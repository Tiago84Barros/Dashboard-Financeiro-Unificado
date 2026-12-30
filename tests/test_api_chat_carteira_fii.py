"""Chat da Carteira-modelo de FIIs na API web (etapa 8). Dado sintético; LLM e banco simulados.

Confere as travas da escrita (token, corpo, critérios fora da faixa), a
seleção montada pelo servidor com os critérios da aba, o histórico gravado só
no sucesso e que a regra é a mesma do Streamlit
(``core.chat_carteira_fii_fluxo``): mesma chave de conversa, mesmo contexto,
mesmos insumos.
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.chat_carteira_fii as ccf
import api.chat_payload as cp
import api.fiis_carteira_integrada as integrada
import core.chat_carteira_fii_fluxo as fluxo_fii
from api import seguranca_escrita
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import chat_carteira_fluxo as fluxo
from core import chat_repository, llm_b3
from core.macro_cenario import CenarioObservado

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
OBSERVADO = CenarioObservado(ano=2025, selic=15.0, ipca=4.0, fonte="fixture sintética")
ITENS = [{"ticker": "CCCC11", "weight": 0.6, "tipo": "tijolo"},
         {"ticker": "DDDD11", "weight": 0.4, "tipo": "papel"}]
ROTA_GET = "/api/chat/carteira-fii"
ROTA_MSG = "/api/chat/carteira-fii/mensagem"
ROTA_LIMPAR = "/api/chat/carteira-fii/limpar"


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    monkeypatch.setattr(cp, "_pendentes", {})
    monkeypatch.setattr(integrada, "cenario_observado", lambda: OBSERVADO)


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


def _insumos(preferences: dict) -> dict:
    return {"items": list(ITENS), "scored": [{"ticker": "CCCC11"}],
            "methodology_rows": [{"ticker": "CCCC11"}], "result": {"items": ITENS},
            "scenario": preferences["scenario"], "reports": [{"ticker": "CCCC11"}],
            "prices": pd.DataFrame(), "scenario_provenance": {"selic": "observado"}}


def _chave(**criterios) -> str:
    from api.telas.fiis import CriteriosIntegrada, preferencias_integrada
    prefs = preferencias_integrada(CriteriosIntegrada(**criterios))
    return fluxo_fii.chave_conversa(ITENS, prefs["scenario"])


@pytest.fixture
def chat(monkeypatch, banco):
    """Seleção, provedor e fluxo simulados; devolve o que o fluxo recebeu."""
    visto: dict = {"prefs": []}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)

    def insumos(preferences):
        visto["prefs"].append(preferences)
        return _insumos(preferences)

    monkeypatch.setattr(integrada, "insumos_do_chat", insumos)

    def contexto(pergunta, **kw):
        visto.update(pergunta=pergunta, insumos=kw)
        return "CONTEXTO", {"CCCC11": {}}

    def responder(context, history, pergunta, avaliacoes):
        visto.update(contexto=context, anterior=list(history), avaliacoes=avaliacoes,
                     interativo=llm_b3._sessao_interativa())
        return f"resposta a {pergunta}", "aviso sintético"

    monkeypatch.setattr(fluxo_fii, "contexto", contexto)
    monkeypatch.setattr(fluxo_fii, "responder", responder)
    return visto


def _perguntar(texto="Por que CCCC11 entrou?", conversa=None, **extra):
    criterios = extra.get("criterios", {})
    corpo = {"pergunta": texto,
             "conversa": _chave(**criterios) if conversa is None else conversa, **extra}
    return cliente.post(ROTA_MSG, json=corpo, headers=COM_TOKEN)


def _consultar(conversa=None, **criterios):
    return cliente.get(ROTA_GET, params={**criterios,
                                         "conversa": _chave(**criterios) if conversa is None else conversa})


def test_post_sem_token_leva_403(chat, banco):
    for cabecalhos in ({}, {CABECALHO: "errado"}):
        for rota in (ROTA_MSG, ROTA_LIMPAR):
            r = cliente.post(rota, json={"pergunta": "oi"}, headers=cabecalhos)
            assert r.status_code == 403
            assert r.json() == {"detail": seguranca_escrita.RECUSADO}
    assert banco["conversas"] == {}
    assert "pergunta" not in chat and chat["prefs"] == []


@pytest.mark.parametrize("corpo", [
    {"pergunta": ""},
    {"pergunta": "x" * 4001},
    {"pergunta": "oi", "user_id": "outro"},
    {"pergunta": "oi", "criterios": {"n_ativos": 30}},
    {"pergunta": "oi", "criterios": {"selic": 45}},
    {"pergunta": "oi", "criterios": {"chave_inventada": 1}},
    {"pergunta": "oi", "criterios": {"macro_mode": "agressivo"}},
    {"pergunta": "oi"},
    {"pergunta": "oi", "conversa": "fii_portfolio:xyz"},
    {"pergunta": "oi", "conversa": "portfolio_b3:" + "a" * 24},
    {},
])
def test_corpo_invalido_leva_422_sem_chamar_a_llm(chat, banco, corpo):
    r = cliente.post(ROTA_MSG, json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat
    assert banco["conversas"] == {}


def test_limpar_recusa_corpo_com_campo_a_mais(chat, banco):
    r = cliente.post(ROTA_LIMPAR, json={"conversa": _chave(), "user_id": "outro"},
                     headers=COM_TOKEN)
    assert r.status_code == 422


def test_get_recusa_criterio_fora_da_faixa(chat):
    conversa = _chave()
    assert _consultar(conversa, n_ativos=30).status_code == 422
    assert _consultar(conversa, selic=45).status_code == 422
    for ruim in ("fii_portfolio:xyz", "portfolio_b3:" + "a" * 24, ""):
        assert _consultar(ruim).status_code == 422
    assert cliente.get(ROTA_GET).status_code == 422
    assert chat["prefs"] == []


def test_get_devolve_textos_do_fluxo_e_quantas_mensagens_lembra(chat, banco):
    banco["conversas"][_chave()] = [{"role": "user", "content": "antes"},
                                    {"role": "assistant", "content": "ok"}]
    out = _consultar().json()
    assert out["titulo"] == fluxo_fii.TITULO
    assert out["intro"] == fluxo_fii.INTRO
    assert out["placeholder"] == fluxo_fii.PLACEHOLDER
    assert out["espera"] == fluxo_fii.ESPERA
    assert out["sugestoes"] == list(fluxo_fii.SUGESTOES)
    assert out["tem_posicoes"] is True and out["disponivel"] is True
    assert out["lembradas"] == 2
    assert out["aviso_memoria"] is None
    assert banco["uids"] == [DONO]


def test_criterios_da_aba_viram_as_preferences_da_montagem(chat, banco):
    from api.telas.fiis import CriteriosIntegrada, preferencias_integrada
    assert _consultar(n_ativos=12, dy_pct=9.5).status_code == 200
    assert chat["prefs"][-1] == preferencias_integrada(
        CriteriosIntegrada(n_ativos=12, dy_pct=9.5))
    assert _perguntar(criterios={"n_ativos": 12, "dy_pct": 9.5}).status_code == 200
    assert chat["prefs"][-1] == chat["prefs"][0]


def test_cenario_diferente_e_outra_conversa(chat, banco):
    assert _chave() != _chave(selic=10.0)
    assert _perguntar(criterios={"selic": 10.0}).status_code == 200
    assert list(banco["conversas"]) == [_chave(selic=10.0)]


def test_sem_selecao_montada_nao_conversa(chat, banco, monkeypatch):
    for vazio in (None, {}, {"items": []}):
        monkeypatch.setattr(integrada, "insumos_do_chat", lambda _p, v=vazio: v)
        out = _consultar().json()
        assert out["tem_posicoes"] is False and out["disponivel"] is False
        r = _perguntar()
        assert r.status_code == 503
        assert r.json()["detail"] == ccf.SEM_SELECAO
    assert "pergunta" not in chat


def test_montagem_que_falha_nao_derruba_e_nao_vaza(chat, banco, monkeypatch, caplog):
    def quebra(_p):
        raise RuntimeError("segredo-da-vitrine")

    monkeypatch.setattr(integrada, "insumos_do_chat", quebra)
    caplog.set_level("WARNING", logger="api")
    out = _consultar()
    assert out.status_code == 200 and out.json()["tem_posicoes"] is False
    r = _perguntar()
    assert r.status_code == 503 and "segredo" not in r.text
    for reg in caplog.records:
        assert reg.exc_info is None
        assert "segredo" not in reg.getMessage()


def test_pergunta_usa_a_memoria_e_grava_pergunta_e_resposta(chat, banco):
    chave = _chave()
    banco["conversas"][chave] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    r = _perguntar("Por que CCCC11 entrou?")
    assert r.status_code == 200
    assert r.json() == {"resposta": "resposta a Por que CCCC11 entrou?",
                        "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    assert chat["insumos"]["items"] == ITENS
    assert set(chat["insumos"]) == {"items", "scored", "methodology_rows", "result",
                                    "scenario", "reports", "prices",
                                    "scenario_provenance"}
    assert chat["anterior"] == [{"role": "user", "content": "antes"},
                                {"role": "assistant", "content": "ok"}]
    assert chat["contexto"] == "CONTEXTO" and chat["avaliacoes"] == {"CCCC11": {}}
    assert chat["interativo"] is True
    assert banco["conversas"][chave][-2:] == [
        {"role": "user", "content": "Por que CCCC11 entrou?"},
        {"role": "assistant", "content": "resposta a Por que CCCC11 entrou?"}]
    assert set(banco["uids"]) == {DONO}


def test_falha_do_provedor_nao_grava_e_nao_vaza_detalhe(chat, banco, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("segredo-do-provedor")

    monkeypatch.setattr(fluxo_fii, "responder", quebra)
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
    assert _consultar().json()["disponivel"] is False
    r = _perguntar()
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo_fii.SEM_PROVEDOR
    assert "pergunta" not in chat


def test_limpar_apaga_so_a_conversa_da_selecao(chat, banco):
    outra = "outra:conversa"
    banco["conversas"][_chave()] = [{"role": "user", "content": "x"}]
    banco["conversas"][outra] = [{"role": "user", "content": "y"}]
    r = cliente.post(ROTA_LIMPAR, json={"conversa": _chave()}, headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert _chave() not in banco["conversas"] and outra in banco["conversas"]


def test_selecao_que_mudou_desde_a_montagem_nao_responde(chat, banco, monkeypatch):
    """A tela mostra a seleção da montagem; se os dados mudaram e a remontagem dá outra
    seleção, o chat não responde sobre a carteira errada nem troca de conversa."""
    mostrada = _chave()
    banco["conversas"][mostrada] = [{"role": "user", "content": "antes"}]

    def outra_selecao(preferences):
        chat["prefs"].append(preferences)
        insumos = _insumos(preferences)
        insumos["items"] = [{"ticker": "CCCC11", "weight": 0.5, "tipo": "tijolo"},
                            {"ticker": "FFFF11", "weight": 0.5, "tipo": "papel"}]
        return insumos

    monkeypatch.setattr(integrada, "insumos_do_chat", outra_selecao)
    out = _consultar(mostrada).json()
    assert out["tem_posicoes"] is True and out["disponivel"] is False
    assert out["mensagem_indisponivel"] == ccf.SELECAO_MUDOU
    r = _perguntar(conversa=mostrada)
    assert r.status_code == 503 and r.json()["detail"] == ccf.SELECAO_MUDOU
    assert "pergunta" not in chat
    assert banco["conversas"] == {mostrada: [{"role": "user", "content": "antes"}]}


def test_limpar_nao_depende_de_remontar_a_selecao(chat, banco, monkeypatch):
    def quebra(_p):
        raise RuntimeError("vitrine fora do ar")

    monkeypatch.setattr(integrada, "insumos_do_chat", quebra)
    banco["conversas"][_chave()] = [{"role": "user", "content": "x"}]
    r = cliente.post(ROTA_LIMPAR, json={"conversa": _chave()}, headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert banco["conversas"] == {}
    assert set(banco["uids"]) == {DONO}


def test_limpar_que_falha_avisa_em_vez_de_dizer_que_limpou(chat, banco, monkeypatch):
    def quebra(conversa, *, uid=None):
        raise RuntimeError("segredo-do-banco")

    monkeypatch.setattr(chat_repository, "clear", quebra)
    r = cliente.post(ROTA_LIMPAR, json={"conversa": _chave()}, headers=COM_TOKEN)
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo.MEMORIA_INDISPONIVEL
    assert "segredo" not in r.text


@pytest.mark.parametrize("corpo", [
    {}, {"conversa": "fii_portfolio:xyz"}, {"conversa": "portfolio_b3:" + "a" * 24},
    {"criterios": {}},
])
def test_limpar_recusa_conversa_que_nao_e_da_carteira_de_fiis(chat, banco, corpo):
    banco["conversas"]["portfolio_b3:" + "a" * 24] = [{"role": "user", "content": "y"}]
    r = cliente.post(ROTA_LIMPAR, json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert list(banco["conversas"]) == ["portfolio_b3:" + "a" * 24]


# -- mesma regra do Streamlit ----------------------------------------------------------

def test_mesma_chave_e_mesmo_fluxo_do_streamlit():
    import views.fiis as view
    fonte = inspect.getsource(view._render_fii_chat)
    assert "fluxo_chat_fii.chave_conversa(" in fonte
    assert "fluxo_chat_fii.contexto(" in fonte and "fluxo_chat_fii.responder(" in fonte
    from core.chat_memory import conversation_key
    cenario = SimpleNamespace(selic=10.0, ipca=4.0)
    assert fluxo_fii.chave_conversa(ITENS, cenario) == conversation_key(
        "fii_portfolio", fluxo_fii.assinatura(ITENS, cenario))


def test_montagem_real_entrega_o_que_o_contexto_pede(monkeypatch):
    """Universo sintético da tela: os insumos são os parâmetros de ``contexto``,
    os itens são os da tabela montada e o cenário é o das preferences."""
    from tests.test_api_fiis_carteira_integrada import _prefs, _universo
    from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

    _sem_escrita_de_lacuna(monkeypatch)
    integrada._limpar_cache_integrada()
    _, gravou = _universo(monkeypatch, "full")
    prefs = _prefs()
    insumos = integrada.insumos_do_chat(prefs)
    integrada._limpar_cache_integrada()
    assert insumos is not None
    params = set(inspect.signature(fluxo_fii.contexto).parameters) - {"pergunta"}
    assert set(insumos) == params
    montada = integrada.montar_integrada(prefs)
    tabela = montada["tabela"]["linhas"]
    assert sorted(i["ticker"] for i in insumos["items"]) == sorted(
        linha["Ticker"] for linha in tabela)
    # A montagem mostrada carrega a conversa da seleção que exibe: a mesma chave
    # que a remontagem do chat calcula, para o chat conferir que fala dela.
    assert montada["conversa"] == fluxo_fii.chave_conversa(insumos["items"],
                                                           insumos["scenario"])
    assert insumos["scenario"] == prefs["scenario"]
    assert gravou == []
    integrada._limpar_cache_integrada()


def test_api_do_chat_nao_grava_carteira_nem_registra_lacuna():
    fonte = inspect.getsource(ccf)
    for nome in ("registrar_lacuna", "aviso_lacuna", "detalhe_tecnico",
                 "registrar_limitacoes", "falha_de_acao", "save_fii_portfolio_model",
                 "restore_fii_portfolio_model", "_salvar_carteira_modelo_fii"):
        assert f"{nome}(" not in fonte, nome
    assert "import streamlit" not in fonte


def test_payload_da_carteira_nao_diz_mais_que_o_chat_fica_no_streamlit():
    import api.fiis_carteira_payload as payload
    assert "chat" not in payload.NOTA_INTEGRADA.lower()
    assert "chat" not in integrada.NOTA_FORA_DA_WEB.lower()
    # O download da revisão também veio para a web: a nota não pode mais mandá-lo ao Streamlit.
    assert "download" not in integrada.NOTA_FORA_DA_WEB.lower()


def test_contexto_pede_noticia_de_cada_fundo_da_selecao_e_do_citado(monkeypatch):
    """Só ``tickers_movimento`` trazia o pregão e nunca o noticiário do fundo."""
    import core.contexto_mercado as cm
    visto: dict = {}
    monkeypatch.setattr(fluxo_fii, "build_fii_chat_context", lambda **k: "SELECAO")
    monkeypatch.setattr(fluxo_fii, "get_warehouse_detail_context", lambda tks: "")
    monkeypatch.setattr(cm, "bloco_contexto_mercado",
                        lambda ativos, **k: visto.update(ativos) or "MERCADO")
    monkeypatch.setattr(fluxo_fii.veredito, "anexar", lambda txt, ativos, mercado: (txt, {}))
    itens = [{"ticker": "TEST11", "segmento": "Logística", "weight": 1.0}]
    texto, _ = fluxo_fii.contexto(
        "E o FORA11?", items=itens, scored=[{"ticker": "FORA11", "segmento": "Papel"}],
        methodology_rows=[], result={}, scenario=None, reports=[], prices=None)
    assert "MERCADO" in texto
    assert visto == {"fii": {"TEST11": "Logística", "FORA11": "Papel"}}
