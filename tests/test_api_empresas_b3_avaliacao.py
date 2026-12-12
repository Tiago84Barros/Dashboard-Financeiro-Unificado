"""Avaliação de Portfólio B3 na API web (etapa 6d1).

Os números e textos vêm de ``core.avaliacao_portfolio_b3``, conferido em
``tests/test_avaliacao_portfolio_b3_core.py``. Aqui se confere o caminho:
cada estado da carteira, o portão salvo, a cobertura CVM, o macro ausente,
as falhas nomeadas e que a API não grava lacuna nem chama LLM.
Dado sintético (AAAA3, BBBB4, CCCC11).
"""
from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_avaliacao as bav
import core.avaliacao_portfolio_b3 as apb3
import core.b3_data as db
import core.b3_portfolio_model as bpm
import core.portao_inteligencia_texto as portao
import core.rag_b3 as rag
from api.main import app
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")

_MACRO = {2024: {"selic": 0.10, "ipca": 4.0, "cambio": 5.0, "pib": 10_000_000.0},
          2025: {"selic": 0.12, "ipca": 5.0, "cambio": 5.5, "pib": 11_000_000.0}}


def _modelo(**extra) -> dict:
    base = {
        "name": "Carteira Sintética", "ano_compra": 2025,
        "params_json": {"inteligencia_vetados": [], "inteligencia_substituicoes": []},
        "metrics_json": {"alpha_selic_medio": 2.0, "score_medio": 70.0},
        "items": [
            {"ticker": "AAAA3", "nome": "Alfa Energia SA", "setor": "Energia",
             "segmento": "Elétricas", "weight": 0.4, "score": 60.0, "alpha_selic": 1.0},
            {"ticker": "BBBB4", "nome": "Beta Bancos SA", "setor": "Financeiro",
             "segmento": "Bancos", "weight": 0.6, "score": 80.0, "alpha_selic": 3.0},
        ],
    }
    base.update(extra)
    return base


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    bav._limpar_cache_avaliacao()
    monkeypatch.setattr(bpm, "load_active_b3_portfolio_model", lambda: _modelo())
    monkeypatch.setattr(db, "load_macro_history", lambda: dict(_MACRO))
    monkeypatch.setattr(rag, "get_cobertura_docs",
                        lambda tks: {tk: (100 if tk == "AAAA3" else 0) for tk in tks})

    def _sem_llm(*_a, **_k):
        raise AssertionError("a API não chama LLM")

    monkeypatch.setattr("core.llm_b3.llm_disponivel", _sem_llm)
    yield
    bav._limpar_cache_avaliacao()


def test_carteira_ok_monta_todos_os_blocos():
    r = bav.montar_avaliacao()
    assert r["estado"] == "ok" and r["mensagem"] is None
    assert r["titulo"] == apb3.TITULO and r["intro"] == apb3.TEXTO_INTRO
    assert r["carteira"]["nome"] == "Carteira Sintética"
    assert r["carteira"]["cards"] == apb3.cards_carteira(_modelo())
    assert [(i["ticker"], i["peso"], i["nome"], i["segmento"])
            for i in r["carteira"]["itens"]] == [
        ("BBBB4", "60.0%", "Beta Bancos SA", "Bancos"),
        ("AAAA3", "40.0%", "Alfa Energia SA", "Elétricas")]
    assert r["carteira"]["itens"][0]["logo"].endswith("/BBBB4.png")
    assert r["portao"]["titulo"] == portao.TITULO_SALVO
    assert r["portao"]["nota"] == portao.SALVO_SEM_CONTEUDO
    assert r["detalhes"] == [apb3.texto_cobertura_rag({"AAAA3": 100, "BBBB4": 0}, 2)]
    assert r["avisos"] == []
    assert r["macro"] == apb3.cenario_macro(_MACRO)
    json.dumps(r)


def test_rota_responde():
    resp = cliente.get("/api/empresas-b3/avaliacao")
    assert resp.status_code == 200
    assert resp.json()["estado"] == "ok"


def test_sem_carteira_defasada_e_falha(monkeypatch):
    monkeypatch.setattr(bpm, "load_active_b3_portfolio_model", lambda: {})
    r = bav.montar_avaliacao()
    assert r["estado"] == "sem_carteira" and r["mensagem"] == apb3.TEXTO_SEM_CARTEIRA
    assert r["carteira"] is None and r["macro"] is None

    bav._limpar_cache_avaliacao()
    monkeypatch.setattr(bpm, "load_active_b3_portfolio_model",
                        lambda: _modelo(is_stale=True, stale_reasons=["versão X"]))
    r = bav.montar_avaliacao()
    assert r["estado"] == "defasada" and "versão X" in r["mensagem"]

    bav._limpar_cache_avaliacao()

    def _quebra():
        raise RuntimeError("postgres://segredo@host")

    monkeypatch.setattr(bpm, "load_active_b3_portfolio_model", _quebra)
    r = bav.montar_avaliacao()
    assert r["estado"] == "falha" and r["mensagem"] == apb3.TEXTO_FALHA_CARTEIRA
    assert "segredo" not in json.dumps(r)


def test_macro_ausente_vira_aviso(monkeypatch):
    monkeypatch.setattr(db, "load_macro_history", lambda: {})
    r = bav.montar_avaliacao()
    assert r["macro"] is None
    assert r["avisos"] == [apb3.TEXTO_MACRO_INDISPONIVEL]

    bav._limpar_cache_avaliacao()

    def _quebra():
        raise RuntimeError("postgres://segredo@host")

    monkeypatch.setattr(db, "load_macro_history", _quebra)
    r = bav.montar_avaliacao()
    assert r["avisos"] == [apb3.TEXTO_MACRO_INDISPONIVEL]
    assert "segredo" not in json.dumps(r)


def test_cobertura_que_falha_vira_sem_documentos(monkeypatch):
    def _quebra(_tks):
        raise RuntimeError("postgres://segredo@host")

    monkeypatch.setattr(rag, "get_cobertura_docs", _quebra)
    r = bav.montar_avaliacao()
    assert r["detalhes"] == [apb3.texto_cobertura_rag({}, 2)]
    assert "segredo" not in json.dumps(r)


def test_portao_sem_log_e_com_veto(monkeypatch):
    monkeypatch.setattr(bpm, "load_active_b3_portfolio_model",
                        lambda: _modelo(params_json={}))
    assert bav.montar_avaliacao()["portao"]["nota"] == portao.SALVO_SEM_LOG

    bav._limpar_cache_avaliacao()
    veto = {"tk": "CCCC11", "segmento": "Bancos", "limite": "trocar", "motivo": "sintético"}
    monkeypatch.setattr(bpm, "load_active_b3_portfolio_model",
                        lambda: _modelo(params_json={"inteligencia_vetados": [veto]}))
    p = bav.montar_avaliacao()["portao"]
    assert p["aberto"] is True and p["nota"] is None
    assert p["linhas"][0]["tipo"] == "vetado"
    assert p["legenda"] == portao.legenda(portao.COMO_SUBSTITUI["b3"])


def test_modelo_do_cache_nao_e_mutado(monkeypatch):
    m = _modelo()
    monkeypatch.setattr(bpm, "load_active_b3_portfolio_model", lambda: m)
    bav.montar_avaliacao()
    assert m == _modelo()


def test_rota_so_aceita_get():
    assert cliente.post("/api/empresas-b3/avaliacao").status_code == 405


@pytest.mark.parametrize("alvo", ["modelo", "macro", "cobertura"])
def test_falha_nao_grava_senha_no_log(monkeypatch, caplog, alvo):
    """Achado do Codex no #891: o ``exc_info`` levava a URL com senha ao terminal da API."""
    url = "postgresql://usuario:s3nh4@db.exemplo.test/x"

    def _quebra(*_a):
        raise RuntimeError(f"falhou {url}")

    modulo, nome = {"modelo": (bpm, "load_active_b3_portfolio_model"),
                    "macro": (db, "load_macro_history"),
                    "cobertura": (rag, "get_cobertura_docs")}[alvo]
    monkeypatch.setattr(modulo, nome, _quebra)
    with caplog.at_level(logging.WARNING, logger="api"):
        bav.montar_avaliacao()
    registros = [r for r in caplog.records if r.name == "api"]
    assert registros, "a falha tem de ser registrada"
    assert "s3nh4" not in caplog.text
    assert all(r.exc_info is None for r in registros)
