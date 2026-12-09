"""Inventário da Etapa 0 das carteiras de FII -- só dados sintéticos.

Cobre: janela ancorada na decisão (VP velho não conta), knowledge_at depois da
decisão não conta, lacuna de IFIX/Selic é lacuna (e o mês pede o anterior),
saída da bolsa dentro da vigência, VP que salta e volta, versão de dois
dígitos, fotos incompletas do universo e a primeira safra suficiente.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from core import fii_inventario_safras as inv


def _meses(t, inicio, fim):
    return pd.DataFrame({"ticker": t, "date": pd.date_range(inicio, fim, freq="ME")})


def test_safra_vai_de_abril_a_marco_e_corta_no_fim_observavel():
    s = inv.Safra.do_ano(2020)
    assert s.decisao == date(2020, 3, 31)
    assert len(s.meses()) == 12
    assert len(s.meses(date(2020, 9, 30))) == 6
    assert s.meses(date(2020, 3, 31)) == []


def test_preco_24m_exige_historico_e_preco_recente():
    precos = pd.concat([
        _meses("LONG11", "2017-01-01", "2020-03-31"),   # 39 meses, vivo
        _meses("CURT11", "2019-01-01", "2020-03-31"),   # 15 meses
        _meses("PARO11", "2016-01-01", "2019-12-31"),   # parou antes da decisão
    ])
    r = inv.tickers_com_preco(precos, inv.Safra.do_ano(2020))
    assert r["na_decisao"] == {"LONG11", "CURT11"}
    assert r["historico_24m"] == {"LONG11"}


def test_metrica_conta_so_o_que_era_publico_e_fresco_na_decisao():
    obs = pd.DataFrame([
        # fresco e público
        {"ticker": "AAA11", "metric_name": "nav_per_share",
         "reference_date": "2020-02-29", "knowledge_at": "2020-03-20"},
        # VP de anos atrás: a janela é da decisão, não do fundo
        {"ticker": "VEL11", "metric_name": "nav_per_share",
         "reference_date": "2018-06-30", "knowledge_at": "2018-07-30"},
        # referência fresca, mas publicada depois da decisão
        {"ticker": "TAR11", "metric_name": "nav_per_share",
         "reference_date": "2020-03-31", "knowledge_at": "2020-04-28"},
        {"ticker": "AAA11", "metric_name": "vacancia_fisica",
         "reference_date": "2020-01-31", "knowledge_at": "2020-02-28"},
    ])
    r = inv.tickers_com_metrica(obs, inv.Safra.do_ano(2020))
    assert r["nav_per_share"] == {"AAA11"}
    assert r["vacancia_fisica"] == {"AAA11"}
    assert r["leverage"] == set()


def test_lacuna_de_referencia_e_lacuna_e_o_mes_pede_o_anterior():
    s = inv.Safra.do_ano(2021)
    datas = list(pd.date_range("2021-03-31", "2022-03-31", freq="ME"))
    assert inv.cobertura_mensal(datas, s, date(2022, 3, 31))["completa"]
    # sem março/2021, o retorno de abril/2021 não existe
    sem_marco = datas[1:]
    c = inv.cobertura_mensal(sem_marco, s, date(2022, 3, 31))
    assert not c["completa"] and c["faltando"] == ["2021-04"]
    # buraco no meio derruba o mês e o seguinte
    furado = [d for d in datas if d.month != 8]
    c = inv.cobertura_mensal(furado, s, date(2022, 3, 31))
    assert c["faltando"] == ["2021-08", "2021-09"]
    assert inv.cobertura_mensal([], s, date(2022, 3, 31))["cobertos"] == 0


def test_selic_pede_so_o_mes_anterior():
    s = inv.Safra.do_ano(2021)
    # março/2021 a fevereiro/2022 cobrem abril/2021 a março/2022
    datas = list(pd.date_range("2021-03-31", "2022-02-28", freq="ME"))
    assert inv.cobertura_mensal(datas, s, date(2022, 3, 31), par=False)["completa"]
    # com o par do IFIX, março/2022 faltaria
    assert inv.cobertura_mensal(datas, s, date(2022, 3, 31))["faltando"] == ["2022-03"]
    # buraco em agosto derruba só setembro
    furado = [d for d in datas if d.month != 8]
    c = inv.cobertura_mensal(furado, s, date(2022, 3, 31), par=False)
    assert c["faltando"] == ["2021-09"]


def test_saida_na_vigencia_conta_fundo_que_parou_de_negociar():
    fita = pd.concat([
        _meses("VIVO11", "2018-01-01", "2023-06-30"),
        _meses("SAIU11", "2018-01-01", "2020-10-31"),   # saiu na safra 2020
        _meses("NOVO11", "2020-06-01", "2020-12-31"),   # não estava na decisão
    ])
    assert inv.saidas_na_vigencia(fita, inv.Safra.do_ano(2020)) == {"SAIU11"}
    # parado só no fim da fita não é saída
    fita2 = pd.concat([_meses("VIVO11", "2018-01-01", "2023-06-30"),
                       _meses("QUIE11", "2018-01-01", "2023-05-31")])
    assert inv.saidas_na_vigencia(fita2, inv.Safra.do_ano(2023)) == set()


def test_vpa_que_salta_e_volta_e_marcado_e_degrau_nao():
    ref = pd.date_range("2020-01-31", "2020-06-30", freq="ME")
    salto = [100, 101, 1010, 102, 103, 104]        # erro de escala isolado
    degrau = [100, 101, 40, 41, 42, 43]            # amortização: não volta
    obs = pd.concat([
        pd.DataFrame({"ticker": "SAL11", "metric_name": "nav_per_share",
                      "reference_date": ref, "value_numeric": salto}),
        pd.DataFrame({"ticker": "DEG11", "metric_name": "nav_per_share",
                      "reference_date": ref, "value_numeric": degrau}),
    ])
    m = inv.vpa_salto_e_volta(obs)
    assert list(m["ticker"]) == ["SAL11"]
    assert float(m["valor"].iloc[0]) == 1010


def test_versao_de_dois_digitos_ordena_por_numero():
    assert inv.ordenar_versoes(["6.9.0", "6.10.0", "6.2.1"]) == ["6.2.1", "6.9.0", "6.10.0"]


def test_foto_incompleta_do_universo_nao_conta_como_completa():
    grande = {f"F{i:03d}11" for i in range(100)}
    fotos = {date(2026, 7, 12): grande,
             date(2026, 7, 14): set(list(grande)[:38]),
             date(2026, 8, 1): grande}
    r = inv.fotos_por_ano(fotos)[2026]
    assert r["fotos"] == 3 and r["completas"] == 2
    assert r["menor"] == 38 and r["maior"] == 100


def _frames(n_fundos: int, inicio_ifix: str) -> inv.Frames:
    tickers = [f"S{i:03d}11" for i in range(n_fundos)]
    precos = pd.concat([_meses(t, "2015-01-01", "2023-03-31") for t in tickers])
    prov = precos.rename(columns={"date": "ex_date"})
    obs = pd.DataFrame([{"ticker": t, "metric_name": m, "reference_date": d,
                         "knowledge_at": d + pd.Timedelta(days=25), "value_numeric": 100.0}
                        for t in tickers for m in inv.METRICAS_SAUDE
                        for d in pd.date_range("2017-01-31", "2023-03-31", freq="ME")])
    return inv.Frames(
        fita_diaria=precos, precos_mensais=pd.DataFrame(columns=["ticker", "date"]),
        proventos=prov, metricas=obs,
        segmentos=pd.DataFrame(columns=["ticker", "reference_date", "knowledge_at"]),
        ifix_oficial=pd.Series(pd.date_range(inicio_ifix, "2023-03-31", freq="ME")),
        selic=pd.Series(pd.date_range("2015-01-31", "2023-03-31", freq="ME")),
        cancelamentos=pd.DataFrame(columns=["ticker", "cancellation_date"]),
        fotos_universo={}, versoes_pit=pd.DataFrame())


def test_primeira_safra_suficiente_espera_o_ifix_oficial():
    rel = inv.inventariar(_frames(35, "2018-06-30"), 2017, 2022, date(2023, 3, 31))
    # 2017 e 2018 têm lacuna de IFIX na vigência; 2019 em diante, não
    assert rel["primeira_safra_suficiente"] == 2019
    linha = {li["safra"]: li for li in rel["safras"]}[2019]
    assert linha["preco_provento_vp"] == 35 and linha["com_saude_completa"] == 35
    assert inv.safra_suficiente({**linha, "preco_provento_vp": 10})


def test_safra_sem_mes_observavel_nao_zera_a_primeira_suficiente():
    # rodar em abril/2023: ate = 31/03/2023, a safra 2023 ainda não tem mês
    rel = inv.inventariar(_frames(35, "2015-01-31"), 2019, 2023, date(2023, 3, 31))
    assert [li["safra"] for li in rel["safras"]] == [2019, 2020, 2021, 2022]
    assert rel["primeira_safra_suficiente"] == 2019


def test_universo_pequeno_nao_e_suficiente():
    rel = inv.inventariar(_frames(10, "2015-01-31"), 2018, 2022, date(2023, 3, 31))
    assert rel["primeira_safra_suficiente"] is None
