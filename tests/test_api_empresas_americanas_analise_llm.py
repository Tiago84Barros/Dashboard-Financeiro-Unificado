"""🚀 Executar Análise LLM da carteira americana na API web.

Confere a rota (token, corpo fechado, cenário validado, uma análise por vez,
os estados que a barram), os textos de tela montados a partir do retorno de
``core.analise_portfolio_us_llm.executar`` e a leitura dos insumos com a
análise trocada. Nenhum teste chama LLM paga: tudo que fala com provedor é
trocado. Dado sintético (USAA, USBB).
"""
from __future__ import annotations

import logging

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.empresas_americanas_analise_llm as ual
import core.analise_portfolio_us_llm as analise
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/chat/portfolio-eua/analise"
TOKEN_OK = {CABECALHO: TOKEN}


def _itens() -> list[dict]:
    return [
        {"ticker": "USAA", "nome": "Alfa Sintética Inc", "peso_pct": 40.0,
         "score_status": "decision_grade", "impairment_flags": [],
         "avancado": {"f_score": 8},
         "dossie": {"metrics": {"pe": 15.0, "ev_ebit": 11.5, "fcf_yield": 0.05,
                                "roic": 0.18, "roe": 0.22, "net_debt_ebitda": 1.2},
                    "classification": "alavancagem baixa", "red_flags": []},
         "analise": {"perspectiva": "forte", "score_qualitativo": 72, "confianca": 80,
                     "resumo": "Síntese sintética A.",
                     "conclusao": {"faixa_valor": "barata", "resumo_executivo": "Tese A."},
                     "relatorio": {"empresa_hoje": "Empresa sintética hoje."}}},
        {"ticker": "USBB", "nome": "Beta Sintética Corp", "peso_pct": 60.0,
         "score_status": "research_grade",
         "impairment_flags": ["patrimonio_liquido_negativo"],
         "avancado": {"f_score": 2}, "dossie": {},
         "analise": {"perspectiva": "fraca", "aviso_ancoragem": "Ancoragem sintética."}},
    ]


# ── Textos de tela ────────────────────────────────────────────────────────────

def test_alocacao_ordena_por_peso_novo_e_usa_o_logo_americano():
    out = ual.montar_alocacao(_itens(), {"USAA": 0.55, "USBB": 0.45})
    assert out["nota"] == ual.NOTA_ALOCACAO
    a, b = out["cards"]
    assert (a["ticker"], a["peso"], a["delta"], a["delta_tom"], a["forca"]) == (
        "USAA", "55.0%", "▲ 15.0pp", "pos", "FORTE")
    assert (b["ticker"], b["delta"], b["forca"]) == ("USBB", "▼ 15.0pp", "FRACA")
    assert a["logo"] and "USAA" in a["logo"]
    assert ual.montar_alocacao([], {"USAA": 1.0}) is None
    assert ual.montar_alocacao(_itens(), {}) is None


def test_empresa_com_dados_completos_nao_leva_aviso():
    avisos: list[str] = []
    detalhes: list[str] = []
    a = ual.montar_empresa(_itens()[0], {"USAA": 0.55}, avisos, detalhes)
    assert a["cabecalho"] == "🟢 USAA  —  BARATA  •  55.0%  [FORTE]"
    assert a["veto"] is None and a["ressalva"] is None and a["balanco_quebrado"] is None
    assert a["sintese"] == "Síntese sintética A."
    assert a["secoes"] == [{"titulo": "O que a empresa é hoje", "texto": "Empresa sintética hoje."}]
    assert a["conclusao"]["tese"] == "Tese A."
    kpis = {k["rotulo"]: k["valor"] for k in a["kpis_dossie"]}
    assert kpis == {"P/L · EV/EBIT": "15.00x · 11.50x", "Retorno do FCL": "5.0%",
                    "ROIC · ROE": "18.0% · 22.0%", "Dív. líq/EBITDA": "1.20x"}
    metricas = {m["rotulo"]: (m["valor"], m["mod"]) for m in a["metricas"]}
    assert metricas["Piotroski F"] == ("8/9", "pos")
    assert avisos == [] and detalhes == []


def test_balanco_quebrado_e_grau_de_cobertura():
    avisos: list[str] = []
    detalhes: list[str] = []
    b = ual.montar_empresa(_itens()[1], {}, avisos, detalhes)
    # Sem peso novo, o cabeçalho mostra o peso atual; a marca vai no título.
    assert b["cabecalho"] == ("🔴 USBB  —  INDETERMINADA  •  60.0%  [FRACA]"
                              " · 🩹 balanço quebrado")
    assert "patrimônio líquido negativo" in b["balanco_quebrado"]
    assert b["kpis_dossie"] == []
    assert {m["rotulo"]: m["mod"] for m in b["metricas"]}["Piotroski F"] == "neg"
    assert len(avisos) == 1 and avisos[0].startswith("USBB: Cobertura de dados: ")
    assert detalhes == ["USBB: Ancoragem sintética."]


def test_piotroski_sem_nota_fica_neutro():
    card = ual._piotroski({})
    assert (card["valor"], card["mod"]) == ("—", "neu")
    assert ual._piotroski({"f_score": 5})["mod"] == "neu"
    assert ual._piotroski({"f_score": "x"})["valor"] == "—"


def test_flag_de_cobertura_vai_para_avisos(monkeypatch):
    import core.severidade_flags as sf

    def _grupos(_flags):
        return {sf.SEVERIDADE_RISCO: ["Risco sintético"],
                sf.SEVERIDADE_CONTEXTO: [],
                sf.SEVERIDADE_COBERTURA: ["Cobertura sintética"]}
    monkeypatch.setattr(sf, "agrupa_flags_por_severidade", _grupos)
    avisos: list[str] = []
    a = ual.montar_empresa(_itens()[0], {}, avisos, [])
    assert [f["icone"] for f in a["flags"]] == ["🚩"]
    assert a["flags"][0]["itens"] == ["Risco sintético"]
    assert avisos == ["USAA: Cobertura sintética"]


def test_resultado_com_erros_nomeia_a_falha():
    avisos: list[str] = []
    detalhes: list[str] = []
    res = {"items_analisados": _itens(), "pesos_novos": {"USAA": 0.3, "USBB": 0.7},
           "port_analise": {"qualidade_carteira": "alta", "resumo_executivo": "Resumo.",
                            "conclusao_estrategica": "Fim."},
           "erros": ["USAA: relatório não gerado — cota."]}
    out = ual.montar_resultado(res, avisos, detalhes)
    assert out["falha"] == ual.FALHA_PARCIAL
    assert avisos[0] == "USAA: relatório não gerado — cota."
    assert [e["ticker"] for e in out["empresas"]] == ["USBB", "USAA"]
    assert out["conclusao"] == "Fim."
    assert out["consolidado"]["resumo"] == [{"titulo": "Resumo Executivo", "texto": "Resumo."}]


def test_resultado_vazio():
    out = ual.montar_resultado({"items_analisados": [], "pesos_novos": {}}, [], [])
    assert out == {"falha": None, "consolidado": None, "alocacao": None,
                   "empresas": [], "conclusao": None}


# ── Rota ──────────────────────────────────────────────────────────────────────

@pytest.fixture
def rota(monkeypatch):
    """Rota pronta para rodar, com a análise inteira trocada por um retorno fixo."""
    _sem_escrita_de_lacuna(monkeypatch)
    chamadas: list[tuple] = []
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(ual, "_modelo", lambda: {"items": [{"ticker": "USAA"}]})

    def _rodar(escolhido, model):
        chamadas.append((escolhido, model))
        return {"avisos": [], "detalhes": [], "falha": None, "consolidado": None,
                "alocacao": None, "empresas": [], "conclusao": "Fim sintético."}
    monkeypatch.setattr(ual, "_rodar", _rodar)
    return chamadas


def test_sem_token_leva_403_e_nao_roda(rota):
    for cab in ({}, {CABECALHO: "errado"}):
        assert cliente.post(ROTA, json={}, headers=cab).status_code == 403
    assert rota == []


def test_corpo_com_campo_extra_leva_422(rota):
    r = cliente.post(ROTA, json={"tickers": ["USAA"]}, headers=TOKEN_OK)
    assert r.status_code == 422
    assert rota == []


def test_cenario_fora_da_faixa_leva_422(rota):
    r = cliente.post(ROTA, json={"cenario": {"chave_inexistente": 1.0}}, headers=TOKEN_OK)
    assert r.status_code == 422
    assert rota == []
    assert not ual._rodando.locked()


def test_com_token_roda_uma_vez(rota):
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert r.status_code == 200
    assert r.json()["conclusao"] == "Fim sintético."
    assert len(rota) == 1
    assert not ual._rodando.locked()


def test_ocupada_leva_503(rota):
    assert ual._rodando.acquire(blocking=False)
    try:
        r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    finally:
        ual._rodando.release()
    assert (r.status_code, r.json()) == (503, {"detail": ual.OCUPADA})
    assert rota == []


def test_sem_provedor_leva_503(rota, monkeypatch):
    from core import chat_carteira_fluxo as fluxo
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert (r.status_code, r.json()["detail"]) == (503, fluxo.SEM_PROVEDOR)
    assert rota == []
    assert not ual._rodando.locked()


def test_sem_carteira_leva_503(rota, monkeypatch):
    import core.avaliacao_portfolio_eua as apf
    monkeypatch.setattr(ual, "_modelo", lambda: {"items": []})
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert (r.status_code, r.json()["detail"]) == (503, apf.TEXTO_SEM_CARTEIRA)
    assert rota == []


def test_carteira_defasada_leva_503(rota, monkeypatch):
    import core.portfolio_staleness as stale
    monkeypatch.setattr(ual, "_modelo", lambda: {"items": [{"ticker": "USAA"}],
                                                 "is_stale": True})
    monkeypatch.setattr(stale, "texto_defasagem", lambda _m: "Carteira defasada sintética.")
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert (r.status_code, r.json()["detail"]) == (503, "Carteira defasada sintética.")
    assert rota == []


def test_erro_inesperado_libera_a_trava(rota, monkeypatch):
    def _quebra(_e, _m):
        raise RuntimeError("segredo-que-nao-pode-vazar")
    monkeypatch.setattr(ual, "_rodar", _quebra)
    r = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False).post(
        ROTA, json={}, headers=TOKEN_OK)
    assert r.status_code == 500
    assert "segredo" not in r.text
    assert not ual._rodando.locked()


# ── _rodar: insumos lidos e análise simulada ─────────────────────────────────

def test_rodar_le_insumos_e_fonte_que_falha_vira_aviso(monkeypatch):
    import api.empresas_americanas_avaliacao as uav
    import api.empresas_americanas_criacao as ucr
    import core.avaliacao_portfolio_eua as apf
    import core.us_data as us

    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(us, "data_status", lambda: {"ok": True})
    monkeypatch.setattr(uav, "_cambio", lambda: (5.0, "2026-12-01"))

    def _macro():
        raise ConnectionError("macro fora")
    monkeypatch.setattr(uav, "_macro_observado", _macro)
    monkeypatch.setattr(ucr, "_universo", lambda: pd.DataFrame({"ticker": ["USAA"]}))
    monkeypatch.setattr(apf, "avaliar_macro", lambda obs, esc: {"obs": obs, "esc": esc})
    monkeypatch.setattr(apf, "avaliacao_quantitativa", lambda its, sc, mac: {"n": len(its)})
    monkeypatch.setattr(ual, "_provedores", lambda: "Claude → Gemini")

    recebido: dict = {}

    def _executar(items, macro, scored, **kw):
        recebido.update(items=items, macro=macro, scored=scored, **kw)
        return {"items_analisados": [], "port_analise": {}, "pesos_novos": {}, "erros": []}
    monkeypatch.setattr(analise, "executar", _executar)

    out = ual._rodar({"juros": 1.0}, {"items": [{"ticker": "USAA"}]})
    assert recebido["macro"] == {"obs": {}, "esc": {"juros": 1.0}}
    assert list(recebido["scored"]["ticker"]) == ["USAA"]
    assert recebido["avaliacao_quant"] == {"n": 1}
    assert recebido["status"] == {"ok": True}
    assert (recebido["usd_brl"], recebido["usd_brl_data"]) == (5.0, "2026-12-01")
    assert recebido["ao_falhar"] is ual._so_log
    assert any("Cenário macro observado" in a for a in out["avisos"])
    assert "Provedores LLM ativos (com fallback automático): Claude → Gemini" in out["detalhes"]
    assert ual.TEXTO_FONTES in out["detalhes"]
    assert out["empresas"] == [] and out["falha"] is None


def test_log_da_falha_nao_leva_a_excecao(caplog):
    with caplog.at_level(logging.WARNING, logger="api"):
        ual._so_log("USAA: relatório não gerado.", RuntimeError("org-segredo"))
    texto = "\n".join(r.getMessage() for r in caplog.records)
    assert "USAA: relatório não gerado. (RuntimeError)" in texto
    assert "org-segredo" not in texto
