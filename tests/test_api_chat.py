"""Chat da carteira na API web (etapa 8). Dado sintético; LLM e banco simulados.

Confere as travas da única escrita da API (token, origem, corpo), a identidade
do servidor, o histórico gravado só no sucesso e que a regra é a mesma do
Streamlit (``core.chat_carteira_fluxo``).
"""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import api.chat_payload as cp
import api.inteligencia_payload as ip
from api import main, seguranca_escrita
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN, exigir_token
from core import chat_carteira_fluxo as fluxo
from core import chat_repository, llm_b3

cliente = TestClient(app, base_url="http://127.0.0.1")
ORIGEM = {"Origin": "http://127.0.0.1:5173"}
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "dono-sintetico"
CARTEIRA = {"posicoes": [{"ticker": "AAAA3"}, {"ticker": "CCCC11"}]}
CHAVE = fluxo.chave_da_conversa("geral", ["AAAA3", "CCCC11"])
LLM_DISPONIVEL_REAL = cp._llm_disponivel


@pytest.fixture(autouse=True)
def _sem_pendentes(monkeypatch):
    """Turnos pendentes moram no processo: cada teste começa do zero."""
    monkeypatch.setattr(cp, "_pendentes", {})


@pytest.fixture
def banco(monkeypatch):
    """Repositório em memória que registra quem gravou o quê."""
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
    """Carteira, provedor e fluxo simulados; devolve o que o fluxo recebeu."""
    visto: dict = {}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cp, "_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(cp, "_proventos", lambda: {"sintetico": True})
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)

    def contexto_geral(carteira, proventos, posicoes, pergunta, *, valores_reais=False):
        visto.update(carteira=carteira, proventos=proventos, pergunta=pergunta,
                     valores_reais=valores_reais)
        return "CONTEXTO"

    def vereditos(carteira, posicoes, analisar):
        visto["analisar"] = analisar
        return lambda pergunta: ("VEREDITO", {"AAAA3": {}})

    def responder(classe, contexto, anterior, pergunta, avaliacoes, *, chat=None):
        visto.update(classe=classe, contexto=contexto, anterior=list(anterior),
                     avaliacoes=avaliacoes, interativo=llm_b3._sessao_interativa())
        return f"resposta a {pergunta}", "aviso sintético"

    monkeypatch.setattr(fluxo, "contexto_geral", contexto_geral)
    monkeypatch.setattr(fluxo, "vereditos_da_carteira", vereditos)
    monkeypatch.setattr(fluxo, "responder", responder)
    return visto


def _perguntar(texto="Como está a concentração?", **extra):
    return cliente.post("/api/chat/carteira/geral/mensagem",
                        json={"pergunta": texto, **extra}, headers=COM_TOKEN)


# -- travas da escrita ------------------------------------------------------------

def test_token_so_sai_para_a_origem_local():
    ok = cliente.get("/api/chat/token", headers=ORIGEM)
    assert ok.status_code == 200
    assert ok.json() == {"cabecalho": CABECALHO, "token": TOKEN}
    assert cliente.get("/api/chat/token").status_code == 403
    fora = cliente.get("/api/chat/token", headers={"Origin": "https://site-qualquer.example"})
    assert fora.status_code == 403
    assert TOKEN not in fora.text


def test_post_sem_token_ou_com_token_errado_leva_403(chat, banco):
    corpo = {"pergunta": "oi"}
    for cabecalhos in ({}, {CABECALHO: "errado"}, {CABECALHO: ""}):
        for rota in ("/api/chat/carteira/geral/mensagem", "/api/chat/carteira/geral/limpar"):
            r = cliente.post(rota, json=corpo, headers=cabecalhos)
            assert r.status_code == 403
            assert r.json() == {"detail": seguranca_escrita.RECUSADO}
    assert banco["conversas"] == {}
    assert "classe" not in chat


def test_preflight_libera_o_cabecalho_do_token_so_para_o_vite():
    pedido = {"Access-Control-Request-Method": "POST",
              "Access-Control-Request-Headers": f"content-type,{CABECALHO.lower()}"}
    ok = cliente.options("/api/chat/carteira/geral/mensagem", headers={**ORIGEM, **pedido})
    assert ok.status_code == 200
    assert ok.headers.get("access-control-allow-origin") == ORIGEM["Origin"]
    fora = cliente.options("/api/chat/carteira/geral/mensagem",
                           headers={"Origin": "https://site-qualquer.example", **pedido})
    assert "access-control-allow-origin" not in fora.headers


def test_host_estranho_nao_escreve(chat, banco):
    r = cliente.post("/api/chat/carteira/geral/mensagem", json={"pergunta": "oi"},
                     headers={**COM_TOKEN, "Host": "evil.example"})
    assert r.status_code == 400
    assert banco["conversas"] == {}


@pytest.mark.parametrize("corpo", [
    {"pergunta": ""},
    {"pergunta": "   "},
    {"pergunta": "x" * 4001},
    {"pergunta": "oi", "user_id": "outro"},
    {"pergunta": "oi", "valores_reais": "talvez"},
    {},
])
def test_corpo_invalido_leva_422_sem_chamar_a_llm(chat, banco, corpo):
    r = cliente.post("/api/chat/carteira/geral/mensagem", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert "classe" not in chat
    assert banco["conversas"] == {}


def test_toda_rota_que_escreve_mora_em_api_chat_e_exige_o_token():
    """A API só lê, salvo o histórico dos chats: um POST novo fora disso falha aqui."""
    escritas = []
    for roteador in main.ROTEADORES:
        for rota in roteador.routes:
            metodos = set(getattr(rota, "methods", set())) - {"GET", "HEAD", "OPTIONS"}
            if not metodos:
                continue
            escritas.append(rota.path)
            assert metodos == {"POST"}, rota.path
            assert rota.path.startswith("/api/chat/"), rota.path
            chamadas = [d.call for d in rota.dependant.dependencies]
            assert exigir_token in chamadas, rota.path
    assert sorted(escritas) == ["/api/chat/carteira/geral/limpar",
                                "/api/chat/carteira/geral/mensagem"]


# -- conversa ---------------------------------------------------------------------

def test_get_devolve_textos_do_fluxo_e_quantas_mensagens_lembra(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "msg-guardada"}]
    r = cliente.get("/api/chat/carteira/geral")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["titulo"] == "💬 Converse sobre sua carteira"
    assert corpo["sugestoes"] == list(fluxo.SUGESTOES["geral"])
    assert corpo["placeholder"] == fluxo.PLACEHOLDER["geral"]
    assert corpo["espera"] == fluxo.ESPERA
    assert corpo["disponivel"] is True and corpo["tem_posicoes"] is True
    assert corpo["lembradas"] == 2 and corpo["aviso_memoria"] is None
    assert corpo["rotulo_reais"] == fluxo.rotulo_reais("geral")[0]
    titulo, texto = fluxo.cartao("geral", 2, True)
    assert corpo["cartao"]["reais"] == {"titulo": titulo, "texto": texto}
    # Como no Streamlit, a memória vai à LLM, mas não volta para a tela.
    assert "msg-guardada" not in r.text
    assert banco["uids"] == [DONO]


def test_get_sem_provedor_ou_sem_posicoes(chat, banco, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    corpo = cliente.get("/api/chat/carteira/geral").json()
    assert corpo["disponivel"] is False
    assert corpo["mensagem_indisponivel"] == fluxo.SEM_PROVEDOR

    monkeypatch.setattr(cp, "_carteira", lambda: {"posicoes": []})
    corpo = cliente.get("/api/chat/carteira/geral").json()
    assert corpo["tem_posicoes"] is False and corpo["lembradas"] == 0


def test_pergunta_usa_a_memoria_e_grava_pergunta_e_resposta(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antes"},
                                 {"role": "assistant", "content": "msg-guardada"}]
    r = _perguntar("E o próximo aporte?", valores_reais=True)
    assert r.status_code == 200
    assert r.json() == {"resposta": "resposta a E o próximo aporte?",
                        "aviso_ancoragem": "aviso sintético",
                        "aviso_memoria": None, "lembradas": 4}
    assert chat["classe"] == "geral"
    assert chat["valores_reais"] is True
    assert chat["carteira"] is CARTEIRA
    assert chat["proventos"] == {"sintetico": True}
    assert chat["contexto"].startswith("CONTEXTO")
    assert chat["avaliacoes"] == {"AAAA3": {}}
    assert chat["anterior"] == [{"role": "user", "content": "antes"},
                                {"role": "assistant", "content": "msg-guardada"}]
    # A análise lembrada da Inteligência, não uma cópia.
    assert chat["analisar"] is ip._analisar
    assert banco["conversas"][CHAVE][-2:] == [
        {"role": "user", "content": "E o próximo aporte?"},
        {"role": "assistant", "content": "resposta a E o próximo aporte?"}]
    assert set(banco["uids"]) == {DONO}


def test_reais_desmarcados_por_padrao(chat, banco):
    assert _perguntar().status_code == 200
    assert chat["valores_reais"] is False


def test_falha_do_provedor_nao_grava_e_nao_vaza_detalhe(chat, banco, monkeypatch, caplog):
    def quebra(*a, **k):
        raise RuntimeError("detalhe-secreto-do-provedor")
    monkeypatch.setattr(fluxo, "responder", quebra)
    r = _perguntar()
    assert r.status_code == 503
    assert r.json() == {"detail": fluxo.FALHA_RESPOSTA}
    assert "detalhe-secreto" not in r.text
    assert banco["conversas"] == {}


def test_sem_provedor_nao_chama_a_llm(chat, banco, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    r = _perguntar()
    assert r.status_code == 503
    assert r.json() == {"detail": fluxo.SEM_PROVEDOR}
    assert "classe" not in chat


def test_sem_dono_configurado_nao_le_nem_grava(chat, banco, monkeypatch):
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=""))
    assert _perguntar().status_code == 503
    assert cliente.get("/api/chat/carteira/geral").status_code == 503
    assert banco["uids"] == []


def test_leitura_da_memoria_falhou_responde_mas_nao_grava_por_cima(chat, banco, monkeypatch):
    def quebra(conversa, *, uid=None):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(chat_repository, "load", quebra)
    banco["conversas"][CHAVE] = [{"role": "user", "content": "guardada"}]
    r = _perguntar()
    assert r.status_code == 200
    assert r.json()["aviso_memoria"] == fluxo.MEMORIA_INDISPONIVEL
    assert banco["conversas"][CHAVE] == [{"role": "user", "content": "guardada"}]


def test_gravacao_que_falha_ainda_entrega_a_resposta(chat, banco, monkeypatch):
    def quebra(conversa, mensagens, *, uid=None):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(chat_repository, "save", quebra)
    r = _perguntar()
    assert r.status_code == 200
    assert r.json()["resposta"] == "resposta a Como está a concentração?"
    assert r.json()["aviso_memoria"] == fluxo.MEMORIA_INDISPONIVEL


def test_limpar_apaga_so_a_conversa_da_carteira(chat, banco):
    banco["conversas"][CHAVE] = [{"role": "user", "content": "x"}]
    banco["conversas"]["outra:conversa"] = [{"role": "user", "content": "y"}]
    r = cliente.post("/api/chat/carteira/geral/limpar", headers=COM_TOKEN)
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert CHAVE not in banco["conversas"]
    assert "outra:conversa" in banco["conversas"]
    assert set(banco["uids"]) == {DONO}


def test_mesma_chave_de_conversa_do_streamlit():
    """A web continua a conversa do Streamlit: mesmo prefixo, mesma assinatura."""
    from core.chat_memory import conversation_key
    assinatura = fluxo.assinatura("geral", fluxo.tickers_presentes(["CCCC11", "AAAA3"]))
    assert CHAVE == conversation_key("chat_carteira", assinatura)
    fonte = inspect.getsource(cp)
    assert "fluxo.chave_da_conversa(CLASSE" in fonte


# -- achados da revisão do PR #901 ----------------------------------------------

def test_pedido_da_web_conta_como_quem_esta_na_tela(chat, banco, monkeypatch):
    """O Claude atende quem está na tela: o pedido da web também, o lote não."""
    monkeypatch.setattr(llm_b3, "_get_anthropic_client", lambda: object())
    for nome in ("_get_openrouter_client", "_get_openai_client", "_get_gemini_client"):
        monkeypatch.setattr(llm_b3, nome, lambda: None)
    monkeypatch.setattr(cp, "_llm_disponivel", LLM_DISPONIVEL_REAL)
    assert llm_b3.llm_disponivel() is False  # fora do pedido, nada muda
    assert cliente.get("/api/chat/carteira/geral").json()["disponivel"] is True
    assert _perguntar().status_code == 200
    assert chat["interativo"] is True
    assert llm_b3._sessao_interativa() is False  # a marca não vaza da requisição


def test_log_de_falha_nao_leva_a_conversa(chat, banco, monkeypatch, caplog):
    """A exceção do banco carrega os parâmetros do SQL: só a classe vai ao log."""
    def quebra_save(conversa, mensagens, *, uid=None):
        raise RuntimeError(f"parametros {mensagens}")

    def quebra_load(conversa, *, uid=None):
        raise RuntimeError("parametros conteudo-privado")

    def quebra_clear(conversa, *, uid=None):
        raise RuntimeError("parametros conteudo-privado")

    caplog.set_level("WARNING", logger="api")
    monkeypatch.setattr(chat_repository, "save", quebra_save)
    assert _perguntar("conteudo-privado").status_code == 200
    monkeypatch.setattr(chat_repository, "load", quebra_load)
    assert _perguntar("conteudo-privado").status_code == 200
    monkeypatch.setattr(chat_repository, "clear", quebra_clear)
    cliente.post("/api/chat/carteira/geral/limpar", headers=COM_TOKEN)
    registros = [r for r in caplog.records if r.name == "api"]
    assert registros, "a falha precisa ser registrada"
    for r in registros:
        assert r.exc_info is None
        assert "conteudo-privado" not in r.getMessage()
        assert "RuntimeError" in r.getMessage()


def test_gravacao_que_falha_nao_esquece_a_conversa_desta_visita(chat, banco, monkeypatch):
    falhar = {"save": True}
    salvar = chat_repository.save

    def save(conversa, mensagens, *, uid=None):
        if falhar["save"]:
            raise RuntimeError("banco fora")
        salvar(conversa, mensagens, uid=uid)

    monkeypatch.setattr(chat_repository, "save", save)
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antiga"}]
    assert _perguntar("primeira").status_code == 200
    assert _perguntar("segunda").status_code == 200
    assert chat["anterior"] == [
        {"role": "user", "content": "antiga"},
        {"role": "user", "content": "primeira"},
        {"role": "assistant", "content": "resposta a primeira"}]
    falhar["save"] = False
    r = _perguntar("terceira")
    assert r.json()["aviso_memoria"] is None
    assert [m["content"] for m in banco["conversas"][CHAVE]] == [
        "antiga", "primeira", "resposta a primeira", "segunda", "resposta a segunda",
        "terceira", "resposta a terceira"]
    assert cp._pendentes == {}


def test_leitura_que_falha_nao_esquece_e_nao_duplica(chat, banco, monkeypatch):
    falhar = {"load": True}
    ler = chat_repository.load

    def load(conversa, *, uid=None):
        if falhar["load"]:
            raise RuntimeError("banco fora")
        return ler(conversa, uid=uid)

    monkeypatch.setattr(chat_repository, "load", load)
    banco["conversas"][CHAVE] = [{"role": "user", "content": "antiga"}]
    assert _perguntar("primeira").status_code == 200
    assert _perguntar("segunda").status_code == 200
    assert chat["anterior"] == [{"role": "user", "content": "primeira"},
                                {"role": "assistant", "content": "resposta a primeira"}]
    assert banco["conversas"][CHAVE] == [{"role": "user", "content": "antiga"}]
    assert cliente.get("/api/chat/carteira/geral").json()["lembradas"] == 4
    falhar["load"] = False
    assert _perguntar("terceira").status_code == 200
    assert [m["content"] for m in banco["conversas"][CHAVE]] == [
        "antiga", "primeira", "resposta a primeira", "segunda", "resposta a segunda",
        "terceira", "resposta a terceira"]


def test_limpar_tambem_esquece_os_turnos_pendentes(chat, banco, monkeypatch):
    def quebra(conversa, mensagens, *, uid=None):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(chat_repository, "save", quebra)
    assert _perguntar("primeira").status_code == 200
    assert cliente.post("/api/chat/carteira/geral/limpar", headers=COM_TOKEN).status_code == 200
    assert _perguntar("segunda").status_code == 200
    assert chat["anterior"] == []


def test_limpar_que_falha_mantem_os_turnos_pendentes(chat, banco, monkeypatch):
    def quebra_save(conversa, mensagens, *, uid=None):
        raise RuntimeError("banco fora")

    def quebra_clear(conversa, *, uid=None):
        raise RuntimeError("banco fora")

    monkeypatch.setattr(chat_repository, "save", quebra_save)
    monkeypatch.setattr(chat_repository, "clear", quebra_clear)
    assert _perguntar("primeira").status_code == 200
    assert cliente.post("/api/chat/carteira/geral/limpar", headers=COM_TOKEN).status_code == 503
    assert _perguntar("segunda").status_code == 200
    assert [m["content"] for m in chat["anterior"]] == ["primeira", "resposta a primeira"]
