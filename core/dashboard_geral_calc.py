"""Contas do Dashboard Geral que não dependem de Streamlit.

A tela do Streamlit (``views/dashboard_geral.py``) e a API do piloto web
(``api/dashboard_payload.py``) chamam estas mesmas funções. Corrigir uma conta
aqui corrige as duas telas (regra "gêmeos" do CLAUDE.md).
"""
from __future__ import annotations

from datetime import date

MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr",
    5: "Mai", 6: "Jun", 7: "Jul", 8: "Ago",
    9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}

#: Rótulo curto do estado do caixa, para o detalhe dos KPIs.
ROTULO_STATUS_CAIXA = {
    "deficit": "déficit de caixa",
    "aportes_excedem_sobra": "positivo · aportes acima da sobra",
    "equilibrio": "em equilíbrio",
    "superavit": "positivo",
}

_LEITURA_POR_STATUS = {
    "deficit": "As despesas superaram as receitas no período: houve déficit de caixa.",
    "aportes_excedem_sobra": (
        "As despesas ficaram abaixo das receitas; o que passou da renda foi "
        "aporte em investimentos, não consumo."
    ),
    "equilibrio": "Receitas e despesas se anularam no período.",
}
_LEITURA_PADRAO = "As despesas ficaram abaixo das receitas: sobrou caixa no mês."


def rotulo_mes_curto(ano: int | str, mes: int) -> str:
    """Rótulo curto de um mês do histórico, ex. "Dez/26" (view e API usam o mesmo)."""
    return f"{MESES_PT[mes]}/{str(ano)[2:]}"


def rotulo_do_periodo(tem_mes_corrente: bool, visao: dict, hoje: date) -> str:
    """Rótulo "Período" do cabeçalho, casado com a origem dos KPIs.

    Sem lançamento no mês corrente, receitas e despesas vêm de `fluxo_mes`, que
    é o último mês com dado. O rótulo era sempre o de hoje: em 1º de setembro a
    tela dizia "Set" sobre os números de agosto.
    """
    atual = f"{MESES_PT[hoje.month]} {hoje.year}"
    if tem_mes_corrente:
        return atual
    return visao.get("mes_referencia") or atual


def mes_parcial_ate(tem_mes_corrente: bool, hoje: date) -> date | None:
    """Dia de corte quando os KPIs são do mês corrente (sempre parcial: o dia
    de hoje ainda não fechou); None quando vêm do último mês fechado."""
    return hoje if tem_mes_corrente else None


def is_exterior_position(pos: dict) -> bool:
    pais = str(pos.get("pais") or pos.get("country") or "BR").upper()
    moeda = str(pos.get("moeda") or "BRL").upper()
    return pais not in ("", "BR") or moeda != "BRL"


def split_br_ext(posicoes: list) -> tuple[float, float]:
    br = sum(float(p.get("valor_mercado") or 0) for p in posicoes if not is_exterior_position(p))
    ext = sum(float(p.get("valor_mercado") or 0) for p in posicoes if is_exterior_position(p))
    return round(br, 2), round(ext, 2)


def n_efetivo(posicoes: list) -> float:
    if not posicoes:
        return 0.0
    hhi = sum((float(p.get("pct_carteira") or 0) / 100) ** 2 for p in posicoes)
    return round(1 / hhi, 1) if hhi > 0 else 0.0


def top5_pct(posicoes: list) -> float:
    ordenadas = sorted(posicoes, key=lambda p: float(p.get("pct_carteira") or 0), reverse=True)
    return sum(float(p.get("pct_carteira") or 0) for p in ordenadas[:5])


def maior_posicao(posicoes: list) -> dict | None:
    if not posicoes:
        return None
    return max(posicoes, key=lambda p: float(p.get("pct_carteira") or 0))


def maiores_posicoes(posicoes: list, n: int = 10) -> list[dict]:
    """As `n` maiores por valor de mercado, da maior para a menor."""
    return sorted(posicoes, key=lambda p: float(p.get("valor_mercado") or 0), reverse=True)[:n]


def label_tesouro_codigo(ticker: str) -> str | None:
    codigo = (ticker or "").upper().strip()
    if not codigo:
        return None
    ano = "".join(ch for ch in codigo if ch.isdigit())
    ano = ano[-4:] if len(ano) >= 4 else ""
    if codigo.startswith("TSELIC"):
        return f"Tesouro Selic {ano}".strip()
    if codigo.startswith("TIPCA"):
        return f"Tesouro IPCA+ {ano}".strip()
    if codigo.startswith("TPRE"):
        return f"Tesouro Prefixado {ano}".strip()
    if codigo.startswith("TEDUCA"):
        return f"Tesouro Educa+ {ano}".strip()
    return None


def is_rf_ou_tesouro(classe: str) -> bool:
    nome_lower = (classe or "").lower()
    return any(k in nome_lower for k in ("tesouro", "renda fixa", "fundo rf", "fundo renda fixa"))


def short_asset_label(label: str, max_len: int = 30) -> str:
    texto = " ".join(str(label or "").split())
    if len(texto) <= max_len:
        return texto
    return texto[:max_len - 1].rstrip() + "…"


def portfolio_position_label(pos: dict) -> str:
    ticker = str(pos.get("ticker") or "").upper().strip()
    nome = str(pos.get("nome") or "").strip()
    classe = str(pos.get("classe") or "")

    if "tesouro" in classe.lower():
        return label_tesouro_codigo(ticker) or nome or ticker

    if is_rf_ou_tesouro(classe):
        if nome and nome.upper() != ticker:
            return nome
        if ticker and not ticker[:1].isalpha():
            return f"{classe} {ticker}".strip()

    return ticker or nome


# ── Tons dos KPIs ─────────────────────────────────────────────────────────────
# O tom é uma palavra; cada tela escolhe a cor (Streamlit: hex da paleta;
# web: variável CSS). A decisão "isto é bom, atenção ou ruim" fica aqui.

def tom_saldo(status: str) -> str:
    """Mesma regra da tela de Controle Financeiro: vermelho só em déficit de
    consumo; azul quando despesas + aportes passam da renda (alocação, não
    gasto); verde no restante."""
    if status == "deficit":
        return "negativo"
    if status == "aportes_excedem_sobra":
        return "info"
    return "positivo"


# Limiares da taxa de poupança (em %): fonte única do Dashboard Geral e da aba
# Análises do Controle Financeiro (``core.controle_financeiro_painel.tom_poupanca``
# chama ``tom_taxa``).
POUPANCA_META = 30
POUPANCA_ATENCAO = 15


def tom_taxa(taxa: float, de_caixa_anterior: bool) -> str:
    """Tom da taxa de poupança já calculada. Aporte de caixa anterior pede atenção, qualquer taxa."""
    if de_caixa_anterior:
        return "alerta"
    if taxa >= POUPANCA_META:
        return "positivo"
    if taxa >= POUPANCA_ATENCAO:
        return "alerta"
    return "negativo"


def rotulo_taxa(taxa: float, de_caixa_anterior: bool) -> str:
    if de_caixa_anterior:
        return "déficit no mês · aporte veio de caixa anterior"
    return "atingida" if taxa >= POUPANCA_META else "em acompanhamento"


def tom_rentabilidade(rentab: float) -> str:
    return "positivo" if rentab >= 0 else "negativo"


def rotulo_fonte(fonte: str) -> tuple[str, str]:
    """(rótulo, tom) da origem dos dados do painel."""
    if fonte == "real":
        return "Dados reais", "positivo"
    if fonte == "mock_fallback":
        return "Fallback demonstrativo", "negativo"
    return "Dados de demonstração", "alerta"


def leitura_do_mes(status: str) -> str:
    return _LEITURA_POR_STATUS.get(status, _LEITURA_PADRAO)
