"""Regras do Dashboard e da aba Análises do Controle Financeiro, sem Streamlit.

Uma cópia só: a view do Streamlit e a API do app web chamam estas funções, então
os dois mostram o mesmo número, o mesmo tom e o mesmo texto.

Tons de saída: ``positivo``, ``info``, ``alerta``, ``negativo`` e, só nos
lançamentos, ``neutro``. Quem desenha traduz o tom em cor.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date

from core.controle import _MESES_PT
from core.dashboard_geral_calc import POUPANCA_META, tom_taxa
from core.utils import fmt_moeda

# Quantos lançamentos manuais o Dashboard exibe.
LIMITE_ULTIMOS = 30

# Aba Tabelas: os tipos do rádio (mesma ordem e texto), o teto de linhas da
# tabela e a sentinela do "Todos" no ano (só a API usa; o Streamlit usa o texto).
TIPOS_CONSULTA = ("Todos", "Receitas", "Despesas", "Investimentos")
LIMITE_TABELA = 200
ANO_TODOS = "todos"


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
    return ultimos_meses(historico, 6)


def ultimos_meses(historico: list[dict], n: int) -> list[dict]:
    """Os ``n`` meses mais recentes do histórico (todos, se houver menos de ``n``)."""
    return list(historico[-n:]) if n > 0 else []


#: Quantos meses o gráfico do Dashboard do Controle Financeiro e o da despesa
#: média por dia (aba Análises) mostram.
MESES_HISTORICO_CONTROLE = 12


def media_simples(valores: list[float | None]) -> float | None:
    """Média dos valores presentes; ``None`` quando não há nenhum."""
    presentes = [float(v) for v in valores if v is not None]
    return round(sum(presentes) / len(presentes), 2) if presentes else None


def lancamentos_do_caixa(transacoes: list[dict]) -> list[dict]:
    """Os lançamentos que os cartões do mês somam, de qualquer origem.

    Renda conta toda entrada; despesa e aporte contam o que não é compra no
    cartão de crédito (essa sai na fatura, que tem aba própria). A lista segue
    a mesma regra: antes ela mostrava só o digitado à mão e escondia, por
    exemplo, o salário trazido pelo banco que a Renda já somava.
    """
    return [t for t in transacoes
            if t.get("eh_receita") or t.get("account_type") != "credit_card"]


#: Rótulo da origem de cada lançamento, pela coluna ``source``.
ORIGENS = {"manual": "Manual", "open_banking": "Banco", "import": "Extrato",
           "csv": "Fatura"}


def rotulo_origem(tx: dict) -> str:
    source = tx.get("source") or "manual"
    return ORIGENS.get(source, source.replace("_", " ").capitalize())


def editavel_no_painel(tx: dict) -> bool:
    """Todo lançamento da lista se edita aqui, menos o da conta do cartão.

    A origem não decide: a aba Tabelas já editava as linhas do banco e do
    extrato pelo mesmo ``atualizar_transacao``, que preserva a origem. O da
    conta do cartão tem campos próprios (parcela, pagamento) e se edita na aba
    Cartão de Crédito.
    """
    return tx.get("account_type") != "credit_card"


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
    return tom_taxa(taxa, de_caixa_anterior)  # limiares: core.dashboard_geral_calc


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
        + f" · meta de referência: {POUPANCA_META}%."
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


#: Texto sob o gráfico da despesa média por dia de cada mês (aba Análises).
DESCRICAO_DESPESA_DIA_12M = (
    f"Despesa liquidada do mês dividida por {DIAS_BASE_DESPESA_MEDIA} dias, a mesma base "
    "do cartão Despesa Média / Dia. Compras no cartão de crédito e aportes não entram. "
    "A linha tracejada é a média dos meses mostrados."
)


#: Texto sob o gráfico da renda de cada mês (aba Análises).
DESCRICAO_RENDA_12M = (
    "Entradas liquidadas do mês, a mesma base do cartão Renda do Dashboard. "
    "Resgates e outros lançamentos de investimento não entram. "
    "A linha tracejada é a média dos meses mostrados."
)


#: Texto sob o gráfico da despesa de cada mês (aba Análises).
DESCRICAO_DESPESA_12M = (
    "Despesas liquidadas do mês, a mesma base do cartão Despesas do Dashboard. "
    "Compras no cartão de crédito e aportes não entram. "
    "A linha tracejada é a média dos meses mostrados."
)


#: Texto sob o gráfico do dinheiro transferido para investimentos (aba Análises).
DESCRICAO_INVESTIMENTOS_12M = (
    "Dinheiro enviado para investimentos no mês, a mesma base das barras Investimentos do Dashboard. "
    "Resgates não são descontados. "
    "A linha tracejada é a média dos meses mostrados."
)


def _serie_12m(historico: list[dict], valor_do_mes: Callable[[dict], float | None]) -> dict:
    """``{"meses": [{ano, mes, rotulo, valor}], "media"}`` dos últimos 12 meses do histórico.

    Mês em que ``valor_do_mes`` devolve ``None`` fica ``None`` e não entra na média.
    """
    meses = []
    for h in ultimos_meses(historico, MESES_HISTORICO_CONTROLE):
        valor = valor_do_mes(h)
        meses.append({
            "ano": h["ano"], "mes": h["mes"],
            "rotulo": h.get("label") or f"{_MESES_PT[h['mes']]}/{str(h['ano'])[-2:]}",
            "valor": None if valor is None else round(valor, 2),
        })
    return {"meses": meses, "media": media_simples([m["valor"] for m in meses])}


def serie_despesa_dia(historico: list[dict]) -> dict:
    """Despesa média por dia de cada um dos últimos 12 meses do histórico, e a média."""
    def valor(h: dict) -> float | None:
        despesas = h.get("despesas")
        return None if despesas is None else despesa_media_dia(float(despesas))

    return _serie_12m(historico, valor)


def serie_renda_mensal(historico: list[dict]) -> dict:
    """Renda de cada um dos últimos 12 meses do histórico, e a média."""
    def valor(h: dict) -> float | None:
        receitas = h.get("receitas")
        return None if receitas is None else float(receitas)

    return _serie_12m(historico, valor)


def serie_despesa_mensal(historico: list[dict]) -> dict:
    """Despesa de cada um dos últimos 12 meses do histórico, e a média."""
    def valor(h: dict) -> float | None:
        despesas = h.get("despesas")
        return None if despesas is None else float(despesas)

    return _serie_12m(historico, valor)


def serie_investimentos_mensal(historico: list[dict]) -> dict:
    """Dinheiro transferido para investimentos em cada um dos últimos 12 meses, e a média."""
    def valor(h: dict) -> float | None:
        investimentos = h.get("investimentos")
        return None if investimentos is None else float(investimentos)

    return _serie_12m(historico, valor)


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
        # Sem investimento (zero ou ausente) cai no saldo positivo; saldo ausente conta 0.
        investido = float(item.get("investimentos")
                          or max(0.0, float(item.get("saldo") or 0.0)))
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


# ── Aba Tabelas: consulta de lançamentos ─────────────────────────────────────

_FLUXO_POR_TIPO = {"Receitas": "income", "Despesas": "expense", "Investimentos": "investment"}


def fluxo_do_tipo(tipo: str) -> str | None:
    """``tipo_fluxo`` do tipo marcado no rádio; ``None`` ("Todos") não recorta."""
    return _FLUXO_POR_TIPO.get(tipo)


def opcoes_consulta(todos: list[dict]) -> dict:
    """Opções dos seletores: categorias em ordem e anos do mais recente ao mais antigo.

    Calculadas sobre todos os lançamentos, fatura de cartão incluída.
    """
    return {
        "categorias": sorted({t["categoria"] for t in todos}),
        "anos": sorted({t.get("ano") for t in todos if t.get("ano")}, reverse=True),
    }


def dias_disponiveis(todos: list[dict], ano: int | None, mes: int | None) -> list[int]:
    """Dias com lançamento em ``ano``/``mes``; ``[]`` se o ano ou o mês é ``None``."""
    if ano is None or mes is None:
        return []
    return sorted({
        t.get("dia") for t in todos
        if t.get("ano") == ano and t.get("mes") == mes and t.get("dia")
    })


def _como_inteiro(valor: object) -> int | None:
    try:
        return int(valor)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None


def normalizar_consulta(todos: list[dict], categoria: str, ano: int | str | None,
                        mes: int | None, dia: int | None) -> dict:
    """Valor fora das opções cai no padrão, como o ``selectbox`` do Streamlit.

    Categoria desconhecida vira "Todas". Ano ausente ou desconhecido vira o mais
    recente (``None`` se não há ano algum); ``ANO_TODOS`` vira ``None`` ("Todos").
    Mês fora de 1 a 12 vira ``None``. Dia só vale com ano e mês e se existir
    lançamento nele; senão vira ``None``.
    """
    opcoes = opcoes_consulta(todos)
    anos = opcoes["anos"]
    if categoria not in opcoes["categorias"]:
        categoria = "Todas"
    if ano == ANO_TODOS:
        ano_ok = None
    else:
        ano_int = _como_inteiro(ano)
        ano_ok = ano_int if ano_int in anos else (anos[0] if anos else None)
    mes_int = _como_inteiro(mes)
    mes_ok = mes_int if mes_int is not None and 1 <= mes_int <= 12 else None
    dia_int = _como_inteiro(dia)
    dia_ok = dia_int if dia_int in dias_disponiveis(todos, ano_ok, mes_ok) else None
    return {"categoria": categoria, "ano": ano_ok, "mes": mes_ok, "dia": dia_ok}


def resumo_consulta(txs_periodo: list[dict], tipo: str) -> dict:
    """Linhas e totais da consulta.

    ``txs_periodo`` já vem recortado por período, categoria e busca, mas NÃO pelo
    tipo. ``linhas`` é o período recortado pelo tipo e ``total_filtrado`` soma o
    ``abs(valor)`` delas. Entradas, Saídas e Investimentos somam por ``tipo_fluxo``
    sobre o período inteiro e não mudam com o tipo marcado: com "Despesas"
    marcado, Entradas e Investimentos seguem mostrando o que há no período.
    """
    fluxo = fluxo_do_tipo(tipo)
    linhas = [t for t in txs_periodo if fluxo is None or t.get("tipo_fluxo") == fluxo]

    def _soma(f: str) -> float:
        return sum(abs(t["valor"]) for t in txs_periodo if t.get("tipo_fluxo") == f)

    return {
        "linhas": linhas,
        "total_filtrado": sum(abs(t["valor"]) for t in linhas),
        "entradas": _soma("income"),
        "saidas": _soma("expense"),
        "investimentos": _soma("investment"),
    }


# ── Aba Tabelas: extratos bancários importados ───────────────────────────────

def rotulo_categoria_extrato(row: dict) -> str:
    """Categoria de um movimento de extrato: confirmada, nome, sugerida ou "Pendente"."""
    return str(row.get("categoria_confirmada_nome") or row.get("categoria_nome")
               or row.get("categoria_sugerida_texto") or "Pendente")


def opcoes_extratos(rows: list[dict]) -> dict:
    """Opções dos filtros do extrato, em ordem e só do que existe nas linhas."""
    return {
        "bancos": sorted({str(r.get("banco") or "") for r in rows if r.get("banco")}),
        "direcoes": sorted({str(r.get("direcao") or "") for r in rows if r.get("direcao")}),
        "categorias": sorted({rotulo_categoria_extrato(r) for r in rows}),
    }


def filtrar_extratos(rows: list[dict], banco: str, direcao: str, categoria: str) -> list[dict]:
    """Filtra por banco, direção e categoria; "Todos"/"Todas" não filtra."""
    return [
        r for r in rows
        if (banco == "Todos" or r.get("banco") == banco)
        and (direcao == "Todos" or r.get("direcao") == direcao)
        and (categoria == "Todas" or rotulo_categoria_extrato(r) == categoria)
    ]
