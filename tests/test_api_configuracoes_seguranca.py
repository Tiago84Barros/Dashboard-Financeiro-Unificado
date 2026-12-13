"""⚙️ Configurações → 🔒 Segurança na API web. Dado sintético; banco simulado.

Confere que as rotas chamam as MESMAS funções de ``core.user_accounts`` do
Streamlit, como o dono configurado (nunca o cliente); que a guarda de
administrador continua no core e o bloco recusado diz por quê; que toda
gravação exige o token e recusa campo a mais; e que a exclusão refaz a
confirmação pelo e-mail no servidor.
"""
from __future__ import annotations

import logging
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_seguranca as seg
import api.identidade as identidade
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import user_accounts
from core.config import settings
from core.user_context import require_admin, require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "44444444-4444-4444-4444-444444444444"
OUTRO = "55555555-5555-5555-5555-555555555555"
NOVO = "66666666-6666-6666-6666-666666666666"


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "ADMIN_USER_ID", DONO)
    monkeypatch.setattr(settings, "APP_PASSWORD", "")
    monkeypatch.setattr(identidade, "ESTADO", {})


@pytest.fixture
def banco(monkeypatch):
    b: dict = {"uids": [], "senha": None, "excluido": None, "falha_lista": False,
               "falhas": [],
               "perfis": [
                   {"id": DONO, "name": "Dono Teste", "email": "dono@exemplo.test",
                    "created_at": datetime(2026, 1, 2), "active": True, "banco": "principal"},
                   {"id": OUTRO, "name": "Pessoa Teste", "email": "Pessoa@Exemplo.test",
                    "created_at": datetime(2026, 3, 4), "active": False, "banco": "principal"},
                   {"id": NOVO, "name": "Nova Teste", "email": "nova@exemplo.test",
                    "created_at": None, "active": True, "banco": "novos"},
               ]}

    def list_users(falhas=None):
        b["uids"].append(require_admin())
        if b["falha_lista"]:
            raise RuntimeError("banco fora")
        if falhas is not None:
            falhas.extend(b["falhas"])
        return [dict(p) for p in b["perfis"]]

    def change_password(old, new):
        b["uids"].append(require_user())
        if len(new) != 8:
            raise ValueError("Use uma senha de exatamente 8 caracteres.")
        if old != "atual123":
            raise ValueError("Não foi possível validar a senha atual.")
        b["senha"] = new

    def excluir_usuario(user_id, banco_):
        b["uids"].append(require_admin())
        if user_id == DONO:
            raise ValueError("A conta do administrador não pode ser excluída.")
        b["excluido"] = (user_id, banco_)
        return {"transactions": 4, "profiles": 1}

    monkeypatch.setattr(user_accounts, "list_users", list_users)
    monkeypatch.setattr(user_accounts, "change_password", change_password)
    monkeypatch.setattr(user_accounts, "excluir_usuario", excluir_usuario)
    return b


# -- leitura ------------------------------------------------------------------------

def test_leitura_do_admin_lista_os_usuarios_como_o_dono(banco):
    r = cliente.get("/api/configuracoes/seguranca")
    assert r.status_code == 200
    d = r.json()
    assert d["admin"] is True
    assert d["protecao"] == {"senha_configurada": False}
    u = d["usuarios"]
    assert u["permitido"] is True and u["ativos"] == 2
    assert [x["perfil"] for x in u["linhas"]] == ["Administrador", "Usuário", "Usuário"]
    assert [x["situacao"] for x in u["linhas"]] == ["Ativo", "Inativo", "Ativo"]
    assert [x["cadastro"] for x in u["linhas"]] == ["02/01/2026", "04/03/2026", "—"]
    assert u["linhas"][2]["banco_nome"] == "Supabase das contas novas"
    assert set(banco["uids"]) == {DONO}
    # O administrador nunca é candidato à exclusão.
    assert [c["id"] for c in d["exclusao"]["candidatos"]] == [OUTRO, NOVO]
    assert d["exclusao"]["permitido"] is True


def test_logados_nao_e_contado_pela_api_e_diz_por_que(banco):
    d = cliente.get("/api/configuracoes/seguranca").json()
    assert d["logados"]["disponivel"] is False
    assert "Streamlit" in d["logados"]["motivo"]


def test_senha_configurada_aparece_sem_expor_o_valor(banco, monkeypatch):
    monkeypatch.setattr(settings, "APP_PASSWORD", "abc123hash")
    r = cliente.get("/api/configuracoes/seguranca")
    assert r.json()["protecao"] == {"senha_configurada": True}
    assert "abc123hash" not in r.text


def test_quem_nao_administra_le_o_motivo_e_nao_a_lista(banco, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_USER_ID", OUTRO)
    d = cliente.get("/api/configuracoes/seguranca").json()
    assert d["admin"] is False
    assert d["usuarios"]["permitido"] is False
    assert d["usuarios"]["motivo"] == seg.SO_ADMIN_LISTA
    assert d["usuarios"]["linhas"] == []
    assert d["exclusao"]["permitido"] is False and d["exclusao"]["candidatos"] == []
    assert d["exclusao"]["motivo"] == seg.SO_ADMIN_EXCLUIR
    assert "exemplo.test" not in str(d)


def test_lista_que_falha_e_nomeada_e_trava_a_exclusao(banco, caplog):
    banco["falha_lista"] = True
    with caplog.at_level(logging.WARNING, logger="api"):
        d = cliente.get("/api/configuracoes/seguranca").json()
    assert d["usuarios"]["erro"] == "Não foi possível carregar os usuários cadastrados."
    assert d["exclusao"]["permitido"] is False
    assert "RuntimeError" in caplog.text and "banco fora" not in caplog.text


def test_banco_das_contas_novas_fora_vira_aviso(banco):
    banco["falhas"] = ["Banco das contas novas inacessível; as contas dele não aparecem."]
    d = cliente.get("/api/configuracoes/seguranca").json()
    assert d["usuarios"]["avisos"] == banco["falhas"]


def test_sem_dono_configurado_responde_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get("/api/configuracoes/seguranca").status_code == 503


# -- troca de senha -----------------------------------------------------------------

def _senha(**extra):
    corpo = {"atual": "atual123", "nova": "nova1234", "confirmacao": "nova1234"}
    corpo.update(extra)
    return cliente.post("/api/configuracoes/seguranca/senha", json=corpo, headers=COM_TOKEN)


def test_troca_a_senha_do_dono(banco):
    r = _senha()
    assert r.status_code == 200 and r.json()["ok"] is True
    assert banco["senha"] == "nova1234" and banco["uids"] == [DONO]


def test_confirmacao_diferente_nao_chega_ao_core(banco):
    r = _senha(confirmacao="outra123")
    assert r.json() == {"ok": False, "mensagem": "As senhas não coincidem."}
    assert banco["uids"] == []


def test_regra_do_core_volta_como_mensagem(banco):
    assert _senha(nova="curta", confirmacao="curta").json()["mensagem"] == (
        "Use uma senha de exatamente 8 caracteres.")
    assert _senha(atual="errada12").json()["mensagem"] == "Não foi possível validar a senha atual."
    assert banco["senha"] is None


def test_falha_inesperada_nao_vaza_a_senha_no_log(banco, monkeypatch, caplog):
    def quebra(old, new):
        raise RuntimeError(f"falhou com {old}")
    monkeypatch.setattr(user_accounts, "change_password", quebra)
    with caplog.at_level(logging.WARNING, logger="api"):
        r = _senha()
    assert r.json() == {"ok": False, "mensagem": "Não foi possível alterar a senha."}
    assert "atual123" not in caplog.text and "RuntimeError" in caplog.text


def test_erro_de_validacao_nao_ecoa_a_senha(banco):
    r = cliente.post("/api/configuracoes/seguranca/senha",
                     json={"atual": "segredo99", "nova": "", "confirmacao": ""},
                     headers=COM_TOKEN)
    assert r.status_code == 422 and "segredo99" not in r.text


def test_senha_exige_token_e_recusa_campo_a_mais(banco):
    corpo = {"atual": "atual123", "nova": "nova1234", "confirmacao": "nova1234"}
    assert cliente.post("/api/configuracoes/seguranca/senha", json=corpo).status_code == 403
    r = cliente.post("/api/configuracoes/seguranca/senha",
                     json={**corpo, "usuario": OUTRO}, headers=COM_TOKEN)
    assert r.status_code == 422 and banco["senha"] is None


# -- exclusão -----------------------------------------------------------------------

def _excluir(**extra):
    corpo = {"id": OUTRO, "banco": "principal", "email": "pessoa@exemplo.TEST", "confirmar": True}
    corpo.update(extra)
    return cliente.post("/api/configuracoes/seguranca/excluir-conta", json=corpo, headers=COM_TOKEN)


def test_exclui_com_o_email_confirmado_sem_diferenciar_caixa(banco):
    r = _excluir()
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True and d["linhas"] == 5 and d["tabelas"] == 2
    assert d["mensagem"] == "Conta de Pessoa Teste excluída: 5 linha(s) em 2 tabela(s)."
    assert banco["excluido"] == (OUTRO, "principal")
    assert set(banco["uids"]) == {DONO}


def test_email_errado_nao_exclui(banco):
    r = _excluir(email="outra@exemplo.test")
    assert r.json()["ok"] is False and banco["excluido"] is None


def test_conta_fora_da_lista_ou_no_banco_errado_e_recusada(banco):
    assert _excluir(id=NOVO, banco="principal", email="nova@exemplo.test").status_code == 422
    assert _excluir(id="77777777-7777-7777-7777-777777777777").status_code == 422
    assert banco["excluido"] is None


def test_core_recusa_o_administrador(banco):
    r = _excluir(id=DONO, email="dono@exemplo.test")
    assert r.json() == {"ok": False, "mensagem": "A conta do administrador não pode ser excluída."}


def test_quem_nao_administra_nao_exclui(banco, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_USER_ID", OUTRO)
    r = _excluir()
    assert r.json() == {"ok": False, "mensagem": seg.SO_ADMIN_EXCLUIR}
    assert banco["excluido"] is None


def test_exclusao_exige_token_confirmacao_e_corpo_fechado(banco):
    corpo = {"id": OUTRO, "banco": "principal", "email": "pessoa@exemplo.test", "confirmar": True}
    url = "/api/configuracoes/seguranca/excluir-conta"
    assert cliente.post(url, json=corpo).status_code == 403
    assert cliente.post(url, json={**corpo, "confirmar": False}, headers=COM_TOKEN).status_code == 422
    assert cliente.post(url, json={**corpo, "banco": "outro"}, headers=COM_TOKEN).status_code == 422
    assert cliente.post(url, json={**corpo, "dono": DONO}, headers=COM_TOKEN).status_code == 422
    assert banco["excluido"] is None


def test_falha_inesperada_na_exclusao_vira_mensagem(banco, monkeypatch, caplog):
    def quebra(user_id, banco_):
        raise RuntimeError("pessoa@exemplo.test sumiu")
    monkeypatch.setattr(user_accounts, "excluir_usuario", quebra)
    with caplog.at_level(logging.WARNING, logger="api"):
        r = _excluir()
    assert r.json() == {"ok": False, "mensagem": "Não foi possível excluir a conta."}
    assert "exemplo.test" not in caplog.text
