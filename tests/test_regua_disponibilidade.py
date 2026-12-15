"""Disponibilidade na data de decisão (dados sintéticos)."""
import pandas as pd
import pytest

import core.regua_disponibilidade as rd


def _precos():
    # Três pregões de 2020; um carregado em 2026 (retroativo), um visto no
    # dia seguinte e um verificado.
    return pd.DataFrame({
        "date": ["2020-01-31", "2020-02-28", "2020-03-31"],
        "knowledge_at": ["2026-01-01", "2020-03-01", "2020-04-01"],
        "availability_quality": ["retrospective_backfill", "first_observed_proxy",
                                 "verified_publication"],
    })


def test_preco_estrito_descarta_carga_retroativa_e_realista_nao():
    f = rd.FONTES["market.historical_prices"]
    _, est = rd.filtrar(_precos(), f, "2020-06-01", "estrito")
    _, rea = rd.filtrar(_precos(), f, "2020-06-01", "realista")
    assert est["linhas"] == 3 and est["descartadas"] == 1
    assert est["meses_descartados"] == 1
    assert est["por_qualidade"]["retrospective_backfill"]["descartadas"] == 1
    assert rea["descartadas"] == 0 and rea["substitutas"] == 2


def test_so_entra_evento_anterior_a_decisao():
    f = rd.FONTES["market.historical_prices"]
    ok, c = rd.filtrar(_precos(), f, "2020-03-01", "realista")
    assert c["linhas"] == 2 and len(ok) == 2


def test_universo_substituto_ganha_defasagem_conservadora():
    f = rd.FONTES["market.fii_universe_history"]
    df = pd.DataFrame({"reference_date": ["2020-01-31", "2020-01-31"],
                       "available_at": ["2023-05-01", "2020-02-05"],
                       "availability_quality": ["first_observed_proxy",
                                                "verified_publication"]})
    desde = rd.disponivel_desde(df, f, "realista")
    assert desde.iloc[0] == pd.Timestamp("2020-03-01")  # 31/01 + 30 dias
    assert desde.iloc[1] == pd.Timestamp("2020-02-05")
    # Decisão em 15/02: o substituto ainda não vale; o verificado já.
    _, c = rd.filtrar(df, f, "2020-02-15", "realista")
    assert c["descartadas"] == 1
    _, c = rd.filtrar(df, f, "2020-03-02", "realista")
    assert c["descartadas"] == 0
    _, c = rd.filtrar(df, f, "2020-03-02", "estrito")
    assert c["descartadas"] == 1


def test_substituto_mais_cedo_que_a_defasagem_fica_com_a_coluna():
    f = rd.FONTES["market.fii_universe_history"]
    df = pd.DataFrame({"reference_date": ["2020-01-31"], "available_at": ["2020-02-03"],
                       "availability_quality": ["first_observed_proxy"]})
    assert rd.disponivel_desde(df, f, "realista").iloc[0] == pd.Timestamp("2020-02-03")


def test_fundamento_trimestral_usa_45_dias_e_anual_90():
    f = rd.FONTES["market.calculated_metric_vintages"]
    df = pd.DataFrame({"fim_do_periodo": rd.fim_do_periodo([2019, 2019], [None, 3]),
                       "available_at": ["2024-01-01", "2024-01-01"],
                       "availability_quality": ["migration_baseline", "first_seen_proxy"]})
    desde = rd.disponivel_desde(df, f, "realista", periodicidade=["annual", "quarterly"])
    assert desde.iloc[0] == pd.Timestamp("2019-12-31") + pd.Timedelta(days=90)
    assert desde.iloc[1] == pd.Timestamp("2019-09-30") + pd.Timedelta(days=45)


def test_fonte_sem_coluna_vale_o_evento_e_avisa():
    f = rd.FONTES["market.b3_security_history"]
    df = pd.DataFrame({"trade_date": ["2020-01-02", "2020-01-03"]})
    _, c = rd.filtrar(df, f, "2020-02-01", "estrito")
    assert c["descartadas"] == 0 and c["limites"]


def test_modo_e_fonte_invalidos_recusam():
    with pytest.raises(ValueError):
        rd.disponivel_desde(_precos(), rd.FONTES["market.historical_prices"], "frouxo")
    with pytest.raises(ValueError):
        rd.Fonte("x", "noticia", "d", "a")


def test_comparar_modos_devolve_os_dois():
    out = rd.comparar_modos(_precos(), rd.FONTES["market.historical_prices"], "2020-06-01")
    assert set(out) == {"estrito", "realista"}
    assert out["estrito"]["descartadas"] >= out["realista"]["descartadas"]


def test_linha_sem_data_do_evento_e_contada_a_parte():
    f = rd.FONTES["market.calculated_metric_vintages"]
    df = pd.DataFrame({"fim_do_periodo": rd.fim_do_periodo([0, 2019], [0, 0]),
                       "available_at": ["2026-07-01", "2020-02-01"],
                       "availability_quality": ["migration_baseline", "published_at"]})
    for modo in rd.MODOS:
        ok, c = rd.filtrar(df, f, "2020-06-01", modo)
        assert c["sem_data_do_evento"] == 1 and c["linhas"] == 1 and len(ok) == 1


def test_fim_do_periodo_preserva_o_indice_do_ano():
    anos = pd.Series([2019, 2020], index=[10, 11])
    fim = rd.fim_do_periodo(anos)
    assert list(fim.index) == [10, 11]
    assert list(fim.dt.strftime("%Y-%m-%d")) == ["2019-12-31", "2020-12-31"]
    tri = rd.fim_do_periodo(anos, pd.Series([1, 2], index=[10, 11]))
    assert list(tri.dt.strftime("%Y-%m-%d")) == ["2019-03-31", "2020-06-30"]
