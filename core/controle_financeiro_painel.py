"""Regras do Dashboard do Controle Financeiro, sem Streamlit.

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
