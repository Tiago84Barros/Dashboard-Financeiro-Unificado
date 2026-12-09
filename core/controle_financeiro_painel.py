"""Regras do Dashboard e da aba Análises do Controle Financeiro, sem Streamlit.

Uma cópia só: a view do Streamlit e a API do app web chamam estas funções, então
os dois mostram o mesmo número, o mesmo tom e o mesmo texto.

Tons de saída: ``positivo``, ``info``, ``alerta``, ``negativo`` e, só nos
lançamentos, ``neutro``. Quem desenha traduz o tom em cor.
"""
from __future__ import annotations

from datetime import date

from core.controle import _MESES_PT
from core.utils import fmt_moeda

# Quantos lançamentos manuais o Dashboard exibe.
LIMITE_ULTIMOS = 30


def tom_comprometido(pct: float | None) -> str:
    """Tom da renda comprometida: sem renda é ``info``; até 60% é bom; até 80% pede atenção."""
    if pct is None:
        return "info"
    if pct < 60:
        return "positivo"
    if pct < 80:
        return "alerta"
    return "negativo"


def descricao_saldo(status: str, investido_mes: float | None) -> str:
    """Texto sob o saldo líquido, conforme o estado do caixa e o aporte do mês."""
    texto = "Receitas − despesas; aportes não são despesas."
    if status == "aportes_excedem_sobra":
        texto += " Despesas + aportes superam a renda, sem déficit de consumo."
    if investido_mes is not None and investido_mes > 0:
        texto += f" Investido no mês: {fmt_moeda(investido_mes)}"
    return texto


def pct_da_renda(gasto: float, receitas: float) -> float | None:
    """Parcela do gasto sobre a renda, em %, com uma casa. ``None`` sem renda positiva."""
    if receitas > 0:
        return round(gasto / receitas * 100, 1)
    return None


def ultimos_seis(historico: list[dict]) -> list[dict]:
    """Os seis meses mais recentes do histórico (todos, se houver menos de seis)."""
    return list(historico[-6:])


def lancamentos_manuais(transacoes: list[dict]) -> list[dict]:
    """Só o que foi digitado à mão.

    Fatura do cartão (``csv``) e extrato bancário (``import``) vivem nas próprias
    abas e não entram no fluxo manual do mês. Item sem ``source`` conta como manual.
    """
    return [t for t in transacoes if (t.get("source") or "manual") == "manual"]


def rotulo_tipo(tx: dict) -> str:
    return tx.get("tipo_label") or ("entrada" if tx.get("eh_receita") else "saída")


def tom_lancamento(tx: dict) -> str:
    """Tom do lançamento pelo ``tipo_fluxo``: entrada, aporte, transferência ou saída."""
    tipo = tx.get("tipo_fluxo")
    if tipo == "income":
        return "positivo"
    if tipo == "investment":
        return "info"
    if tipo == "transfer":
        return "neutro"
    return "negativo"


def opcoes_mes(n: int, hoje: date) -> list[dict]:
    """``n`` meses, do mês de ``hoje`` para trás: ``{label, ano, mes}``."""
    resultado = []
    for i in range(n):
        m = hoje.month - i
        y = hoje.year
        while m <= 0:
            m += 12
            y -= 1
        resultado.append({"label": f"{_MESES_PT[m]}/{y}", "ano": y, "mes": m})
    return resultado


def indice_periodo_com_dados(opcoes: list[dict], historico: list[dict]) -> int:
    """Índice do mês mais recente realmente presente no histórico (0 se nenhum)."""
    indices = {
        (int(opcao["ano"]), int(opcao["mes"])): indice
        for indice, opcao in enumerate(opcoes)
    }
    periodos_disponiveis: list[tuple[int, int]] = []
    for item in historico:
        try:
            periodo = (int(item["ano"]), int(item["mes"]))
        except (KeyError, TypeError, ValueError):
            continue
        if periodo in indices:
            periodos_disponiveis.append(periodo)

    if not periodos_disponiveis:
        return 0
    return indices[max(periodos_disponiveis)]


# ─────────────────────────────────────────────────────────────────────────────
# Aba Análises
# ─────────────────────────────────────────────────────────────────────────────

# Meta de referência da taxa de poupança, e limiar de atenção (em %).
_POUPANCA_META = 30
_POUPANCA_ATENCAO = 15
# Uso do orçamento da maior categoria: a partir daqui é atenção / estouro (em %).
_ORCAMENTO_ATENCAO = 70
_ORCAMENTO_ESTOURO = 90
# A despesa média por dia é calculada sobre uma base fixa de 30 dias.
DIAS_BASE_DESPESA_MEDIA = 30


def tom_poupanca(taxa: float | None, de_caixa_anterior: bool) -> str:
    """Tom da taxa de poupança.

    Sem renda (``None``) é ``info``. Aporte que veio de caixa anterior pede
    atenção, qualquer que seja a taxa. Depois: 30% ou mais é bom, 15% ou mais
    pede atenção, abaixo disso é ruim.
    """
    if taxa is None:
        return "info"
    if de_caixa_anterior:
        return "alerta"
    if taxa >= _POUPANCA_META:
        return "positivo"
    if taxa >= _POUPANCA_ATENCAO:
        return "alerta"
    return "negativo"


def descricao_poupanca(
    taxa: float | None, saldo: float, investido: float,
    no_teto: bool, de_caixa_anterior: bool,
) -> str:
    """Texto sob a taxa de poupança."""
    if taxa is None:
        return "Sem renda positiva para calcular a taxa."
    return (
        f"(Sobra do mês {fmt_moeda(saldo)} + aportes {fmt_moeda(investido)})"
        " / renda, com teto na renda"
        + (" · no teto" if no_teto else "")
        + " · meta de referência: 30%."
        + (" Mês em déficit: o aporte veio de caixa anterior." if de_caixa_anterior else "")
    )


def maior_categoria(cats: list[dict]) -> dict:
    """A maior categoria do mês (a primeira da lista, já ordenada) e o texto dela.

    Devolve ``{nome, gasto, pct_usado, descricao, tom}``. Sem orçamento cadastrado
    (``pct_usado`` ausente ou ``None``) não há "% do orçamento" a mostrar: o antigo
    limite implícito (gasto × 1,2) dava 83% para qualquer um. Sem categorias, o
    nome é "—" e ``gasto``/``pct_usado`` são ``None``.
    """
    if not cats:
        return {"nome": "—", "gasto": None, "pct_usado": None,
                "descricao": "Sem dados.", "tom": "info"}
    topo = cats[0]
    pct = topo.get("pct_usado")
    gasto = topo["gasto"]
    if pct is None:
        descricao = f"{fmt_moeda(gasto)} · sem orçamento cadastrado"
        tom = "info"
    else:
        descricao = f"{fmt_moeda(gasto)} ({pct:.0f}% do orçamento)"
        tom = ("negativo" if pct >= _ORCAMENTO_ESTOURO else
               "alerta" if pct >= _ORCAMENTO_ATENCAO else "positivo")
    return {"nome": topo["nome"], "gasto": gasto, "pct_usado": pct,
            "descricao": descricao, "tom": tom}


#: Texto sob o "Saldo Acumulado" da aba Análises (a aba Dashboard tem o seu, com o aporte).
DESCRICAO_SALDO_ANALISES = "Receitas − despesas no período; aportes não reduzem este saldo."


def descricao_despesa_dia(n_lancamentos: int | None) -> str:
    """Texto sob a despesa média por dia. Sem a contagem, só a base de dias."""
    base = f"Baseado em {DIAS_BASE_DESPESA_MEDIA} dias"
    return base if n_lancamentos is None else f"{base} · {n_lancamentos} lançamentos"


def despesa_media_dia(despesas: float) -> float:
    """Despesa média por dia, sobre a base fixa de 30 dias que a tela declara."""
    return despesas / DIAS_BASE_DESPESA_MEDIA


def agrupar_categorias_pequenas(
    cats: list, min_pct: float = 3.0, max_itens: int = 7,
) -> list:
    """Mantém as maiores categorias e junta as pequenas em um único "Outros".

    Fica de fora do "Outros": quem tem ao menos ``min_pct`` % do total, até
    ``max_itens`` categorias. A categoria "Outros" que já existe nos dados
    entra na soma. Devolve ordem decrescente, com "Outros" por último.
    """
    total = sum(c["gasto"] for c in cats)
    if total <= 0:
        return list(cats)
    ordenadas = sorted(
        (c for c in cats if str(c["nome"]).strip().lower() != "outros"),
        key=lambda c: c["gasto"], reverse=True,
    )
    grandes = [c for c in ordenadas[:max_itens]
               if c["gasto"] / total * 100 >= min_pct]
    nomes_grandes = {c["nome"] for c in grandes}
    resto = [c for c in cats if c["nome"] not in nomes_grandes]
    resultado = [dict(c) for c in grandes]
    soma_resto = sum(c["gasto"] for c in resto)
    if resto and soma_resto > 0:
        # Só uma categoria pequena e nenhuma "Outros" antes: mantém o nome dela.
        if len(resto) == 1:
            resultado.append(dict(resto[0]))
        else:
            resultado.append({"nome": "Outros", "gasto": soma_resto,
                              "orcamento": 0.0, "pct_usado": 0.0,
                              "tipo_badge": ""})
    return resultado


def serie_cartao_mensal(dados: list[dict], ano: int, hoje: date) -> list[dict]:
    """Série mensal densa dos gastos de cartão: ``[{mes, rotulo "MM/AAAA", total}]``.

    Mostra todos os meses do ano (janeiro até o mês atual, no ano corrente; até
    dezembro nos demais) com 0 onde não houve lançamento manual, e nunca termina
    antes do último mês com dado. Sem dado nenhum devolve ``[]``: não se inventa
    série de zeros.
    """
    if not dados:
        return []
    por_mes = {int(item["mes"]): float(item["total"]) for item in dados}
    mes_fim = hoje.month if ano == hoje.year else 12
    mes_fim = max(mes_fim, max(por_mes))
    return [
        {"mes": m, "rotulo": f"{m:02d}/{ano}", "total": round(por_mes.get(m, 0.0), 2)}
        for m in range(1, mes_fim + 1)
    ]


def patrimonio_investido(por_ano: dict, anos: list) -> list[dict]:
    """Investido por ano e acumulado: ``[{ano, investido, acumulado}]``.

    Usa os investimentos reais do ano; sem eles (zero ou ausente), cai no saldo
    positivo (``max(0, saldo)``).
    """
    resultado = []
    total = 0.0
    for a in anos:
        item = por_ano[a]
        investido = float(item.get("investimentos") or max(0.0, float(item["saldo"])))
        total += investido
        resultado.append({"ano": a, "investido": investido, "acumulado": round(total, 2)})
    return resultado


def aporte_do_mes(historico: list[dict], ano: int, mes: int) -> float:
    """Aporte (``investimentos``) do mês no histórico; ``0.0`` se o mês não está nele."""
    return float(next((h.get("investimentos") or 0.0 for h in historico
                       if h.get("ano") == ano and h.get("mes") == mes), 0.0))


def texto_periodo_sem_lancamentos(rotulo: str) -> str:
    """Aviso de mês sem lançamento liquidado (``rotulo`` como "Dez/2026")."""
    return (f"Não há lançamentos liquidados em {rotulo}. Os indicadores "
            "permanecem zerados até existirem movimentações nesse período.")


_FONTE_ROTULO = {"real": ("Dados reais", "positivo"),
                 "mock_fallback": ("Fallback (mock)", "negativo")}
_FONTE_PADRAO = ("Modo mock", "alerta")


def rotulo_fonte(fonte: str) -> tuple[str, str]:
    """Rótulo e tom do selo de fonte dos dados: real, fallback ou modo mock."""
    return _FONTE_ROTULO.get(fonte, _FONTE_PADRAO)
