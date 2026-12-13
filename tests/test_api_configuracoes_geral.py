"""⚙️ Configurações → Geral na API web. Dado sintético; banco simulado.

Confere que as rotas chamam as MESMAS funções de ``core/`` do Streamlit, como
o dono configurado em settings (nunca o cliente), que toda gravação exige o
token e recusa campo a mais, e que fonte que falha aparece nomeada.
"""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_geral as geral
import api.identidade as identidade
import core.controle as controle
import core.user_preferences as prefs
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import categorias as cat_repo
from core import chat_repository, secoes_app
from core.config import settings
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "33333333-3333-3333-3333-333333333333"
OPCIONAL = secoes_app.OPCIONAIS[0]


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(identidade, "ESTADO", {})


@pytest.fixture
def banco(monkeypatch):
    """Preferências, categorias, orçamento e chats em memória; registra o uid."""
    b: dict = {"uids": [], "ocultas": [OPCIONAL], "falha_leitura": False,
               "categorias": {
                   "saida": [
                       {"id": "c1", "nome": "LOJA TESTE", "minha": True, "retirada": False},
                       {"id": "c2", "nome": "Mercado Teste", "minha": False, "retirada": True},
                       {"id": "c3", "nome": "Velha Teste", "minha": False, "retirada": True},
                       {"id": None, "nome": "Sem Banco", "minha": False, "retirada": False},
                   ]},
               "vigentes": {"c1": 100.0, "c2": 50.0}, "gravado": None,
               "contagens": {chat_repository.SECOES[0].prefixo: 3}, "apagou": None}

    def uid():
        b["uids"].append(require_user())

    def load_ocultas():
        uid()
        if b["falha_leitura"]:
            raise RuntimeError("banco fora")
        return list(b["ocultas"])

    def save_ocultas(ocultas):
        uid()
        b["ocultas"] = list(ocultas)

    def listar(tipo, *, com_retiradas=False):
        uid()
        return [dict(c) for c in b["categorias"].get(tipo, [])]

    def criar(nome, tipo):
        uid()
        return True, f"Categoria {nome} criada."

    def retirar(ids, tipo):
        uid()
        return True, f"{len(list(ids))} retirada(s)."

    def devolver(ids):
        uid()
        return True, f"{len(list(ids))} devolvida(s)."

    def vigentes(ano, mes, estrito=True):
        uid()
        return dict(b["vigentes"])

    def salvar(ano, mes, limites):
        uid()
        b["gravado"] = (ano, mes, dict(limites))
        return True, ""

    def contagens():
        uid()
        return dict(b["contagens"])

    def clear_prefixos(prefixos):
        uid()
        b["apagou"] = list(prefixos)
        return sum(b["contagens"].get(p, 0) for p in prefixos)

    monkeypatch.setattr(prefs, "load_secoes_ocultas", load_ocultas)
    monkeypatch.setattr(prefs, "save_secoes_ocultas", save_ocultas)
    monkeypatch.setattr(cat_repo, "listar", listar)
    monkeypatch.setattr(cat_repo, "criar", criar)
    monkeypatch.setattr(cat_repo, "retirar", retirar)
    monkeypatch.setattr(cat_repo, "devolver", devolver)
    monkeypatch.setattr(controle, "get_orcamentos_vigentes", vigentes)
    monkeypatch.setattr(controle, "salvar_orcamentos", salvar)
    monkeypatch.setattr(chat_repository, "contagens", contagens)
    monkeypatch.setattr(chat_repository, "clear_prefixos", clear_prefixos)
    return b


# -- leitura --------------------------------------------------------------------

def test_tela_geral_le_como_o_dono_de_settings(banco):
    r = cliente.get("/api/configuracoes/geral")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["secoes"]["ocultas"] == [OPCIONAL]
    assert corpo["secoes"]["leitura_falhou"] is False
    assert {s["modulo"] for s in corpo["secoes"]["fixas"]} == set(secoes_app.FIXAS)
    assert [s["modulo"] for s in corpo["secoes"]["opcionais"]] == list(secoes_app.OPCIONAIS)
    assert banco["uids"] and set(banco["uids"]) == {DONO}


def test_orcamento_oferece_a_mesma_selecao_do_streamlit(banco):
    """Retirada só aparece com limite em vigor; sem id não entra."""
    corpo = geral.montar_orcamento(date(2026, 12, 13))
    assert corpo["mes"] == "12/2026"
    assert [(i["id"], i["retirada"], i["limite"]) for i in corpo["itens"]] == [
        ("c1", False, 100.0), ("c2", True, 50.0)]


def test_categoria_de_investimento_nao_ganha_teto(banco, monkeypatch):
    monkeypatch.setattr(controle, "is_investment_category", lambda nome: nome == "LOJA TESTE")
    assert [i["id"] for i in geral.montar_orcamento(date(2026, 12, 13))["itens"]] == ["c2"]


def test_categorias_separa_seletor_retiradas_e_sem_banco(banco):
    r = cliente.get("/api/configuracoes/geral/categorias", params={"tipo": "saida"})
    assert r.status_code == 200
    corpo = r.json()
    assert [c["nome"] for c in corpo["no_seletor"]] == ["LOJA TESTE", "Sem Banco"]
    assert [c["id"] for c in corpo["retiradas"]] == ["c2", "c3"]
    assert corpo["sem_banco"] == ["Sem Banco"]
    assert corpo["erro"] is None


def test_tipo_desconhecido_leva_422(banco):
    assert cliente.get("/api/configuracoes/geral/categorias",
                       params={"tipo": "outro"}).status_code == 422


def test_fonte_que_falha_aparece_nomeada(banco, monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("fora")
    monkeypatch.setattr(controle, "get_orcamentos_vigentes", quebra)
    monkeypatch.setattr(chat_repository, "contagens", quebra)
    corpo = cliente.get("/api/configuracoes/geral").json()
    assert corpo["orcamento"]["erro"] == "Não foi possível ler os limites de orçamento."
    assert corpo["memoria"]["erro"] == "Não foi possível ler o histórico de conversas."


def test_leitura_das_secoes_que_falha_aparece_e_bloqueia_gravar(banco):
    banco["falha_leitura"] = True
    corpo = cliente.get("/api/configuracoes/geral").json()["secoes"]
    assert corpo["leitura_falhou"] is True and corpo["ocultas"] == []
    r = cliente.post("/api/configuracoes/geral/secoes", json={"ocultas": []},
                     headers=COM_TOKEN)
    assert r.status_code == 409
    assert banco["ocultas"] == [OPCIONAL]


def test_sem_dono_configurado_leva_503_com_recado(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.get("/api/configuracoes/geral")
    assert r.status_code == 503
    assert "OWNER_USER_ID" in r.json()["detail"]


# -- gravação -------------------------------------------------------------------

ESCRITAS = [
    ("/api/configuracoes/geral/secoes", {"ocultas": []}),
    ("/api/configuracoes/geral/categorias/criar", {"nome": "Nova Teste", "tipo": "saida"}),
    ("/api/configuracoes/geral/categorias/retirar", {"ids": ["c1"], "tipo": "saida"}),
    ("/api/configuracoes/geral/categorias/devolver", {"ids": ["c2"]}),
    ("/api/configuracoes/geral/orcamento", {"limites": {"c1": 120.0}}),
    ("/api/configuracoes/geral/memoria/limpar",
     {"secao": chat_repository.SECOES[0].prefixo, "confirmar": True}),
]


@pytest.mark.parametrize(("rota", "corpo"), ESCRITAS)
def test_gravacao_sem_token_leva_403_e_nada_grava(banco, rota, corpo):
    r = cliente.post(rota, json=corpo)
    assert r.status_code == 403
    assert banco["uids"] == [] and banco["gravado"] is None and banco["apagou"] is None


@pytest.mark.parametrize(("rota", "corpo"), ESCRITAS)
def test_campo_a_mais_leva_422(banco, rota, corpo):
    r = cliente.post(rota, json={**corpo, "user_id": "outro"}, headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["gravado"] is None and banco["apagou"] is None


@pytest.mark.parametrize(("rota", "corpo"), ESCRITAS)
def test_gravacao_com_token_roda_como_o_dono(banco, rota, corpo):
    r = cliente.post(rota, json=corpo, headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    assert banco["uids"] and set(banco["uids"]) == {DONO}


def test_salvar_secoes_grava_e_o_menu_ja_ve(banco):
    r = cliente.post("/api/configuracoes/geral/secoes", json={"ocultas": []},
                     headers=COM_TOKEN)
    assert r.json() == {"ok": True, "mensagem": "Todas as seções estão no menu."}
    assert banco["ocultas"] == []
    assert cliente.get("/api/configuracoes/secoes").json()["ocultas"] == []


def test_secao_fixa_ou_desconhecida_e_recusada(banco):
    fixa = secoes_app.FIXAS[0]
    for ocultas in ([fixa], ["nao_existe"]):
        r = cliente.post("/api/configuracoes/geral/secoes", json={"ocultas": ocultas},
                         headers=COM_TOKEN)
        assert r.status_code == 422
    assert banco["ocultas"] == [OPCIONAL]


def test_orcamento_grava_so_o_que_mudou(banco):
    r = geral.salvar_orcamento({"c1": 100.0, "c2": 75.5}, date(2026, 12, 13))
    assert r == {"ok": True, "gravados": 1,
                 "mensagem": "1 limite(s) gravado(s) a partir de 12/2026."}
    assert banco["gravado"] == (2026, 12, {"c2": 75.5})


def test_orcamento_sem_mudanca_nao_grava(banco):
    r = geral.salvar_orcamento({"c1": 100.004}, date(2026, 12, 13))
    assert r["mensagem"] == "Nenhum limite mudou." and banco["gravado"] is None


@pytest.mark.parametrize("limites", [{"c3": 10.0}, {"fora": 10.0}, {"c1": -1.0},
                                     {"c1": 1e12}])
def test_orcamento_recusa_categoria_fora_do_editor_ou_valor_fora_da_faixa(banco, limites):
    r = cliente.post("/api/configuracoes/geral/orcamento", json={"limites": limites},
                     headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["gravado"] is None


def test_orcamento_que_o_banco_recusa_volta_com_a_mensagem(banco, monkeypatch):
    monkeypatch.setattr(controle, "salvar_orcamentos", lambda ano, mes, limites: (False, ""))
    r = geral.salvar_orcamento({"c1": 1.0}, date(2026, 12, 13))
    assert r == {"ok": False, "gravados": 0,
                 "mensagem": "Não foi possível gravar os limites."}


def test_limpar_memoria_exige_confirmacao(banco):
    prefixo = chat_repository.SECOES[0].prefixo
    for corpo in ({"secao": prefixo}, {"secao": prefixo, "confirmar": False}):
        r = cliente.post("/api/configuracoes/geral/memoria/limpar", json=corpo,
                         headers=COM_TOKEN)
        assert r.status_code == 422
    assert banco["apagou"] is None


def test_limpar_todas_apaga_todos_os_prefixos(banco):
    r = cliente.post("/api/configuracoes/geral/memoria/limpar",
                     json={"secao": geral.TODAS, "confirmar": True}, headers=COM_TOKEN)
    assert r.json()["mensagem"] == "3 conversa(s) apagada(s)."
    assert banco["apagou"] == [s.prefixo for s in chat_repository.SECOES]


def test_limpar_secao_desconhecida_leva_422(banco):
    r = cliente.post("/api/configuracoes/geral/memoria/limpar",
                     json={"secao": "outro_", "confirmar": True}, headers=COM_TOKEN)
    assert r.status_code == 422 and banco["apagou"] is None


def test_limpar_que_falha_diz_que_nada_foi_apagado(banco, monkeypatch):
    def quebra(prefixos):
        raise RuntimeError("fora")
    monkeypatch.setattr(chat_repository, "clear_prefixos", quebra)
    r = cliente.post("/api/configuracoes/geral/memoria/limpar",
                     json={"secao": geral.TODAS, "confirmar": True}, headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": False, "apagadas": 0, "mensagem": "Nada foi apagado."}


def test_limpar_esquece_turnos_pendentes_so_das_secoes_apagadas(banco, monkeypatch):
    """Turno que o banco não guardou não volta pela próxima pergunta."""
    import api.chat_payload as chat_payload
    alvo = chat_repository.SECOES[0].prefixo
    outra = chat_repository.SECOES[1].prefixo
    pendentes = {(DONO, f"{alvo}:conversa_um"): [{"role": "user", "content": "a"}],
                 (DONO, f"{outra}:conversa_dois"): [{"role": "user", "content": "b"}],
                 ("outro-dono", f"{alvo}:conversa_um"): [{"role": "user", "content": "c"}]}
    monkeypatch.setattr(chat_payload, "_pendentes", dict(pendentes))
    r = cliente.post("/api/configuracoes/geral/memoria/limpar",
                     json={"secao": alvo, "confirmar": True}, headers=COM_TOKEN)
    assert r.json()["ok"] is True
    assert set(chat_payload._pendentes) == {(DONO, f"{outra}:conversa_dois"),
                                            ("outro-dono", f"{alvo}:conversa_um")}


def test_limpar_que_falha_mantem_os_pendentes(banco, monkeypatch):
    import api.chat_payload as chat_payload
    alvo = chat_repository.SECOES[0].prefixo
    monkeypatch.setattr(chat_payload, "_pendentes",
                        {(DONO, f"{alvo}:conversa_um"): [{"role": "user", "content": "a"}]})

    def quebra(prefixos):
        raise RuntimeError("fora")
    monkeypatch.setattr(chat_repository, "clear_prefixos", quebra)
    cliente.post("/api/configuracoes/geral/memoria/limpar",
                 json={"secao": alvo, "confirmar": True}, headers=COM_TOKEN)
    assert (DONO, f"{alvo}:conversa_um") in chat_payload._pendentes


def test_limpar_espera_a_resposta_do_chat_em_andamento(banco, monkeypatch):
    """Apaga sob a mesma trava de conversar(): não corre no meio de uma resposta."""
    import api.chat_payload as chat_payload
    visto: list[bool] = []
    original = chat_repository.clear_prefixos

    def espia(prefixos):
        visto.append(chat_payload._trava_escrita.locked())
        return original(prefixos)
    monkeypatch.setattr(chat_repository, "clear_prefixos", espia)
    r = cliente.post("/api/configuracoes/geral/memoria/limpar",
                     json={"secao": geral.TODAS, "confirmar": True}, headers=COM_TOKEN)
    assert r.json()["ok"] is True and visto == [True]
