"""Cliente Pluggy (Meu Pluggy) e prévia: tudo com respostas falsas, sem rede.

Os ids e valores abaixo são inventados. O repositório é público.
"""
from __future__ import annotations

from datetime import date

import pytest
import requests

from core.open_finance import pluggy
from core.open_finance.pluggy import (
    Credenciais,
    PluggyAuthError,
    PluggyClient,
    PluggyConfigError,
    PluggyError,
    credenciais_do_ambiente,
    item_ids_do_ambiente,
)
from core.open_finance.resumo import formatar_conta, resumir_conta, resumir_item
from scripts import open_finance_previa

ITEM = "11111111-2222-3333-4444-555555555555"
CONTA_BANCO = "aaaaaaaa-0000-0000-0000-00000000b001"
CONTA_CARTAO = "aaaaaaaa-0000-0000-0000-00000000c002"
SEGREDO = "segredo-falso-nao-real"


class Resp:
    def __init__(self, status: int, corpo=None, headers=None):
        self.status_code = status
        self._corpo = corpo
        self.headers = headers or {}

    def json(self):
        if self._corpo is None:
            raise ValueError("sem json")
        return self._corpo


class SessaoFalsa:
    """Responde por fila; registra cada chamada."""

    def __init__(self, gets=(), posts=None):
        self.gets = list(gets)
        self.posts = list(posts) if posts is not None else [Resp(200, {"apiKey": "chave-1"})]
        self.chamadas: list[tuple] = []

    def post(self, url, json=None, timeout=None):
        self.chamadas.append(("POST", url, json))
        item = self.posts.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def get(self, url, params=None, headers=None, timeout=None):
        self.chamadas.append(("GET", url, params, (headers or {}).get("X-API-KEY")))
        item = self.gets.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _cliente(sessao, **kw):
    esperas: list[float] = []
    cliente = PluggyClient(
        Credenciais("cid-falso", SEGREDO), session=sessao, base_url="https://api.teste", dormir=esperas.append, **kw
    )
    return cliente, esperas


# ── ambiente ────────────────────────────────────────────────────────────
def test_credenciais_faltando_diz_o_nome_e_nunca_o_valor():
    with pytest.raises(PluggyConfigError, match="PLUGGY_CLIENT_SECRET"):
        credenciais_do_ambiente({"PLUGGY_CLIENT_ID": "cid"})


def test_repr_nao_mostra_o_secret():
    cred = credenciais_do_ambiente({"PLUGGY_CLIENT_ID": "cid", "PLUGGY_CLIENT_SECRET": SEGREDO})
    assert SEGREDO not in repr(cred)
    cliente, _ = _cliente(SessaoFalsa())
    assert SEGREDO not in repr(cliente)


def test_item_ids_sem_repeticao_e_valida_uuid():
    outro = "66666666-7777-8888-9999-000000000000"
    env = {"PLUGGY_ITEM_IDS": f" {ITEM}, {outro},{ITEM.upper()} ,"}
    assert item_ids_do_ambiente(env) == [ITEM, outro]
    with pytest.raises(PluggyConfigError, match="UUID"):
        item_ids_do_ambiente({"PLUGGY_ITEM_IDS": "nao-e-uuid"})
    with pytest.raises(PluggyConfigError, match="PLUGGY_ITEM_IDS"):
        item_ids_do_ambiente({"PLUGGY_ITEM_IDS": " , "})


# ── autenticação e repetição ────────────────────────────────────────────
def test_autentica_uma_vez_e_manda_a_chave_no_cabecalho():
    sessao = SessaoFalsa(gets=[Resp(200, {"id": ITEM}), Resp(200, {"id": ITEM})])
    cliente, _ = _cliente(sessao)
    cliente.item(ITEM)
    cliente.item(ITEM)
    posts = [c for c in sessao.chamadas if c[0] == "POST"]
    assert len(posts) == 1
    assert posts[0][1] == "https://api.teste/auth"
    assert posts[0][2] == {"clientId": "cid-falso", "clientSecret": SEGREDO}
    assert all(c[3] == "chave-1" for c in sessao.chamadas if c[0] == "GET")


def test_chave_vencida_renova_uma_vez():
    sessao = SessaoFalsa(
        gets=[Resp(401, {"codeDescription": "EXPIRED"}), Resp(200, {"id": ITEM})],
        posts=[Resp(200, {"apiKey": "chave-1"}), Resp(200, {"apiKey": "chave-2"})],
    )
    cliente, _ = _cliente(sessao)
    assert cliente.item(ITEM) == {"id": ITEM}
    gets = [c for c in sessao.chamadas if c[0] == "GET"]
    assert [g[3] for g in gets] == ["chave-1", "chave-2"]


def test_recusa_depois_de_renovar_vira_erro_de_autenticacao():
    sessao = SessaoFalsa(
        gets=[Resp(403), Resp(403, {"codeDescription": "FORBIDDEN"})],
        posts=[Resp(200, {"apiKey": "chave-1"}), Resp(200, {"apiKey": "chave-2"})],
    )
    cliente, _ = _cliente(sessao)
    with pytest.raises(PluggyAuthError) as erro:
        cliente.item(ITEM)
    assert erro.value.codigo == "FORBIDDEN"
    assert SEGREDO not in str(erro.value)


def test_secret_recusado_no_auth():
    sessao = SessaoFalsa(posts=[Resp(401, {"codeDescription": "INVALID_CREDENTIALS"})])
    cliente, _ = _cliente(sessao)
    with pytest.raises(PluggyAuthError) as erro:
        cliente.item(ITEM)
    assert SEGREDO not in str(erro.value)


def test_secret_recusado_no_auth_nao_repete():
    sessao = SessaoFalsa(posts=[Resp(401), Resp(200, {"apiKey": "nao-devia-chegar"})])
    cliente, esperas = _cliente(sessao)
    with pytest.raises(PluggyAuthError):
        cliente.item(ITEM)
    assert esperas == [] and len(sessao.posts) == 1


def test_auth_com_limite_de_taxa_espera_e_repete():
    sessao = SessaoFalsa(
        posts=[Resp(429, headers={"Retry-After": "2"}), Resp(503), Resp(200, {"apiKey": "chave-1"})],
        gets=[Resp(200, {"id": ITEM})],
    )
    cliente, esperas = _cliente(sessao)
    assert cliente.item(ITEM) == {"id": ITEM}
    assert esperas == [2.0, 4.0]


def test_auth_com_rede_instavel_repete_e_depois_desiste_sem_vazar():
    exc = requests.Timeout(f"lento {SEGREDO}")
    sessao = SessaoFalsa(posts=[exc, Resp(200, {"apiKey": "chave-1"})], gets=[Resp(200, {"id": ITEM})])
    cliente, esperas = _cliente(sessao)
    assert cliente.item(ITEM) == {"id": ITEM}
    assert esperas == [2.0]

    sessao = SessaoFalsa(posts=[exc, exc])
    cliente, _ = _cliente(sessao, max_tentativas=2)
    with pytest.raises(PluggyError, match="Timeout") as erro:
        cliente.item(ITEM)
    assert SEGREDO not in str(erro.value)


def test_auth_desiste_no_teto_de_tentativas():
    sessao = SessaoFalsa(posts=[Resp(500), Resp(500)])
    cliente, esperas = _cliente(sessao, max_tentativas=2)
    with pytest.raises(PluggyError) as erro:
        cliente.item(ITEM)
    assert erro.value.status == 500 and len(esperas) == 1


def test_429_espera_o_retry_after_e_repete():
    sessao = SessaoFalsa(gets=[Resp(429, headers={"Retry-After": "3"}), Resp(503), Resp(200, {"id": ITEM})])
    cliente, esperas = _cliente(sessao)
    assert cliente.item(ITEM) == {"id": ITEM}
    assert esperas == [3.0, 4.0]


def test_desiste_depois_do_teto_de_tentativas():
    sessao = SessaoFalsa(gets=[Resp(500), Resp(500)])
    cliente, esperas = _cliente(sessao, max_tentativas=2)
    with pytest.raises(PluggyError) as erro:
        cliente.item(ITEM)
    assert erro.value.status == 500
    assert len(esperas) == 1


def test_falha_de_rede_repete_e_depois_desiste_sem_vazar_detalhe():
    exc = requests.ConnectionError(f"host caiu {SEGREDO}")
    sessao = SessaoFalsa(gets=[exc, exc])
    cliente, _ = _cliente(sessao, max_tentativas=2)
    with pytest.raises(PluggyError, match="ConnectionError") as erro:
        cliente.item(ITEM)
    assert SEGREDO not in str(erro.value)


def test_404_nao_repete():
    sessao = SessaoFalsa(gets=[Resp(404, {"codeDescription": "ITEM_NOT_FOUND"})])
    cliente, esperas = _cliente(sessao)
    with pytest.raises(PluggyError) as erro:
        cliente.item(ITEM)
    assert erro.value.codigo == "ITEM_NOT_FOUND"
    assert esperas == []


# ── paginação ───────────────────────────────────────────────────────────
def test_contas_seguem_as_paginas():
    sessao = SessaoFalsa(
        gets=[
            Resp(200, {"results": [{"id": CONTA_BANCO}], "page": 1, "totalPages": 2}),
            Resp(200, {"results": [{"id": CONTA_CARTAO}], "page": 2, "totalPages": 2}),
        ]
    )
    cliente, _ = _cliente(sessao)
    assert [c["id"] for c in cliente.contas(ITEM)] == [CONTA_BANCO, CONTA_CARTAO]
    gets = [c for c in sessao.chamadas if c[0] == "GET"]
    assert [g[2]["page"] for g in gets] == [1, 2]
    assert all(g[2]["itemId"] == ITEM for g in gets)


def test_transacoes_usam_v2_com_cursor_e_datas():
    proximo = f"?accountId={CONTA_BANCO}&after=Y3Vyc29y"
    sessao = SessaoFalsa(
        gets=[
            Resp(200, {"results": [{"id": "t1"}, {"id": "t2"}], "next": proximo}),
            Resp(200, {"results": [{"id": "t3"}], "next": None}),
        ]
    )
    cliente, _ = _cliente(sessao)
    ids = [t["id"] for t in cliente.transacoes(CONTA_BANCO, desde=date(2026, 11, 1), ate=date(2026, 11, 30))]
    assert ids == ["t1", "t2", "t3"]
    primeira, segunda = [c for c in sessao.chamadas if c[0] == "GET"]
    assert primeira[1] == "https://api.teste/v2/transactions"
    assert primeira[2] == {"accountId": CONTA_BANCO, "dateFrom": "2026-11-01", "dateTo": "2026-11-30"}
    assert segunda[1] == "https://api.teste/v2/transactions" + proximo
    assert segunda[2] is None


def test_cursor_repetido_e_laco():
    pagina = Resp(200, {"results": [], "next": "?after=X"})
    sessao = SessaoFalsa(gets=[pagina, pagina])
    cliente, _ = _cliente(sessao)
    with pytest.raises(PluggyError, match="repetiu"):
        list(cliente.transacoes(CONTA_BANCO))


def test_teto_de_paginas(monkeypatch):
    monkeypatch.setattr(pluggy, "MAX_PAGINAS", 2)
    sessao = SessaoFalsa(gets=[Resp(200, {"results": [], "next": "?after=A"}), Resp(200, {"results": [], "next": "?after=B"})])
    cliente, _ = _cliente(sessao)
    with pytest.raises(PluggyError, match="demais"):
        list(cliente.transacoes(CONTA_BANCO))


# ── resumo e prévia ─────────────────────────────────────────────────────
TRANSACOES = [
    {"id": "t1", "date": "2026-11-03T00:00:00.000Z", "type": "DEBIT", "status": "POSTED",
     "description": "PADARIA FICTICIA", "amount": -12.5},
    {"id": "t2", "date": "2026-11-20T00:00:00.000Z", "type": "CREDIT", "status": "POSTED",
     "description": "PIX FICTICIO", "amount": 100.0},
    {"id": "t3", "date": "2026-11-10", "type": "DEBIT", "status": "PENDING",
     "description": "MERCADO FICTICIO", "amount": -40.0},
]


def test_resumo_conta_conta_e_nao_carrega_descricao_nem_valor():
    conta = {"id": CONTA_BANCO, "type": "BANK", "subtype": "CHECKING_ACCOUNT", "number": "0001/99999-0",
             "name": "Conta Ficticia", "balance": 1234.56}
    r = resumir_conta(conta, TRANSACOES)
    assert (r.transacoes, r.debitos, r.creditos, r.pendentes) == (3, 2, 1, 1)
    assert (r.primeira, r.ultima) == (date(2026, 11, 3), date(2026, 11, 20))
    assert r.destino == "checking"
    texto = formatar_conta(r)
    for sensivel in ("PADARIA", "PIX", "12.5", "1234", "99999", "Conta Ficticia", CONTA_BANCO):
        assert sensivel not in texto
    assert "fluxo de caixa" in texto


def test_cartao_vai_para_credit_card_e_tipo_desconhecido_fica_fora():
    assert resumir_conta({"id": CONTA_CARTAO, "type": "CREDIT", "subtype": "CREDIT_CARD"}, []).destino == "credit_card"
    outro = resumir_conta({"id": "x", "type": "INVESTMENT"}, [])
    assert outro.destino is None
    assert "fora do escopo" in formatar_conta(outro)
    assert "sem transações" in formatar_conta(outro)


def test_resumo_item_sem_consentimento():
    r = resumir_item({"connector": {"name": "MeuPluggy"}, "status": "UPDATED", "executionStatus": "SUCCESS"})
    assert (r.conector, r.status, r.consentimento_ate) == ("MeuPluggy", "UPDATED", None)


class ClienteFalso:
    def __init__(self):
        self.janelas = []

    def item(self, item_id):
        return {"connector": {"name": "MeuPluggy"}, "status": "UPDATED", "executionStatus": "SUCCESS",
                "lastUpdatedAt": "2026-12-13T08:00:00Z", "consentExpiresAt": "2027-12-01T00:00:00Z"}

    def contas(self, item_id):
        return [{"id": CONTA_BANCO, "type": "BANK", "subtype": "CHECKING_ACCOUNT"},
                {"id": CONTA_CARTAO, "type": "CREDIT", "subtype": "CREDIT_CARD"}]

    def transacoes(self, account_id, *, desde, ate):
        self.janelas.append((account_id, desde, ate))
        return iter(TRANSACOES if account_id == CONTA_BANCO else [])


def test_previa_lista_conexao_e_contas_sem_dado_sensivel():
    cliente = ClienteFalso()
    linhas = open_finance_previa.executar(cliente, [ITEM], dias=30, hoje=date(2026, 12, 14))
    texto = "\n".join(linhas)
    assert "consentimento até 2027-12-01" in texto
    assert "3 transações" in texto and "0 transações" in texto
    assert "cartão (fluxo futuro)" in texto
    assert linhas[-1] == "Nada foi gravado."
    assert cliente.janelas[0] == (CONTA_BANCO, date(2026, 11, 14), date(2026, 12, 14))
    for sensivel in ("PADARIA", "MERCADO", "-40", ITEM):
        assert sensivel not in texto


def test_main_sem_configuracao_sai_com_2(monkeypatch, capsys):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    for nome in ("PLUGGY_CLIENT_ID", "PLUGGY_CLIENT_SECRET", "PLUGGY_ITEM_IDS"):
        monkeypatch.delenv(nome, raising=False)
    assert open_finance_previa.main(["--dias", "7"]) == 2
    assert "PLUGGY_CLIENT_ID" in capsys.readouterr().err
