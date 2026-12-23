"""Preços mensais só do armazém, para a Criação B3 da web. Sem dado real.

A web nunca cai no yfinance: buscar na internet é decisão do usuário, tela a
tela. Aqui se confere que a leitura só-armazém devolve os mesmos preços da
leitura com reserva quando o banco responde, e um vazio rotulado quando não.
"""
from __future__ import annotations

import pandas as pd
import pytest

import core.b3_precos_mensais as pm


@pytest.fixture(autouse=True)
def _sem_internet(monkeypatch):
    def _proibido(*_a, **_k):
        raise AssertionError("a leitura só-armazém não chama o yfinance")
    monkeypatch.setattr(pm.yahoo_lote, "baixar", _proibido)


def _precos() -> pd.DataFrame:
    idx = pd.date_range("2015-01-31", periods=12 * 11, freq="ME")
    return pd.DataFrame({"AAAA3": range(len(idx)), "BBBB4": range(len(idx))},
                        index=idx, dtype=float)


def test_le_o_banco_e_corta_pelo_periodo(monkeypatch):
    pedidos = []

    def _ler(tickers, **k):
        pedidos.append((tickers, k))
        return _precos()
    monkeypatch.setattr(pm._mr, "load_precos_mensais", _ler)
    df = pm.precos_mensais_do_armazem(("AAAA3", "BBBB4"), period="5y",
                                      trocas=(("CCCC3", "AAAA3"),))
    assert df.attrs["fonte_precos"] == "market.historical_prices"
    assert df.index.min() >= df.index.max() - pd.DateOffset(years=5)
    assert pedidos == [(("AAAA3", "BBBB4"), {"trocas": (("CCCC3", "AAAA3"),)})]
    assert pm.texto_fonte_precos(df, "a seleção") is None


def test_mesmo_resultado_da_leitura_com_reserva_quando_o_banco_responde(monkeypatch):
    monkeypatch.setattr(pm._mr, "load_precos_mensais", lambda *_a, **_k: _precos())
    so_armazem = pm.precos_mensais_do_armazem(("AAAA3", "BBBB4"), period="10y")
    com_reserva = pm._batch_yf_precos_mensais(("AAAA3", "BBBB4"), period="10y")
    pd.testing.assert_frame_equal(so_armazem, com_reserva)


def test_banco_vazio_vira_indisponivel_sem_yfinance(monkeypatch):
    monkeypatch.setattr(pm._mr, "load_precos_mensais", lambda *_a, **_k: pd.DataFrame())
    df = pm.precos_mensais_do_armazem(("AAAA3",))
    assert df.empty and df.attrs["fonte_precos"] == "indisponivel"
    codigo, texto = pm.texto_fonte_precos(df, "a seleção")
    assert codigo == "tela.b3.precos_indisponiveis"
    assert "yfinance" not in texto and "sem dado" in texto


def test_banco_quebrado_vira_indisponivel_com_o_tipo_da_falha(monkeypatch):
    def _quebra(*_a, **_k):
        raise ConnectionError("detalhe interno")
    monkeypatch.setattr(pm._mr, "load_precos_mensais", _quebra)
    df = pm.precos_mensais_do_armazem(("AAAA3",))
    assert df.attrs["fonte_precos_erro"] == "ConnectionError"
    texto = pm.texto_fonte_precos(df, "a seleção")[1]
    assert "ConnectionError" in texto and "detalhe interno" not in texto
    assert "yfinance" not in texto


def test_sem_ticker_nao_le_nada(monkeypatch):
    def _proibido(*_a, **_k):
        raise AssertionError("sem ticker não há leitura")
    monkeypatch.setattr(pm._mr, "load_precos_mensais", _proibido)
    assert pm.precos_mensais_do_armazem(()).empty


def test_texto_do_yfinance_continua_na_tela_antiga():
    df = pd.DataFrame()
    df.attrs.update(fonte_precos="yfinance")
    codigo, texto = pm.texto_fonte_precos(df, "a seleção")
    assert codigo == "tela.b3.precos_fallback_yfinance" and "yfinance ao vivo" in texto
    df.attrs.update(fonte_precos="indisponivel", fonte_precos_erro="X")
    assert "yfinance falharam (X)" in pm.texto_fonte_precos(df, "a seleção")[1]
