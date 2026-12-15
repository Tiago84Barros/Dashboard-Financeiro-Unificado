"""Regras puras do estudo do corte pelo score (dado sintético)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts.estudo_fii_corte_score import (
    CUSTO,
    corte_pelo_score,
    corte_sorteado,
    giro_entre,
    metades,
    percentil_no_sorteio,
    quantos_cortar,
    simular,
)


def test_corte_tira_os_de_menor_score():
    scores = {"A": 5.0, "B": 1.0, "C": 3.0, "D": 4.0, "E": 2.0}
    assert corte_pelo_score(scores, 0.4) == ["A", "C", "D"]


def test_corte_zero_mantem_todos():
    scores = {"A": 1.0, "B": 2.0}
    assert corte_pelo_score(scores, 0.0) == ["A", "B"]


def test_corte_arredonda_para_baixo():
    assert quantos_cortar(9, 0.2) == 1
    assert quantos_cortar(10, 0.2) == 2
    assert quantos_cortar(4, 0.2) == 0


def test_corte_com_fracao_invalida_falha():
    with pytest.raises(ValueError):
        quantos_cortar(10, 1.0)


def test_empate_decide_pelo_ticker_e_nao_pela_ordem():
    a = corte_pelo_score({"Z": 1.0, "A": 1.0, "M": 9.0}, 0.34)
    b = corte_pelo_score({"A": 1.0, "M": 9.0, "Z": 1.0}, 0.34)
    assert a == b == ["M", "Z"]


def test_score_ausente_sai_primeiro():
    scores = {"A": None, "B": float("nan"), "C": -50.0, "D": 0.0}
    assert corte_pelo_score(scores, 0.5) == ["C", "D"]


def test_corte_sorteado_tira_o_mesmo_numero():
    rng = np.random.default_rng(1)
    nomes = [f"F{i}" for i in range(23)]
    for _ in range(20):
        sobra = corte_sorteado(nomes, 0.2, rng)
        assert len(sobra) == 23 - 4
        assert set(sobra) <= set(nomes)


def test_giro_entrada_e_troca():
    assert giro_entre(None, {"A": 1.0}) == 1.0
    assert giro_entre({"A": 0.5, "B": 0.5}, {"A": 0.5, "B": 0.5}) == 0.0
    assert giro_entre({"A": 0.5, "B": 0.5}, {"A": 0.5, "C": 0.5}) == pytest.approx(0.5)


def _datas(n):
    return list(pd.date_range("2020-01-31", periods=n, freq="ME"))


def test_simular_sem_ir_cobra_custo_de_giro():
    d = _datas(2)
    total = pd.DataFrame({"A": [0.02, 0.01], "B": [0.00, 0.03]}, index=d)
    sim = simular([(d[0], ["A", "B"]), (d[1], ["A", "B"])], total, com_ir=False)
    assert sim.loc[d[0], "bruto"] == pytest.approx(0.01)
    assert sim.loc[d[0], "liquido"] == pytest.approx(0.01 - CUSTO)
    assert sim.loc[d[1], "giro"] == 0.0
    assert sim.loc[d[1], "liquido"] == pytest.approx(0.02)


def test_fundo_sem_retorno_rende_zero():
    d = _datas(1)
    total = pd.DataFrame({"A": [0.04], "B": [np.nan]}, index=d)
    sim = simular([(d[0], ["A", "B"])], total, com_ir=False)
    assert sim.loc[d[0], "bruto"] == pytest.approx(0.02)


def test_fundo_que_sumiu_rende_o_mesmo_que_presente_com_zero():
    d = _datas(2)
    com_zero = pd.DataFrame({"A": [0.03, 0.01], "B": [0.0, -0.02]}, index=d)
    sumido = pd.DataFrame({"A": [0.03, 0.01], "B": [np.nan, -0.02]}, index=d)
    preco = pd.DataFrame({"A": [0.02, 0.0], "B": [0.0, -0.02]}, index=d)
    alvos = [(d[0], ["A", "B"]), (d[1], ["A", "B"])]
    a = simular(alvos, com_zero, preco)
    b = simular(alvos, sumido, preco)
    pd.testing.assert_series_equal(a["liquido"], b["liquido"])


def test_ir_cobra_na_venda_com_ganho_de_capital():
    d = _datas(2)
    total = pd.DataFrame({"A": [0.10, 0.0], "B": [0.0, 0.0]}, index=d)
    preco = total.copy()   # todo ganho é de preço, nada de provento
    sim = simular([(d[0], ["A"]), (d[1], ["B"])], total, preco)
    # vendeu A, que subiu 10%: IR de 20% sobre o ganho, em fração da carteira
    assert sim.loc[d[1], "ir"] == pytest.approx(0.2 * 0.10 / 1.10)


def test_provento_nao_paga_ir():
    d = _datas(2)
    total = pd.DataFrame({"A": [0.10, 0.0], "B": [0.0, 0.0]}, index=d)
    preco = pd.DataFrame({"A": [0.0, 0.0], "B": [0.0, 0.0]}, index=d)
    sim = simular([(d[0], ["A"]), (d[1], ["B"])], total, preco)
    assert sim.loc[d[1], "ir"] == pytest.approx(0.0)


def test_alvo_vazio_falha():
    d = _datas(1)
    with pytest.raises(ValueError):
        simular([(d[0], [])], pd.DataFrame(index=d))


def test_percentil_e_metades():
    assert percentil_no_sorteio(0.5, [0.1, 0.2, 0.6, 0.9]) == 50.0
    assert np.isnan(percentil_no_sorteio(0.5, []))
    a, b = metades(pd.Index(range(7)))
    assert list(a) == [0, 1, 2] and list(b) == [3, 4, 5, 6]
