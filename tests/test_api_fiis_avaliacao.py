"""🧠 Avaliação de Portfólio da Seleção de FIIs na API web.

Os números vêm de ``core.avaliacao_portfolio_fii``; aqui se confere cada estado
da carteira, as falhas nomeadas e que abrir a aba não chama LLM nem grava
lacuna. Dado sintético (TEST11, SINT11).
"""
from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

import api.fiis_avaliacao as fav
import core.avaliacao_portfolio_b3 as apb3
import core.avaliacao_portfolio_fii as apfii
import core.b3_data as db
import core.fii_portfolio_model as fpm
import core.portao_inteligencia_texto as portao
from api.main import app
from core.fii_tela import fii_logo_url
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/fiis/avaliacao"
_MACRO = {2024: {"selic": 0.10, "ipca": 4.0, "cambio": 5.0, "pib": 10_000_000.0},
          2025: {"selic": 0.12, "ipca": 5.0, "cambio": 5.5, "pib": 11_000_000.0}}


def _modelo(**extra) -> dict:
    return {"name": "Carteira Sintética", "integrity": {"ok": True},
            "params_json": {"inteligencia_vetados": [], "inteligencia_substituicoes": []},
            "metrics_json": {"trailing_yield_12m": 0.085},
            "items": [
                {"ticker": "TEST11", "nome": "Fundo Alfa", "tipo": "Tijolo",
                 "segmento": "Logística", "weight": 0.4, "score": 60.0, "pvp": 0.9},
                {"ticker": "SINT11", "nome": "Fundo Beta", "tipo": "Papel",
                 "segmento": "CRI", "weight": 0.6, "score": 80.0, "pvp": 1.0}],
            **extra}


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    fav._limpar_cache_avaliacao()
    monkeypatch.setattr(fpm, "load_active_fii_portfolio_model", lambda: _modelo())
    monkeypatch.setattr(db, "load_macro_history", lambda: dict(_MACRO))

    def _sem_llm(*_a, **_k):
        raise AssertionError("abrir a aba não chama LLM")

    monkeypatch.setattr("core.llm_b3.llm_disponivel", _sem_llm)
    yield
    fav._limpar_cache_avaliacao()


def _com_modelo(monkeypatch, model):
    fav._limpar_cache_avaliacao()
    monkeypatch.setattr(fpm, "load_active_fii_portfolio_model", lambda: model)
    return fav.montar_avaliacao()


def test_carteira_ok_monta_todos_os_blocos():
    r = cliente.get(ROTA).json()
    assert (r["estado"], r["mensagem"], r["avisos"]) == ("ok", None, [])
    assert (r["titulo"], r["intro"]) == (apfii.TITULO, apfii.TEXTO_INTRO)
    assert r["carteira"]["nome"] == "Carteira Sintética"
    assert r["carteira"]["cards"] == apfii.cards_carteira(_modelo())
    assert r["carteira"]["itens"][0] == {
        "ticker": "SINT11", "nome": "Fundo Beta", "setor": "Papel", "segmento": "CRI",
        "peso": "60.0%", "logo": fii_logo_url("SINT11")}
    assert r["carteira"]["itens"][1]["ticker"] == "TEST11"
    assert r["portao"]["titulo"] == portao.TITULO_SALVO
    assert r["portao"]["nota"] == portao.SALVO_SEM_CONTEUDO
    assert r["macro"] == json.loads(json.dumps(apb3.cenario_macro(_MACRO)))


def test_sem_carteira(monkeypatch):
    for vazio in ({}, _modelo(items=[])):
        r = _com_modelo(monkeypatch, vazio)
        assert (r["estado"], r["mensagem"]) == ("sem_carteira", apfii.TEXTO_SEM_CARTEIRA)
        assert r["carteira"] is None and r["macro"] is None


def test_carteira_que_nao_confere_nao_mostra_numero(monkeypatch):
    r = _com_modelo(monkeypatch, _modelo(
        integrity={"ok": False, "reasons": ["hash sintético diferente"]}))
    assert (r["estado"], r["mensagem"]) == ("defasada", apfii.TEXTO_DEFASADA)
    assert r["detalhes"] == ["hash sintético diferente"]
    assert r["carteira"] is None


def test_macro_ausente_vira_aviso(monkeypatch):
    monkeypatch.setattr(db, "load_macro_history", lambda: {})
    r = fav.montar_avaliacao()
    assert (r["estado"], r["macro"]) == ("ok", None)
    assert r["avisos"] == [apb3.TEXTO_MACRO_INDISPONIVEL]


def test_portao_mostra_o_veto_salvo(monkeypatch):
    veto = {"tk": "FORA11", "segmento": "CRI", "limite": "trocar", "motivo": "sintético"}
    p = _com_modelo(monkeypatch, _modelo(params_json={"inteligencia_vetados": [veto]}))["portao"]
    assert p["aberto"] is True and p["linhas"][0]["tipo"] == "vetado"
    assert p["legenda"] == portao.legenda(portao.COMO_SUBSTITUI["fii"])


@pytest.mark.parametrize("alvo", ["modelo", "macro"])
def test_falha_e_nomeada_sem_vazar_senha(monkeypatch, caplog, alvo):
    senha = "s3nh4" + "Sint"
    url = "postgresql" + "://usuario:" + senha + "@db.exemplo.test/x"

    def _quebra():
        raise RuntimeError(f"falhou {url}")

    modulo, nome = {"modelo": (fpm, "load_active_fii_portfolio_model"),
                    "macro": (db, "load_macro_history")}[alvo]
    monkeypatch.setattr(modulo, nome, _quebra)
    with caplog.at_level(logging.WARNING, logger="api"):
        r = fav.montar_avaliacao()
    if alvo == "modelo":
        assert (r["estado"], r["mensagem"]) == ("falha", apb3.TEXTO_FALHA_CARTEIRA)
    else:
        assert r["avisos"] == [apb3.TEXTO_MACRO_INDISPONIVEL]
    assert senha not in json.dumps(r) and senha not in caplog.text
    assert [x for x in caplog.records if x.name == "api"], "a falha tem de ser registrada"


def test_a_retrospectiva_saiu_da_web():
    assert cliente.get("/api/fiis/retrospectiva").status_code == 404
    assert cliente.post(ROTA).status_code == 405
