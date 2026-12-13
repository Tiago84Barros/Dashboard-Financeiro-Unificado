"""Chat do Portfólio EUA na API web (etapa 8). Dado sintético; LLM e banco simulados.

Confere as travas da escrita (token, corpo, cenário macro), a carteira salva
lida pelo servidor, o histórico gravado só no sucesso e que a regra é a mesma
do Streamlit (``core.chat_portfolio_eua_fluxo``).
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.chat_portfolio_eua as cpe
import core.chat_portfolio_eua_fluxo as fluxo_eua
from api import seguranca_escrita
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import chat_carteira_fluxo as fluxo
from core import chat_repository, llm_b3

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
MODELO = {"items": [
    {"ticker": "USBB", "weight": 0.4, "setor": "Tecnologia", "industria": "Software",
     "nome": "Empresa B", "entry_score": 71.2, "coverage": 90},
    {"ticker": "USAA", "weight": 0.6, "setor": "Saúde", "industria": "Equipamentos",
     "nome": "Empresa A"},
]}
CHAVE = fluxo_eua.chave_conversa(MODELO)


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
    """Carteira, macro, provedor e fluxo simulados; devolve o que o fluxo recebeu."""
    import api.empresas_americanas_avaliacao as aval

    visto: dict = {}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cpe, "_modelo", lambda: MODELO)
    monkeypatch.setattr(aval, "_macro_observado", lambda: {})
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)

    def contexto(model, state, macro, pergunta):
        visto.update(model=model, state=state, macro=macro, pergunta=pergunta)
        return "CONTEXTO", {"USAA": {}}

    def responder(context, history, pergunta, avaliacoes):
        visto.update(contexto=context, anterior=list(history), avaliacoes=avaliacoes,
                     interativo=llm_b3._sessao_interativa())
        return f"resposta a {pergunta}", "aviso sintético"

    monkeypatch.setattr(fluxo_eua, "contexto", contexto)
    monkeypatch.setattr(fluxo_eua, "responder", responder)
    return visto


def _perguntar(texto="Qual o P/L médio?", **extra):
    return cliente.post("/api/chat/portfolio-eua/mensagem",
                        json={"pergunta": texto, **extra}, headers=COM_TOKEN)


def test_post_sem_token_leva_403(chat, banco):
    for cabecalhos in ({}, {CABECALHO: "errado"}):
        for rota in ("/api/chat/portfolio-eua/mensagem", "/api/chat/portfolio-eua/limpar"):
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
    {"pergunta": "oi", "cenario": {"fed_funds": "muito"}},
    {"pergunta": "oi", "cenario": {"chave_inventada": 1.0}},
    {"pergunta": "oi", "cenario": {"fed_funds": 999.0}},
    {},
])
def test_corpo_invalido_leva_422_sem_chamar_a_llm(chat, banco, corpo):
    r = cliente.post("/api/chat/portfolio-eua/mensagem", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat
    assert banco["conversas"] == {}


def test_get_devolve_textos_do_fluxo_e_quantas_mensagens_lembra(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    out = cliente.get("/api/chat/portfolio-eua").json()
    assert out["titulo"] == fluxo_eua.TITULO == "💬 Tire Dúvidas sobre o Portfólio"
    assert out["intro"] == fluxo_eua.INTRO
    assert "<" not in out["intro"]
    assert out["placeholder"] == fluxo_eua.PLACEHOLDER
    assert out["espera"] == fluxo_eua.ESPERA
    assert out["tem_posicoes"] is True and out["disponivel"] is True
    assert out["lembradas"] == 2
    assert out["aviso_memoria"] is None
    assert banco["uids"] == [DONO]


@pytest.mark.parametrize("model", [{}, {"items": []}, {**MODELO, "is_stale": True}])
def test_sem_carteira_valida_nao_conversa(chat, banco, monkeypatch, model):
    monkeypatch.setattr(cpe, "_modelo", lambda: model)
    out = cliente.get("/api/chat/portfolio-eua").json()
    assert out["tem_posicoes"] is False and out["disponivel"] is False
    r = _perguntar()
    assert r.status_code == 503
    assert r.json()["detail"] == cpe.SEM_CARTEIRA
    assert "pergunta" not in chat


def test_pergunta_usa_a_memoria_e_grava_pergunta_e_resposta(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    r = _perguntar("Qual o P/L médio?")
    assert r.status_code == 200
    assert r.json() == {"resposta": "resposta a Qual o P/L médio?",
                        "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    assert chat["model"] is MODELO
    assert chat["state"] == {}
    assert chat["anterior"] == [{"role": "user", "content": "antes"},
                                {"role": "assistant", "content": "ok"}]
    assert chat["contexto"] == "CONTEXTO" and chat["avaliacoes"] == {"USAA": {}}
    assert chat["interativo"] is True
    assert banco["conversas"][CHAVE][-2:] == [
        {"role": "user", "content": "Qual o P/L médio?"},
        {"role": "assistant", "content": "resposta a Qual o P/L médio?"}]
    assert set(banco["uids"]) == {DONO}


def test_cenario_da_aba_vira_o_macro_do_contexto(chat, banco):
    import core.avaliacao_portfolio_eua as apf

    assert _perguntar().status_code == 200
    assert chat["macro"] == apf.avaliar_macro({}, None)
    r = _perguntar(cenario={"fed_funds": 2.5})
    assert r.status_code == 200
    assert chat["macro"] == apf.avaliar_macro({}, {"fed_funds": 2.5})
    assert chat["macro"] != apf.avaliar_macro({}, None)


def test_falha_do_provedor_nao_grava_e_nao_vaza_detalhe(chat, banco, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("segredo-do-provedor")

    monkeypatch.setattr(fluxo_eua, "responder", quebra)
    caplog.set_level("WARNING", logger="api")
    r = _perguntar()
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo.FALHA_RESPOSTA
    assert "segredo" not in r.text
    assert banco["conversas"] == {}
    for reg in caplog.records:
        assert reg.exc_info is None
        assert "segredo" not in reg.getMessage()


def test_macro_observado_que_falha_nao_derruba_o_chat(chat, banco, monkeypatch, caplog):
    import api.empresas_americanas_avaliacao as aval
    import core.avaliacao_portfolio_eua as apf

    def quebra():
        raise RuntimeError("serie-privada")

    monkeypatch.setattr(aval, "_macro_observado", quebra)
    caplog.set_level("WARNING", logger="api")
    assert _perguntar().status_code == 200
    assert chat["macro"] == apf.avaliar_macro({}, None)
    for reg in caplog.records:
        assert "serie-privada" not in reg.getMessage()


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
    r = cliente.post("/api/chat/portfolio-eua/limpar", headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert CHAVE not in banco["conversas"] and outra in banco["conversas"]


def test_mesma_chave_de_conversa_do_streamlit():
    """A web continua a conversa do Streamlit: prefixo apus e tickers em ordem."""
    from core.chat_memory import conversation_key
    assert CHAVE == conversation_key("apus", "USAA,USBB")
    import views.analise_portfolio_us as view
    fonte = inspect.getsource(view._render_chat)
    assert "_chat.chave_conversa(model)" in fonte
    assert "_chat.contexto(" in fonte and "_chat.responder(" in fonte


def test_avaliacao_nao_diz_mais_que_o_chat_fica_no_streamlit():
    import api.empresas_americanas_avaliacao as aval
    assert "chat" not in aval.NOTA_STREAMLIT


# -- regra do core -------------------------------------------------------------------

def test_contexto_base_tem_carteira_portao_e_analise_nao_executada():
    pesos = fluxo_eua.pesos_do_modelo(MODELO)
    assert pesos == {"USBB": 0.4, "USAA": 0.6}
    texto = fluxo_eua.contexto_base(MODELO, {}, {}, pesos)
    assert "PORTFÓLIO AMERICANO ATUALMENTE AVALIADO:" in texto
    assert "Nº de empresas: 2" in texto
    assert "Composição por setor: Saúde=60%, Tecnologia=40%" in texto
    assert "Portão da Inteligência dos Ativos na criação" in texto
    assert texto.index("USAA (Empresa A)") < texto.index("USBB (Empresa B)")
    assert "score_entrada=71.2" in texto and "cobertura=90%" in texto
    assert "ainda não executada nesta sessão" in texto


def test_contexto_junta_camada_ampla_conjuntura_e_veredito(monkeypatch):
    import core.contexto_mercado as cm
    from core.inteligencia_ativos import veredito

    visto: dict = {}

    def ampla(**kw):
        visto.update(kw)
        return "AMPLO", {"mentioned_tickers": ["USCC"]}

    def anexar(texto, items, mencionados, mercado):
        visto.update(anexado=texto, mencionados=mencionados, mercado=mercado)
        return texto + "|VEREDITO", {"USAA": {}}

    monkeypatch.setattr(fluxo_eua, "build_llm_context_for_us_portfolio_chat", ampla)
    monkeypatch.setattr(cm, "conjuntura_da_carteira", lambda mercado, items: f"CONJ-{mercado}")
    monkeypatch.setattr(veredito, "anexar", anexar)
    texto, avaliacoes = fluxo_eua.contexto(MODELO, None, {"regime": "x"}, "e a USCC?")
    assert texto == "AMPLO\n\nCONJ-us|VEREDITO" and avaliacoes == {"USAA": {}}
    assert visto["user_question"] == "e a USCC?"
    assert visto["macro"] == {"regime": "x"}
    assert visto["portfolio_tickers"] == ["USBB", "USAA"]
    assert "ainda não executada" in visto["base_context"]
    assert visto["mencionados"] == ["USCC"] and visto["mercado"] == "us"


def test_responder_confere_e_mede_ancoragem(monkeypatch):
    monkeypatch.setattr(fluxo_eua, "chat_coerente",
                        lambda ctx, hist, perg, avs: f"R:{perg}:{len(hist)}")
    monkeypatch.setattr(fluxo_eua, "aviso_ancoragem",
                        lambda resp, ctx, perg: f"A:{resp}")
    assert fluxo_eua.responder("ctx", [{"role": "user", "content": "x"}], "p", {}) == (
        "R:p:1", "A:R:p:1")
