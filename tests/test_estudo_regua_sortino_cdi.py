"""Funções puras do estudo da régua por Sortino contra o CDI (dados sintéticos)."""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from scripts import estudo_regua_sortino_cdi as est


def test_sortino_usa_so_a_queda_e_anualiza():
    exc = np.array([0.02, -0.01, 0.03, -0.02])
    queda = math.sqrt((0.01 ** 2 + 0.02 ** 2) / 4)
    assert est.sortino(exc, 12) == pytest.approx(exc.mean() / queda * math.sqrt(12))


def test_sortino_sem_queda_e_infinito_e_nao_nan():
    assert est.sortino(np.array([0.01, 0.02]), 1) == math.inf


def test_fator_cdi_compoe_os_dias_da_janela():
    cdi = pd.Series([0.05, 0.05, 0.05],
                    index=pd.to_datetime(["2021-01-04", "2021-01-05", "2021-01-06"]))
    assert est.fator_cdi(cdi, date(2021, 1, 4), date(2021, 1, 5)) == pytest.approx(1.0005 ** 2)


def test_fator_cdi_recusa_janela_alem_do_fim_da_serie():
    cdi = pd.Series([0.05], index=pd.to_datetime(["2021-01-04"]))
    assert est.fator_cdi(cdi, date(2021, 1, 4), date(2021, 3, 1)) is None


def test_fator_cdi_recusa_serie_que_comeca_depois_do_inicio():
    # só o último mês de uma janela anual: fator parcial seria CDI subestimado
    dias = pd.bdate_range("2022-03-01", "2022-03-31")
    cdi = pd.Series(0.05, index=dias)
    assert est.fator_cdi(cdi, date(2021, 4, 1), date(2022, 3, 31)) is None


def test_fator_cdi_recusa_buraco_no_meio():
    dias = pd.bdate_range("2021-01-04", "2021-01-29").drop(pd.bdate_range("2021-01-11", "2021-01-22"))
    cdi = pd.Series(0.05, index=dias)
    assert est.fator_cdi(cdi, date(2021, 1, 4), date(2021, 1, 29)) is None


def test_fator_cdi_aceita_feriadao():
    # Carnaval: sexta -> quarta (5 dias) não é buraco
    dias = pd.bdate_range("2021-02-01", "2021-02-26").drop(pd.to_datetime(["2021-02-15", "2021-02-16"]))
    cdi = pd.Series(0.05, index=dias)
    assert est.fator_cdi(cdi, date(2021, 2, 1), date(2021, 2, 28)) == pytest.approx(1.0005 ** len(dias))


def test_ic_com_reamostra_sem_queda_nao_vira_nan():
    exc = np.array([0.3, 0.2, -0.05, 0.4, 0.1])
    ic = est.ic_bootstrap_metrica(exc, est.sortino, 1, bloco=1)["ic95"]
    assert not any(math.isnan(v) for v in ic)


def test_bloco_de_tres_em_nove_pontos_cobre_menos_que_o_t():
    r = est.cobertura_bootstrap(n=9, sims=300)
    assert r["bloco_3"] < r["t_student"]
