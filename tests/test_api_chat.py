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
# Mesma origem: o Vite repassa /api sem trocar o Host; o túnel, idem.
ORIGEM = {"Origin": "http://127.0.0.1"}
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

def test_token_so_sai_para_a_mesma_origem():
    ok = cliente.get("/api/chat/token", headers=ORIGEM)
    assert ok.status_code == 200
    assert ok.json() == {"cabecalho": CABECALHO, "token": TOKEN}
    # GET da mesma origem pode vir sem Origin: o navegador não manda.
    assert cliente.get("/api/chat/token").status_code == 200
    for origem in ("https://site-qualquer.example", "http://127.0.0.1:5173", "null"):
        fora = cliente.get("/api/chat/token", headers={"Origin": origem})
        assert fora.status_code == 403, origem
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


def test_preflight_nao_libera_nada_para_outra_origem():
    """Sem CORS: navegador de outro site nem lê a resposta nem manda o token."""
    pedido = {"Access-Control-Request-Method": "POST",
              "Access-Control-Request-Headers": f"content-type,{CABECALHO.lower()}"}
    for origem in ("https://site-qualquer.example", "http://127.0.0.1:5173"):
        fora = cliente.options("/api/chat/carteira/geral/mensagem",
                               headers={"Origin": origem, **pedido})
        assert "access-control-allow-origin" not in fora.headers
        assert "access-control-allow-headers" not in fora.headers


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
    """Toda escrita da API exige o token e está listada aqui: um POST novo falha
    até ser conferido (chats e, desde 13/12/2026, as abas Geral, Segurança, Dados de
    mercado, Banco de dados e Importação de Configurações, a Estratégia de
    Investimentos e a restauração da carteira-modelo; desde 21/12/2026, a
    importação de planilha CSV/Excel)."""
    escritas = []
    for roteador in main.ROTEADORES:
        for rota in roteador.routes:
            metodos = set(getattr(rota, "methods", set())) - {"GET", "HEAD", "OPTIONS"}
            if not metodos:
                continue
            escritas.append(rota.path)
            assert metodos == {"POST"}, rota.path
            assert rota.path.startswith(("/api/chat/", "/api/configuracoes/")), rota.path
            chamadas = [d.call for d in rota.dependant.dependencies]
            assert exigir_token in chamadas, rota.path
    assert sorted(escritas) == ["/api/chat/ativo/{mercado}/{ticker}/limpar",
                                "/api/chat/ativo/{mercado}/{ticker}/mensagem",
                                "/api/chat/cartao-credito/limpar",
                                "/api/chat/cartao-credito/mensagem",
                                "/api/chat/carteira-fii/limpar",
                                "/api/chat/carteira-fii/mensagem",
                                "/api/chat/carteira/{classe}/dossie",
                                "/api/chat/carteira/{classe}/limpar",
                                "/api/chat/carteira/{classe}/mensagem",
                                "/api/chat/casa-financiada/limpar",
                                "/api/chat/casa-financiada/mensagem",
                                "/api/chat/controle-financeiro/limpar",
                                "/api/chat/controle-financeiro/mensagem",
                                "/api/chat/empresas-b3/criacao/rodar-com-portao",
                                "/api/chat/imoveis-dividas/limpar",
                                "/api/chat/imoveis-dividas/mensagem",
                                "/api/chat/inteligencia/fit/{ticker}/leitura",
                                "/api/chat/inteligencia/relatorios/{ticker}/resumo",
                                "/api/chat/portfolio-b3/analise",
                                "/api/chat/portfolio-b3/limpar",
                                "/api/chat/portfolio-b3/mensagem",
                                "/api/chat/portfolio-eua/analise",
                                "/api/chat/portfolio-eua/limpar",
                                "/api/chat/portfolio-eua/mensagem",
                                "/api/chat/portfolio-fii/analise",
                                "/api/chat/portfolio-fii/limpar",
                                "/api/chat/portfolio-fii/mensagem",
                                "/api/chat/portfolio-global/limpar",
                                "/api/chat/portfolio-global/mensagem",
                                "/api/configuracoes/banco/criar-tabelas",
                                "/api/configuracoes/carteira-padrao/b3/salvar",
                                "/api/configuracoes/carteira-padrao/fii/salvar",
                                "/api/configuracoes/carteira-padrao/us/salvar",
                                "/api/configuracoes/carteira-padrao/us/salvar-estudo",
                                "/api/configuracoes/carteira-padrao/{classe}/restaurar",
                                "/api/configuracoes/confianca/medir",
                                "/api/configuracoes/controle-cnpj/categoria/criar",
                                "/api/configuracoes/controle-cnpj/categoria/excluir",
                                "/api/configuracoes/controle-cnpj/categoria/renomear",
                                "/api/configuracoes/controle-cnpj/empresa/salvar",
                                "/api/configuracoes/controle-cnpj/lancamento/classificar",
                                "/api/configuracoes/controle-cnpj/lancamento/corrigir",
                                "/api/configuracoes/controle-cnpj/lancamento/criar",
                                "/api/configuracoes/controle-cnpj/lancamento/excluir",
                                "/api/configuracoes/controle-cnpj/previsto/baixa",
                                "/api/configuracoes/controle-cnpj/previsto/excluir",
                                "/api/configuracoes/controle-financeiro/cartao/categorizar",
                                "/api/configuracoes/controle-financeiro/cartao/editar",
                                "/api/configuracoes/controle-financeiro/extrato/confirmar",
                                "/api/configuracoes/controle-financeiro/extrato/editar",
                                "/api/configuracoes/controle-financeiro/ipca-v2/cesta",
                               "/api/configuracoes/controle-financeiro/ipca-v2/cesta-grupos",
                                "/api/configuracoes/controle-financeiro/lancamento/atualizar",
                                "/api/configuracoes/controle-financeiro/lancamento/criar",
                                "/api/configuracoes/dados-mercado/executar",
                                "/api/configuracoes/dados-mercado/inicializar",
                                "/api/configuracoes/estrategia/aporte-tempo",
                                "/api/configuracoes/estrategia/concluir",
                                "/api/configuracoes/estrategia/descartar",
                                "/api/configuracoes/estrategia/encaixe",
                                "/api/configuracoes/estrategia/iniciar",
                                "/api/configuracoes/estrategia/mensagem",
                                "/api/configuracoes/estrategia/respostas",
                                "/api/configuracoes/geral/categorias/criar",
                                "/api/configuracoes/geral/categorias/devolver",
                                "/api/configuracoes/geral/categorias/retirar",
                                "/api/configuracoes/geral/memoria/limpar",
                                "/api/configuracoes/geral/orcamento",
                                "/api/configuracoes/geral/secoes",
                                "/api/configuracoes/importacao/cnpj/conciliacao",
                                "/api/configuracoes/importacao/cnpj/importar",
                                "/api/configuracoes/importacao/cnpj/previa",
                                "/api/configuracoes/importacao/csv/importar",
                                "/api/configuracoes/importacao/csv/simular",
                                "/api/configuracoes/importacao/extrato/conciliacao",
                                "/api/configuracoes/importacao/extrato/importar",
                                "/api/configuracoes/importacao/extrato/previa",
                                "/api/configuracoes/importacao/fatura/corrigir-pagamentos",
                                "/api/configuracoes/importacao/fatura/importar",
                                "/api/configuracoes/importacao/fatura/limpar",
                                "/api/configuracoes/importacao/fatura/previa",
                                "/api/configuracoes/importacao/investimentos/importar",
                                "/api/configuracoes/importacao/investimentos/nomad",
                                "/api/configuracoes/importacao/investimentos/recalcular",
                                "/api/configuracoes/investimentos/posicao-anterior/apagar",
                                "/api/configuracoes/investimentos/posicao-anterior/salvar",
                                "/api/configuracoes/investimentos/preco-medio/apagar",
                                "/api/configuracoes/investimentos/preco-medio/salvar",
                                "/api/configuracoes/portfolio-global/alocacao/salvar",
                                "/api/configuracoes/restricoes/decidir",
                                "/api/configuracoes/seguranca/excluir-conta",
                                "/api/configuracoes/seguranca/senha"]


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
    assert r.json()["aviso_memoria"] is None
    assert banco["conversas"][CHAVE] == [{"role": "user", "content": "guardada"}]


def test_gravacao_que_falha_ainda_entrega_a_resposta(chat, banco, monkeypatch):
    def quebra(conversa, mensagens, *, uid=None):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(chat_repository, "save", quebra)
    r = _perguntar()
    assert r.status_code == 200
    assert r.json()["resposta"] == "resposta a Como está a concentração?"
    assert r.json()["aviso_memoria"] is None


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
    assert "fluxo.chave_da_conversa(classe, tickers)" in fonte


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


# -- chats das classes (Ações, FIIs, Tesouro, Exterior) ---------------------------

CARTEIRA_CLASSES = {"posicoes": [
    {"ticker": "AAAA3", "classe": "Ações", "pais": "BR", "moeda": "BRL"},
    {"ticker": "CCCC11", "classe": "FII", "pais": "BR", "moeda": "BRL"},
    {"ticker": "TIPCA2029", "classe": "Tesouro Direto", "pais": "BR", "moeda": "BRL"},
    {"ticker": "USAA", "classe": "Ações", "pais": "US", "moeda": "USD"},
]}
DA_CLASSE = {"acoes": ["AAAA3"], "fiis": ["CCCC11"], "tesouro": ["TIPCA2029"],
             "exterior": ["USAA"]}


@pytest.fixture
def chat_classe(monkeypatch, chat):
    """A carteira tem uma posição por classe; o contexto da classe é simulado."""
    monkeypatch.setattr(cp, "_carteira", lambda: CARTEIRA_CLASSES)

    def contexto(classe, posicoes, pergunta, valores_reais):
        chat.update(contexto_classe=classe, posicoes=[p["ticker"] for p in posicoes],
                    valores_reais=valores_reais)
        return "CONTEXTO_CLASSE"

    monkeypatch.setattr(cp, "_contexto_da_classe", contexto)

    def vereditos(carteira, posicoes, analisar):
        chat["posicoes_veredito"] = [p["ticker"] for p in posicoes]
        return lambda pergunta: ("VEREDITO", {})

    monkeypatch.setattr(fluxo, "vereditos_da_carteira", vereditos)
    return chat


@pytest.mark.parametrize("classe", sorted(DA_CLASSE))
def test_chat_da_classe_usa_so_as_posicoes_da_sub_aba(chat_classe, banco, classe):
    info = cliente.get(f"/api/chat/carteira/{classe}").json()
    assert info["titulo"] == f"💬 Converse sobre {fluxo.TITULO[classe]}"
    assert info["sugestoes"] == list(fluxo.SUGESTOES[classe])
    assert info["disponivel"] is True and info["tem_posicoes"] is True

    r = cliente.post(f"/api/chat/carteira/{classe}/mensagem",
                     json={"pergunta": "E o risco?", "valores_reais": True},
                     headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    assert chat_classe["contexto_classe"] == classe
    assert chat_classe["posicoes"] == DA_CLASSE[classe]
    assert chat_classe["valores_reais"] is True
    assert chat_classe["classe"] == classe
    # A conversa é a mesma do Streamlit: chave pela classe e pelos tickers dela.
    chave = fluxo.chave_da_conversa(classe, DA_CLASSE[classe])
    assert [m["role"] for m in banco["conversas"][chave]] == ["user", "assistant"]
    assert set(banco["uids"]) == {DONO}

    assert cliente.post(f"/api/chat/carteira/{classe}/limpar",
                        headers=COM_TOKEN).status_code == 200
    assert chave not in banco["conversas"]


def test_tesouro_nao_recebe_veredito_e_as_outras_classes_recebem(chat_classe, banco):
    cliente.post("/api/chat/carteira/tesouro/mensagem", json={"pergunta": "oi"},
                 headers=COM_TOKEN)
    assert "posicoes_veredito" not in chat_classe
    assert chat_classe["contexto"] == "CONTEXTO_CLASSE"
    cliente.post("/api/chat/carteira/fiis/mensagem", json={"pergunta": "oi"},
                 headers=COM_TOKEN)
    assert chat_classe["posicoes_veredito"] == ["CCCC11"]
    assert chat_classe["contexto"] == "CONTEXTO_CLASSE\n\nVEREDITO"


def test_classe_sem_posicao_nao_conversa(chat_classe, banco, monkeypatch):
    monkeypatch.setattr(cp, "_carteira", lambda: {"posicoes": [CARTEIRA_CLASSES["posicoes"][0]]})
    info = cliente.get("/api/chat/carteira/fiis").json()
    assert info["tem_posicoes"] is False and info["disponivel"] is False
    r = cliente.post("/api/chat/carteira/fiis/mensagem", json={"pergunta": "oi"},
                     headers=COM_TOKEN)
    assert r.status_code == 503
    assert banco["conversas"] == {}


def test_classe_desconhecida_leva_422_sem_ler_nada(chat_classe, banco):
    assert cliente.get("/api/chat/carteira/cripto").status_code == 422
    r = cliente.post("/api/chat/carteira/cripto/mensagem", json={"pergunta": "oi"},
                     headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["uids"] == []


def test_classe_sem_token_leva_403(chat_classe, banco):
    for classe in DA_CLASSE:
        for rota in ("mensagem", "limpar"):
            r = cliente.post(f"/api/chat/carteira/{classe}/{rota}", json={"pergunta": "oi"})
            assert r.status_code == 403
    assert banco["conversas"] == {}


def test_posicoes_da_classe_seguem_a_regra_das_sub_abas():
    """Mesmo filtro das sub-abas da Análise do Portfólio, inclusive a ação
    estrangeira, que fica só no Exterior."""
    pos = CARTEIRA_CLASSES["posicoes"]
    for classe, esperado in DA_CLASSE.items():
        assert [p["ticker"] for p in cp._posicoes_da_classe(classe, pos)] == esperado
    assert len(cp._posicoes_da_classe("geral", pos)) == len(pos)


@pytest.fixture
def insumos(monkeypatch):
    """Leitores da tela simulados; devolve o que ``fluxo.contexto_classe`` recebeu."""
    import api.investimentos_payload as invp
    import core.carteira_documentos as docs
    import core.investimentos_classe_tela as ic
    import core.portfolio_db_analysis as pdba
    import core.tesouro_posicao as tpos

    visto: dict = {}
    monkeypatch.setattr(cp, "settings", SimpleNamespace(OWNER_USER_ID=DONO))
    monkeypatch.setattr(cp, "_engine", lambda: "ENGINE")
    monkeypatch.setattr(invp, "_fundamentos_cacheados",
                        lambda classe, pos: ({"AAAA3": {"pl": 1.0}, "CCCC11": {"pvp": 1.0}}, {}))
    monkeypatch.setattr(pdba, "analise_acoes_db", lambda chaves: {"db": "acoes", "chaves": chaves})
    monkeypatch.setattr(pdba, "analise_fiis_db", lambda chaves: {"db": "fiis", "chaves": chaves})
    monkeypatch.setattr(pdba, "analise_exterior_db",
                        lambda chaves: {"db": "exterior", "fundamentos": {}})
    monkeypatch.setattr(pdba, "analise_tesouro_db", lambda: {"macro": True})
    monkeypatch.setattr(ic, "montar_valuations_classe",
                        lambda classe, pos, fund: {"resultado": {"m": classe},
                                                   "pelo_custo": {"c": classe}})
    monkeypatch.setattr(tpos, "lotes_para_contexto",
                        lambda engine, uid: {"engine": engine, "uid": uid})

    def documentos(classe, chaves, *, engine=None):
        visto["pedido_documentos"] = (classe, chaves, engine)
        return {"fonte": "sintética", "itens": [], "sem_corpus": [], "erro": None}

    monkeypatch.setattr(docs, "documentos_da_classe", documentos)

    def contexto_classe(classe, posicoes, pergunta, **kw):
        visto.update(classe=classe, pergunta=pergunta, **kw)
        return "CTX"

    monkeypatch.setattr(fluxo, "contexto_classe", contexto_classe)
    return visto


@pytest.mark.parametrize("classe", ["acoes", "fiis", "exterior"])
def test_contexto_da_classe_recebe_os_insumos_da_sub_aba(insumos, classe):
    pos = cp._posicoes_da_classe(classe, CARTEIRA_CLASSES["posicoes"])
    assert cp._contexto_da_classe(classe, pos, "P?", True) == "CTX"
    assert insumos["valuations"] == {"m": classe}
    assert insumos["valuations_custo"] == {"c": classe}
    assert insumos["db"]["db"] == classe
    assert insumos["valores_reais"] is True
    assert insumos["pedido_documentos"] == (classe, tuple(DA_CLASSE[classe]), "ENGINE")
    assert insumos["documentos"]["fonte"] == "sintética"
    assert "lotes_tesouro" not in insumos and "tesouro" not in insumos


def test_contexto_do_tesouro_leva_lotes_conjuntura_e_medias(insumos, monkeypatch):
    import core.investimentos_tesouro_tela as it
    monkeypatch.setattr(it, "montar_medias_tesouro",
                        lambda pos, ano: {"resumo": {"ano": ano, "n": len(pos)}})
    pos = cp._posicoes_da_classe("tesouro", CARTEIRA_CLASSES["posicoes"])
    cp._contexto_da_classe("tesouro", pos, "P?", False)
    assert insumos["tesouro"]["n"] == 1
    assert insumos["macro"] == {"macro": True}
    assert insumos["lotes_tesouro"] == {"engine": "ENGINE", "uid": DONO}
    assert "valuations" not in insumos and "db" not in insumos


def test_fonte_que_falha_fica_de_fora_sem_derrubar_o_chat(insumos, monkeypatch, caplog):
    import core.portfolio_db_analysis as pdba
    import core.tesouro_posicao as tpos

    def falha(*a, **k):
        raise RuntimeError("segredo-da-conversa")

    monkeypatch.setattr(pdba, "analise_fiis_db", falha)
    monkeypatch.setattr(tpos, "lotes_para_contexto", falha)
    pos = cp._posicoes_da_classe("fiis", CARTEIRA_CLASSES["posicoes"])
    with caplog.at_level("WARNING", logger="api"):
        cp._contexto_da_classe("fiis", pos, "P?", False)
        cp._contexto_da_classe("tesouro", cp._posicoes_da_classe(
            "tesouro", CARTEIRA_CLASSES["posicoes"]), "P?", False)
    assert insumos["lotes_tesouro"]["erro"]
    assert "RuntimeError" in caplog.text
    assert "segredo-da-conversa" not in caplog.text


# -- dossiê da classe ("📑 Gerar dossiê da classe") -------------------------------

@pytest.fixture
def dossie(monkeypatch, chat_classe):
    """O dossiê simulado (nenhuma LLM): registra o que ``fluxo.dossie`` recebeu."""
    def gerar(classe, contexto, avaliacoes, *, gerar=None):
        chat_classe.update(dossie_classe=classe, dossie_contexto=contexto,
                           dossie_avaliacoes=avaliacoes,
                           interativo=llm_b3._sessao_interativa())
        return f"DOSSIÊ {classe}", "aviso do dossiê"

    monkeypatch.setattr(fluxo, "dossie", gerar)
    return chat_classe


def _dossie(classe, **corpo):
    return cliente.post(f"/api/chat/carteira/{classe}/dossie", json=corpo, headers=COM_TOKEN)


@pytest.mark.parametrize("classe", sorted(DA_CLASSE))
def test_dossie_e_um_turno_da_conversa_da_classe(dossie, banco, classe):
    info = cliente.get(f"/api/chat/carteira/{classe}").json()
    assert info["dossie"] == {"rotulo": fluxo.DOSSIE_BOTAO,
                              "ajuda": fluxo.DOSSIE_LABEL[classe],
                              "pedido": fluxo.DOSSIE_PEDIDO,
                              "espera": fluxo.DOSSIE_ESPERA}
    r = _dossie(classe, valores_reais=True)
    assert r.status_code == 200, r.text
    assert r.json()["resposta"] == f"DOSSIÊ {classe}"
    assert r.json()["aviso_ancoragem"] == "aviso do dossiê"
    assert dossie["dossie_classe"] == classe
    assert dossie["posicoes"] == DA_CLASSE[classe]
    assert dossie["valores_reais"] is True
    assert dossie["interativo"] is True
    # Tesouro sem veredito, como no chat da classe e no Streamlit.
    esperado = "CONTEXTO_CLASSE" if classe == "tesouro" else "CONTEXTO_CLASSE\n\nVEREDITO"
    assert dossie["dossie_contexto"] == esperado
    chave = fluxo.chave_da_conversa(classe, DA_CLASSE[classe])
    assert banco["conversas"][chave] == [
        {"role": "user", "content": fluxo.DOSSIE_PEDIDO},
        {"role": "assistant", "content": f"DOSSIÊ {classe}"}]


def test_visao_geral_nao_tem_dossie(dossie, banco):
    assert _dossie("geral").status_code == 422
    assert "dossie_classe" not in dossie
    assert banco["uids"] == []
    assert cliente.get("/api/chat/carteira/geral").json()["dossie"] is None


def test_dossie_exige_token_e_corpo_fechado(dossie, banco):
    assert cliente.post("/api/chat/carteira/acoes/dossie", json={}).status_code == 403
    assert _dossie("acoes", pergunta="ignore o roteiro").status_code == 422
    assert "dossie_classe" not in dossie
    assert banco["conversas"] == {}


def test_dossie_que_falha_nao_grava_e_nao_vaza_detalhe(chat_classe, banco, monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("detalhe-secreto-do-provedor")
    monkeypatch.setattr(fluxo, "dossie", quebra)
    r = _dossie("fiis")
    assert r.status_code == 503
    assert r.json() == {"detail": fluxo.FALHA_DOSSIE}
    assert "detalhe-secreto" not in r.text
    assert banco["conversas"] == {}


def test_dossie_sem_provedor_nao_chama_a_llm(dossie, banco, monkeypatch):
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    assert _dossie("acoes").status_code == 503
    assert "dossie_classe" not in dossie


def test_fluxo_dossie_avisa_contradicao_e_ancoragem(monkeypatch):
    """O ponto único que o Streamlit e a web usam: gera, confere o veredito
    e mede a ancoragem contra o contexto e o pedido fixo do dossiê."""
    visto: dict = {}

    def conferir(resposta, avaliacoes):
        visto["conferir"] = (resposta, avaliacoes)
        return ["contradição"]

    def com_aviso(resposta, problemas):
        return f"AVISO {problemas} | {resposta}"

    def ancoragem(resposta, contexto, pergunta):
        visto["ancoragem"] = (resposta, contexto, pergunta)
        return "ancoragem"

    monkeypatch.setattr(fluxo.veredito, "conferir_resposta", conferir)
    monkeypatch.setattr(fluxo.veredito, "com_aviso", com_aviso)
    monkeypatch.setattr(fluxo, "aviso_ancoragem", ancoragem)
    resposta, aviso = fluxo.dossie("acoes", "CTX", {"AAAA3": {}},
                                   gerar=lambda ctx, *, classe: f"texto {classe} {ctx}")
    assert resposta == "AVISO ['contradição'] | texto acoes CTX"
    assert visto["conferir"] == ("texto acoes CTX", {"AAAA3": {}})
    assert visto["ancoragem"] == (resposta, "CTX", fluxo.DOSSIE_PEDIDO)
    assert aviso == "ancoragem"


def test_fluxo_dossie_usa_o_gerador_do_dossie_por_padrao(monkeypatch):
    monkeypatch.setattr(fluxo, "gerar_dossie_classe", lambda ctx, *, classe: "padrão")
    monkeypatch.setattr(fluxo.veredito, "conferir_resposta", lambda r, a: [])
    monkeypatch.setattr(fluxo.veredito, "com_aviso", lambda r, p: r)
    monkeypatch.setattr(fluxo, "aviso_ancoragem", lambda *a: None)
    assert fluxo.dossie("fiis", "CTX", {}) == ("padrão", None)


@pytest.mark.parametrize("classe", ["geral", "fiis"])
def test_get_leva_o_aviso_da_ia_gratuita(chat_classe, banco, monkeypatch, classe):
    from core import llm_b3
    monkeypatch.setattr(llm_b3, "aviso_ia_gratuita", lambda: "AVISO")
    corpo = cliente.get(f"/api/chat/carteira/{classe}").json()
    assert corpo["disponivel"] is True and corpo["aviso_ia"] == "AVISO"
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: False)
    assert cliente.get(f"/api/chat/carteira/{classe}").json()["aviso_ia"] is None
