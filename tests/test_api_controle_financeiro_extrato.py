"""Edição e confirmação dos extratos importados na API web.

Dado sintético; banco simulado. Confere que as rotas chamam as MESMAS funções
de ``core.bank_statement_import`` do Streamlit, como o dono de settings, que a
categoria é resolvida pelo id (rótulos únicos de ``rotulos_de_categoria``) e
que toda gravação exige o token e recusa campo a mais.
"""
from __future__ import annotations

import inspect
import re

import pytest
from fastapi.testclient import TestClient

import api.controle_financeiro_extrato as ext
import api.identidade as identidade
from api.controle_financeiro_payload import _linha_extrato
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import bank_statement_import as bsi
from core.config import settings
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "55555555-5555-5555-5555-555555555555"
BASE = "/api/configuracoes/controle-financeiro/extrato"
CATEGORIAS = [
    {"id": "c1", "nome": "LOJA TESTE", "tipo": "expense", "minha": True},
    {"id": "c2", "nome": "Outros", "tipo": "expense", "minha": False},
    {"id": "c3", "nome": "Outros", "tipo": "income", "minha": False},
]


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(identidade, "ESTADO", {})


@pytest.fixture
def banco(monkeypatch):
    b: dict = {"uids": [], "editados": [], "confirmados": [], "ok": True,
               "categorias": [dict(c) for c in CATEGORIAS], "erro": None}

    def categorias():
        b["uids"].append(require_user())
        return [dict(c) for c in b["categorias"]]

    def editar(**kw):
        b["uids"].append(require_user())
        if b["erro"]:
            raise b["erro"]
        b["editados"].append(kw)
        return (True, "ok") if b["ok"] else (False, b.get("recusa", "Movimento nao encontrado."))

    def confirmar(movement_id, category_id, account_id=None, save_rule=False, palavra_chave=None):
        b["uids"].append(require_user())
        if b["erro"]:
            raise b["erro"]
        b["confirmados"].append({"movement_id": movement_id, "category_id": category_id,
                                 "save_rule": save_rule, "palavra_chave": palavra_chave})
        return (True, "ok") if b["ok"] else (False, b.get("recusa", "Movimento nao encontrado."))

    monkeypatch.setattr(bsi, "get_bank_statement_categories", categorias)
    monkeypatch.setattr(bsi, "update_bank_statement_movement", editar)
    monkeypatch.setattr(bsi, "confirm_bank_statement_movement", confirmar)
    return b


def _edicao(**extra):
    corpo = {"id": "m1", "descricao": " LOJA TESTE ", "direcao": "saida",
             "valor": 12.5, "categoria_id": "c1"}
    corpo.update(extra)
    return corpo


def _confirmacao(**extra):
    corpo = {"id": "m1", "categoria_id": "c2", "salvar_regra": True, "palavra_chave": " LOJA "}
    corpo.update(extra)
    return corpo


def test_opcoes_usam_os_rotulos_unicos_do_streamlit(banco):
    r = cliente.get(f"{BASE}/opcoes")
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["disponivel"] is True and corpo["aviso"] is None
    assert corpo["rotulo_pendente"] == bsi.ROTULO_PENDENTE
    esperado, _ = bsi.rotulos_de_categoria(CATEGORIAS)
    assert [c["rotulo"] for c in corpo["categorias"]] == list(esperado)
    assert {c["rotulo"]: c["id"] for c in corpo["categorias"]} == {
        r: c["id"] for r, c in esperado.items()}
    # Os dois "Outros" ficam distintos e cada um leva o próprio id.
    assert len({c["id"] for c in corpo["categorias"]}) == 3
    assert banco["uids"] and set(banco["uids"]) == {DONO}


def test_opcoes_sem_categorias_mostram_o_aviso_do_streamlit(banco):
    banco["categorias"] = []
    corpo = cliente.get(f"{BASE}/opcoes").json()
    assert corpo["disponivel"] is False
    assert corpo["aviso"] == ext.MSG_SEM_CATEGORIAS


def test_editar_chama_a_funcao_do_core_como_o_dono(banco):
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": True, "mensagem": "Movimento atualizado."}
    assert banco["editados"] == [{"movement_id": "m1", "category_id": "c1",
                                  "descricao": "LOJA TESTE", "valor": 12.5,
                                  "direcao": "saida"}]
    assert set(banco["uids"]) == {DONO}


def test_editar_sem_categoria_deixa_pendente(banco):
    r = cliente.post(f"{BASE}/editar", json=_edicao(categoria_id=None, direcao="entrada"),
                     headers=COM_TOKEN)
    assert r.status_code == 200
    assert banco["editados"][0]["category_id"] is None
    assert banco["editados"][0]["direcao"] == "entrada"


def test_editar_recusa_categoria_que_a_tela_nao_ofereceu(banco):
    r = cliente.post(f"{BASE}/editar", json=_edicao(categoria_id="outra"), headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["editados"] == []


@pytest.mark.parametrize("valor", [0, -1, 1e10])
def test_editar_recusa_valor_fora_da_faixa(banco, valor):
    r = cliente.post(f"{BASE}/editar", json=_edicao(valor=valor), headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["editados"] == []


def test_editar_recusa_direcao_desconhecida(banco):
    r = cliente.post(f"{BASE}/editar", json=_edicao(direcao="lateral"), headers=COM_TOKEN)
    assert r.status_code == 422


def test_editar_devolve_a_recusa_do_banco(banco):
    banco["ok"] = False
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": False, "mensagem": "Erro: Movimento nao encontrado."}


def test_recusas_conhecidas_cobrem_o_que_o_core_devolve():
    fonte = (inspect.getsource(bsi.update_bank_statement_movement)
             + inspect.getsource(bsi.confirm_bank_statement_movement))
    for m in re.findall(r'return False, "([^"]+)"', fonte):
        assert m.startswith(ext.RECUSAS_CONHECIDAS), m


@pytest.mark.parametrize("rota,corpo", [("editar", _edicao), ("confirmar", _confirmacao)])
def test_falha_devolvida_pelo_core_nao_vaza_o_detalhe(banco, rota, corpo):
    # O core captura a exceção do banco e devolve (False, "Erro ao editar movimento: <exc>"),
    # com SQL e parâmetros: isso nunca vai à tela (achado do Codex no PR #930).
    banco["ok"] = False
    banco["recusa"] = "Erro ao editar movimento: (psycopg) detalhe-interno-secreto"
    r = cliente.post(f"{BASE}/{rota}", json=corpo(), headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": False, "mensagem": ext.MSG_FALHA}
    assert "secreto" not in r.text


def test_editar_nao_vaza_o_detalhe_da_excecao(banco):
    banco["erro"] = RuntimeError("detalhe-interno-secreto")
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.json() == {"ok": False, "mensagem": ext.MSG_FALHA}
    assert "secreto" not in r.text


def test_confirmar_chama_a_funcao_do_core(banco):
    r = cliente.post(f"{BASE}/confirmar", json=_confirmacao(), headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": True, "mensagem": "Classificação confirmada."}
    assert banco["confirmados"] == [{"movement_id": "m1", "category_id": "c2",
                                     "save_rule": True, "palavra_chave": "LOJA"}]


def test_confirmar_sem_palavra_chave_deixa_o_core_escolher(banco):
    cliente.post(f"{BASE}/confirmar", json=_confirmacao(palavra_chave="  ", salvar_regra=False),
                 headers=COM_TOKEN)
    assert banco["confirmados"][0]["palavra_chave"] is None
    assert banco["confirmados"][0]["save_rule"] is False


def test_confirmar_exige_categoria_valida(banco):
    r = cliente.post(f"{BASE}/confirmar", json=_confirmacao(categoria_id="outra"),
                     headers=COM_TOKEN)
    assert r.status_code == 422
    r = cliente.post(f"{BASE}/confirmar", json={"id": "m1"}, headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["confirmados"] == []


@pytest.mark.parametrize("rota,corpo", [("editar", _edicao()), ("confirmar", _confirmacao())])
def test_gravacao_exige_token(banco, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo)
    assert r.status_code in (401, 403)
    assert banco["editados"] == [] and banco["confirmados"] == []


@pytest.mark.parametrize("rota,corpo", [("editar", _edicao(user_id=DONO)),
                                        ("confirmar", _confirmacao(user_id=DONO))])
def test_gravacao_recusa_campo_a_mais(banco, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["editados"] == [] and banco["confirmados"] == []


def test_sem_dono_responde_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", None)
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.status_code == 503
    assert banco["editados"] == []


def test_linha_da_consulta_leva_a_categoria_pelo_id_como_o_streamlit():
    base = {"id": "m1", "data_movimento": "2026-12-01", "banco": "Banco Teste",
            "descricao_original": "LOJA TESTE", "direcao": "saida", "valor": -10.0,
            "status_classificacao": "sugerida"}
    assert _linha_extrato({**base, "categoria_id": "c2",
                           "categoria_confirmada_id": "c3"})["categoria_id"] == "c3"
    assert _linha_extrato({**base, "categoria_id": "c2"})["categoria_id"] == "c2"
    assert _linha_extrato(dict(base))["categoria_id"] is None
    # A escolha é a mesma do rótulo do editor do Streamlit.
    _, rotulo_por_id = bsi.rotulos_de_categoria(CATEGORIAS)
    assert bsi.rotulo_da_linha({"categoria_id": "c2", "categoria_confirmada_id": "c3"},
                               rotulo_por_id) == rotulo_por_id["c3"]
