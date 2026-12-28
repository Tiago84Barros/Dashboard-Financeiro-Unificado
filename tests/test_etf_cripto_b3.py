"""ETF de criptoativo listado na B3 é exposição a cripto, não a ação brasileira."""
from types import SimpleNamespace as NS

import pytest

from core import empresas, financeiro
from core import investimentos as inv
from core.carteira_risco import _categoria
from core.global_portfolio.carteira_real import _POR_ROTULO
from core.inteligencia_ativos.calculos import CLASSE_POLITICA


@pytest.mark.parametrize("raw", ["etf", "fii", "reit", "other", "", None, "stock"])
def test_ticker_conhecido_vira_cripto(raw):
    assert inv._class_key_from_snapshot(raw, "BITH11", "BR", None) == "crypto"


def test_nome_identifica_etf_fora_da_lista():
    assert inv._class_key_from_snapshot("etf", "XPTO11", "BR", "Fundo de Índice Bitcoin") == "crypto"


@pytest.mark.parametrize("raw,ticker,nome,esperado", [
    ("etf", "BOVA11", "iShares Ibovespa", "etf_br"),
    ("etf", "XPTO11", "Empresas de Blockchain", "etf_br"),
    ("stock", "XPTO3", "Bitcoin Mineradora SA", "stock"),
    ("fii", "ABCD11", "FII ABCD", "fii"),
    ("fixed_income", "TREND-PE-XIX", "Trend PE XIX", "fundo_rf"),
])
def test_vizinhos_nao_mudam(raw, ticker, nome, esperado):
    assert inv._class_key_from_snapshot(raw, ticker, "BR", nome) == esperado


def test_fica_fora_da_politica_mas_dentro_do_retorno_e_do_risco():
    rotulo = inv._CLASS_LABEL["crypto"]
    assert rotulo not in CLASSE_POLITICA
    assert _POR_ROTULO.get(rotulo, "outros") == "outros"
    assert rotulo not in inv._CLASSES_COM_PROVENTO  # não distribui
    pos = {"ticker": "BITH11", "classe": rotulo, "moeda": "BRL"}
    assert _categoria(pos, inv._CLASSES_RV_B3) == "brl"


def test_resumo_e_cadastro_usam_a_mesma_classe_da_carteira():
    linhas = [NS(asset_id=str(i), asset_class="etf", ticker=t, asset_name=t, currency="BRL",
                 total_invested=100, current_market_value=110, usd_brl_rate=None)
              for i, t in enumerate(("BITH11", "BOVA11"))]
    classes, n, _ = financeiro._resumo_por_classe(linhas)
    assert n == 2 and {c["nome"] for c in classes} == {"Cripto", "ETF"}
    ativo = empresas._build_ativo("BITH11", "Hashdex", "etf", None, "BRL", "B3", 1)
    assert ativo["classe"] == "Cripto"


def test_recalculo_das_negociacoes_usa_a_mesma_classe():
    """Quem importou negociações e não tem foto de custódia passa por aqui."""
    linhas = [NS(ticker=t, asset_name=t, asset_class="etf", quantity=1.0, average_price=100.0,
                 total_invested=100.0, current_price=110.0, currency="BRL", usd_brl_rate=None,
                 sector=None) for t in ("BITH11", "BOVA11")]
    posicoes, _, _ = inv._posicoes_do_recalculo(linhas, {})
    assert {p["ticker"]: p["classe"] for p in posicoes} == {"BITH11": "Cripto", "BOVA11": "ETF"}
