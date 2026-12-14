"""Edição da fatura do cartão e categorização "A revisar" na API web.

Dado sintético; banco simulado. Confere que as rotas chamam as MESMAS funções
de ``core.controle`` do Streamlit, como o dono de settings, que o sinal do
valor e a palavra-chave da regra saem do lançamento lido (nunca do pedido) e
que toda gravação exige o token e recusa campo a mais.
"""
from __future__ import annotations

import inspect
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

import api.controle_financeiro_cartao as cc
import api.identidade as identidade
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import controle
from core.card_categorization import REVIEW_SENTINEL
from core.config import settings
from core.user_context import require_user
from tests.test_cartao_credito_core import _tx

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "66666666-6666-6666-6666-666666666666"
BASE = "/api/configuracoes/controle-financeiro/cartao"
MAI = date(2026, 5, 10)


def _txs() -> list[dict]:
    return [
        _tx(1, "MERCADO TESTE", 200, MAI, categoria="Mercado"),
        _tx(2, "LOJA TESTE", 80, MAI, categoria=REVIEW_SENTINEL),
        _tx(3, "ESTORNO LOJA TESTE", 30, MAI, categoria="Compras", tipo_fluxo="income"),
    ]


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(identidade, "ESTADO", {})


@pytest.fixture
def banco(monkeypatch):
    b: dict = {"uids": [], "editados": [], "categorizados": [], "regras": [],
               "ok": True, "erro": None, "txs": _txs(),
               "cartoes": [{"id": "k1", "nome": "Cartão Teste"}]}

    def ler(fn):
        def f(*a, **kw):
            b["uids"].append(require_user())
            return fn(*a, **kw)
        return f

    def atualizar(**kw):
        b["uids"].append(require_user())
        if b["erro"]:
            raise b["erro"]
        b["editados"].append(kw)
        return (True, "ok") if b["ok"] else (False, b.get(
            "recusa", "Transação, conta ou categoria indisponível para este usuário."))

    def definir(tx_id, categoria):
        b["uids"].append(require_user())
        if b["erro"]:
            raise b["erro"]
        b["categorizados"].append((tx_id, categoria))
        return (True, "ok") if b["ok"] else (False, "falhou")

    def regra(palavra, categoria):
        if b.get("erro_regra"):
            raise b["erro_regra"]
        b["regras"].append((palavra, categoria))
        return (False, "detalhe interno") if b.get("regra_recusa") else (True, "ok")

    monkeypatch.setattr(controle, "get_opcoes_formulario", ler(lambda: {
        "categorias": [{"id": "c1", "nome": "Mercado"}, {"id": "c2", "nome": "Compras"}],
        "contas": []}))
    monkeypatch.setattr(controle, "get_contas_cartao_credito", ler(lambda: b["cartoes"]))
    monkeypatch.setattr(controle, "get_transacoes_cartao_credito_estrito", ler(lambda: b["txs"]))
    monkeypatch.setattr(controle, "atualizar_transacao_cartao", atualizar)
    monkeypatch.setattr(controle, "definir_categoria_transacao_cartao", definir)
    monkeypatch.setattr(controle, "add_card_category_rule", regra)
    return b


def _edicao(**extra):
    corpo = {"id": "1", "descricao": " MERCADO TESTE ", "valor": 210.5,
             "vencimento": "2026-05-10", "compra": "2026-05-05", "categoria_id": "c1",
             "conta_id": "k1", "parcela_atual": 1, "parcela_total": 1, "status": "settled"}
    corpo.update(extra)
    return corpo


# ── opções ───────────────────────────────────────────────────────────────────

def test_opcoes_lidas_como_dono(banco):
    r = cliente.get(f"{BASE}/opcoes")
    assert r.status_code == 200
    d = r.json()
    assert d["categorias"] == [{"id": "c1", "nome": "Mercado"}, {"id": "c2", "nome": "Compras"}]
    assert d["cartoes"] == [{"id": "k1", "nome": "Cartão Teste"}]
    assert d["aviso_sem_cartao"] is None
    assert d["status"] == ["pending", "settled"]
    assert d["rotulo_revisao"] == REVIEW_SENTINEL
    assert REVIEW_SENTINEL not in d["categorias_revisao"] and "Mercado" in d["categorias_revisao"]
    assert set(banco["uids"]) == {DONO}


def test_opcoes_sem_cartao_avisa(banco):
    banco["cartoes"] = []
    assert "Nenhum cartão" in cliente.get(f"{BASE}/opcoes").json()["aviso_sem_cartao"]


def test_sem_dono_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get(f"{BASE}/opcoes").status_code == 503
    assert cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN).status_code == 503
    assert banco["editados"] == []


# ── editar ───────────────────────────────────────────────────────────────────

def test_editar_preserva_sinal_e_grava_como_dono(banco):
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "mensagem": "Lançamento atualizado."}
    (kw,) = banco["editados"]
    assert kw == {"tx_id": "1", "descricao": "MERCADO TESTE", "valor": -210.5,
                  "data_vencimento": date(2026, 5, 10), "data_compra": date(2026, 5, 5),
                  "categoria_id": "c1", "conta_id": "k1", "installment_current": 1,
                  "installment_total": 1, "status": "settled"}
    assert set(banco["uids"]) == {DONO}


def test_editar_estorno_mantem_sinal_positivo(banco):
    cliente.post(f"{BASE}/editar", json=_edicao(id="3", valor=30), headers=COM_TOKEN)
    assert banco["editados"][0]["valor"] == 30.0


def test_editar_sem_categoria_grava_none(banco):
    cliente.post(f"{BASE}/editar", json=_edicao(categoria_id=None), headers=COM_TOKEN)
    assert banco["editados"][0]["categoria_id"] is None


@pytest.mark.parametrize("extra, trecho", [
    ({"id": "99"}, "não encontrado"),
    ({"conta_id": "k-outro"}, "Cartão inválido"),
    ({"categoria_id": "c-outra"}, "Categoria inválida"),
    ({"status": "cancelled"}, "Status inválido"),
    ({"descricao": "   "}, "descrição"),
    ({"valor": -1}, "maior que zero"),
    ({"valor": 2e9}, "teto"),
    ({"parcela_atual": 3, "parcela_total": 2}, "parcela atual"),
])
def test_editar_recusa_o_que_a_tela_nao_ofereceu(banco, extra, trecho):
    r = cliente.post(f"{BASE}/editar", json=_edicao(**extra), headers=COM_TOKEN)
    assert r.status_code == 422
    assert trecho in r.json()["detail"]
    assert banco["editados"] == []


def test_editar_aceita_o_status_atual_fora_do_padrao(banco):
    banco["txs"][0]["status"] = "cancelled"
    r = cliente.post(f"{BASE}/editar", json=_edicao(status="cancelled"), headers=COM_TOKEN)
    assert r.status_code == 200 and banco["editados"][0]["status"] == "cancelled"


def test_editar_recusa_do_banco_vira_mensagem(banco):
    banco["ok"] = False
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.json() == {"ok": False, "mensagem":
                        "Erro: Transação, conta ou categoria indisponível para este usuário."}


def test_editar_falha_devolvida_pelo_core_nao_vaza_o_detalhe(banco):
    # O core devolve str(exc) no mesmo canal das recusas de negócio.
    banco["ok"] = False
    banco["recusa"] = "relation secreto does not exist"
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.json() == {"ok": False, "mensagem": cc.MSG_FALHA}
    assert "secreto" not in r.text


def test_recusas_conhecidas_cobrem_o_que_o_core_devolve():
    fonte = inspect.getsource(controle.atualizar_transacao_cartao)
    achadas = re.findall(r'return False, "([^"]+)"', fonte)
    assert achadas
    for m in achadas:
        assert m.startswith(cc.RECUSAS_CONHECIDAS), m


def test_editar_excecao_nao_vaza_detalhe(banco):
    banco["erro"] = RuntimeError("segredo-do-banco")
    r = cliente.post(f"{BASE}/editar", json=_edicao(), headers=COM_TOKEN)
    assert r.json() == {"ok": False, "mensagem": cc.MSG_FALHA}
    assert "segredo" not in r.text


# ── categorizar ──────────────────────────────────────────────────────────────

def test_categorizar_com_regra_pelo_estabelecimento_lido(banco):
    r = cliente.post(f"{BASE}/categorizar", headers=COM_TOKEN,
                     json={"itens": [{"id": "2", "categoria": "Compras", "criar_regra": True}]})
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "gravou": True,
                        "mensagem": "1 lançamento(s) categorizado(s) · 1 regra(s) aprendida(s)."}
    assert banco["categorizados"] == [("2", "Compras")]
    assert banco["regras"] == [("LOJA TESTE", "Compras")]


def test_categorizar_sem_regra(banco):
    r = cliente.post(f"{BASE}/categorizar", headers=COM_TOKEN,
                     json={"itens": [{"id": "2", "categoria": "Compras", "criar_regra": False}]})
    assert r.json()["mensagem"] == "1 lançamento(s) categorizado(s)."
    assert banco["regras"] == []


@pytest.mark.parametrize("itens, trecho", [
    ([], "pelo menos uma linha"),
    ([{"id": "2", "categoria": REVIEW_SENTINEL}], "Categoria inválida"),
    ([{"id": "2", "categoria": "Inventada"}], "Categoria inválida"),
    ([{"id": "2", "categoria": "Compras"}, {"id": "2", "categoria": "Mercado"}], "repetido"),
    ([{"id": "1", "categoria": "Compras"}], "já categorizado"),
])
def test_categorizar_recusa(banco, itens, trecho):
    r = cliente.post(f"{BASE}/categorizar", json={"itens": itens}, headers=COM_TOKEN)
    assert r.status_code == 422
    assert trecho in r.json()["detail"]
    assert banco["categorizados"] == []


def test_categorizar_falha_vira_mensagem(banco):
    banco["ok"] = False
    r = cliente.post(f"{BASE}/categorizar", headers=COM_TOKEN,
                     json={"itens": [{"id": "2", "categoria": "Compras"}]})
    assert r.json() == {"ok": False, "mensagem": cc.MSG_FALHA_CATEGORIZAR, "gravou": False}
    assert banco["regras"] == []


@pytest.mark.parametrize("falha", ["recusa", "excecao"])
def test_categorizar_regra_que_falha_e_dita(banco, falha):
    """A categoria grava; a regra que falha não some no "sucesso" (achado do Codex no #931)."""
    if falha == "recusa":
        banco["regra_recusa"] = True
    else:
        banco["erro_regra"] = RuntimeError("detalhe interno")
    r = cliente.post(f"{BASE}/categorizar", headers=COM_TOKEN,
                     json={"itens": [{"id": "2", "categoria": "Compras", "criar_regra": True}]})
    corpo = r.json()
    assert corpo["ok"] is False and corpo["gravou"] is True
    assert corpo["mensagem"] == ("1 lançamento(s) categorizado(s). "
                                 + cc.MSG_FALHA_REGRA.format(n=1))
    assert banco["categorizados"] == [("2", "Compras")]
    assert "detalhe interno" not in r.text


def test_categorizar_parcial_avisa_que_gravou(banco, monkeypatch):
    """Um grava, outro falha: `gravou` faz a tela recarregar (achado do Codex no #931)."""
    banco["txs"] = banco["txs"] + [_tx(4, "LOJA TESTE B", 50, MAI, categoria=REVIEW_SENTINEL)]
    original = controle.definir_categoria_transacao_cartao

    def definir(tx_id, categoria):
        return (False, "falhou") if tx_id == "4" else original(tx_id, categoria)

    monkeypatch.setattr(controle, "definir_categoria_transacao_cartao", definir)
    r = cliente.post(f"{BASE}/categorizar", headers=COM_TOKEN, json={"itens": [
        {"id": "2", "categoria": "Compras", "criar_regra": False},
        {"id": "4", "categoria": "Mercado", "criar_regra": False}]})
    assert r.json() == {"ok": False, "gravou": True, "mensagem":
                        "1 lançamento(s) categorizado(s). " + cc.MSG_FALHA_CATEGORIZAR}


# ── segurança ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("rota, corpo", [
    ("editar", _edicao()),
    ("categorizar", {"itens": [{"id": "2", "categoria": "Compras"}]}),
])
def test_sem_token_403_e_campo_a_mais_422(banco, rota, corpo):
    assert cliente.post(f"{BASE}/{rota}", json=corpo).status_code in (401, 403)
    assert cliente.post(f"{BASE}/{rota}", json={**corpo, "user_id": DONO},
                        headers=COM_TOKEN).status_code == 422
    assert banco["editados"] == [] and banco["categorizados"] == []
