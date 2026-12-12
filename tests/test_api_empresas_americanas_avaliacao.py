"""Avaliação de Portfólio dos EUA na API web (etapa 5d).

Os números e textos vêm de ``core.avaliacao_portfolio_eua``, conferido em
``tests/test_avaliacao_portfolio_eua_core.py``. Aqui se confere o caminho:
cada estado da carteira, o cenário macro da query, o 422 de controle
inválido, as falhas nomeadas e que a API não grava lacuna.
Dado sintético (USAA, USBB, USCC).
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_americanas_avaliacao as eav
import api.empresas_americanas_criacao as eac
import core.avaliacao_portfolio_eua as apf
import core.portao_inteligencia_texto as portao
import core.us_portfolio_model as upm
from api.main import app
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")

_OBSERVADO = {"fed_funds": 4.0, "cpi_yoy": 3.0, "real_gdp_yoy": 2.0,
              "unemployment": 4.0, "yield_curve_10y_2y": 0.5,
              "high_yield_spread": 4.0, "as_of": "2026-01-15"}


def _modelo(**extra) -> dict:
    base = {
        "name": "Carteira Sintética", "ano_compra": 2025,
        "params_json": {"inteligencia_vetados": [], "inteligencia_substituicoes": []},
        "metrics_json": {"entry_score": 65.0},
        "items": [
            {"symbol": "USAA", "ticker": "USAA", "nome": "Alpha Corp", "weight": 0.6,
             "setor": "Tecnologia", "industria": "Software", "entry_score": 70.0},
            {"symbol": "USBB", "ticker": "USBB", "nome": "Bravo Inc", "weight": 0.4,
             "setor": "Saúde", "industria": "Biotech", "entry_score": 60.0},
        ],
    }
    base.update(extra)
    return base


def _scored() -> pd.DataFrame:
    return pd.DataFrame([
        {"symbol": "USAA", "score": 70.0, "entry_score": 70.0, "sector": "Tecnologia",
         "coverage": 90.0},
        {"symbol": "USBB", "score": 60.0, "entry_score": 60.0, "sector": "Saúde",
         "coverage": 80.0},
    ])


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    eac._limpar_cache_criacao()
    eav._limpar_cache_avaliacao()
    monkeypatch.setattr(upm, "load_active_us_portfolio_model", lambda: _modelo())
    monkeypatch.setattr(apf, "usd_brl_da_base", lambda: (5.0, dt.date(2026, 1, 30)))
    monkeypatch.setattr(eav.us, "macro_observado", lambda: dict(_OBSERVADO))
    monkeypatch.setattr(eav.us, "data_status",
                        lambda: {"mode": "warehouse", "companies": 100,
                                 "last_update": "2026-01-02 03:04:05"})
    monkeypatch.setattr(eac.us, "scored_universe", _scored)
    yield
    eac._limpar_cache_criacao()
    eav._limpar_cache_avaliacao()


def test_carteira_ok_monta_todos_os_blocos():
    r = eav.montar_avaliacao({})
    assert r["estado"] == "ok" and r["mensagem"] is None
    assert r["intro"] == apf.TEXTO_INTRO
    assert r["carteira"]["nome"] == "Carteira Sintética"
    assert [c["rotulo"] for c in r["carteira"]["cards"]] == [
        "Empresas", "Ano-base", "Score de entrada", "Setores"]
    assert [(i["ticker"], i["peso"]) for i in r["carteira"]["itens"]] == [
        ("USAA", "60.0%"), ("USBB", "40.0%")]
    assert r["portao"]["titulo"] == portao.TITULO_SALVO
    assert r["portao"]["nota"] == portao.SALVO_SEM_CONTEUDO
    assert r["cambio"]["referencia"].startswith(" (referência na base: R$ 5.00")
    assert apf.texto_base({"mode": "warehouse", "companies": 100,
                           "last_update": "2026-01-02 03:04:05"}) in r["detalhes"]
    assert apf.TEXTO_SEM_BASE_DOCUMENTAL in r["detalhes"]
    assert r["macro"]["selo"] == {"observado": True, "texto": "📡 observado · 2026-01-15"}
    assert r["macro"]["ajustado"] is False
    campos = r["macro"]["controles"]["campos"]
    assert campos[0]["chave"] == "fed_funds" and campos[0]["atual"] == 4.0
    assert r["quantitativa"]["titulo"] == apf.TITULO_QUANTITATIVA
    assert len(r["quantitativa"]["cards"]) == 4
    json.dumps(r)


def test_cenario_da_query_vira_premissa_e_move_os_controles():
    r = eav.montar_avaliacao({"fed_funds": "6.5"})
    assert r["macro"]["selo"]["observado"] is False
    assert r["macro"]["ajustado"] is True
    assert r["macro"]["controles"]["campos"][0]["atual"] == 6.5
    assert r["macro"]["controles"]["campos"][0]["valor"] == 4.0
    igual = eav.montar_avaliacao({"fed_funds": "4.0"})
    assert igual["macro"]["selo"]["observado"] is True


def test_controle_invalido_e_422_pela_rota():
    assert cliente.get("/api/empresas-americanas/avaliacao").status_code == 200
    for q in ("fed_funds=99", "fed_funds=abc", "selic=10", "fed_funds=1&fed_funds=2"):
        assert cliente.get(f"/api/empresas-americanas/avaliacao?{q}").status_code == 422, q


def test_sem_carteira_defasada_e_falha(monkeypatch):
    monkeypatch.setattr(upm, "load_active_us_portfolio_model", lambda: {})
    r = eav.montar_avaliacao({})
    assert r["estado"] == "sem_carteira" and r["mensagem"] == apf.TEXTO_SEM_CARTEIRA
    assert r["carteira"] is None and r["macro"] is None

    eav._limpar_cache_avaliacao()
    monkeypatch.setattr(upm, "load_active_us_portfolio_model",
                        lambda: _modelo(is_stale=True, stale_reasons=["versão X"]))
    r = eav.montar_avaliacao({})
    assert r["estado"] == "defasada" and "versão X" in r["mensagem"]

    eav._limpar_cache_avaliacao()

    def _quebra():
        raise RuntimeError("postgres://segredo@host")

    monkeypatch.setattr(upm, "load_active_us_portfolio_model", _quebra)
    r = eav.montar_avaliacao({})
    assert r["estado"] == "falha" and r["mensagem"] == apf.TEXTO_FALHA_CARTEIRA
    assert "segredo" not in json.dumps(r)


def test_fontes_que_falham_viram_aviso(monkeypatch):
    monkeypatch.setattr(apf, "usd_brl_da_base", lambda: (None, None))
    monkeypatch.setattr(eav.us, "macro_observado", lambda: {})
    monkeypatch.setattr(eac.us, "scored_universe", lambda: pd.DataFrame())
    r = eav.montar_avaliacao({})
    assert apf.TEXTO_SEM_CAMBIO in r["avisos"]
    assert apf.TEXTO_MACRO_PREMISSA in r["avisos"]
    assert r["macro"]["selo"]["observado"] is False
    assert r["quantitativa"]["cards"] == []
    assert r["cambio"]["referencia"] == "."


def test_portao_sem_log_e_com_veto(monkeypatch):
    monkeypatch.setattr(upm, "load_active_us_portfolio_model",
                        lambda: _modelo(params_json={}))
    assert eav.montar_avaliacao({})["portao"]["nota"] == portao.SALVO_SEM_LOG

    eav._limpar_cache_avaliacao()
    veto = {"tk": "USCC", "segmento": "Software", "limite": "trocar", "motivo": "sintético"}
    monkeypatch.setattr(upm, "load_active_us_portfolio_model",
                        lambda: _modelo(params_json={"inteligencia_vetados": [veto]}))
    p = eav.montar_avaliacao({})["portao"]
    assert p["aberto"] is True and p["nota"] is None
    assert p["linhas"][0]["tipo"] == "vetado"
    assert p["legenda"] == portao.legenda(portao.COMO_SUBSTITUI["us"])


def test_sem_pontuacao_vira_aviso(monkeypatch):
    itens = _modelo()["items"] + [{"symbol": "USCC", "ticker": "USCC", "weight": 0.1,
                                   "setor": "Energia", "entry_score": 0.0}]
    monkeypatch.setattr(upm, "load_active_us_portfolio_model", lambda: _modelo(items=itens))
    r = eav.montar_avaliacao({})
    sem = r["quantitativa"]["sem_pontuacao"]
    assert sem and "USCC" in sem and sem in r["avisos"]


def test_modelo_do_cache_nao_e_mutado(monkeypatch):
    m = _modelo()
    monkeypatch.setattr(upm, "load_active_us_portfolio_model", lambda: m)
    eav.montar_avaliacao({})
    assert "setor_traduzido" not in m["items"][0]
    assert m["items"][0]["setor"] == "Tecnologia"
