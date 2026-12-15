"""Testes de core.risco_ajustado_cdi, só com séries sintéticas."""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from core.risco_ajustado_cdi import (
    bootstrap_estacionario,
    cdi_por_periodo,
    excesso_sobre_cdi,
    sharpe,
    sortino,
)


def _cdi_constante(inicio: date, fim: date, taxa_dia_pct: float) -> dict[date, float]:
    out, d = {}, inicio
    while d <= fim:
        if d.weekday() < 5:
            out[d] = taxa_dia_pct
        d += timedelta(days=1)
    return out


def test_cdi_por_periodo_compoe_dias_uteis_do_intervalo():
    cdi = _cdi_constante(date(2021, 1, 1), date(2021, 3, 31), 0.05)
    cortes = [pd.Timestamp("2021-01-31"), pd.Timestamp("2021-02-28"), pd.Timestamp("2021-03-31")]
    s = cdi_por_periodo(cdi, cortes)
    uteis_fev = sum(1 for d in cdi if d.month == 2)
    assert s[pd.Timestamp("2021-02-28")] == pytest.approx(1.0005 ** uteis_fev - 1)
    # primeiro corte sem anterior usa o mês que termina nele
    uteis_jan = sum(1 for d in cdi if d.month == 1)
    assert s[pd.Timestamp("2021-01-31")] == pytest.approx(1.0005 ** uteis_jan - 1)


def test_cdi_por_periodo_intervalo_sem_dado_vira_nan_e_nao_zero():
    cdi = _cdi_constante(date(2021, 1, 1), date(2021, 1, 31), 0.05)
    s = cdi_por_periodo(cdi, [pd.Timestamp("2021-01-31"), pd.Timestamp("2021-02-28")])
    assert math.isnan(s[pd.Timestamp("2021-02-28")])



def test_cdi_por_periodo_cobertura_parcial_vira_nan():
    # CDI publicado começa no último dia de janeiro e acaba no meio de março
    cdi = _cdi_constante(date(2021, 1, 29), date(2021, 3, 15), 0.05)
    cortes = [pd.Timestamp("2021-01-31"), pd.Timestamp("2021-02-28"), pd.Timestamp("2021-03-31")]
    s = cdi_por_periodo(cdi, cortes)
    assert math.isnan(s[pd.Timestamp("2021-01-31")])
    assert math.isnan(s[pd.Timestamp("2021-03-31")])
    assert np.isfinite(s[pd.Timestamp("2021-02-28")])


def test_cdi_por_periodo_buraco_no_meio_vira_nan():
    cdi = _cdi_constante(date(2021, 1, 1), date(2021, 1, 31), 0.05)
    for d in [date(2021, 1, 11) + timedelta(days=k) for k in range(10)]:
        cdi.pop(d, None)
    assert math.isnan(cdi_por_periodo(cdi, [pd.Timestamp("2021-01-31")]).iloc[0])


def test_cdi_por_periodo_recusa_intervalo_de_dois_meses():
    cdi = _cdi_constante(date(2021, 1, 1), date(2021, 3, 31), 0.05)
    cortes = [pd.Timestamp("2021-01-31"), pd.Timestamp("2021-03-31")]
    livre = cdi_por_periodo(cdi, cortes)
    assert np.isfinite(livre[pd.Timestamp("2021-03-31")])
    s = cdi_por_periodo(cdi, cortes, intervalo_max_dias=45)
    assert math.isnan(s[pd.Timestamp("2021-03-31")])
    assert np.isfinite(s[pd.Timestamp("2021-01-31")])

def test_excesso_alinha_pela_data_e_descarta_sem_cdi():
    r = pd.Series([0.02, 0.01, 0.03], index=pd.to_datetime(["2021-01-31", "2021-02-28", "2021-03-31"]))
    c = pd.Series([0.005, float("nan")], index=pd.to_datetime(["2021-01-31", "2021-02-28"]))
    ex = excesso_sobre_cdi(r, c)
    assert list(ex.index) == [pd.Timestamp("2021-01-31")]
    assert ex.iloc[0] == pytest.approx(0.015)


def test_sortino_e_sharpe_contas_de_mao():
    x = np.array([0.02, -0.01, 0.03, -0.02])
    media = x.mean()
    semi = math.sqrt((0.01 ** 2 + 0.02 ** 2) / 4)
    assert sortino(x) == pytest.approx(media / semi * math.sqrt(12))
    assert sharpe(x) == pytest.approx(media / x.std(ddof=1) * math.sqrt(12))


def test_sortino_sem_perda_nao_vira_infinito():
    assert math.isnan(sortino([0.01, 0.02, 0.03]))
    assert math.isnan(sharpe([0.01, 0.01]))
    assert math.isnan(sortino([0.01]))


def test_sortino_negativo_quando_perde_do_cdi():
    rng = np.random.default_rng(1)
    x = rng.normal(-0.005, 0.02, 120)
    assert sortino(x) < 0 and sharpe(x) < 0


def test_bootstrap_ic_contem_a_estimativa_e_e_reproduzivel():
    rng = np.random.default_rng(3)
    x = rng.normal(0.01, 0.03, 120)
    a = bootstrap_estacionario(sortino, x, reamostras=500)
    b = bootstrap_estacionario(sortino, x, reamostras=500)
    assert a == b
    assert a.inferior <= a.estimativa <= a.superior
    assert 0 < a.reamostras_validas <= 500


def test_bootstrap_detecta_vantagem_clara_e_nao_inventa_vantagem():
    rng = np.random.default_rng(5)
    forte = rng.normal(0.02, 0.01, 240)
    assert bootstrap_estacionario(sortino, forte, reamostras=500).exclui_zero
    nula = rng.normal(0.0, 0.03, 240)
    nula = nula - nula.mean()
    ic = bootstrap_estacionario(sortino, nula, reamostras=500)
    assert not ic.exclui_zero
    assert 0.2 < ic.prob_menor_ou_igual_zero < 0.8


def test_bootstrap_pareado_diferenca_de_series_identicas_e_zero():
    rng = np.random.default_rng(9)
    x = rng.normal(0.005, 0.02, 100)
    ic = bootstrap_estacionario(lambda a, b: sortino(a) - sortino(b), x, x.copy(), reamostras=300)
    assert ic.estimativa == 0 and ic.inferior == 0 and ic.superior == 0


def test_bootstrap_recusa_serie_desalinhada_ou_com_nan():
    with pytest.raises(ValueError):
        bootstrap_estacionario(sortino, [0.1, 0.2, 0.3], [0.1, 0.2])
    with pytest.raises(ValueError):
        bootstrap_estacionario(sortino, [0.1, float("nan"), 0.3])
    with pytest.raises(ValueError):
        bootstrap_estacionario(sortino)


def test_script_mede_csv_sintetico(tmp_path, monkeypatch, capsys):
    import scripts.medir_risco_ajustado_cdi as script

    cdi = _cdi_constante(date(2020, 1, 1), date(2021, 12, 31), 0.03)
    monkeypatch.setattr(script, "ler_cdi_publicado", lambda: cdi)
    datas = pd.date_range("2020-01-31", periods=24, freq="ME")
    rng = np.random.default_rng(11)
    pd.DataFrame({"data": datas.strftime("%Y-%m-%d"),
                  "retorno": rng.normal(0.01, 0.03, 24),
                  "referencia": rng.normal(0.008, 0.03, 24)}).to_csv(tmp_path / "s.csv", index=False)
    assert script.main(["csv", str(tmp_path / "s.csv"), "--reamostras", "200"]) == 0
    saida = capsys.readouterr().out
    assert "períodos: 24" in saida and "Sortino" in saida and "diferença de Sortino" in saida


def test_script_recusa_cdi_vazio(tmp_path, monkeypatch):
    import scripts.medir_risco_ajustado_cdi as script

    monkeypatch.setattr(script, "ler_cdi_publicado", lambda: {})
    pd.DataFrame({"data": ["2020-01-31", "2020-02-29"], "retorno": [0.01, 0.02]}).to_csv(
        tmp_path / "s.csv", index=False)
    with pytest.raises(SystemExit):
        script.main(["csv", str(tmp_path / "s.csv")])


def _csv_sintetico(tmp_path, datas, ref=None):
    rng = np.random.default_rng(5)
    df = pd.DataFrame({"data": pd.DatetimeIndex(datas).strftime("%Y-%m-%d"),
                       "retorno": rng.normal(0.01, 0.03, len(datas))})
    if ref is not None:
        df["referencia"] = ref
    df.to_csv(tmp_path / "s.csv", index=False)
    return tmp_path / "s.csv"


def test_script_referencia_incompleta_sai_da_amostra_comum(tmp_path, monkeypatch, capsys):
    import scripts.medir_risco_ajustado_cdi as script

    monkeypatch.setattr(script, "ler_cdi_publicado",
                        lambda: _cdi_constante(date(2020, 1, 1), date(2021, 12, 31), 0.03))
    datas = pd.date_range("2020-01-31", periods=24, freq="ME")
    ref = np.random.default_rng(6).normal(0.008, 0.03, 24)
    ref[[3, 10, 17]] = np.nan
    assert script.main(["csv", str(_csv_sintetico(tmp_path, datas, ref)),
                        "--reamostras", "200"]) == 0
    saida = capsys.readouterr().out
    assert "fora da amostra comum" in saida and ": 3" in saida
    assert "períodos: 21" in saida and "nan%" not in saida


def test_script_mes_faltando_nao_desconta_dois_meses_de_cdi(tmp_path, monkeypatch, capsys):
    import scripts.medir_risco_ajustado_cdi as script

    monkeypatch.setattr(script, "ler_cdi_publicado",
                        lambda: _cdi_constante(date(2020, 1, 1), date(2021, 12, 31), 0.03))
    datas = pd.date_range("2020-01-31", periods=24, freq="ME").delete(5)
    assert script.main(["csv", str(_csv_sintetico(tmp_path, datas)), "--reamostras", "200"]) == 0
    saida = capsys.readouterr().out
    assert "períodos: 22" in saida and ": 1" in saida


def test_anual_com_mes_sem_dado_e_nan():
    from scripts.medir_risco_ajustado_cdi import _anual

    assert math.isnan(_anual(pd.Series([0.01, float("nan"), 0.02])))
    assert _anual(pd.Series([0.01] * 12)) == pytest.approx(1.01 ** 12 - 1)
