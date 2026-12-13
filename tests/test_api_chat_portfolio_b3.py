"""Chat do Portfólio B3 na API web (etapa 8). Dado sintético; LLM e banco simulados.

Confere as travas da escrita (token, corpo), a carteira salva lida pelo
servidor, o histórico gravado só no sucesso e que a regra é a mesma do
Streamlit (``core.chat_portfolio_b3_fluxo``).
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.chat_portfolio_b3 as cpb
import core.chat_portfolio_b3_fluxo as fluxo_b3
from api import seguranca_escrita
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import chat_carteira_fluxo as fluxo
from core import chat_repository, llm_b3

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
MODELO = {"items": [{"ticker": "BBBB4", "weight": 0.4}, {"ticker": "AAAA3", "weight": 0.6}]}
CHAVE = fluxo_b3.chave_conversa(MODELO)


@pytest.fixture(autouse=True)
def _sem_pendentes(monkeypatch):
    monkeypatch.setattr(cp, "_pendentes", {})


@pytest.fixture
def banco(monkeypatch):
    salvo: dict = {"conversas": {}, "uids": []}

    def load(conversa, *, uid=None):
        salvo["uids"].append(uid)
        return list(salvo["conversas"].get(conversa, []))

    def save(conversa, mensagens, *, uid=None):
        salvo["uids"].append(uid)
        salvo["conversas"][conversa] = list(mensagens)

    def clear(conversa, *, uid=None):
        salvo["uids"].append(uid)
        salvo["conversas"].pop(conversa, None)

    monkeypatch.setattr(chat_repository, "load", load)
    monkeypatch.setattr(chat_repository, "save", save)
    monkeypatch.setattr(chat_repository, "clear", clear)
    return salvo


@pytest.fixture
def chat(monkeypatch, banco):
    """Carteira, insumos, provedor e fluxo simulados; devolve o que o fluxo recebeu."""
    visto: dict = {}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cpb, "_modelo", lambda: MODELO)
    monkeypatch.setattr(cpb, "_insumos", lambda model: ({"selic": 1}, {"AAAA3": 2}))
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)

    def contexto(model, pergunta, history, macro_hist, cobertura_docs, **kw):
        visto.update(model=model, pergunta=pergunta, anterior=list(history),
                     macro=macro_hist, cobertura=cobertura_docs, kw=kw)
        return "CONTEXTO", {"AAAA3": {}}, {"mentioned_tickers": []}

    def responder(context, history, pergunta, avaliacoes):
        visto.update(contexto=context, avaliacoes=avaliacoes,
                     interativo=llm_b3._sessao_interativa())
        return f"resposta a {pergunta}", [{"type": "bar"}], "aviso sintético"

    monkeypatch.setattr(fluxo_b3, "contexto", contexto)
    monkeypatch.setattr(fluxo_b3, "responder", responder)
    return visto


def _perguntar(texto="Qual o DY médio?", **extra):
    return cliente.post("/api/chat/portfolio-b3/mensagem",
                        json={"pergunta": texto, **extra}, headers=COM_TOKEN)


def test_post_sem_token_leva_403(chat, banco):
    for cabecalhos in ({}, {CABECALHO: "errado"}):
        for rota in ("/api/chat/portfolio-b3/mensagem", "/api/chat/portfolio-b3/limpar"):
            r = cliente.post(rota, json={"pergunta": "oi"}, headers=cabecalhos)
            assert r.status_code == 403
            assert r.json() == {"detail": seguranca_escrita.RECUSADO}
    assert banco["conversas"] == {}
    assert "pergunta" not in chat


@pytest.mark.parametrize("corpo", [
    {"pergunta": ""},
    {"pergunta": "x" * 4001},
    {"pergunta": "oi", "user_id": "outro"},
    {"pergunta": "oi", "valores_reais": True},
    {},
])
def test_corpo_invalido_leva_422_sem_chamar_a_llm(chat, banco, corpo):
    r = cliente.post("/api/chat/portfolio-b3/mensagem", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat
    assert banco["conversas"] == {}


def test_get_devolve_textos_do_fluxo_e_quantas_mensagens_lembra(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    out = cliente.get("/api/chat/portfolio-b3").json()
    assert out["titulo"] == fluxo_b3.TITULO == "💬 Tire Dúvidas sobre o Portfólio"
    assert out["intro"] == fluxo_b3.INTRO
    assert out["placeholder"] == fluxo_b3.PLACEHOLDER
    assert out["espera"] == fluxo_b3.ESPERA
    assert out["tem_posicoes"] is True and out["disponivel"] is True
    assert out["lembradas"] == 2
    assert out["aviso_memoria"] is None
    assert banco["uids"] == [DONO]


@pytest.mark.parametrize("model", [{}, {"items": []}, {**MODELO, "is_stale": True}])
def test_sem_carteira_valida_nao_conversa(chat, banco, monkeypatch, model):
    monkeypatch.setattr(cpb, "_modelo", lambda: model)
    out = cliente.get("/api/chat/portfolio-b3").json()
    assert out["tem_posicoes"] is False and out["disponivel"] is False
    r = _perguntar()
    assert r.status_code == 503
    assert r.json()["detail"] == cpb.SEM_CARTEIRA
    assert "pergunta" not in chat


def test_pergunta_usa_a_memoria_e_grava_pergunta_e_resposta(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    r = _perguntar("Qual o DY médio?")
    assert r.status_code == 200
    assert r.json() == {"resposta": "resposta a Qual o DY médio?",
                        "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    assert chat["model"] is MODELO
    assert chat["anterior"] == [{"role": "user", "content": "antes"},
                                {"role": "assistant", "content": "ok"}]
    assert chat["macro"] == {"selic": 1} and chat["cobertura"] == {"AAAA3": 2}
    assert chat["contexto"] == "CONTEXTO" and chat["avaliacoes"] == {"AAAA3": {}}
    assert chat["interativo"] is True
    assert banco["conversas"][CHAVE][-2:] == [
        {"role": "user", "content": "Qual o DY médio?"},
        {"role": "assistant", "content": "resposta a Qual o DY médio?"}]
    assert set(banco["uids"]) == {DONO}


def test_falha_do_provedor_nao_grava_e_nao_vaza_detalhe(chat, banco, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("segredo-do-provedor")

    monkeypatch.setattr(fluxo_b3, "responder", quebra)
    caplog.set_level("WARNING", logger="api")
    r = _perguntar()
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo.FALHA_RESPOSTA
    assert "segredo" not in r.text
    assert banco["conversas"] == {}
    for reg in caplog.records:
        assert reg.exc_info is None
        assert "segredo" not in reg.getMessage()


def test_sem_provedor_nao_chama_a_llm(chat, banco, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = _perguntar()
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo.SEM_PROVEDOR
    assert "pergunta" not in chat


def test_limpar_apaga_so_a_conversa_da_carteira(chat, banco):
    outra = "outra:conversa"
    banco["conversas"][CHAVE] = [{"role": "user", "content": "x"}]
    banco["conversas"][outra] = [{"role": "user", "content": "y"}]
    r = cliente.post("/api/chat/portfolio-b3/limpar", headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert CHAVE not in banco["conversas"] and outra in banco["conversas"]


def test_mesma_chave_de_conversa_do_streamlit():
    """A web continua a conversa do Streamlit: prefixo apb3 e tickers em ordem."""
    from core.chat_memory import conversation_key
    assert CHAVE == conversation_key("apb3", "AAAA3,BBBB4")
    import views.analise_portfolio_b3 as view
    fonte = inspect.getsource(view._render_chat)
    assert "_chat.chave_conversa(model)" in fonte
    assert "_chat.contexto(" in fonte and "_chat.responder(" in fonte


def test_insumos_falham_sem_derrubar_o_chat(monkeypatch, caplog):
    import api.empresas_b3_avaliacao as aval

    def quebra(*a, **k):
        raise RuntimeError("parametros-privados")

    monkeypatch.setattr(aval, "_macro_hist", quebra)
    monkeypatch.setattr(aval, "_cobertura", quebra)
    caplog.set_level("WARNING", logger="api")
    assert cpb._insumos(MODELO) == ({}, {})
    for reg in caplog.records:
        assert "parametros-privados" not in reg.getMessage()


def test_avaliacao_nao_diz_mais_que_o_chat_fica_no_streamlit():
    import api.empresas_b3_avaliacao as aval
    assert "chat" not in aval.NOTA_STREAMLIT
