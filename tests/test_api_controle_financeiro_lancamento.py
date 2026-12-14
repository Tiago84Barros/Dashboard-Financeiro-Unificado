"""Lançamento manual e edição do Controle Financeiro na API web.

Dado sintético; banco simulado. Confere que as rotas chamam as MESMAS funções
de ``core/`` do Streamlit (``inserir_transacao``, ``atualizar_transacao``),
como o dono de settings, com as regras de ``core.lancamento_manual``, e que
toda gravação exige o token e recusa campo a mais.
"""
from __future__ import annotations

import inspect
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

import api.controle_financeiro_lancamento as lanc
import api.identidade as identidade
import core.controle as controle
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import categorias as cat_repo
from core import lancamento_manual
from core.config import settings
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "44444444-4444-4444-4444-444444444444"
BASE = "/api/configuracoes/controle-financeiro/lancamento"


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(identidade, "ESTADO", {})


@pytest.fixture
def banco(monkeypatch):
    b: dict = {
        "uids": [], "inseridos": [], "atualizados": [], "ok": True,
        "categorias": {
            "saida": [
                {"id": "c1", "nome": "LOJA TESTE", "minha": True, "retirada": False},
                {"id": "c2", "nome": "Pagamento de Cartão", "minha": False, "retirada": False},
                {"id": "c3", "nome": "Fatura Teste", "minha": False, "retirada": False},
                {"id": None, "nome": "Sem Banco Teste", "minha": False, "retirada": False},
            ],
            "entrada": [{"id": "e1", "nome": "Salário Teste", "minha": False,
                         "retirada": False}],
        },
        "opcoes": {
            "categorias": [{"id": "c1", "nome": "LOJA TESTE", "tipo": "expense"},
                           {"id": "e1", "nome": "Salário Teste", "tipo": "income"}],
            "contas": [{"id": "k0", "nome": "Cartão Teste", "tipo": "credit_card"},
                       {"id": "k1", "nome": "Investimento Teste", "tipo": "investment"},
                       {"id": "k2", "nome": "Conta Teste", "tipo": "checking"}],
        },
    }

    def uid():
        b["uids"].append(require_user())

    def listar(tipo, *, com_retiradas=False):
        uid()
        return [dict(c) for c in b["categorias"].get(tipo, [])]

    def opcoes():
        uid()
        return {k: [dict(x) for x in v] for k, v in b["opcoes"].items()}

    def inserir(**kw):
        uid()
        b["inseridos"].append(kw)
        return (True, "") if b["ok"] else (False, b.get("recusa", "Conta ou categoria indisponível."))

    def atualizar(**kw):
        uid()
        b["atualizados"].append(kw)
        return (True, "") if b["ok"] else (False, b.get(
            "recusa", "Lançamento, conta ou categoria indisponível para este usuário."))

    monkeypatch.setattr(cat_repo, "listar", listar)
    monkeypatch.setattr(controle, "get_opcoes_formulario", opcoes)
    monkeypatch.setattr(controle, "inserir_transacao", inserir)
    monkeypatch.setattr(controle, "atualizar_transacao", atualizar)
    return b


def _novo(**extra):
    corpo = {"tipo": "saida", "categoria_id": "c1", "data": "2026-12-10",
             "valor": 12.5, "descricao": ""}
    corpo.update(extra)
    return corpo


def _edicao(**extra):
    corpo = {"id": "tx1", "tipo": "saída", "categoria_id": "c1", "data": "2026-12-10",
             "valor": 12.5, "descricao": "Compra teste", "conta_id": "k2"}
    corpo.update(extra)
    return corpo


# -- regras em core (as mesmas do Streamlit) ------------------------------------

def test_trava_do_cartao_libera_so_o_pagamento_da_fatura():
    assert lancamento_manual.texto_de_cartao("Fatura do Cartão")
    assert lancamento_manual.texto_de_cartao("credito teste")
    assert not lancamento_manual.texto_de_cartao("Pagamento de Cartão")
    assert not lancamento_manual.texto_de_cartao("LOJA TESTE")


def test_streamlit_usa_a_mesma_trava():
    from views.controle_financeiro import _is_manual_card_related_text
    for texto in ("Fatura do Cartão", "Pagamento de Cartão", "LOJA TESTE"):
        assert _is_manual_card_related_text(texto) == lancamento_manual.texto_de_cartao(texto)


def test_conta_de_movimentacao_prefere_corrente_e_pula_cartao():
    contas = [{"id": "a", "tipo": "credit_card"}, {"id": "b", "tipo": "investment"},
              {"id": "c", "tipo": "checking"}]
    assert lancamento_manual.conta_de_movimentacao(contas) == "c"
    assert lancamento_manual.conta_de_movimentacao(contas[:2]) == "b"
    assert lancamento_manual.conta_de_movimentacao(contas[:1]) is None


def test_sinal_da_edicao():
    assert lancamento_manual.valor_com_sinal(10, "income") == 10
    assert lancamento_manual.valor_com_sinal(10, "transfer") == 10
    assert lancamento_manual.valor_com_sinal(-10, "expense") == -10
    assert lancamento_manual.valor_com_sinal(10, "investment") == -10


# -- leitura ---------------------------------------------------------------------

def test_opcoes_le_como_o_dono_e_separa_sem_banco(banco):
    r = cliente.get(f"{BASE}/opcoes", params={"ano": 2026, "mes": 11})
    assert r.status_code == 200
    corpo = r.json()
    assert [c["id"] for c in corpo["categorias"]["saida"]["opcoes"]] == ["c1", "c2", "c3"]
    assert corpo["categorias"]["saida"]["sem_banco"] == ["Sem Banco Teste"]
    assert corpo["conta_padrao"]["id"] == "k2"
    assert corpo["aviso_sem_conta"] is None
    assert corpo["data_padrao"] == "2026-11-28"
    assert [c["id"] for c in corpo["edicao"]["contas"]] == ["k0", "k1", "k2"]
    assert corpo["edicao"]["tipos"] == ["entrada", "saída", "investimento", "transferência"]
    assert set(banco["uids"]) == {DONO}


def test_data_padrao_e_hoje_no_mes_corrente():
    assert lanc._data_padrao(date(2026, 12, 14), 2026, 12) == date(2026, 12, 14)
    assert lanc._data_padrao(date(2026, 12, 30), None, None) == date(2026, 12, 28)


def test_sem_conta_de_movimentacao_avisa(banco):
    banco["opcoes"]["contas"] = [{"id": "k0", "nome": "Cartão Teste", "tipo": "credit_card"}]
    corpo = cliente.get(f"{BASE}/opcoes").json()
    assert corpo["conta_padrao"] is None
    assert corpo["aviso_sem_conta"] == lancamento_manual.MSG_SEM_CONTA


# -- criar -----------------------------------------------------------------------

def test_criar_grava_pago_na_corrente_com_o_nome_da_categoria(banco):
    r = cliente.post(f"{BASE}/criar", json=_novo(), headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "mensagem": "Lançamento salvo."}
    assert banco["inseridos"] == [{
        "descricao": "LOJA TESTE", "valor": 12.5, "tipo": "expense",
        "data": date(2026, 12, 10), "categoria_id": "c1", "conta_id": "k2"}]
    assert set(banco["uids"]) == {DONO}


def test_criar_entrada_usa_o_tipo_do_banco(banco):
    r = cliente.post(f"{BASE}/criar", headers=COM_TOKEN,
                     json=_novo(tipo="entrada", categoria_id="e1", descricao=" Bônus "))
    assert r.status_code == 200
    assert banco["inseridos"][0]["tipo"] == "income"
    assert banco["inseridos"][0]["descricao"] == "Bônus"


@pytest.mark.parametrize("extra,mensagem", [
    ({"valor": 0}, "Informe um valor maior que zero."),
    ({"valor": -3}, "Informe um valor maior que zero."),
    ({"valor": 2e9}, "Valor acima do teto"),
    ({"categoria_id": "e1"}, "Informe a categoria."),
    ({"categoria_id": "c3"}, lancamento_manual.MSG_CARTAO),
    ({"descricao": "compra no cartao"}, lancamento_manual.MSG_CARTAO),
])
def test_criar_recusa_o_que_o_streamlit_recusa(banco, extra, mensagem):
    r = cliente.post(f"{BASE}/criar", json=_novo(**extra), headers=COM_TOKEN)
    assert r.status_code == 422
    assert mensagem in r.json()["detail"]
    assert banco["inseridos"] == []


def test_pagamento_de_cartao_passa_pela_trava(banco):
    r = cliente.post(f"{BASE}/criar", json=_novo(categoria_id="c2"), headers=COM_TOKEN)
    assert r.status_code == 200
    assert banco["inseridos"][0]["descricao"] == "Pagamento de Cartão"


def test_criar_sem_conta_recusa(banco):
    banco["opcoes"]["contas"] = []
    r = cliente.post(f"{BASE}/criar", json=_novo(), headers=COM_TOKEN)
    assert r.status_code == 422
    assert r.json()["detail"] == lancamento_manual.MSG_SEM_CONTA


def test_criar_repassa_a_recusa_do_banco(banco):
    banco["ok"] = False
    r = cliente.post(f"{BASE}/criar", json=_novo(), headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": False, "mensagem": "Erro: Conta ou categoria indisponível."}


@pytest.mark.parametrize("rota,corpo", [("criar", lambda: _novo()), ("atualizar", lambda: _edicao())])
def test_falha_devolvida_pelo_core_nao_vaza_o_detalhe(banco, rota, corpo):
    # O core devolve str(exc) quando o banco falha (SQL, parâmetros): só recusa
    # conhecida vai à tela. Mesmo achado da revisão do extrato (PR #930).
    banco["ok"] = False
    banco["recusa"] = "(psycopg.errors.Foo) detalhe-interno-secreto"
    r = cliente.post(f"{BASE}/{rota}", json=corpo(), headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": False, "mensagem": lanc.MSG_FALHA}
    assert "secreto" not in r.text


def test_recusas_conhecidas_cobrem_o_que_o_core_devolve():
    fonte = inspect.getsource(controle.inserir_transacao) + inspect.getsource(controle.atualizar_transacao)
    for m in re.findall(r'return False, "([^"]+)"', fonte):
        assert m.startswith(lanc.RECUSAS_CONHECIDAS), m


# -- atualizar -------------------------------------------------------------------

def test_atualizar_aplica_o_sinal_e_chama_o_core(banco):
    r = cliente.post(f"{BASE}/atualizar", json=_edicao(), headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    assert banco["atualizados"] == [{
        "tx_id": "tx1", "descricao": "Compra teste", "valor": -12.5,
        "data": date(2026, 12, 10), "categoria_id": "c1", "conta_id": "k2",
        "tipo": "expense"}]


def test_atualizar_transferencia_fica_positiva_e_aceita_sem_categoria(banco):
    r = cliente.post(f"{BASE}/atualizar", headers=COM_TOKEN,
                     json=_edicao(tipo="transferência", categoria_id=None))
    assert r.status_code == 200
    assert banco["atualizados"][0]["valor"] == 12.5
    assert banco["atualizados"][0]["categoria_id"] is None


@pytest.mark.parametrize("extra,mensagem", [
    ({"conta_id": "kX"}, "Conta inválida"),
    ({"categoria_id": "cX"}, "Categoria inválida"),
    ({"valor": 0}, "Informe um valor maior que zero."),
])
def test_atualizar_recusa_id_que_a_tela_nao_ofereceu(banco, extra, mensagem):
    r = cliente.post(f"{BASE}/atualizar", json=_edicao(**extra), headers=COM_TOKEN)
    assert r.status_code == 422
    assert mensagem in r.json()["detail"]
    assert banco["atualizados"] == []


# -- segurança -------------------------------------------------------------------

@pytest.mark.parametrize("rota,corpo", [("criar", _novo()), ("atualizar", _edicao())])
def test_gravacao_exige_token(banco, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo)
    assert r.status_code == 403
    assert banco["inseridos"] == [] and banco["atualizados"] == []


@pytest.mark.parametrize("rota,corpo", [
    ("criar", _novo(user_id="55555555-5555-5555-5555-555555555555")),
    ("atualizar", _edicao(user_id="55555555-5555-5555-5555-555555555555")),
])
def test_corpo_com_usuario_e_recusado(banco, rota, corpo):
    r = cliente.post(f"{BASE}/{rota}", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422
    assert banco["inseridos"] == [] and banco["atualizados"] == []


def test_sem_dono_responde_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.post(f"{BASE}/criar", json=_novo(), headers=COM_TOKEN)
    assert r.status_code == 503
    assert banco["inseridos"] == []
