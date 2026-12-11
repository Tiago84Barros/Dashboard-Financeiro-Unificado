"""Regra única da aba 🔍 Análise de Empresa dos EUA (core.analise_empresa_eua).

Os testes de equivalência comparam a regra nova com uma cópia literal do que
``views/empresas_americanas.py::_tab_empresa`` calculava antes de a conta
mudar para o core. Dados sintéticos (USAA, USBB): o repositório é público.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from core import analise_empresa_eua as ae
from core.crescimento import sem_ano_em_curso, ultimo_preco_nao_positivo
from core.us_company_analysis import (
    annual_dividends,
    annual_price_returns,
    derive_metric_history,
    last_value,
    numeric_financials,
    regression_growth,
)

_POS, _NEG, _NEU = "#00C896", "#FC5C7D", "#9CA3AF"


def _financials() -> pd.DataFrame:
    linhas = []
    for i, ano in enumerate(range(2019, 2024)):
        k = 1.1 ** i
        linhas.append({
            "fiscal_year": ano, "revenue": 1000 * k, "operating_income": 200 * k,
            "ebit": 200 * k, "ebitda": 260 * k, "net_income": 100 * k,
            "total_assets": 2000 * k, "total_equity": 800 * k, "total_debt": 400,
            "short_term_debt": 100, "long_term_debt": 300,
            "cash_and_equivalents": 150 * k, "net_debt": 400 - 150 * k,
            "invested_capital": 1000 * k, "current_assets": 600 * k,
            "current_liabilities": 300 * k, "shares_outstanding": 100,
            "operating_cash_flow": 180 * k, "investing_cash_flow": -60 * k,
            "free_cash_flow": 120 * k, "dividends_paid": -20 * k,
        })
    return pd.DataFrame(linhas)


def _precos(com_quebra: bool = False) -> pd.DataFrame:
    datas = pd.date_range("2019-01-02", "2023-12-29", freq="B")
    precos = np.linspace(10, 30, len(datas))
    if com_quebra:
        precos[100] = -1.0
    return pd.DataFrame({"date": datas.strftime("%Y-%m-%d"), "price": precos})


def _dividendos() -> pd.DataFrame:
    return pd.DataFrame({
        "date": ["2020-03-01", "2021-03-01", "2022-03-01", "2023-03-01"],
        "amount": [0.10, 0.12, 0.14, 0.16],
    })


def _row(**extra) -> pd.Series:
    base = {
        "symbol": "USAA", "name": "Usaa Corp", "sector": "Tecnologia",
        "industry": "Software", "score": 72.0, "coverage": 90.0,
        "score_quality": 80.0, "score_growth": 70.0, "score_solidity": 60.0,
        "score_capital_efficiency": 75.0, "score_valuation": 50.0,
        "score_shareholder": 40.0, "roic": 0.20, "fcf_yield": 0.05,
        "sbc_to_revenue": 0.03, "fcf_ex_sbc_margin": 0.09,
        "share_count_cagr_3y": 0.01, "net_margin": 0.1, "operating_margin": 0.2,
        "roe": 0.12, "roa": 0.05, "pe": 20.0, "ev_ebit": 15.0, "p_fcf": 18.0,
        "debt_to_equity": 0.5, "current_ratio": 2.0,
        "_revenue": 999.0, "_ebit": 99.0, "_net_income": 9.0, "_net_debt": 5.0,
    }
    base.update(extra)
    return pd.Series(base)


# ── Cópia literal do cálculo antigo da view (antes do core) ────────────────

def _cor(value, *, invert=False):
    try:
        v = float(value)
        if not np.isfinite(v):
            return _NEU
        positive = v > 0
        if invert:
            positive = not positive
        return _POS if positive else _NEG
    except (TypeError, ValueError):
        return _NEU


def _legado(row, financials_raw, market_data):
    financials = numeric_financials(financials_raw)
    prices = market_data.get("prices", pd.DataFrame()) if isinstance(market_data, dict) else pd.DataFrame()
    dividends = market_data.get("dividends", pd.DataFrame()) if isinstance(market_data, dict) else pd.DataFrame()
    corte_preco = None
    if not prices.empty:
        prices = prices.copy()
        prices["date"] = pd.to_datetime(prices["date"], errors="coerce")
        prices["price"] = pd.to_numeric(prices["price"], errors="coerce")
        prices = prices.dropna().sort_values("date")
        corte_preco = ultimo_preco_nao_positivo(prices["date"], prices["price"])
        if corte_preco is not None:
            prices = prices[prices["date"] > corte_preco]
    history = derive_metric_history(financials, prices, dividends)
    dividend_history = annual_dividends(financials, dividends)
    current_price = last_value(prices.rename(columns={"price": "value"}), "value") \
        if not prices.empty else None
    price_text = f"US$ {current_price:,.2f}" if current_price is not None else "—"

    annual_returns = annual_price_returns(prices)
    if not annual_returns.empty:
        annual_returns = annual_returns.sort_values("Ano")
        annual_returns["Ano"] = annual_returns["Rotulo"]
        annual_returns["Positivo"] = annual_returns["Retorno"] >= 0
        annual_returns["Texto"] = annual_returns["Retorno"].map(lambda value: f"{value:+.2f}%")

    cagr_items = []
    dividend_cagr_source = (sem_ano_em_curso(dividend_history, "fiscal_year")
                            if dividends is not None and not dividends.empty
                            else dividend_history)
    for label, field, source in (
        ("Receita Líquida", "revenue", financials),
        ("EBIT", "ebit", financials),
        ("Lucro Líquido", "net_income", financials),
        ("Dividendos", "dividends_per_share", dividend_cagr_source),
    ):
        growth = regression_growth(source, field)
        rate = growth.taxa if growth is not None else None
        caption = growth.legenda() if growth is not None else "Sem histórico"
        cagr_items.append((label, ae.fmt_growth(rate), caption, _cor(rate)))

    latest_items = []
    for label, field, row_field, invert in (
        ("Receita Líquida", "revenue", "_revenue", False),
        ("EBIT", "ebit", "_ebit", False),
        ("Lucro Líquido", "net_income", "_net_income", False),
        ("Dívida Líquida", "net_debt", "_net_debt", True),
    ):
        value = last_value(financials, field)
        if value is None:
            value = row.get(row_field)
        latest_items.append((label, ae.fmt_usd(value), "Último registro SEC/GAAP",
                             _cor(value, invert=invert)))

    cash_items = []
    for field, label in ae.FLUXO_CAIXA.items():
        value = last_value(financials, field)
        cash_items.append((label, ae.fmt_usd(value), "Fonte: SEC/GAAP", _cor(value)))

    capital_items = []
    for label, field, invert in ae.CAPITAL:
        value = last_value(financials, field)
        capital_items.append((label, ae.fmt_usd(value), "Último período disponível",
                              _cor(value, invert=invert)))

    def latest_metric(name, row_name=None):
        value = last_value(history, name)
        if value is None and row_name:
            value = row.get(row_name)
        return value

    profitability = []
    for label, metric, row_metric, subtitle in (
        ("Margem Líquida", "net_margin", "net_margin", "% Lucro/Receita"),
        ("Margem Operacional", "operating_margin", "operating_margin", "% EBIT/Receita"),
        ("ROE", "roe", "roe", "Retorno s/ PL"), ("ROA", "roa", "roa", "Retorno s/ Ativos"),
        ("ROIC", "roic", "roic", "Retorno s/ Capital"),
        ("Dividend Yield", "dividend_yield", None, "Dividendos/Preço"),
    ):
        value = latest_metric(metric, row_metric)
        profitability.append((label, ae.fmt_pct(value, 2), subtitle, _cor(value)))
    valuation = []
    for label, metric, row_metric, subtitle in (
        ("P/VP", "p_b", None, "Preço/Valor Patrimonial"),
        ("P/L", "pe", "pe", "Preço/Lucro"),
        ("EV/EBIT", "ev_ebit", "ev_ebit", "Valor Empresa/EBIT"),
        ("P/FCL", "p_fcf", "p_fcf", "Preço/Fluxo de Caixa Livre"),
    ):
        value = latest_metric(metric, row_metric)
        valuation.append((label, ae.fmt_ratio(value, 2), subtitle, _cor(value)))
    payout = latest_metric("payout")
    valuation.append(("Payout", ae.fmt_pct(payout, 2), "% Lucro distribuído", _cor(payout)))
    structure = []
    for label, metric, row_metric, subtitle, invert in (
        ("Endividamento", "debt_to_equity", "debt_to_equity", "Dívida Total/PL", True),
        ("Alavancagem Fin.", "financial_leverage", None, "Ativos/PL", True),
        ("Liquidez Corrente", "current_ratio", "current_ratio",
         "Ativo Circ./Passivo Circ.", False),
    ):
        value = latest_metric(metric, row_metric)
        structure.append((label, ae.fmt_ratio(value, 2), subtitle, _cor(value, invert=invert)))

    return {
        "prices": prices, "corte": corte_preco, "price_text": price_text,
        "current_price": current_price, "returns": annual_returns,
        "history": history, "dividend_history": dividend_history,
        "cagr": cagr_items, "ultimo": latest_items, "caixa": cash_items,
        "capital": capital_items, "rentabilidade": profitability,
        "valuation": valuation, "estrutura": structure,
    }


def _como_tuplas(cards):
    cor = {ae.POSITIVO: _POS, ae.NEGATIVO: _NEG, ae.NEUTRO: _NEU}
    return [(c["rotulo"], c["valor"], c["legenda"], cor[c["tom"]]) for c in cards]


@pytest.mark.parametrize("com_quebra", [False, True])
def test_montar_analise_equivale_ao_calculo_antigo_da_view(com_quebra):
    market = {"prices": _precos(com_quebra), "dividends": _dividendos()}
    row = _row()
    novo = ae.montar_analise("USAA", row, _financials(), market)
    velho = _legado(row, _financials(), market)

    assert novo["corte_preco"] == velho["corte"]
    assert (novo["corte_preco"] is not None) is com_quebra
    pd.testing.assert_frame_equal(novo["precos"].reset_index(drop=True),
                                  velho["prices"].reset_index(drop=True))
    assert novo["preco_atual"] == velho["current_price"]
    assert novo["preco_texto"] == velho["price_text"]
    assert novo["retornos"].to_dict("records") == \
        velho["returns"][["Ano", "Retorno", "Positivo", "Texto"]].to_dict("records")
    pd.testing.assert_frame_equal(novo["history"], velho["history"])
    for chave in ("cagr", "ultimo", "caixa", "capital", "rentabilidade",
                  "valuation", "estrutura"):
        assert _como_tuplas(novo[chave]) == velho[chave], chave


def test_corte_do_preco_vira_aviso_com_o_mesmo_texto_da_view():
    novo = ae.montar_analise("USAA", _row(), _financials(),
                             {"prices": _precos(True), "dividends": _dividendos()})
    codigos = [a["codigo"] for a in novo["avisos"]]
    assert codigos == ["tela.eua.preco_ajustado_quebrado"]
    assert novo["avisos"][0]["mensagem"].startswith("Preço ajustado chega a ≤ 0 até ")


def test_sem_dado_nenhum_gera_os_avisos_de_cada_secao():
    novo = ae.montar_analise("USBB", _row(symbol="USBB"), None, None)
    assert [a["codigo"] for a in novo["avisos"]] == [
        "tela.eua.precos_sem_historico",
        "tela.eua.retornos_anuais_sem_precos",
        "tela.eua.demonstracoes_sem_historico",
        "tela.eua.dividendos_sem_historico",
        "tela.eua.margens_sem_historico",
    ]
    assert novo["preco_texto"] == "—"
    assert novo["demonstracoes"] is None and novo["multiplos"] is None
    assert novo["fluxo"] is None and novo["capital_grafico"] is None
    # Sem demonstrações, o último exercício cai para a linha do universo.
    assert [c["valor"] for c in novo["ultimo"]] == [
        "US$ 999.00", "US$ 99.00", "US$ 9.00", "US$ 5.00"]
    assert novo["ultimo"][3]["tom"] == ae.NEGATIVO  # dívida positiva é ruim


def test_series_escolhiveis_usam_os_padroes_da_view():
    novo = ae.montar_analise("USAA", _row(), _financials(),
                             {"prices": _precos(), "dividends": _dividendos()})
    demo = novo["demonstracoes"]
    assert demo["padrao"] == ["Receita Líquida", "Lucro Líquido"]
    assert list(demo["rotulos"]) == [c for c in ae.DEMONSTRACOES if c in _financials()]
    mult = novo["multiplos"]
    assert mult["padrao"] == list(mult["rotulos"].values())[:2]
    # Múltiplos saem em pontos percentuais, como o gráfico da view.
    col = mult["colunas"][0]
    assert mult["tabela"][col].iloc[-1] == pytest.approx(novo["history"][col].iloc[-1] * 100)
    assert list(novo["fluxo"]["rotulos"].values()) == list(ae.FLUXO_CAIXA.values())
    assert list(novo["capital_grafico"]["rotulos"].values()) == ["Caixa", "Dívida CP", "Dívida LP"]


def test_bloco_score_e_diluicao():
    bloco = ae.bloco_score(_row())
    assert bloco["selo"] == {"rotulo": "Forte", "tipo": "info"}
    assert [c["valor"] for c in bloco["principais"]] == ["72.0/100", "90%", "20.0%", "5.0%"]
    assert bloco["diluicao"] is None
    assert [t["rotulo"] for t in bloco["radar"]] == list(ae.TRILHAS.values())
    assert bloco["radar"][0]["nota"] == 80.0
    assert ae.bloco_score(_row(share_count_cagr_3y=0.05))["diluicao"] == ae.AVISO_DILUICAO


def test_trilhas_sao_as_mesmas_da_view():
    import views.empresas_americanas as view

    assert view._TRACK_LABELS is ae.TRILHAS


def test_formatadores_e_tons():
    assert ae.fmt_usd(2.5e12) == "US$ 2.50 tri"
    assert ae.fmt_usd(-3e9) == "-US$ 3.00 bi"
    assert ae.fmt_usd(None) == "—"
    assert ae.fmt_growth(0.1234) == "+12.34%"
    assert ae.fmt_growth(float("nan")) == "—"
    assert ae.fmt_ratio(1.234, 2) == "1.23×"
    assert ae.tom_do_valor(0) == ae.NEGATIVO
    assert ae.tom_do_valor(1, invert=True) == ae.NEGATIVO
    assert ae.tom_do_valor(None) == ae.NEUTRO
    assert ae.score_label(None) == ("Sem classificação", "neutro")
    assert ae.score_label(80) == ("Excelente", "sucesso")


def test_busca_e_periodo():
    universo = ae.preparar_universo(pd.DataFrame({
        "symbol": ["usaa", "USBB"], "name": ["Usaa Corp", "Usbb Holdings"]}))
    assert list(universo["symbol"]) == ["USAA", "USBB"]
    assert ae.candidatos_da_busca(universo, "USAA") == [("USAA", "Usaa Corp")]
    assert ae.candidatos_da_busca(universo, "  ") == []
    assert ae.rotulo_candidato("USAA", "USAA") == "USAA"
    assert ae.rotulo_candidato("USAA", "Usaa Corp") == "USAA — Usaa Corp"
    precos, _ = ae.preparar_precos(_precos())
    um_ano = ae.filtrar_periodo(precos, "1A")
    assert um_ano["date"].min() >= precos["date"].max() - pd.Timedelta(days=365)
    assert len(ae.filtrar_periodo(precos, "Máx")) == len(precos)
