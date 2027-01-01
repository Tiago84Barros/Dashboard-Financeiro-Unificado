"""Séries de índice da régua (dados sintéticos)."""
import math

import pandas as pd
import pytest

import core.regua_series as rs


def test_retornos_de_niveis_usa_o_ultimo_valor_do_mes():
    niv = pd.Series([100, 105, 110, 99], index=pd.to_datetime(
        ["2020-01-31", "2020-02-14", "2020-02-28", "2020-03-31"]))
    r = rs.retornos_de_niveis(niv)
    assert list(r.round(4)) == [0.10, -0.10]


def test_mes_faltando_nao_vira_zero():
    niv = pd.Series([100, 110, 121], index=pd.to_datetime(
        ["2020-01-31", "2020-02-29", "2020-04-30"]))
    r = rs.retornos_de_niveis(niv)
    assert math.isnan(r.loc["2020-03-31"]) and math.isnan(r.loc["2020-04-30"])


def test_converter_para_reais_compoe_dolar_e_cambio():
    idx = pd.to_datetime(["2020-01-31", "2020-02-29"])
    r_usd = pd.Series([0.0, 0.10], index=idx)
    fx = pd.Series([4.0, 5.0], index=idx)
    r = rs.converter_para_reais(r_usd, fx)
    assert len(r) == 1 and abs(r.iloc[0] - (1.10 * 1.25 - 1)) < 1e-12


def test_cambio_faltando_nao_vira_variacao_de_dois_meses():
    idx = pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31"])
    r_usd = pd.Series([0.0, 0.10, 0.10], index=idx)
    fx = pd.Series([4.0, 5.0], index=pd.to_datetime(["2020-01-31", "2020-03-31"]))
    r = rs.converter_para_reais(r_usd, fx)
    assert r.empty


def test_retorno_na_janela_de_safra_e_janela_incompleta():
    meses = pd.date_range("2020-04-30", "2021-03-31", freq="ME")
    r = pd.Series(0.01, index=meses)
    assert abs(rs.retorno_na_janela(r, "2020-04-01", "2021-03-31") - (1.01 ** 12 - 1)) < 1e-12
    assert rs.retorno_na_janela(r.drop(meses[5]), "2020-04-01", "2021-03-31") is None


def test_fim_de_mes_aceita_coluna_de_datas():
    import pandas as pd

    from core.regua_series import _fim_de_mes
    col = pd.Series(pd.to_datetime(["2024-01-15", "2024-02-29"]).date)
    out = _fim_de_mes(col)
    assert list(out.strftime("%Y-%m-%d")) == ["2024-01-31", "2024-02-29"]


def test_cdi_mensal_compoe_os_dias_uteis():
    from datetime import date

    diario = {date(2020, 1, 2): 1.0, date(2020, 1, 3): 1.0, date(2020, 2, 3): 0.5}
    m = rs.cdi_mensal(diario)
    assert m.iloc[0] == pytest.approx(1.01 ** 2 - 1)
    assert m.iloc[1] == pytest.approx(0.005)
    assert rs.retorno_na_janela(m, "2020-01-01", "2020-02-29") == pytest.approx(1.01 ** 2 * 1.005 - 1)


def test_so_meses_fechados_tira_o_mes_corrente():
    idx = pd.to_datetime(["2020-01-31", "2020-02-29", "2020-03-31"])
    r = pd.Series([0.01, 0.02, 0.03], index=idx)
    f = rs.so_meses_fechados(r, hoje="2020-03-10")
    assert list(f.index) == list(idx[:2])
    assert len(rs.so_meses_fechados(r, hoje="2020-04-01")) == 3


def test_juntar_cambio_sem_mensal_usa_o_diario():
    d = pd.Series([4.0, 5.0], index=pd.to_datetime(["2020-01-31", "2020-02-29"]))
    vazio = pd.Series([], dtype=float, index=pd.DatetimeIndex([]))
    assert list(rs.juntar_cambio(vazio, d)) == [4.0, 5.0]
    m = pd.Series([3.9], index=pd.to_datetime(["2020-01-31"]))
    assert list(rs.juntar_cambio(m, d)) == [3.9, 5.0]
