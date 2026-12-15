"""🚀 Executar Análise LLM da carteira B3 na API web.

Confere a rota (token, corpo fechado, uma análise por vez, os estados que a
barram), os textos de tela montados a partir do retorno de
``core.analise_portfolio_b3_llm.executar`` e esse ``executar`` com a LLM
simulada. Nenhum teste chama LLM paga: tudo que fala com provedor é trocado.
Dado sintético (AAAA3, BBBB4).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.empresas_b3_analise_llm as bal
import core.analise_portfolio_b3_llm as analise
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")
ROTA = "/api/chat/portfolio-b3/analise"
TOKEN_OK = {CABECALHO: TOKEN}


def _itens() -> list[dict]:
    return [
        {"ticker": "AAAA3", "nome": "Alfa Energia Sintética SA", "peso_pct": 40.0,
         "n_docs": 12, "rag_stats": {"mode": "semantic", "total_hits": 7, "months_back": 48},
         "dossie": {"red_flags": []},
         "analise": {"perspectiva": "forte", "score_qualitativo": 72, "confianca": 80,
                     "resumo": "Síntese sintética A.",
                     "classificacao_selecao": "aprovar_com_ressalvas",
                     "motivo_selecao": "dívida sintética",
                     "conclusao": {"faixa_valor": "barata", "resumo_executivo": "Tese A."},
                     "relatorio": {"empresa_hoje": "Empresa sintética hoje."}}},
        {"ticker": "BBBB4", "nome": "Beta Bancos Sintéticos SA", "peso_pct": 60.0,
         "n_docs": 0, "rag_stats": {}, "dossie": {},
         "analise": {"perspectiva": "fraca", "classificacao_selecao": "vetar",
                     "motivo_selecao": "governança sintética",
                     "aviso_ancoragem": "Ancoragem sintética."}},
    ]


# ── Textos de tela ────────────────────────────────────────────────────────────

def test_alocacao_ordena_por_peso_novo_e_mostra_a_variacao():
    out = bal.montar_alocacao(_itens(), {"AAAA3": 0.55, "BBBB4": 0.45})
    assert out["nota"] == bal.NOTA_ALOCACAO
    a, b = out["cards"]
    assert (a["ticker"], a["peso"], a["delta"], a["delta_tom"], a["forca"]) == (
        "AAAA3", "55.0%", "▲ 15.0pp", "pos", "FORTE")
    assert (b["ticker"], b["delta"], b["delta_tom"], b["forca"]) == (
        "BBBB4", "▼ 15.0pp", "neg", "FRACA")
    assert a["nome"] == "Alfa Energia Sintética SA"[:24]
    assert a["logo"].endswith("/AAAA3.png")
    assert bal.montar_alocacao([], {"AAAA3": 1.0}) is None
    assert bal.montar_alocacao(_itens(), {}) is None


def test_peso_igual_vira_sem_mudanca():
    out = bal.montar_alocacao(_itens()[:1], {"AAAA3": 0.40})
    assert out["cards"][0]["delta"] == "= sem mudança"
    assert out["cards"][0]["delta_tom"] == "neu"


def test_empresa_leva_cabecalho_parecer_e_detalhes():
    detalhes: list[str] = []
    pesos = {"AAAA3": 0.55, "BBBB4": 0.45}
    a = bal.montar_empresa(_itens()[0], pesos, detalhes)
    assert a["cabecalho"] == "🟢 AAAA3  —  BARATA  •  55.0%  [FORTE]"
    assert a["veto"] is None
    assert a["ressalva"] == "⚠️ Ressalva do parecer: dívida sintética"
    assert a["sintese"] == "Síntese sintética A."
    assert a["secoes"] == [{"titulo": "O que a empresa é hoje", "texto": "Empresa sintética hoje."}]
    assert a["conclusao"]["tese"] == "Tese A."
    assert [m["rotulo"] for m in a["metricas"]] == [
        "Score qualitativo", "Confiança", "Valuation", "Docs CVM"]
    assert "AAAA3: RAG semântico: 7 chunks recuperados (últimos 48 meses)" in detalhes

    b = bal.montar_empresa(_itens()[1], pesos, detalhes)
    assert b["cabecalho"].startswith("🔴 BBBB4  —  INDETERMINADA")
    assert b["veto"] == "🚫 Parecer recomenda VETO: governança sintética"
    assert b["ressalva"] is None
    assert "BBBB4: Ancoragem sintética." in detalhes


def test_nao_avaliado_vai_para_o_detalhe_tecnico():
    it = _itens()[1]
    it["analise"] = {"classificacao_selecao": "nao_avaliado"}
    detalhes: list[str] = []
    out = bal.montar_empresa(it, {}, detalhes)
    assert out["veto"] is None and out["ressalva"] is None
    assert "BBBB4: Não avaliado pelo portão: parecer indisponível" in detalhes
    # Sem peso novo, o cabeçalho mostra o peso atual.
    assert "60.0%" in out["cabecalho"]


def test_resultado_com_erros_nomeia_a_falha():
    avisos: list[str] = []
    detalhes: list[str] = []
    res = {"items_analisados": _itens(), "pesos_novos": {"AAAA3": 0.3, "BBBB4": 0.7},
           "port_analise": {"qualidade_carteira": "alta", "perspectiva_12m": "cautelosa",
                            "score_medio": 65, "resumo_executivo": "Resumo sintético.",
                            "pontos_fortes": ["Forte"], "conclusao_estrategica": "Fim."},
           "erros": ["AAAA3: relatório não gerado — cota."]}
    out = bal.montar_resultado(res, avisos, detalhes)
    assert out["falha"].startswith("1 parte(s) da análise não foram geradas")
    assert avisos == ["AAAA3: relatório não gerado — cota."]
    assert bal.CAUSAS_FALHA in detalhes
    assert [e["ticker"] for e in out["empresas"]] == ["BBBB4", "AAAA3"]
    assert out["conclusao"] == "Fim."
    kpis = {k["rotulo"]: (k["valor"], k["mod"]) for k in out["consolidado"]["kpis"]}
    assert kpis["Qualidade"] == ("ALTA", "pos")
    assert kpis["Perspectiva 12m"] == ("CAUTELOSA", "neg")
    assert kpis["Score LLM"] == ("65", "pos")
    assert out["consolidado"]["resumo"] == [{"titulo": "Resumo Executivo",
                                             "texto": "Resumo sintético."}]


def test_resultado_sem_erro_e_sem_consolidado():
    out = bal.montar_resultado({"items_analisados": [], "pesos_novos": {}}, [], [])
    assert out == {"falha": None, "consolidado": None, "alocacao": None,
                   "empresas": [], "conclusao": None}


# ── Rota ──────────────────────────────────────────────────────────────────────

@pytest.fixture
def rota(monkeypatch):
    """Rota pronta para rodar, com a análise inteira trocada por um retorno fixo."""
    _sem_escrita_de_lacuna(monkeypatch)
    chamadas: list[dict] = []
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(bal, "_modelo", lambda: {"items": [{"ticker": "AAAA3"}]})

    def _rodar(model):
        chamadas.append(model)
        return {"avisos": [], "detalhes": [], "falha": None, "consolidado": None,
                "alocacao": None, "empresas": [], "conclusao": "Fim sintético."}
    monkeypatch.setattr(bal, "_rodar", _rodar)
    return chamadas


def test_sem_token_leva_403_e_nao_roda(rota):
    for cab in ({}, {CABECALHO: "errado"}):
        assert cliente.post(ROTA, json={}, headers=cab).status_code == 403
    assert rota == []


def test_corpo_com_campo_extra_leva_422(rota):
    r = cliente.post(ROTA, json={"tickers": ["AAAA3"]}, headers=TOKEN_OK)
    assert r.status_code == 422
    assert rota == []


def test_com_token_roda_uma_vez(rota):
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert r.status_code == 200
    assert r.json()["conclusao"] == "Fim sintético."
    assert len(rota) == 1
    assert not bal._rodando.locked()


def test_ocupada_leva_503(rota):
    assert bal._rodando.acquire(blocking=False)
    try:
        r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    finally:
        bal._rodando.release()
    assert r.status_code == 503
    assert r.json() == {"detail": bal.OCUPADA}
    assert rota == []


def test_sem_provedor_leva_503(rota, monkeypatch):
    from core import chat_carteira_fluxo as fluxo
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert (r.status_code, r.json()["detail"]) == (503, fluxo.SEM_PROVEDOR)
    assert rota == []
    assert not bal._rodando.locked()


def test_sem_carteira_leva_503(rota, monkeypatch):
    import core.avaliacao_portfolio_b3 as apb3
    monkeypatch.setattr(bal, "_modelo", lambda: {"items": []})
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert (r.status_code, r.json()["detail"]) == (503, apb3.TEXTO_SEM_CARTEIRA)
    assert rota == []


def test_carteira_defasada_leva_503(rota, monkeypatch):
    import core.portfolio_staleness as stale
    monkeypatch.setattr(bal, "_modelo", lambda: {"items": [{"ticker": "AAAA3"}],
                                                 "is_stale": True})
    monkeypatch.setattr(stale, "texto_defasagem", lambda _m: "Carteira defasada sintética.")
    r = cliente.post(ROTA, json={}, headers=TOKEN_OK)
    assert (r.status_code, r.json()["detail"]) == (503, "Carteira defasada sintética.")
    assert rota == []


def test_erro_inesperado_libera_a_trava(rota, monkeypatch):
    def _quebra(_m):
        raise RuntimeError("segredo-que-nao-pode-vazar")
    monkeypatch.setattr(bal, "_rodar", _quebra)
    r = TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False).post(
        ROTA, json={}, headers=TOKEN_OK)
    assert r.status_code == 500
    assert "segredo" not in r.text
    assert not bal._rodando.locked()


# ── _rodar: insumos, web e LLM simulados ─────────────────────────────────────

def test_rodar_le_insumos_e_web_que_falha_vira_aviso(monkeypatch):
    import api.empresas_b3_avaliacao as bav
    import api.empresas_b3_payload as pay
    import core.avaliacao_portfolio_b3 as apb3
    import core.b3_data as db
    import core.llm_context_b3 as ctx

    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(pay, "conferir_volta_do_armazem", lambda: None)
    monkeypatch.setattr(pay, "aviso_reserva", lambda: None)
    monkeypatch.setattr(bav, "_macro_hist", lambda: {2025: {"selic": 0.1}})
    monkeypatch.setattr(bav, "_cobertura", lambda tks: {"AAAA3": 3})
    monkeypatch.setattr(apb3, "texto_cobertura_rag", lambda cob, n: f"cobertura {len(cob)}/{n}")
    monkeypatch.setattr(db, "load_multiplos_historico_batch", lambda tks: {"AAAA3": "mult"})

    def _dre(_tks):
        raise ConnectionError("dre fora")
    monkeypatch.setattr(db, "load_demonstracoes_batch", _dre)

    def _web(_tks):
        raise TimeoutError("web fora")
    monkeypatch.setattr(ctx, "get_web_evidence_context", _web)
    monkeypatch.setattr(bal, "_provedores", lambda: "Claude → Gemini")

    recebido: dict = {}

    def _executar(items, macro, mult, dre, **kw):
        recebido.update(items=items, macro=macro, mult=mult, dre=dre, **kw)
        return {"items_analisados": [], "port_analise": {}, "pesos_novos": {}, "erros": []}
    monkeypatch.setattr(analise, "executar", _executar)

    out = bal._rodar({"items": [{"ticker": "BBBB4"}, {"ticker": "AAAA3"}]})
    assert recebido["macro"] == {2025: {"selic": 0.1}}
    assert recebido["mult"] == {"AAAA3": "mult"}
    assert recebido["dre"] == {}
    assert recebido["cobertura_docs"] == {"AAAA3": 3}
    assert (recebido["web_context"], recebido["web_sinal"]) == ("", {})
    assert bal.AVISO_WEB in out["avisos"]
    assert any("Demonstrações financeiras" in a for a in out["avisos"])
    assert "cobertura 1/2" in out["detalhes"]
    assert "Provedores LLM ativos (com fallback automático): Claude → Gemini" in out["detalhes"]
    assert out["empresas"] == [] and out["falha"] is None


# ── core: executar com a LLM simulada ────────────────────────────────────────

@pytest.fixture
def llm_falsa(monkeypatch):
    """Troca tudo que chega a provedor, armazém, túnel ou RAG por respostas fixas."""
    import core.contexto_mercado as cm
    import core.llm_context_b3 as ctx
    import core.portfolio_report_common as prc

    monkeypatch.setattr(analise.veredito, "avaliar_acao_b3", lambda *a, **k: None)
    monkeypatch.setattr(analise.veredito, "regra_relatorio", lambda *a, **k: "")
    monkeypatch.setattr(analise.veredito, "coerente", lambda an, _av: an)
    monkeypatch.setattr(cm, "conjuntura_da_empresa", lambda *a, **k: "")
    monkeypatch.setattr(cm, "conjuntura_da_carteira", lambda *a, **k: "")
    monkeypatch.setattr(ctx, "get_warehouse_detail_context", lambda tks: f"det {tks[0]}")
    monkeypatch.setattr(prc, "detalhe_do_consolidado", lambda det, its: "det consolidado")
    monkeypatch.setattr(analise, "redistribuir_pesos",
                        lambda its, sinal_web=None: {it["ticker"]: 0.5 for it in its})
    chamadas: list[str] = []

    def _empresa(tk, **kw):
        chamadas.append(tk)
        if tk == "BBBB4":
            raise RuntimeError("HTTP 429 org-segredo")
        return {"confianca": 70, "perspectiva": "forte"}, {"red_flags": []}
    monkeypatch.setattr(analise, "generate_company_portfolio_report", _empresa)
    monkeypatch.setattr(analise, "analyze_portfolio_report",
                        lambda *a, **k: {"confianca_media": 60, "conclusao_estrategica": "ok"})

    def _rag(tk, **kw):
        raise OSError("rag fora")
    monkeypatch.setattr(analise, "retrieve_chunks", _rag)
    return chamadas


def test_executar_segue_com_fallback_e_nomeia_erros(llm_falsa):
    itens = [{"ticker": "AAAA3", "weight": 0.4, "score": 70, "alpha_selic": 1.0},
             {"ticker": "BBBB4", "weight": 0.6, "score": 50, "alpha_selic": -1.0}]
    progresso: list[str] = []
    falhas: list[str] = []
    out = analise.executar(itens, {}, {}, {}, cobertura_docs={"AAAA3": 5},
                           progresso=lambda _f, t: progresso.append(t),
                           ao_falhar=lambda msg, _e: falhas.append(msg))
    assert llm_falsa == ["AAAA3", "BBBB4"]
    a, b = out["items_analisados"]
    assert a["rag_stats"] == {"mode": "error", "error": "OSError"}
    assert a["analise"]["perspectiva"] == "forte"
    assert b["analise"] and b["n_docs"] == 0
    assert out["pesos_novos"] == {"AAAA3": 0.5, "BBBB4": 0.5}
    assert out["port_analise"]["conclusao_estrategica"] == "ok"
    assert falhas == ["BBBB4: relatório não gerado."]
    assert len(out["erros"]) == 1 and out["erros"][0].startswith("BBBB4: relatório não gerado — ")
    assert "segredo" not in out["erros"][0]
    assert progresso[0] == analise.TEXTO_INICIO and analise.TEXTO_CONSOLIDADO in progresso


def test_log_da_falha_mascara_url_com_senha(llm_falsa, monkeypatch, caplog):
    """A exceção de uma empresa pode trazer a URL do banco: o log sai mascarado.

    Vale para o ``ao_falhar`` padrão (o da API) e para o aviso do RAG, que usam
    o mesmo logger deste módulo -- o filtro do logger ``api`` não o alcança.
    """
    import logging

    senha = "s3nh4" + "Sint"
    url = "postgresql" + "://usuario:" + senha + "@host.exemplo.test:5432/db"

    def _empresa(tk, **kw):
        raise RuntimeError(f"conexão recusada em {url}")

    def _rag(tk, **kw):
        raise OSError(f"rag fora em {url}")
    monkeypatch.setattr(analise, "generate_company_portfolio_report", _empresa)
    monkeypatch.setattr(analise, "retrieve_chunks", _rag)
    itens = [{"ticker": "AAAA3", "weight": 1.0, "score": 70, "alpha_selic": 1.0}]
    with caplog.at_level(logging.WARNING, logger=analise.__name__):
        analise.executar(itens, {}, {}, {}, cobertura_docs={"AAAA3": 5})
    texto = "\n".join(r.getMessage() + (caplog.text or "") for r in caplog.records)
    assert caplog.records, "a falha precisa ser registrada"
    assert senha not in texto
    assert all(r.exc_info is None for r in caplog.records)
