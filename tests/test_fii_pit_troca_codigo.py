"""A fita da B3 no motor PIT de FII leva o passado do código antigo ao atual."""
from __future__ import annotations

import pandas as pd

from data_pipeline.market import fii_pit


def _fita(linhas):
    return pd.DataFrame(linhas, columns=["ticker", "trade_date", "close", "financial_volume"])


_LINHAS = [
    ("MALL11", "2025-06-30", 101.0, 5.0),
    ("MALL11", "2025-07-21", 100.0, 6.0),
    ("PMLL11", "2025-07-31", 99.0, 7.0),
    ("HGLG11", "2025-07-31", 160.0, 8.0),
]


def test_fita_mensal_do_codigo_antigo_vai_ao_atual_e_o_atual_vence(monkeypatch):
    monkeypatch.setattr(fii_pit.pd, "read_sql",
                        lambda *a, **k: _fita(_LINHAS)[["ticker", "trade_date", "close"]])
    f = fii_pit._load_fita_mensal(None)
    pm = f[f["ticker"] == "PMLL11"].set_index("date")["close"]
    assert list(pm.index.strftime("%Y-%m")) == ["2025-06", "2025-07"]
    assert pm["2025-06-30"] == 101.0
    assert pm["2025-07-31"] == 99.0  # mês dos dois códigos: vale o atual
    assert f[f["ticker"] == "HGLG11"]["close"].tolist() == [160.0]


def test_fita_diaria_do_codigo_antigo_da_liquidez_ao_atual(monkeypatch):
    monkeypatch.setattr(fii_pit.pd, "read_sql",
                        lambda *a, **k: _fita(_LINHAS)[["ticker", "trade_date",
                                                        "financial_volume"]])
    f = fii_pit._load_fita_diaria(None)
    assert list(f.columns) == ["ticker", "trade_date", "financial_volume"]
    pm = f[f["ticker"] == "PMLL11"].set_index("trade_date")["financial_volume"]
    assert pm.to_dict() == {pd.Timestamp("2025-06-30"): 5.0, pd.Timestamp("2025-07-21"): 6.0,
                            pd.Timestamp("2025-07-31"): 7.0}
