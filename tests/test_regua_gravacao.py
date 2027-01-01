"""Montagem das linhas da régua (dados sintéticos; sem banco)."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from core import regua_gravacao as rg
from core.regua_portfolio import medir


def test_nan_vira_null_e_nao_zero():
    lin = rg.linha_de_periodo(classe="b3", estrategia="x", rodada="r1", inicio="2020-04-01",
                            fim="2021-03-31", retorno=float("nan"), pesos={"AAA": 0.5, "BBB": 0.5},
                            periodicidade="anual")
    assert lin["retorno"] is None
    assert json.loads(lin["pesos"]) == {"AAA": 0.5, "BBB": 0.5}


def test_periodo_invertido_e_periodicidade_invalida_falham():
    with pytest.raises(ValueError):
        rg.linha_de_periodo(classe="b3", estrategia="x", rodada="r", inicio="2021-01-01",
                            fim="2020-01-01", retorno=0.1)
    with pytest.raises(ValueError):
        rg.linha_de_periodo(classe="b3", estrategia="x", rodada="r", inicio="2020-01-01",
                            fim="2020-02-01", retorno=0.1, periodicidade="semanal")


def test_linhas_de_comparacao_b3_leem_o_json_do_script():
    payload = {"series": {"valor": [
        {"safra": 2020, "inicio": "2020-04-01", "fim": "2021-03-31", "pesos": {"AAA": 1.0},
         "caixa": 0.0, "liquido": 0.12, "renda_caixa": 0.01, "equal_weight": 0.08}]}}
    (lin,) = rg.linhas_de_comparacao_b3(payload, rodada="sint")
    assert (lin["classe"], lin["estrategia"], lin["periodicidade"]) == ("b3", "valor", "anual")
    assert lin["retorno"] == 0.12 and lin["proventos"] == 0.01 and lin["benchmark_retorno"] == 0.08


def test_resumo_anualiza_o_ic_pela_periodicidade():
    idx = pd.date_range("2015-01-31", periods=60, freq="ME")
    rng = np.random.default_rng(1)
    c = pd.Series(rng.normal(0.01, 0.04, 60), index=idx)
    i = pd.Series(rng.normal(0.008, 0.04, 60), index=idx)
    m = medir(c, i, n_variantes=10)
    r = rg.linha_de_resumo(m, classe="fii", estrategia="s", rodada="1", indice="IFIX")
    assert r["periodos"] == 60 and r["periodos_por_ano"] == 12
    assert math.isclose(r["ic_baixo_aa"], m["excesso"]["ic_t"][0] * 12)
    assert r["n_variantes"] == 10


def test_resumo_de_amostra_curta_nao_gera_linha():
    m = medir(pd.Series([0.01], index=pd.to_datetime(["2020-01-31"])),
              pd.Series([0.0], index=pd.to_datetime(["2020-01-31"])))
    assert rg.linha_de_resumo(m, classe="b3", estrategia="s", rodada="1", indice="IBOV") is None


def test_renda_com_cobertura_parcial_fica_vazia():
    base = {"safra": 2020, "inicio": "2020-04-01", "fim": "2021-03-31",
            "pesos": {"AAA": 0.5, "BBB": 0.5}, "caixa": False, "liquido": 0.12,
            "renda_caixa": 0.10, "equal_weight": 0.08}
    (parcial,) = rg.linhas_de_comparacao_b3(
        {"series": {"v": [{**base, "cobertura_renda": 0.5}]}}, rodada="sint")
    assert parcial["proventos"] is None and parcial["retorno"] == 0.12
    (cheia,) = rg.linhas_de_comparacao_b3(
        {"series": {"v": [{**base, "cobertura_renda": 1.0}]}}, rodada="sint")
    assert cheia["proventos"] == 0.10
