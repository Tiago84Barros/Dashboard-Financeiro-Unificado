"""Chat da Avaliação de Portfólio de FIIs na API web. Dado sintético.

LLM e banco simulados: travas da escrita, carteira lida pelo servidor,
histórico gravado só no sucesso e o que entra no contexto.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.chat_portfolio_fii as cpf
import core.chat_portfolio_fii_fluxo as fluxo_fii
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import chat_carteira_fluxo as fluxo
from core import chat_repository
from core.chat_memory import conversation_key

cliente = TestClient(app, base_url="http://127.0.0.1")
BASE = "/api/chat/portfolio-fii"
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
MODELO = {"name": "Carteira Sintética", "integrity": {"ok": True},
          "metrics_json": {"trailing_yield_12m": 0.085},
          "params_json": '{"metodo": "metodo-sintetico"}',
          "items": [{"ticker": "TEST11", "weight": 0.4}, {"ticker": "SINT11", "weight": 0.6}]}
CHAVE = conversation_key("apfii", "SINT11,TEST11")
ANTES = [{"role": "user", "content": "antes"}, {"role": "assistant", "content": "ok"}]


@pytest.fixture
def banco(monkeypatch):
    salvo: dict = {}
    monkeypatch.setattr(chat_repository, "load", lambda c, *, uid=None: list(salvo.get(c, [])))
    monkeypatch.setattr(chat_repository, "save",
                        lambda c, m, *, uid=None: salvo.__setitem__(c, list(m)))
    monkeypatch.setattr(chat_repository, "clear", lambda c, *, uid=None: salvo.pop(c, None))
    return salvo


@pytest.fixture
def chat(monkeypatch, banco):
    visto: dict = {}
    monkeypatch.setattr(cp, "_pendentes", {})
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)
    monkeypatch.setattr(cpf, "_modelo", lambda: MODELO)
    monkeypatch.setattr(cpf, "_linhas", lambda: {"TEST11": {}})

    def contexto(model, pergunta, linhas):
        visto.update(model=model, pergunta=pergunta, linhas=linhas)
        return "CONTEXTO", {"TEST11": {}}

    def responder(context, history, pergunta, avaliacoes):
        visto.update(contexto=context, anterior=list(history), avaliacoes=avaliacoes)
        return f"resposta a {pergunta}", "aviso sintético"
    monkeypatch.setattr(fluxo_fii, "contexto", contexto)
    monkeypatch.setattr(fluxo_fii, "responder", responder)
    return visto


def _perguntar(cab=COM_TOKEN, **corpo):
    return cliente.post(f"{BASE}/mensagem", json=corpo or {"pergunta": "Qual o DY?"}, headers=cab)


def test_token_e_corpo_fechado(chat, banco):
    assert _perguntar(cab={}).status_code == 403
    assert cliente.post(f"{BASE}/limpar", headers={CABECALHO: "errado"}).status_code == 403
    for corpo in ({"pergunta": ""}, {"pergunta": "x" * 4001}, {"pergunta": "oi", "user_id": "o"}):
        assert _perguntar(**corpo).status_code == 422
    assert "pergunta" not in chat and banco == {}


def test_get_devolve_textos_e_quantas_lembra(chat, banco):
    banco[CHAVE] = list(ANTES)
    out = cliente.get(BASE).json()
    assert (out["titulo"], out["intro"], out["placeholder"], out["espera"]) == (
        fluxo_fii.TITULO, fluxo_fii.INTRO, fluxo_fii.PLACEHOLDER, fluxo_fii.ESPERA)
    assert (out["tem_posicoes"], out["disponivel"], out["lembradas"]) == (True, True, 2)


@pytest.mark.parametrize("model", [{}, {**MODELO, "items": []},
                                   {**MODELO, "integrity": {"ok": False}}])
def test_sem_carteira_valida_nao_conversa(chat, monkeypatch, model):
    monkeypatch.setattr(cpf, "_modelo", lambda: model)
    assert cliente.get(BASE).json()["disponivel"] is False
    r = _perguntar()
    assert (r.status_code, r.json()["detail"]) == (503, cpf.SEM_CARTEIRA)
    assert "pergunta" not in chat


def test_usa_a_memoria_e_grava_no_sucesso(chat, banco):
    banco[CHAVE] = list(ANTES)
    r = _perguntar()
    assert r.json() == {"resposta": "resposta a Qual o DY?", "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    assert chat["anterior"] == ANTES and chat["linhas"] == {"TEST11": {}}
    assert [m["content"] for m in banco[CHAVE][-2:]] == ["Qual o DY?", "resposta a Qual o DY?"]


def test_falha_nao_grava_nem_vaza(chat, banco, monkeypatch, caplog):
    def quebra(*_a, **_k):
        raise RuntimeError("segredo-do-provedor")
    monkeypatch.setattr(fluxo_fii, "responder", quebra)
    with caplog.at_level("WARNING", logger="api"):
        r = _perguntar()
    assert (r.status_code, r.json()["detail"]) == (503, fluxo.FALHA_RESPOSTA)
    assert "segredo" not in r.text + caplog.text and banco == {}


def test_sem_provedor_e_limpar(chat, banco, monkeypatch):
    banco.update({CHAVE: list(ANTES), "outra": list(ANTES)})
    assert cliente.post(f"{BASE}/limpar", headers=COM_TOKEN).json() == {"ok": True}
    assert list(banco) == ["outra"]
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = _perguntar()
    assert (r.status_code, r.json()["detail"]) == (503, fluxo.SEM_PROVEDOR)


def test_contexto_junta_carteira_fichas_armazem_e_mercado(monkeypatch):
    """Premissa do app: a LLM recebe tudo que existe, e a falta é nomeada."""
    import core.contexto_mercado as cm
    visto: dict = {}
    monkeypatch.setattr(fluxo_fii, "get_warehouse_detail_context", lambda tks: "ARMAZEM")

    def bloco(ativos, **kw):
        visto.update(ativos)
        return "MERCADO"
    monkeypatch.setattr(cm, "bloco_contexto_mercado", bloco)
    monkeypatch.setattr(fluxo_fii.veredito, "anexar",
                        lambda txt, ativos, mercado: (txt, {"mercado": mercado, "ativos": ativos}))
    linhas = {"TEST11": {"ticker": "TEST11", "tipo": "Tijolo", "pvp": 0.9}}
    texto, av = fluxo_fii.contexto(MODELO, "E o TEST11 contra o FORA11?", linhas)
    assert "[SINT11] peso na carteira=60.0%" in texto and "[TEST11] peso na carteira=40.0%" in texto
    assert texto.count(fluxo_fii.SEM_FICHA) == 1
    assert "metodo-sintetico" in texto and "ARMAZEM" in texto and "MERCADO" in texto
    # A notícia vem por ``ativos``: a carteira inteira e o fundo citado de fora.
    assert set(visto["fii"]) == {"SINT11", "TEST11", "FORA11"}
    assert av["mercado"] == "fii"
