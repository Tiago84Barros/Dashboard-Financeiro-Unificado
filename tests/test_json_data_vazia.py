"""Data vazia do pandas (``NaT``) vira nulo no JSON, nunca o texto "NaT".

``NaT`` é instância de ``datetime``: o ramo de datas o aceitava e gravava
``"NaT"``. Em 01/01/2027 isso derrubou a vitrine de FIIs inteira, porque a data
de referência da linha compara as datas do payload e ``NaT`` não se compara.
"""
from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from data_pipeline.market.fii_pit import _json_safe
from data_pipeline.us.snapshot import jsonable
from scripts.publish_fii_selection_snapshot import _jsonable, build_rows

CONVERSORES = pytest.mark.parametrize(
    "converter", [_jsonable, _json_safe, jsonable],
    ids=["selecao_fii", "pit_fii", "vitrine_us"])


@CONVERSORES
@pytest.mark.parametrize(
    "vazia", [pd.NaT, np.datetime64("NaT"), np.datetime64("NaT", "ns")],
    ids=["pandas", "numpy", "numpy_ns"])
def test_data_vazia_vira_nulo(converter, vazia):
    assert converter(vazia) is None
    assert converter({"datas": [vazia]}) == {"datas": [None]}


@CONVERSORES
def test_data_preenchida_continua_em_iso(converter):
    assert converter(dt.date(2026, 12, 30)) == "2026-12-30"
    assert converter(pd.Timestamp("2026-12-30")) == "2026-12-30T00:00:00"


def _fundo(ticker: str, **datas) -> dict:
    return {"ticker": ticker, "tipo": "tijolo", "dy_12m": 0.10, "pvp": 0.90,
            "liquidez_diaria": 1_000_000, "history_months": 36, **datas}


def test_fundo_sem_uma_das_datas_nao_derruba_a_vitrine():
    frame = pd.DataFrame([
        _fundo("ABCD11", cvm_ref_date=pd.Timestamp("2026-11-01"),
               updated_at=pd.Timestamp("2026-12-30", tz="UTC")),
        _fundo("EFGH11", cvm_ref_date=pd.NaT,
               updated_at=pd.Timestamp("2026-12-29", tz="UTC")),
        _fundo("IJKL11", cvm_ref_date=pd.NaT, updated_at=pd.NaT),
    ])

    linhas = {linha["ticker"]: linha for linha in build_rows(frame)}

    assert linhas["ABCD11"]["reference_date"] == dt.date(2026, 12, 30)
    assert linhas["EFGH11"]["reference_date"] == dt.date(2026, 12, 29)
    assert linhas["IJKL11"]["reference_date"] is None
    assert json.loads(linhas["EFGH11"]["payload_json"])["cvm_ref_date"] is None
    assert not any("NaT" in linha["payload_json"] for linha in linhas.values())
