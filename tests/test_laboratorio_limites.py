"""Ferramentas de limite do laboratório de hipóteses, só com dados sintéticos."""

import math

import numpy as np
import pytest
from scipy import stats

from core import laboratorio_limites as lab


def test_efeito_minimo_detectavel_segue_a_formula_do_teste_t():
    esperado = (stats.t.ppf(0.975, 6) + stats.t.ppf(0.8, 6)) * 0.08 / math.sqrt(7)
    assert lab.efeito_minimo_detectavel(0.08, 7) == pytest.approx(esperado)


def test_mais_safras_enxergam_efeito_menor():
    mdes = [lab.efeito_minimo_detectavel(0.08, n) for n in (4, 7, 15, 30)]
    assert mdes == sorted(mdes, reverse=True)


def test_sem_amostra_nao_ha_resolucao():
    assert lab.efeito_minimo_detectavel(0.08, 1) is None
    assert lab.efeito_minimo_detectavel(float("nan"), 7) is None
    assert lab.efeito_minimo_detectavel(-0.1, 7) is None


def test_safras_necessarias_e_a_primeira_que_alcanca_o_efeito():
    n = lab.safras_necessarias(0.03, 0.08)
    assert lab.efeito_minimo_detectavel(0.08, n) <= 0.03
    assert lab.efeito_minimo_detectavel(0.08, n - 1) > 0.03
    assert lab.safras_necessarias(0.0, 0.08) is None
    assert lab.safras_necessarias(0.0001, 0.08, n_max=10) is None


def test_barra_do_acaso_bate_com_a_simulacao():
    rng = np.random.default_rng(7)
    for n_variantes in (5, 32, 200):
        simulado = rng.standard_normal((20_000, n_variantes)).max(axis=1).mean()
        assert lab.maximo_esperado_do_acaso(n_variantes, 1.0) == pytest.approx(simulado, rel=0.08)


def test_uma_variante_so_nao_tem_barra():
    assert lab.maximo_esperado_do_acaso(1, 0.03) == 0.0
    assert lab.maximo_esperado_do_acaso(32, 0.03) > lab.maximo_esperado_do_acaso(5, 0.03)


def test_quadro_de_limites_ignora_ausente_e_compara_com_a_barra():
    excessos = [0.05, -0.02, 0.01, None, float("nan"), 0.03, -0.01, 0.04, 0.0]
    q = lab.quadro_de_limites(excessos, n_variantes=32)
    assert q["n"] == 7
    assert q["media"] == pytest.approx(np.mean([0.05, -0.02, 0.01, 0.03, -0.01, 0.04, 0.0]))
    assert q["ic"][0] < q["media"] < q["ic"][1]
    assert q["acima_da_barra"] is (q["media"] > q["barra_do_acaso"])
    assert lab.quadro_de_limites([0.1])["status"] == "sem_amostra"


def test_teto_do_oraculo_pega_os_k_melhores_de_cada_safra():
    rets = {2020: {"A": 0.10, "B": -0.05, "C": 0.30, "D": float("nan")},
            2021: {"A": 0.02, "B": 0.04},
            2022: {"A": 0.01}}
    t = lab.teto_do_oraculo(rets, k=2, referencia={2020: 0.05, 2021: 0.0, 2022: 0.0})
    por_safra = {li["safra"]: li for li in t["safras"]}
    assert por_safra[2020]["teto"] == pytest.approx(0.20)
    assert por_safra[2020]["excesso"] == pytest.approx(0.15)
    assert por_safra[2021]["teto"] == pytest.approx(0.03)
    assert por_safra[2022]["insuficiente"] is True
    assert t["n"] == 2
    assert t["media_excesso"] == pytest.approx((0.15 + 0.03) / 2)


def test_sorteio_e_reprodutivel_e_situa_o_oraculo_no_topo():
    rng = np.random.default_rng(3)
    rets = {ano: {f"F{i}": float(r) for i, r in enumerate(rng.normal(0.08, 0.15, 40))}
            for ano in range(2018, 2025)}
    teto = lab.teto_do_oraculo(rets, k=4)["media_teto"]
    a = lab.acaso_por_sorteio(rets, k=4, n_sorteios=2000, semente=1, estrategia=teto)
    b = lab.acaso_por_sorteio(rets, k=4, n_sorteios=2000, semente=1, estrategia=teto)
    assert a == b
    assert a["p5"] < a["p50"] < a["p95"] < teto
    assert a["percentil_estrategia"] == 100.0


def test_sorteio_sem_fundos_suficientes_nao_inventa_numero():
    assert lab.acaso_por_sorteio({2020: {"A": 0.1}}, k=2)["status"] == "sem_amostra"


def test_sorteio_nao_inventa_referencia_zero():
    rets = {2020: {"A": 0.10, "B": 0.10}, 2021: {"A": 0.10, "B": 0.10},
            2022: {"A": 0.10, "B": 0.10}}
    a = lab.acaso_por_sorteio(rets, k=1, n_sorteios=50,
                              referencia={2020: 0.10, 2021: None, 2022: float("nan")})
    assert a["n_safras"] == 1
    assert a["safras_sem_referencia"] == [2021, 2022]
    assert a["p50"] == pytest.approx(0.0)
    sem = lab.acaso_por_sorteio(rets, k=1, referencia={2020: None})
    assert sem["status"] == "sem_amostra"


def test_teto_sem_referencia_finita_fica_fora_do_excesso():
    rets = {2020: {"A": 0.10}, 2021: {"A": 0.30}}
    t = lab.teto_do_oraculo(rets, k=1, referencia={2020: 0.05, 2021: float("nan")})
    assert t["media_excesso"] == pytest.approx(0.05)


def test_aceita_array_e_series_como_amostra():
    import pandas as pd

    q = lab.quadro_de_limites(np.array([0.1, 0.2, 0.3]))
    assert q["n"] == 3
    assert lab.quadro_de_limites(pd.Series([0.1, 0.2, 0.3]))["media"] == pytest.approx(0.2)
    rets = {2020: np.array([0.1, 0.2, 0.3]), 2021: pd.Series([0.0, 0.4])}
    assert lab.teto_do_oraculo(rets, k=2)["n"] == 2
    assert lab.acaso_por_sorteio(rets, k=2, n_sorteios=10)["status"] == "ok"


def test_sorteio_aceita_um_tamanho_por_safra():
    rets = {2020: {"A": 0.0, "B": 0.0, "C": 0.0, "D": 1.0},
            2021: {"E": 0.5, "F": 0.5},
            2022: {"G": 9.0}}
    # 2020 sorteia os 4 (média 0,25), 2021 um só (0,5); 2022 fora do mapa.
    a = lab.acaso_por_sorteio(rets, k={2020: 4, 2021: 1}, n_sorteios=200, estrategia=0.4)
    assert a["n_safras"] == 2
    assert a["k"] == {2020: 4, 2021: 1}
    assert a["p5"] == pytest.approx(0.375) and a["p95"] == pytest.approx(0.375)
    assert a["percentil_estrategia"] == pytest.approx(100.0)
    # Tamanho maior que o universo da safra deixa a safra fora, como no k fixo.
    assert lab.acaso_por_sorteio(rets, k={2021: 3})["status"] == "sem_amostra"


def test_teto_aceita_um_tamanho_por_safra():
    rets = {2020: {"A": 0.1, "B": 0.3}, 2021: {"C": 0.2, "D": 0.4, "E": 0.0}}
    t = lab.teto_do_oraculo(rets, k={2020: 1, 2021: 2})
    assert t["k"] == {2020: 1, 2021: 2}
    assert t["media_teto"] == pytest.approx((0.3 + 0.3) / 2)
    assert lab.teto_do_oraculo(rets, k={2020: 1})["n"] == 1
