"""Regras puras do estudo FII com macro e relatórios (H10/H11). Dado inventado."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts.estudo_fii_macro_relatorios import (
    ALTA,
    QUEDA,
    corte_pelo_maior,
    diferenca_entre_grupos,
    informes_conhecidos,
    periodos_suficientes,
    regime_selic,
    regimes_sem_meses,
    sinal_do_informe,
    universo_tijolo,
)


def _selic(pontos):
    return pd.Series([v for _, v in pontos], index=pd.to_datetime([d for d, _ in pontos]))


def test_regime_compara_com_seis_meses_antes():
    selic = _selic([("2024-01-01", 10.0), ("2024-05-09", 10.5), ("2024-09-19", 11.0)])
    assert regime_selic(selic, pd.Timestamp("2024-09-30")) == ALTA
    estavel = _selic([("2023-01-01", 13.75), ("2023-12-31", 13.75)])
    assert regime_selic(estavel, pd.Timestamp("2023-12-31")) == QUEDA


def test_regime_usa_a_meta_publicada_no_proprio_dia():
    selic = _selic([("2024-01-01", 10.0), ("2024-07-31", 11.0)])
    assert regime_selic(selic, pd.Timestamp("2024-07-31")) == ALTA
    assert regime_selic(selic, pd.Timestamp("2024-07-30")) == QUEDA


def test_regime_sem_historia_devolve_none():
    selic = _selic([("2024-06-01", 10.0)])
    assert regime_selic(selic, pd.Timestamp("2024-09-30")) is None


def _obs(linhas):
    df = pd.DataFrame(linhas, columns=["ticker", "reference_date", "knowledge_at", "valor"])
    df["reference_date"] = pd.to_datetime(df["reference_date"])
    df["knowledge_at"] = pd.to_datetime(df["knowledge_at"])
    return df


def test_informe_publicado_depois_da_decisao_nao_entra():
    obs = _obs([
        ("AAAA11", "2024-03-31", "2024-05-15", 0.10),
        ("AAAA11", "2024-06-30", "2024-08-14", 0.20),
        ("AAAA11", "2024-09-30", "2024-11-14", 0.40),
    ])
    sinal = sinal_do_informe(obs, pd.Timestamp("2024-10-31"))
    assert sinal["AAAA11"] == pytest.approx({"nivel": 0.20, "delta": 0.10})


def test_reapresentacao_conhecida_substitui_a_primeira_versao():
    obs = _obs([
        ("AAAA11", "2024-03-31", "2024-05-15", 0.10),
        ("AAAA11", "2024-06-30", "2024-08-14", 0.20),
        ("AAAA11", "2024-06-30", "2024-09-20", 0.30),
    ])
    assert sinal_do_informe(obs, pd.Timestamp("2024-08-31"))["AAAA11"]["nivel"] == 0.20
    assert sinal_do_informe(obs, pd.Timestamp("2024-09-30"))["AAAA11"]["nivel"] == 0.30
    assert len(informes_conhecidos(obs, pd.Timestamp("2024-09-30"))) == 2


def test_sinal_exige_dois_trimestres_e_informe_recente():
    obs = _obs([
        ("SOZI11", "2024-06-30", "2024-08-14", 0.20),
        ("VELH11", "2023-03-31", "2023-05-15", 0.10),
        ("VELH11", "2023-06-30", "2023-08-14", 0.15),
    ])
    assert sinal_do_informe(obs, pd.Timestamp("2024-09-30")) == {}


def test_universo_so_tijolo_liquido():
    universo = {
        "TIJO11": {"tipo": "tijolo", "liquidez_diaria": 2e6},
        "POUC11": {"tipo": "tijolo", "liquidez_diaria": 5e5},
        "SEML11": {"tipo": "tijolo", "liquidez_diaria": None},
        "PAPE11": {"tipo": "papel", "liquidez_diaria": 9e6},
    }
    assert universo_tijolo(universo) == ["TIJO11"]


def test_corte_tira_os_de_maior_sinal_e_mantem_quem_nao_tem_sinal():
    sinais = {"A": 0.30, "B": 0.10, "C": -0.05, "D": 0.20, "E": None}
    assert corte_pelo_maior(sinais, 0.20) == ["B", "C", "D", "E"]
    assert corte_pelo_maior(sinais, 0.40) == ["B", "C", "E"]
    assert corte_pelo_maior(sinais, 0.0) == ["A", "B", "C", "D", "E"]


def test_diferenca_entre_grupos_ve_o_deslocamento():
    rng = np.random.default_rng(1)
    a = rng.normal(0.02, 0.01, 60)
    b = rng.normal(0.0, 0.01, 60)
    ic = diferenca_entre_grupos(a, b, reamostras=500)
    assert ic.inferior > 0
    assert ic.estimativa == pytest.approx(a.mean() - b.mean())
    nulo = diferenca_entre_grupos(b, b, reamostras=500)
    assert nulo.inferior < 0 < nulo.superior


def test_diferenca_entre_grupos_recusa_grupo_vazio_ou_com_nan():
    with pytest.raises(ValueError):
        diferenca_entre_grupos([], [0.1])
    with pytest.raises(ValueError):
        diferenca_entre_grupos([0.1, float("nan")], [0.1])


def test_corte_para_no_numero_de_fundos_com_sinal():
    # 10 fundos, só um com sinal: 20% pediria 2 cortes, mas só o que tem sinal sai.
    sinais = {f"F{i:02d}": None for i in range(9)} | {"Z99": 0.05}
    fica = corte_pelo_maior(sinais, 0.20)
    assert "Z99" not in fica
    assert fica == sorted(f"F{i:02d}" for i in range(9))


def test_corte_sem_nenhum_sinal_nao_tira_ninguem():
    sinais = {"A": None, "B": float("nan"), "C": None}
    assert corte_pelo_maior(sinais, 0.40) == ["A", "B", "C"]


def test_regime_sem_meses_e_apontado():
    assert regimes_sem_meses({ALTA: [1, 2], QUEDA: []}) == [QUEDA]
    assert regimes_sem_meses({ALTA: [1], QUEDA: [2]}) == []


def test_periodos_suficientes_exige_o_minimo():
    assert not periodos_suficientes(1)
    assert not periodos_suficientes(11)
    assert periodos_suficientes(12)
