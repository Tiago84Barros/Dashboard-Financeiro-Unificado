"""Aba 🔍 Análise de Empresa dos EUA: a regra única da tela.

O Streamlit (``views/empresas_americanas.py::_tab_empresa``) e a API da web
(``api/empresas_americanas_payload.py``) leem daqui os mesmos números, os
mesmos cards e os mesmos avisos. A tela só desenha: escolhe o período do
gráfico, as séries ligadas e as cores de cada tom.

Nada aqui grava, registra lacuna ou chama LLM. Os avisos saem como
``{"codigo", "mensagem"}``; o Streamlit os registra com ``aviso_lacuna`` e a
API os devolve na lista de avisos.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.busca_empresa import buscar_empresas
from core.crescimento import sem_ano_em_curso, ultimo_preco_nao_positivo
from core.market_companies import us_logo_url
from core.us_company_analysis import (
    annual_dividends,
    annual_price_returns,
    derive_metric_history,
    last_value,
    numeric_financials,
    regression_growth,
)

POSITIVO, NEGATIVO, NEUTRO = "positivo", "negativo", "neutro"

MSG_SEM_BUSCA = "Digite um ticker ou o nome da empresa e clique em **Analisar**."
MSG_NADA_ACHADO = "Nenhuma empresa com esse ticker ou nome no universo americano publicado."
MSG_FORA_DA_VITRINE = "Ticker não encontrado no universo americano publicado."
MSG_SEM_UNIVERSO = "Sem empresas com demonstrações suficientes para análise."

# Períodos do gráfico de preço, em dias corridos até a última cotação.
PERIODOS = {"1A": 365, "3A": 1095, "5A": 1825, "Máx": None}
PERIODO_PADRAO = "Máx"

DEMONSTRACOES = {
    "revenue": "Receita Líquida", "ebit": "EBIT", "ebitda": "EBITDA",
    "net_income": "Lucro Líquido", "total_equity": "Patrimônio Líquido",
    "net_debt": "Dívida Líquida", "total_debt": "Dívida Total",
    "total_assets": "Ativo Total",
}
MULTIPLOS = {
    "net_margin": "Margem Líquida", "operating_margin": "Margem Operacional",
    "roe": "ROE", "roa": "ROA", "roic": "ROIC", "fcf_margin": "Margem FCL",
    "dividend_yield": "Dividend Yield", "payout": "Payout",
}
FLUXO_CAIXA = {
    "operating_cash_flow": "FCO (Operacional)",
    "investing_cash_flow": "FCI (Investimento)",
    "free_cash_flow": "FCL (Livre)",
}
# (rótulo, coluna, menor é melhor). Só os três primeiros entram no gráfico.
CAPITAL = (
    ("Caixa", "cash_and_equivalents", False), ("Dívida CP", "short_term_debt", True),
    ("Dívida LP", "long_term_debt", True), ("Dívida Total", "total_debt", True),
    ("Dívida Líquida", "net_debt", True), ("Patrimônio Líquido", "total_equity", False),
)
TRILHAS = {
    "score_quality": "Qualidade",
    "score_growth": "Crescimento",
    "score_solidity": "Solidez",
    "score_capital_efficiency": "Efic. Capital",
    "score_valuation": "Avaliação",
    "score_shareholder": "Retorno ao acionista",
}
AVISO_DILUICAO = "⚠️ Diluição: a emissão de ações supera as recompras."


# ── Formatação (a mesma em toda a aba) ─────────────────────────────────────

def score_label(value) -> tuple[str, str]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "Sem classificação", "neutro"
    if v >= 75:
        return "Excelente", "sucesso"
    if v >= 65:
        return "Forte", "info"
    if v >= 50:
        return "Neutra", "neutro"
    if v >= 35:
        return "Fraca", "alerta"
    return "Crítica", "erro"


def fmt_pct(value, decimals: int = 1) -> str:
    try:
        v = float(value)
        return "—" if not np.isfinite(v) else f"{v * 100:.{decimals}f}%"
    except (TypeError, ValueError):
        return "—"


def fmt_ratio(value, decimals: int = 1) -> str:
    try:
        v = float(value)
        return "—" if not np.isfinite(v) else f"{v:.{decimals}f}×"
    except (TypeError, ValueError):
        return "—"


def fmt_usd(value) -> str:
    try:
        v = float(value)
        if not np.isfinite(v):
            return "—"
    except (TypeError, ValueError):
        return "—"
    sign = "-" if v < 0 else ""
    n = abs(v)
    if n >= 1e12:
        return f"{sign}US$ {n / 1e12:.2f} tri"
    if n >= 1e9:
        return f"{sign}US$ {n / 1e9:.2f} bi"
    if n >= 1e6:
        return f"{sign}US$ {n / 1e6:.2f} mi"
    return f"{sign}US$ {n:,.2f}"


def fmt_growth(value) -> str:
    try:
        v = float(value)
        return "—" if not np.isfinite(v) else f"{v:+.2%}"
    except (TypeError, ValueError):
        return "—"


def tom_do_valor(value, *, invert: bool = False) -> str:
    """Positivo pinta de verde; ``invert`` para o que é melhor menor (dívida).

    Zero conta como negativo (sem ``invert``), como sempre foi na tela.
    """
    try:
        v = float(value)
        if not np.isfinite(v):
            return NEUTRO
        positive = v > 0
        if invert:
            positive = not positive
        return POSITIVO if positive else NEGATIVO
    except (TypeError, ValueError):
        return NEUTRO


def _card(rotulo: str, valor: str, legenda: str, tom: str) -> dict:
    return {"rotulo": rotulo, "valor": valor, "legenda": legenda, "tom": tom}


# ── Busca ──────────────────────────────────────────────────────────────────

def preparar_universo(scored: pd.DataFrame | None) -> pd.DataFrame:
    """Universo pontuado com ``symbol`` em caixa alta; vazio quando não há."""
    if scored is None or scored.empty:
        return pd.DataFrame()
    out = scored.copy()
    out["symbol"] = out["symbol"].astype(str).str.upper()
    return out


def candidatos_da_busca(universo: pd.DataFrame, texto: str) -> list[tuple[str, str]]:
    """Mesma regra da aba B3 (core.busca_empresa): um candidato abre direto,
    vários viram botões de escolha, nenhum vira aviso."""
    if universo is None or universo.empty or not (texto or "").strip():
        return []
    return buscar_empresas(texto, universo, set(universo["symbol"]),
                           col_ticker="symbol", col_nome="name")


def rotulo_candidato(ticker: str, nome: str) -> str:
    return ticker if nome == ticker else f"{ticker} — {nome}"


# ── Preços ─────────────────────────────────────────────────────────────────

def preparar_precos(prices: pd.DataFrame | None) -> tuple[pd.DataFrame, pd.Timestamp | None]:
    """Datas e preços numéricos, em ordem, e o corte do ajuste quebrado.

    Mesmo corte da Empresas B3: antes do último preço ≤ 0 o ajuste por
    proventos quebrou e a série está noutra escala.
    """
    if prices is None or prices.empty:
        return (pd.DataFrame() if prices is None else prices.copy()), None
    out = prices.copy()
    out["date"] = pd.to_datetime(out["date"], errors="coerce")
    out["price"] = pd.to_numeric(out["price"], errors="coerce")
    out = out.dropna().sort_values("date")
    corte = ultimo_preco_nao_positivo(out["date"], out["price"])
    if corte is not None:
        out = out[out["date"] > corte]
    return out, corte


def inicio_do_periodo(prices: pd.DataFrame, periodo: str) -> pd.Timestamp | None:
    """Primeira data que o período mostra; ``None`` mostra tudo."""
    days = PERIODOS.get(periodo)
    if not days or prices is None or prices.empty:
        return None
    return prices["date"].max() - pd.Timedelta(days=days)


def filtrar_periodo(prices: pd.DataFrame, periodo: str) -> pd.DataFrame:
    inicio = inicio_do_periodo(prices, periodo)
    return prices if inicio is None else prices[prices["date"] >= inicio]


def retornos_do_preco(prices: pd.DataFrame) -> pd.DataFrame:
    """Retorno por ano civil, em ordem cronológica, com o texto da barra.

    "2026 (até 28/10)": o ano aberto é acumulado no ano, não o do ano.
    """
    annual = annual_price_returns(prices)
    if annual.empty:
        return pd.DataFrame(columns=["Ano", "Retorno", "Positivo", "Texto"])
    annual = annual.sort_values("Ano").copy()
    annual["Ano"] = annual["Rotulo"]
    annual["Positivo"] = annual["Retorno"] >= 0
    annual["Texto"] = annual["Retorno"].map(lambda value: f"{value:+.2f}%")
    return annual[["Ano", "Retorno", "Positivo", "Texto"]].reset_index(drop=True)


# ── Séries com seletor ─────────────────────────────────────────────────────

def _colunas_com_dado(frame: pd.DataFrame, mapa: dict[str, str]) -> list[str]:
    return [c for c in mapa if c in frame and frame[c].notna().any()]


def _serie_escolhivel(frame: pd.DataFrame, mapa: dict[str, str],
                      padrao: list[str] | None, *, escala: float = 1.0) -> dict | None:
    colunas = _colunas_com_dado(frame, mapa)
    if not colunas:
        return None
    rotulos = [mapa[c] for c in colunas]
    if padrao is None:
        escolha = rotulos[:2]
    else:
        escolha = [r for r in padrao if r in rotulos] or rotulos[:2]
    tabela = frame[["fiscal_year", *colunas]].copy()
    if escala != 1.0:
        tabela[colunas] = tabela[colunas] * escala
    return {"colunas": colunas, "rotulos": dict(zip(colunas, rotulos)),
            "padrao": escolha, "tabela": tabela.reset_index(drop=True)}


# ── Montagem ───────────────────────────────────────────────────────────────

def _cards_cagr(financials: pd.DataFrame, dividend_history: pd.DataFrame,
                dividends: pd.DataFrame | None) -> list[dict]:
    # Proventos somados por ano civil: o ano em curso ainda não acabou e
    # entraria no CAGR como queda. A série GAAP é por exercício fiscal, fechado.
    dividend_source = (sem_ano_em_curso(dividend_history, "fiscal_year")
                       if dividends is not None and not dividends.empty
                       else dividend_history)
    cards = []
    for rotulo, campo, fonte in (
        ("Receita Líquida", "revenue", financials),
        ("EBIT", "ebit", financials),
        ("Lucro Líquido", "net_income", financials),
        ("Dividendos", "dividends_per_share", dividend_source),
    ):
        growth = regression_growth(fonte, campo)
        rate = growth.taxa if growth is not None else None
        legenda = growth.legenda() if growth is not None else "Sem histórico"
        cards.append(_card(rotulo, fmt_growth(rate), legenda, tom_do_valor(rate)))
    return cards


def _cards_ultimo(financials: pd.DataFrame, row) -> list[dict]:
    cards = []
    for rotulo, campo, campo_row, invert in (
        ("Receita Líquida", "revenue", "_revenue", False),
        ("EBIT", "ebit", "_ebit", False),
        ("Lucro Líquido", "net_income", "_net_income", False),
        ("Dívida Líquida", "net_debt", "_net_debt", True),
    ):
        value = last_value(financials, campo)
        if value is None:
            value = row.get(campo_row)
        cards.append(_card(rotulo, fmt_usd(value), "Último registro SEC/GAAP",
                           tom_do_valor(value, invert=invert)))
    return cards


def _cards_de_indicadores(history: pd.DataFrame, row) -> dict[str, list[dict]]:
    def latest(name: str, row_name: str | None = None):
        value = last_value(history, name)
        if value is None and row_name:
            value = row.get(row_name)
        return value

    rentabilidade = []
    for rotulo, metrica, metrica_row, legenda in (
        ("Margem Líquida", "net_margin", "net_margin", "% Lucro/Receita"),
        ("Margem Operacional", "operating_margin", "operating_margin", "% EBIT/Receita"),
        ("ROE", "roe", "roe", "Retorno s/ PL"), ("ROA", "roa", "roa", "Retorno s/ Ativos"),
        ("ROIC", "roic", "roic", "Retorno s/ Capital"),
        ("Dividend Yield", "dividend_yield", None, "Dividendos/Preço"),
    ):
        value = latest(metrica, metrica_row)
        rentabilidade.append(_card(rotulo, fmt_pct(value, 2), legenda, tom_do_valor(value)))

    valuation = []
    for rotulo, metrica, metrica_row, legenda in (
        ("P/VP", "p_b", None, "Preço/Valor Patrimonial"),
        ("P/L", "pe", "pe", "Preço/Lucro"),
        ("EV/EBIT", "ev_ebit", "ev_ebit", "Valor Empresa/EBIT"),
        ("P/FCL", "p_fcf", "p_fcf", "Preço/Fluxo de Caixa Livre"),
    ):
        value = latest(metrica, metrica_row)
        valuation.append(_card(rotulo, fmt_ratio(value, 2), legenda, tom_do_valor(value)))
    payout = latest("payout")
    valuation.append(_card("Payout", fmt_pct(payout, 2), "% Lucro distribuído",
                           tom_do_valor(payout)))

    estrutura = []
    for rotulo, metrica, metrica_row, legenda, invert in (
        ("Endividamento", "debt_to_equity", "debt_to_equity", "Dívida Total/PL", True),
        ("Alavancagem Fin.", "financial_leverage", None, "Ativos/PL", True),
        ("Liquidez Corrente", "current_ratio", "current_ratio",
         "Ativo Circ./Passivo Circ.", False),
    ):
        value = latest(metrica, metrica_row)
        estrutura.append(_card(rotulo, fmt_ratio(value, 2), legenda,
                               tom_do_valor(value, invert=invert)))
    return {"rentabilidade": rentabilidade, "valuation": valuation, "estrutura": estrutura}


def bloco_score(row) -> dict:
    """Cards, selo, alerta de diluição e radar da seção 🏆."""
    rotulo, tipo = score_label(row.get("score"))
    variacao = row.get("share_count_cagr_3y")
    diluicao = variacao is not None and float(variacao) > 0.02
    return {
        "selo": {"rotulo": rotulo, "tipo": tipo},
        "principais": [
            {"rotulo": "Pontuação fundamentalista", "valor": f"{row.get('score', 0):.1f}/100"},
            {"rotulo": "Cobertura", "valor": f"{row.get('coverage', 0):.0f}%"},
            {"rotulo": "ROIC", "valor": fmt_pct(row.get("roic"))},
            {"rotulo": "Retorno do fluxo de caixa livre", "valor": fmt_pct(row.get("fcf_yield"))},
        ],
        # SBC e diluição entraram no score v0.5.0 (auditoria 2026-07): a margem de
        # caixa GAAP soma a remuneração em ações de volta, e recompra só cria valor
        # se a base acionária realmente encolher.
        "acionista": [
            {"rotulo": "Remuneração em ações / receita", "valor": fmt_pct(row.get("sbc_to_revenue"))},
            {"rotulo": "Margem de FCL ex-SBC", "valor": fmt_pct(row.get("fcf_ex_sbc_margin"))},
            {"rotulo": "Variação da base acionária (3a)", "valor": fmt_pct(variacao)},
        ],
        "diluicao": AVISO_DILUICAO if diluicao else None,
        "radar": [{"rotulo": nome, "nota": float(row.get(col, 50))}
                  for col, nome in TRILHAS.items()],
    }


def montar_analise(symbol: str, row, financials_raw: pd.DataFrame | None,
                   market_data: dict | None) -> dict:
    """Tudo o que a aba mostra de ``symbol``.

    ``row`` é a linha do universo pontuado já localizada
    (``localize_us_company_frame``); ``financials_raw`` e ``market_data`` são o
    que ``core.us_data`` devolve.
    """
    financials = numeric_financials(financials_raw)
    md = market_data if isinstance(market_data, dict) else {}
    prices_raw = md.get("prices", pd.DataFrame())
    dividends = md.get("dividends", pd.DataFrame())
    prices, corte = preparar_precos(prices_raw)
    history = derive_metric_history(financials, prices, dividends)
    dividend_history = annual_dividends(financials, dividends)
    current_price = (last_value(prices.rename(columns={"price": "value"}), "value")
                     if not prices.empty else None)

    avisos: list[dict] = []

    def aviso(codigo: str, mensagem: str) -> None:
        avisos.append({"codigo": codigo, "mensagem": mensagem})

    if corte is not None:
        aviso("tela.eua.preco_ajustado_quebrado",
              f"Preço ajustado chega a ≤ 0 até {corte:%d/%m/%Y}: o histórico "
              "anterior foi omitido do gráfico, do retorno anual e dos múltiplos "
              "históricos.")
    if prices.empty:
        aviso("tela.eua.precos_sem_historico",
              "Histórico de preços ainda não publicado para este ticker.")
    retornos = retornos_do_preco(prices)
    if retornos.empty:
        aviso("tela.eua.retornos_anuais_sem_precos",
              "Retornos anuais dependem da publicação do histórico de preços.")
    demonstracoes = _serie_escolhivel(financials, DEMONSTRACOES,
                                      ["Receita Líquida", "Lucro Líquido"])
    if demonstracoes is None:
        aviso("tela.eua.demonstracoes_sem_historico",
              "Demonstrações históricas indisponíveis para este ticker.")
    if dividend_history.empty:
        aviso("tela.eua.dividendos_sem_historico",
              "Sem histórico de dividendos por ação publicado.")
    multiplos = _serie_escolhivel(history, MULTIPLOS, None, escala=100.0)
    if multiplos is None:
        aviso("tela.eua.margens_sem_historico",
              "Histórico de margens e retornos ainda indisponível.")

    fluxo_cols = _colunas_com_dado(financials, FLUXO_CAIXA)
    capital_mapa = {campo: rotulo for rotulo, campo, _ in CAPITAL}
    capital_cols = _colunas_com_dado(financials, {c: capital_mapa[c] for _, c, _ in CAPITAL[:3]})

    return {
        "symbol": symbol,
        "nome": str(row.get("name", "")),
        "setor": str(row.get("sector", "—")),
        "industria": str(row.get("industry", "—")),
        "logo": us_logo_url(symbol),
        "preco_atual": current_price,
        "preco_texto": f"US$ {current_price:,.2f}" if current_price is not None else "—",
        "precos": prices,
        "corte_preco": corte,
        "retornos": retornos,
        "cagr": _cards_cagr(financials, dividend_history, dividends),
        "ultimo": _cards_ultimo(financials, row),
        "demonstracoes": demonstracoes,
        "dividendos": dividend_history.reset_index(drop=True),
        "multiplos": multiplos,
        "caixa": [_card(rotulo, fmt_usd(last_value(financials, campo)), "Fonte: SEC/GAAP",
                        tom_do_valor(last_value(financials, campo)))
                  for campo, rotulo in FLUXO_CAIXA.items()],
        "fluxo": ({"colunas": fluxo_cols, "rotulos": {c: FLUXO_CAIXA[c] for c in fluxo_cols},
                   "tabela": financials[["fiscal_year", *fluxo_cols]].reset_index(drop=True)}
                  if fluxo_cols else None),
        "capital": [_card(rotulo, fmt_usd(last_value(financials, campo)),
                          "Último período disponível",
                          tom_do_valor(last_value(financials, campo), invert=invert))
                    for rotulo, campo, invert in CAPITAL],
        "capital_grafico": ({"colunas": capital_cols,
                             "rotulos": {c: capital_mapa[c] for c in capital_cols},
                             "tabela": financials[["fiscal_year", *capital_cols]].reset_index(drop=True)}
                            if capital_cols else None),
        **_cards_de_indicadores(history, row),
        "score": bloco_score(row),
        "avisos": avisos,
        # Para o contexto do chat do ativo (só no Streamlit).
        "financials": financials,
        "history": history,
    }


__all__ = [
    "AVISO_DILUICAO", "CAPITAL", "DEMONSTRACOES", "FLUXO_CAIXA", "MSG_FORA_DA_VITRINE",
    "MSG_NADA_ACHADO", "MSG_SEM_BUSCA", "MSG_SEM_UNIVERSO", "MULTIPLOS", "PERIODOS",
    "PERIODO_PADRAO", "TRILHAS", "bloco_score", "candidatos_da_busca", "filtrar_periodo",
    "fmt_growth", "fmt_pct", "fmt_ratio", "fmt_usd", "inicio_do_periodo", "montar_analise",
    "preparar_precos", "preparar_universo", "retornos_do_preco", "rotulo_candidato",
    "score_label", "tom_do_valor",
]
