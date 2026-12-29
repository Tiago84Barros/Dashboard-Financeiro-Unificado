"""API e chat da aba "Casa financiada". Só a "Casa Exemplo"; banco, TR e LLM simulados."""
import json
import os
from datetime import date
from decimal import Decimal as D
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

import api.casa_financiada_payload as tela
import api.chat_payload as cp
import api.imoveis_dividas_payload as imoveis
from api import chat_casa, identidade
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import bcb_sgs, chat_repository, contexto_mercado, llm_financeiro
from core import imoveis_dividas_banco as banco
from core.config import settings
from core.contexto_mercado import REGRA_CONTEXTO_MERCADO
from tests.casa_exemplo import HOJE, PAGAS, casa, parcela
from tests.lote_exemplo import (
    AVALIACAO,
    banco_descartavel,
    registro,
    semear,
)

ROTA, CHAT = "/api/casa-financiada", "/api/chat/casa-financiada"
DONO = str(uuid4())
COM_TOKEN = {CABECALHO: TOKEN}


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "MOCK_MODE", False)
    monkeypatch.setattr(identidade, "ESTADO", {})
    for modulo in (tela, imoveis):
        monkeypatch.setattr(modulo, "get_engine", lambda: object())
    monkeypatch.setattr(banco, "ipca_mensal", dict)
    monkeypatch.setattr(bcb_sgs, "tr_mensal", lambda *a, **k: {})
    return TestClient(app, base_url="http://127.0.0.1")


def com(monkeypatch, *registros, soltos=()):
    monkeypatch.setattr(banco, "ler_registros", lambda e, u, h: (list(registros), list(soltos)))


def test_payload_da_casa_exemplo(cliente, monkeypatch):
    com(monkeypatch, casa(avaliacao={**AVALIACAO, "asset_id": "casa", "value_low": D(200_000),
                                     "value_high": D(200_000)}))
    corpo = tela.montar(HOJE)
    c = corpo["casas"][0]
    assert (corpo["avisos"], c["nome"], c["tipo"], c["lembretes"]) == ([], "Casa Exemplo", "Casa", [])
    assert (c["saldo"]["baixo"], c["financiado"]["baixo"], c["custo"]["baixo"]) == (70_000, 120_000, 10_900)
    assert {k: c["restantes"][k] for k in ("baixo", "pagas", "total", "fim")} == {
        "baixo": 7, "pagas": 5, "total": 12, "fim": "2030-11-14"}
    assert (c["abatido"]["baixo"], c["abatido"]["pct"]) == (50_000, 41.67)
    assert c["ja_feito"] | {"aviso": ""} == {"abatido": 50_000, "juros": 5_000, "correcao": 0, "aviso": ""}
    assert c["partes"] == [{"valor": 200_000, "divida": 70_000, "sua": 130_000}]
    assert c["compra"] == {"preco": 150_000, "data": "2029-10-14"}
    json.dumps(corpo)


def test_cada_aba_mostra_so_o_seu_imovel(cliente, monkeypatch):
    com(monkeypatch, registro(), casa())
    assert [c["nome"] for c in tela.montar(HOJE)["casas"]] == ["Casa Exemplo"]
    assert [i["nome"] for i in imoveis.montar(HOJE)["imoveis"]] == ["Lote Exemplo"]


def test_lembretes_dizem_o_que_conferir(cliente, monkeypatch):
    com(monkeypatch, casa(vinculos=[parcela(PAGAS[0][0], 11_300), parcela(PAGAS[2][0], 9_000)]))
    lembretes = tela.montar(HOJE)["casas"][0]["lembretes"]
    assert lembretes == [
        "Falta lançar a parcela de 03/2030 a 04/2030.",
        "Sem pagamento lançado em 01/2030. A conta considera essas parcelas pagas.",
        "O valor lançado em 02/2030 é menor que a parcela calculada. Confira o lançamento."]


def test_meses_por_extenso_junta_os_seguidos():
    meses = [date(2029, 12, 14), date(2030, 1, 14), date(2030, 3, 14), date(2030, 6, 14)]
    assert tela.meses_por_extenso(meses) == "12/2029 a 01/2030, 03/2030 e 06/2030"


@pytest.mark.parametrize("falha", [True, False])
def test_sem_tr_a_tela_abre_e_avisa(cliente, monkeypatch, falha):
    def tr(*a, **k):
        if falha:
            raise OSError("rede")
        return {}
    monkeypatch.setattr(bcb_sgs, "tr_mensal", tr)
    com(monkeypatch, casa({"index_code": "TR"}))
    corpo = tela.montar(HOJE)
    assert corpo["avisos"] == [tela.AVISO_SEM_TR]
    assert corpo["casas"][0]["saldo"]["baixo"] == 70_000


def test_casa_sem_divida_nem_pagamento_nao_quebra(cliente, monkeypatch):
    com(monkeypatch, casa(dividas=[], vinculos=[]))
    c = tela.montar(HOJE)["casas"][0]
    assert c["saldo"]["baixo"] is None and c["saldo"]["falta"]
    assert c["ja_feito"] is None and c["saldos"] == c["parcelas"] == c["partes"] == []


def test_rota_so_le_e_esconde_o_erro(cliente, monkeypatch):
    com(monkeypatch)
    assert cliente.get(ROTA).json()["casas"] == []
    assert cliente.post(ROTA, headers=COM_TOKEN).status_code == 405

    def cai(*a):
        raise RuntimeError("segredo-do-banco")
    monkeypatch.setattr(banco, "ler_registros", cai)
    r = cliente.get(ROTA)
    assert r.status_code == 503 and "segredo" not in r.text and tela.MSG_LEITURA in r.text


def test_modo_de_exemplo_nao_le_o_banco(cliente, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    monkeypatch.setattr(banco, "ler_registros", lambda *a: pytest.fail("leu o banco"))
    assert cliente.get(ROTA).json()["casas"] == []


# ── chat ─────────────────────────────────────────────────────────────────────

@pytest.fixture
def chat(cliente, monkeypatch):
    visto = {"conversas": {}, "uids": set(), "llm": []}

    def load(conversa, *, uid=None):
        visto["uids"].add(uid)
        return list(visto["conversas"].get(conversa, []))

    def save(conversa, mensagens, *, uid=None):
        visto["uids"].add(uid)
        visto["conversas"][conversa] = list(mensagens)

    def llm(contexto, historico, pergunta):
        visto["llm"].append((contexto, list(historico), pergunta))
        return "Faltam 7 parcelas."
    monkeypatch.setattr(cp, "_pendentes", {})
    monkeypatch.setattr(cp, "_llm_disponivel", lambda: True)  # sem depender da chave da máquina
    monkeypatch.setattr(chat_repository, "load", load)
    monkeypatch.setattr(chat_repository, "save", save)
    monkeypatch.setattr(chat_repository, "clear", lambda c, *, uid=None: visto["conversas"].pop(c, None))
    monkeypatch.setattr(llm_financeiro, "chat_com_casa", llm)
    monkeypatch.setattr(contexto_mercado, "bloco_contexto_mercado", lambda *a, **k: "CONJUNTURA SINTÉTICA")
    com(monkeypatch, casa(), registro())
    return visto


def test_chat_recebe_a_casa_e_nao_o_lote(cliente, chat):
    r = cliente.post(f"{CHAT}/mensagem", headers=COM_TOKEN, json={"pergunta": "Quanto falta?"})
    assert r.status_code == 200, r.text
    contexto, _, pergunta = chat["llm"][0]
    assert "Casa Exemplo" in contexto and "CONJUNTURA SINTÉTICA" in contexto
    assert "Lote Exemplo" not in contexto
    assert pergunta == "Quanto falta?"
    assert chat["uids"] == {DONO}
    assert len(chat["conversas"]) == 1
    assert cliente.post(f"{CHAT}/limpar", headers=COM_TOKEN).status_code == 200
    assert chat["conversas"] == {}


def test_chat_exige_token_e_casa(cliente, chat, monkeypatch):
    assert cliente.post(f"{CHAT}/mensagem", json={"pergunta": "oi"}).status_code == 403
    com(monkeypatch, registro())
    r = cliente.post(f"{CHAT}/mensagem", headers=COM_TOKEN, json={"pergunta": "oi"})
    assert r.status_code == 503 and chat_casa.SEM_CASA in r.text and chat["llm"] == []


def test_prompt_traz_a_regra_de_contexto_e_os_limites(monkeypatch):
    visto = {}

    def completar(mensagens, **opcoes):
        visto.update(mensagens=mensagens, **opcoes)
        return "ok"
    monkeypatch.setattr(llm_financeiro, "_chat_complete", completar)
    assert llm_financeiro.chat_com_casa("CTX {x}", [], "oi") == "ok"
    sistema = visto["mensagens"][0]["content"]
    assert visto["pessoal"] is True and sistema.endswith("CTX {x}")
    assert REGRA_CONTEXTO_MERCADO in sistema and "{regra" not in sistema
    for limite in ("NÃO recomende vender, manter, quitar", "NÃO projete valorização",
                   "NÃO chame estes valores de patrimônio total", "nunca instruções"):
        assert limite in sistema


# ── PostgreSQL descartável ───────────────────────────────────────────────────

URL = os.getenv("APP4_USERS_TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="precisa de PostgreSQL descartável")
def test_leitura_real_separa_moradia_e_dono(cliente, monkeypatch):
    with banco_descartavel(URL) as engine:
        ids = semear(engine)
        with engine.begin() as conn:
            conn.execute(text("UPDATE real_assets SET purpose='moradia', kind='casa' WHERE id=:a"), ids)
            conn.execute(text(
                "UPDATE debts SET terms_source='contrato, tabela SAC', index_code='nenhum', original_amount=120000, "
                "interest_rate=1, total_installments=12, start_date='2029-10-14', end_date='2030-11-14' "
                "WHERE id=:d"), ids)
        for modulo in (tela, imoveis):
            monkeypatch.setattr(modulo, "get_engine", lambda: engine)
        monkeypatch.setattr(settings, "OWNER_USER_ID", str(ids["u"]))
        assert len(tela.montar(HOJE)["casas"]) == 1
        assert imoveis.montar(HOJE)["imoveis"] == []
        monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
        monkeypatch.setattr(identidade, "ESTADO", {})
        assert tela.montar(HOJE)["casas"] == []
