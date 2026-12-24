"""Chat do Portfólio Global na API web (etapa 8). Dado sintético; LLM e banco simulados.

Confere as travas da escrita (token, corpo, conversa de outro chat), os
insumos montados pelo servidor com o alvo do motor da tela, o histórico
gravado só no sucesso e que a regra é a mesma do Streamlit
(``core.chat_portfolio_global_fluxo``): mesma chave, mesmo contexto.
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.chat_portfolio_global as cpg
import core.chat_portfolio_global_fluxo as fluxo_chat
from api import seguranca_escrita
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import chat_carteira_fluxo as fluxo
from core import chat_repository, llm_b3

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
ROTA_GET = "/api/chat/portfolio-global"
ROTA_MSG = "/api/chat/portfolio-global/mensagem"
ROTA_LIMPAR = "/api/chat/portfolio-global/limpar"
CHAVES_CONTEXTO = {"alvos", "total_brl", "ret", "cob", "pesos", "papeis", "acoes",
                   "macro", "bl"}


def _df(simbolos=("AAAA3", "CCCC11", "USAA")) -> pd.DataFrame:
    n = len(simbolos)
    return pd.DataFrame({"symbol": list(simbolos), "weight_global": [1 / n] * n})


def _insumos(df: pd.DataFrame) -> dict:
    return {"df": df, "alvos": {"acoes_br": 0.5}, "total_brl": 1000.0,
            "ret": pd.DataFrame(), "cob": None, "pesos": {"AAAA3": 0.5},
            "papeis": [], "acoes": [], "macro": None, "bl": None}


CHAVE = fluxo_chat.chave_conversa(_df())
# A versão do patrimônio que a tela mostrou: posições de _df() e a alocação de carregar().
VERSAO = fluxo_chat.versao_tela(_df(), {}, None, None)
LER = {"conversa": CHAVE, "versao": VERSAO}


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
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
    """Carteiras, provedor e fluxo simulados; devolve o que o fluxo recebeu."""
    visto: dict = {"motores": [], "cargas": 0}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)

    def carregar():
        visto["cargas"] += 1
        return {"b3": "snap"}, {"targets": {}}

    monkeypatch.setattr(cpg, "_carregar", carregar)
    monkeypatch.setattr(fluxo_chat, "posicoes", lambda _s, _a: _df())

    def insumos(_s, _a, *, alvo_motor="tilt"):
        visto["motores"].append(alvo_motor)
        return _insumos(_df())

    monkeypatch.setattr(fluxo_chat, "insumos", insumos)

    def contexto(df, pergunta, **kw):
        visto.update(df=df, pergunta=pergunta, insumos=kw)
        return "CONTEXTO", {"AAAA3": {}}

    def responder(context, history, pergunta, avaliacoes):
        visto.update(contexto=context, anterior=list(history), avaliacoes=avaliacoes,
                     interativo=llm_b3._sessao_interativa())
        return f"resposta a {pergunta}", "aviso sintético"

    monkeypatch.setattr(fluxo_chat, "contexto", contexto)
    monkeypatch.setattr(fluxo_chat, "responder", responder)
    return visto


def _perguntar(texto="Como está o risco?", conversa=CHAVE, versao=VERSAO, **extra):
    return cliente.post(ROTA_MSG, json={"pergunta": texto, "conversa": conversa,
                                        "versao": versao, **extra},
                        headers=COM_TOKEN)


def test_post_sem_token_leva_403(chat, banco):
    for cabecalhos in ({}, {CABECALHO: "errado"}):
        for rota in (ROTA_MSG, ROTA_LIMPAR):
            r = cliente.post(rota, json={"pergunta": "oi", **LER},
                             headers=cabecalhos)
            assert r.status_code == 403
            assert r.json() == {"detail": seguranca_escrita.RECUSADO}
    assert banco["conversas"] == {}
    assert "pergunta" not in chat and chat["cargas"] == 0


@pytest.mark.parametrize("corpo", [
    {"pergunta": "", **LER},
    {"pergunta": "x" * 4001, **LER},
    {"pergunta": "oi", **LER, "user_id": "outro"},
    {"pergunta": "oi", **LER, "alvo_motor": "agressivo"},
    {"pergunta": "oi"},
    {"pergunta": "oi", "conversa": CHAVE},
    {"pergunta": "oi", "conversa": CHAVE, "versao": "xyz"},
    {"pergunta": "oi", "conversa": CHAVE, "versao": "A" * 24},
    {"pergunta": "oi", "conversa": "portfolio_global:xyz", "versao": VERSAO},
    {"pergunta": "oi", "conversa": "portfolio_b3:" + "a" * 24, "versao": VERSAO},
    {},
])
def test_corpo_invalido_leva_422_sem_chamar_a_llm(chat, banco, corpo):
    r = cliente.post(ROTA_MSG, json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert "pergunta" not in chat and chat["cargas"] == 0
    assert banco["conversas"] == {}


def test_get_recusa_conversa_de_outro_chat(chat):
    for ruim in ("portfolio_global:xyz", "portfolio_b3:" + "a" * 24, ""):
        assert cliente.get(ROTA_GET, params={**LER, "conversa": ruim}).status_code == 422
    for ruim in ("xyz", "A" * 24, ""):
        assert cliente.get(ROTA_GET, params={**LER, "versao": ruim}).status_code == 422
    assert cliente.get(ROTA_GET).status_code == 422
    assert cliente.get(ROTA_GET, params={"conversa": CHAVE}).status_code == 422
    assert cliente.get(ROTA_GET, params={**LER, "extra": 1}).status_code == 422
    assert chat["cargas"] == 0


def test_get_devolve_textos_do_fluxo_e_quantas_mensagens_lembra(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    out = cliente.get(ROTA_GET, params=LER).json()
    assert out["titulo"] == fluxo_chat.TITULO
    assert out["intro"] == ""
    assert out["placeholder"] == fluxo_chat.PLACEHOLDER
    assert out["espera"] == fluxo_chat.ESPERA
    assert out["tem_posicoes"] is True and out["disponivel"] is True
    assert out["lembradas"] == 2 and out["aviso_memoria"] is None
    assert banco["uids"] == [DONO]
    # O GET não monta o contexto pesado (Black-Litterman, motor): só as posições.
    assert chat["motores"] == []


def test_alvo_do_motor_da_tela_chega_aos_insumos(chat, banco):
    assert _perguntar().status_code == 200
    assert _perguntar(alvo_motor="bl").status_code == 200
    assert chat["motores"] == ["tilt", "bl"]


def test_sem_carteira_nao_conversa(chat, banco, monkeypatch):
    monkeypatch.setattr(fluxo_chat, "posicoes", lambda _s, _a: None)
    monkeypatch.setattr(fluxo_chat, "insumos", lambda _s, _a, alvo_motor="tilt": None)
    out = cliente.get(ROTA_GET, params=LER).json()
    assert out["tem_posicoes"] is False and out["disponivel"] is False
    r = _perguntar()
    assert r.status_code == 503 and r.json()["detail"] == cpg.SEM_CARTEIRA
    assert "pergunta" not in chat


def test_leitura_que_falha_nao_derruba_e_nao_vaza(chat, banco, monkeypatch, caplog):
    def quebra():
        raise RuntimeError("segredo-do-banco")

    monkeypatch.setattr(cpg, "_carregar", quebra)
    caplog.set_level("WARNING", logger="api")
    out = cliente.get(ROTA_GET, params=LER)
    assert out.status_code == 200 and out.json()["tem_posicoes"] is False
    r = _perguntar()
    assert r.status_code == 503 and "segredo" not in r.text
    for reg in caplog.records:
        assert reg.exc_info is None
        assert "segredo" not in reg.getMessage()


def test_pergunta_usa_a_memoria_e_grava_pergunta_e_resposta(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "ok"}]
    r = _perguntar("Como está o risco?")
    assert r.status_code == 200
    assert r.json() == {"resposta": "resposta a Como está o risco?",
                        "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    assert set(chat["insumos"]) == CHAVES_CONTEXTO
    assert list(chat["df"]["symbol"]) == ["AAAA3", "CCCC11", "USAA"]
    assert chat["anterior"] == [{"role": "user", "content": "antes"},
                                {"role": "assistant", "content": "ok"}]
    assert chat["contexto"] == "CONTEXTO" and chat["avaliacoes"] == {"AAAA3": {}}
    assert chat["interativo"] is True
    assert banco["conversas"][CHAVE][-2:] == [
        {"role": "user", "content": "Como está o risco?"},
        {"role": "assistant", "content": "resposta a Como está o risco?"}]
    assert set(banco["uids"]) == {DONO}


def test_falha_do_provedor_nao_grava_e_nao_vaza_detalhe(chat, banco, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("segredo-do-provedor")

    monkeypatch.setattr(fluxo_chat, "responder", quebra)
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
    assert cliente.get(ROTA_GET, params=LER).json()["disponivel"] is False
    r = _perguntar()
    assert r.status_code == 503 and r.json()["detail"] == fluxo.SEM_PROVEDOR
    assert "pergunta" not in chat and chat["motores"] == []


def test_carteira_que_mudou_nao_responde(chat, banco, monkeypatch):
    """A tela mostra as posições da leitura; se as carteiras mudaram, o chat não
    responde sobre o patrimônio errado nem troca de conversa."""
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"}]
    outra = _df(("AAAA3", "FFFF11"))
    monkeypatch.setattr(fluxo_chat, "posicoes", lambda _s, _a: outra)
    monkeypatch.setattr(fluxo_chat, "insumos",
                        lambda _s, _a, alvo_motor="tilt": _insumos(outra))
    out = cliente.get(ROTA_GET, params=LER).json()
    assert out["tem_posicoes"] is True and out["disponivel"] is False
    assert out["mensagem_indisponivel"] == cpg.CARTEIRA_MUDOU
    r = _perguntar()
    assert r.status_code == 503 and r.json()["detail"] == cpg.CARTEIRA_MUDOU
    assert "pergunta" not in chat
    assert banco["conversas"] == {CHAVE: [{"role": "user", "content": "antes"}]}


@pytest.mark.parametrize("alocacao", [
    {"targets": {}, "total_brl": 2000.0},
    {"targets": {"acoes_br": 0.5}},
    {"targets": {}, "renda_fixa": 0.1},
])
def test_alocacao_que_mudou_com_os_mesmos_ativos_nao_responde(chat, banco, monkeypatch,
                                                            alocacao):
    """Mesmos ativos, mesma conversa (o histórico fica), mas outro alvo, total ou
    renda fixa: a pergunta não é respondida com números que a tela não mostra."""
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"}]
    monkeypatch.setattr(cpg, "_carregar", lambda: ({"b3": "snap"}, alocacao))
    out = cliente.get(ROTA_GET, params=LER).json()
    assert out["disponivel"] is False and out["mensagem_indisponivel"] == cpg.CARTEIRA_MUDOU
    r = _perguntar()
    assert r.status_code == 503 and r.json()["detail"] == cpg.CARTEIRA_MUDOU
    assert "pergunta" not in chat
    assert banco["conversas"] == {CHAVE: [{"role": "user", "content": "antes"}]}


def test_peso_que_mudou_com_os_mesmos_ativos_nao_responde(chat, banco, monkeypatch):
    pesos = _df().assign(weight_global=[0.5, 0.25, 0.25])
    assert fluxo_chat.chave_conversa(pesos) == CHAVE
    monkeypatch.setattr(fluxo_chat, "posicoes", lambda _s, _a: pesos)
    monkeypatch.setattr(fluxo_chat, "insumos",
                        lambda _s, _a, alvo_motor="tilt": _insumos(pesos))
    assert cliente.get(ROTA_GET, params=LER).json()["mensagem_indisponivel"] == cpg.CARTEIRA_MUDOU
    r = _perguntar()
    assert r.status_code == 503 and r.json()["detail"] == cpg.CARTEIRA_MUDOU
    assert "pergunta" not in chat and banco["conversas"] == {}


def test_versao_ignora_a_ordem_das_linhas():
    assert fluxo_chat.versao_tela(_df(), {}, None, None) == fluxo_chat.versao_tela(
        _df().iloc[::-1], {}, None, None)


def test_limpar_apaga_so_a_conversa_mostrada_sem_remontar(chat, banco, monkeypatch):
    def quebra():
        raise RuntimeError("carteiras fora do ar")

    monkeypatch.setattr(cpg, "_carregar", quebra)
    outra = "outra:conversa"
    banco["conversas"][CHAVE] = [{"role": "user", "content": "x"}]
    banco["conversas"][outra] = [{"role": "user", "content": "y"}]
    r = cliente.post(ROTA_LIMPAR, json={"conversa": CHAVE}, headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert list(banco["conversas"]) == [outra]
    assert set(banco["uids"]) == {DONO}


def test_limpar_que_falha_avisa_em_vez_de_dizer_que_limpou(chat, banco, monkeypatch):
    def quebra(conversa, *, uid=None):
        raise RuntimeError("segredo-do-banco")

    monkeypatch.setattr(chat_repository, "clear", quebra)
    r = cliente.post(ROTA_LIMPAR, json={"conversa": CHAVE}, headers=COM_TOKEN)
    assert r.status_code == 503
    assert r.json()["detail"] == fluxo.MEMORIA_INDISPONIVEL
    assert "segredo" not in r.text


@pytest.mark.parametrize("corpo", [
    {}, {"conversa": "portfolio_global:xyz"}, {"conversa": "portfolio_b3:" + "a" * 24},
    {"conversa": CHAVE, "user_id": "outro"},
])
def test_limpar_recusa_corpo_fora_do_contrato(chat, banco, corpo):
    banco["conversas"]["portfolio_b3:" + "a" * 24] = [{"role": "user", "content": "y"}]
    r = cliente.post(ROTA_LIMPAR, json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert list(banco["conversas"]) == ["portfolio_b3:" + "a" * 24]


# -- mesma regra do Streamlit ----------------------------------------------------------

def test_mesma_chave_e_mesmo_fluxo_do_streamlit():
    import views.portfolio_global as view
    fonte = inspect.getsource(view._painel_chat)
    assert "fluxo_chat.chave_conversa(" in fonte
    assert "fluxo_chat.contexto(" in fonte and "fluxo_chat.responder(" in fonte
    import re
    assert re.fullmatch(cpg.CONVERSA, CHAVE)


def test_insumos_sao_os_parametros_do_contexto():
    params = set(inspect.signature(fluxo_chat.contexto).parameters) - {"df", "pergunta"}
    assert params == CHAVES_CONTEXTO


def test_api_do_chat_nao_grava_carteira_nem_registra_lacuna():
    fonte = inspect.getsource(cpg)
    for nome in ("registrar_lacuna", "aviso_lacuna", "detalhe_tecnico",
                 "registrar_limitacoes", "falha_de_acao", "save_allocation_targets",
                 "salvar", "restore"):
        assert f"{nome}(" not in fonte, nome
    assert "import streamlit" not in fonte


def test_get_leva_o_aviso_da_ia_gratuita(chat, banco, monkeypatch):
    from core import llm_b3
    monkeypatch.setattr(llm_b3, "aviso_ia_gratuita", lambda: "AVISO")
    out = cliente.get(ROTA_GET, params=LER).json()
    assert out["disponivel"] is True and out["aviso_ia"] == "AVISO"
