"""A lista do estudo de FIIs nas telas: leitura, Streamlit e API. Só dado sintético."""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import api.fiis_carteira_payload as fc
import core.market_read as mr
from api.main import app as api_app
from core import fii_lista_estudo as fle
from tests.fii_liquidez_preview import linhas_do_cenario, rendimentos_sinteticos
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from views import fiis as _view  # noqa: F401 - importado antes de qualquer monkeypatch

cliente = TestClient(api_app, base_url="http://127.0.0.1")


# ── Leitura dos rendimentos ────────────────────────────────────────────────

def _limpar():
    mr._load_fii_rendimentos_cached.clear()


def test_leitor_filtra_ticker_e_janela_e_devolve_so_renda(monkeypatch):
    _limpar()
    visto = {}

    def _q(sql, params=None, engine=None):
        visto.update(sql=sql, params=params)
        return pd.DataFrame([
            {"ticker": "SINT0111", "type": "RENDIMENTO", "ex_date": date(2026, 3, 31),
             "payment_date": date(2026, 4, 14), "event_date": date(2026, 3, 31),
             "amount": 1.0, "created_at": pd.Timestamp("2026-04-01")},
            {"ticker": "SINT0111", "type": "AMORTIZAÇÃO", "ex_date": date(2026, 4, 30),
             "payment_date": date(2026, 5, 14), "event_date": date(2026, 4, 30),
             "amount": 9.0, "created_at": pd.Timestamp("2026-05-01")}])

    monkeypatch.setattr(mr, "_q", _q)
    out = mr.load_fii_rendimentos(("SINT0111",), date(2025, 12, 1), date(2026, 11, 30))
    assert "market.dividends" in visto["sql"]
    assert visto["params"]["tickers"] == ["SINT0111"]
    assert visto["params"]["inicio"] == date(2025, 12, 1)
    assert visto["params"]["fim"] == date(2026, 11, 30)
    assert out["amount"].tolist() == [1.0]


def test_leitor_nao_guarda_a_falha(monkeypatch):
    _limpar()
    ruim = pd.DataFrame()
    ruim.attrs["load_error"] = "query_failed"
    monkeypatch.setattr(mr, "_q", lambda *a, **k: ruim)
    args = (("SINT0111",), date(2025, 12, 1), date(2026, 11, 30))
    assert mr.load_fii_rendimentos(*args).attrs["load_error"] == "query_failed"
    monkeypatch.setattr(mr, "_q", lambda *a, **k: pd.DataFrame([
        {"ticker": "SINT0111", "type": "RENDIMENTO", "ex_date": date(2026, 3, 31),
         "payment_date": date(2026, 4, 14), "event_date": date(2026, 3, 31),
         "amount": 1.0, "created_at": pd.Timestamp("2026-04-01")}]))
    assert len(mr.load_fii_rendimentos(*args)) == 1
    _limpar()


# ── Streamlit ──────────────────────────────────────────────────────────────

def _abrir(cenario="normal", rodar=True):
    tela = AppTest.from_string(
        "from tests.fii_liquidez_preview import render_liquidez_preview\n"
        f"render_liquidez_preview({cenario!r})", default_timeout=60).run()
    tela.radio(key="fii_carteira_modo").set_value(fle.METODO_NOME).run()
    if rodar:
        tela.button(key="fii_estudo_rodar").click().run()
    assert not tela.exception
    return tela


def _textos(tela, tipo):
    return " ".join(item.value for item in getattr(tela, tipo))


def test_tela_mostra_os_limites_e_nao_monta_sem_clique():
    tela = _abrir(rodar=False)
    assert fle.LIMITES[0] in _textos(tela, "info")
    assert not tela.dataframe


def test_tela_monta_a_mesma_lista_da_regra_e_deixa_salvar():
    tela = _abrir()
    tabela = next(d.value for d in tela.dataframe if "Peso-alvo (%)" in d.value.columns)
    linhas = linhas_do_cenario("normal").to_dict("records")
    esperado = fle.montar_da_vitrine(linhas, rendimentos_sinteticos, date.today())
    assert tabela["Ticker"].tolist() == [c["ticker"] for c in esperado["carteira"]]
    assert len(tabela) == 10
    assert tabela["Peso-alvo (%)"].tolist() == pytest.approx([10.0] * 10)
    assert [b for b in tela.button if b.key and b.key.startswith("fii_save_model_estudo")]


def test_tela_separa_rendimento_nao_lido_de_fundo_que_nao_pagou():
    tela = _abrir("sem_rendimentos")
    assert fle.FALHA_RENDIMENTOS["titulo"] in _textos(tela, "markdown")
    assert not tela.dataframe


# ── API ────────────────────────────────────────────────────────────────────

@pytest.fixture
def _api(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(fc._mr, "load_fii_methodology_inputs",
                        lambda *a, **k: linhas_do_cenario("normal"))
    monkeypatch.setattr(fc._mr, "load_fii_rendimentos", rendimentos_sinteticos)


def test_spec_traz_o_terceiro_modo():
    spec = cliente.get("/api/fiis/carteira/liquidez").json()
    assert spec["modos"][-1] == fle.METODO_NOME
    assert spec["modo_padrao"] == fc.MODO_INTEGRADO
    assert spec["estudo"] == {"metodo_nome": fle.METODO_NOME, "subtitulo": fle.SUBTITULO,
                              "texto_metodo": fle.TEXTO_METODO, "limites": list(fle.LIMITES)}


def test_api_monta_a_mesma_lista_e_devolve_o_bloco_de_gravar(_api):
    out = cliente.get("/api/fiis/carteira/estudo/montar").json()
    esperado = fle.montar_da_vitrine(linhas_do_cenario("normal").to_dict("records"),
                                     rendimentos_sinteticos, date.today())
    assert out["falha"] is None and out["avisos"] == []
    assert out["resultado"]["pesos"] == pytest.approx(esperado["pesos"])
    assert [c["ticker"] for c in out["resultado"]["carteira"]] == [
        c["ticker"] for c in esperado["carteira"]]
    assert out["gravacao"]
    assert out["textos"]["cabecalho"] == fle.textos_resultado(
        esperado, date.today(), "2026-11-28")["cabecalho"]


def test_api_nomeia_o_rendimento_que_nao_veio(_api, monkeypatch):
    vazio = pd.DataFrame()
    vazio.attrs["load_error"] = "query_failed"
    monkeypatch.setattr(fc._mr, "load_fii_rendimentos", lambda *a: vazio)
    out = cliente.get("/api/fiis/carteira/estudo/montar").json()
    assert out["falha"]["titulo"] == fle.FALHA_RENDIMENTOS["titulo"]
    assert out["detalhes"] == [fle.FALHA_RENDIMENTOS["detalhe"]]
    assert out["resultado"] is None and out["gravacao"] is None


def test_api_falha_de_vitrine_nao_vira_lista_vazia(_api, monkeypatch):
    monkeypatch.setattr(fc._mr, "load_fii_methodology_inputs",
                        lambda *a, **k: linhas_do_cenario("falha"))
    out = cliente.get("/api/fiis/carteira/estudo/montar").json()
    assert out["falha"]["titulo"] and out["resultado"] is None


def test_textos_dizem_a_data_da_proxima_revisao():
    linhas = linhas_do_cenario("normal").to_dict("records")
    hoje = date(2026, 12, 30)
    textos = fle.textos_resultado(
        fle.montar_da_vitrine(linhas, rendimentos_sinteticos, hoje), hoje, "")
    assert "30/12/2027" in textos["revisao"]
    assert "data não informada" in textos["cabecalho"]


def test_cabecalho_mostra_a_data_dos_dados_no_formato_do_leitor():
    resultado = {"status": "incompleta", "regra": {"revisao_meses": 12}, "n_elegiveis": 1,
                 "n_universo": 9, "pesos": {}, "motivos_inviavel": [], "avisos": []}
    for bruta, lida in (("2026-12-27", "27/12/2026"), ("2026-12-27T03:00:00", "27/12/2026"),
                        ("", "data não informada")):
        cabecalho = fle.textos_resultado(resultado, date(2026, 12, 30), bruta)["cabecalho"]
        assert cabecalho.endswith(f"com os dados de {lida}")
