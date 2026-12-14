"""⚙️ Configurações → 🔁 Atualização de dados → 🏢 CNPJ, na web.

OFX sintético montado aqui ("EMPRESA TESTE", "LOJA TESTE"); o repositório do
Controle CNPJ é simulado -- nada aqui lê extrato real nem grava no banco.
Confere que as rotas chamam as MESMAS funções de ``core.pj`` do Streamlit,
como o dono configurado; que o arquivo é lido de novo no servidor a cada
pedido; que categoria e par têm de estar entre os oferecidos; que a
importação só grava se os pares forem os conferidos; que a conferência de
saldo usa a mesma conta da tela antiga; que toda rota POST exige o token e
recusa campo a mais; e que recusa do ambiente sai em frase neutra.
"""
from __future__ import annotations

import base64
from datetime import date

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_cnpj as cnpj
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core.config import settings
from core.pj import repositorio as repo
from core.pj.extratos import ler_extrato
from core.pj.plano_contas import PLANO_PADRAO, SEM_CATEGORIA
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "55555555-5555-5555-5555-555555555555"
LANC = "66666666-6666-6666-6666-666666666666"
BASE = "/api/configuracoes/importacao/cnpj"
NOME = "extrato_teste.ofx"

OFX = b"""OFXHEADER:100
DATA:OFXSGML
VERSION:102
ENCODING:USASCII
CHARSET:1252

<OFX>
<SIGNONMSGSRSV1><SONRS><FI><ORG>Banco Teste<FID>999</FI></SONRS></SIGNONMSGSRSV1>
<BANKMSGSRSV1><STMTTRNRS><STMTRS>
<CURDEF>BRL
<BANKACCTFROM><BANKID>999<ACCTID>00000-0<ACCTTYPE>CHECKING</BANKACCTFROM>
<BANKTRANLIST>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20260503<TRNAMT>5000.00<FITID>T1<NAME>EMPRESA TESTE<MEMO>Pix recebido</STMTTRN>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260505<TRNAMT>-120,00<FITID>T2<NAME>LOJA TESTE</STMTTRN>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260506<TRNAMT>-80,00<FITID>T3<NAME>LOJA TESTE DOIS</STMTTRN>
</BANKTRANLIST>
<LEDGERBAL><BALAMT>9800.00<DTASOF>20260506</LEDGERBAL>
</STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""

RECEITA = PLANO_PADRAO.nomes()[0]


def b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode("ascii")


MOVS = ler_extrato(OFX, NOME).movimentos


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "MOCK_MODE", False)


@pytest.fixture
def banco(monkeypatch):
    """Repositório simulado: o 1º movimento já foi gravado; o 2º tem par manual."""
    b: dict = {
        "uids": [], "importou": [],
        "ctx": {"ok": True, "ja_importadas": {MOVS[0]["chave"]},
                "regras": {}, "vinculos": {1: {
                    "transaction_id": LANC, "descricao": "LOJA TESTE manual",
                    "data": date(2026, 5, 4), "valor": -120.0, "forca": "forte",
                    "previsto": True}}},
        "empresa": {"saldo_inicial": 10000.0, "data_saldo_inicial": date(2026, 5, 1)},
        "lancs": [
            {"id": "a", "data": date(2026, 5, 3), "valor": 5000.0, "status": "pago"},
            {"id": LANC, "data": date(2026, 5, 4), "valor": -120.0, "status": "previsto"},
            {"id": "c", "data": date(2026, 5, 2), "valor": -5000.0, "status": "pago"},
        ],
        "resposta": {"ok": True, "message": "2 movimento(s) novo(s)."},
    }

    def preparar(movs):
        b["uids"].append(require_user())
        return b["ctx"]

    def importar(movs, arquivo, saldo):
        b["uids"].append(require_user())
        b["importou"].append({"movs": movs, "arquivo": arquivo, "saldo": saldo})
        return b["resposta"]

    monkeypatch.setattr(repo, "preparar_importacao", preparar)
    monkeypatch.setattr(repo, "plano_de_contas", lambda: PLANO_PADRAO)
    monkeypatch.setattr(repo, "obter_empresa", lambda: b["empresa"])
    monkeypatch.setattr(repo, "listar_lancamentos", lambda: b["lancs"])
    monkeypatch.setattr(repo, "importar_extrato", importar)
    return b


def _corpo(**extra) -> dict:
    return {"nome": NOME, "conteudo": b64(OFX), **extra}


def _assinatura() -> str:
    return cliente.post(f"{BASE}/conciliacao", json=_corpo(), headers=COM_TOKEN).json()["assinatura"]


def _importar(banco, **extra) -> dict:
    corpo = _corpo(
        categorias=[{"indice": 1, "categoria": SEM_CATEGORIA},
                    {"indice": 2, "categoria": RECEITA}],
        vincular=[1], assinatura=_assinatura(), **extra)
    return cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)


def test_contexto_diz_formatos_e_mock(monkeypatch):
    r = cliente.get(BASE).json()
    assert r["extensoes"] == ["ofx"]
    assert r["mock"] is False and r["aviso_mock"] is None
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    assert cliente.get(BASE).json()["aviso_mock"] == cnpj.MODO_MOCK


def test_previa_mostra_so_os_movimentos_novos_como_dono(banco):
    r = cliente.post(f"{BASE}/previa", json=_corpo(), headers=COM_TOKEN)
    assert r.status_code == 200
    p = r.json()
    assert p["formato"] == "OFX" and p["movimentos"] == 3 and p["ja_importados"] == 1
    assert p["periodo_inicio"] == "2026-05-03" and p["periodo_fim"] == "2026-05-06"
    assert [x["indice"] for x in p["linhas"]] == [1, 2]
    assert p["linhas"][0] == {"indice": 1, "data": "2026-05-05", "descricao": "LOJA TESTE",
                              "valor": -120.0, "categoria": p["linhas"][0]["categoria"]}
    assert p["categorias"][0] == SEM_CATEGORIA and RECEITA in p["categorias"]
    assert p["tem_saldo"] is True and p["pode_importar"] is True
    assert banco["uids"] == [DONO]


def test_previa_em_modo_mock_nao_deixa_importar(banco, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    p = cliente.post(f"{BASE}/previa", json=_corpo(), headers=COM_TOKEN).json()
    assert p["pode_importar"] is False


def test_arquivo_que_nao_e_extrato_vira_aviso_sem_linhas(banco):
    r = cliente.post(f"{BASE}/previa", json={"nome": "x.txt", "conteudo": b64(b"oi")},
                     headers=COM_TOKEN).json()
    assert r["linhas"] == [] and r["pode_importar"] is False
    assert "não reconhecido" in r["avisos"][0]
    assert banco["uids"] == []


def test_base64_invalido_e_422(banco):
    r = cliente.post(f"{BASE}/previa", json={"nome": NOME, "conteudo": "@@@"}, headers=COM_TOKEN)
    assert r.status_code == 422 and r.json()["detail"] == cnpj.ARQUIVO_INVALIDO


def test_conciliacao_marca_os_pares_e_confere_o_saldo_como_o_streamlit(banco):
    c = cliente.post(f"{BASE}/conciliacao", json=_corpo(), headers=COM_TOKEN).json()
    assert c["ok"] is True and len(c["assinatura"]) == 32
    assert c["vinculos"] == [{
        "indice": 1, "data_movimento": "2026-05-05", "descricao_movimento": "LOJA TESTE",
        "valor_movimento": -120.0, "previsto": True, "data": "2026-05-04",
        "descricao": "LOJA TESTE manual", "forca": "par forte", "marcado": True}]
    # Abertura 10000 em 01/05, pagos +5000 e -5000, o previsto conciliado vira
    # pago (-120) e o movimento novo entra (-80): 9800, o saldo do banco.
    conf = c["conferencia"]
    assert conf["tipo"] == "comparada" and conf["data"] == "2026-05-06"
    assert conf["saldo_banco"] == 9800.0 and conf["saldo_app"] == 9800.0
    assert conf["diferenca"] == 0.0 and conf["fecha"] is True


def test_desmarcar_o_par_cria_lancamento_e_abre_diferenca(banco):
    c = cliente.post(f"{BASE}/conciliacao", json=_corpo(desmarcar=[1]),
                     headers=COM_TOKEN).json()
    assert c["vinculos"][0]["marcado"] is False
    # O previsto continua previsto e o movimento entra como pago novo: mesma conta.
    assert c["conferencia"]["saldo_app"] == 9800.0


def test_primeiro_extrato_com_saldo_define_a_abertura(banco):
    banco["empresa"] = None
    conf = cliente.post(f"{BASE}/conciliacao", json=_corpo(), headers=COM_TOKEN).json()["conferencia"]
    assert conf["tipo"] == "primeiro" and conf["saldo_banco"] == 9800.0
    assert conf["saldo_app"] is None


def test_importar_grava_categoria_e_par_com_as_funcoes_do_core(banco):
    r = _importar(banco)
    assert r.status_code == 200 and r.json() == {"ok": True, "mensagem": "2 movimento(s) novo(s)."}
    gravado = banco["importou"][0]
    assert gravado["arquivo"] == NOME
    assert gravado["saldo"] == {"data": date(2026, 5, 6), "valor": 9800.0}
    m1, m2 = gravado["movs"]
    assert m1["chave"] == MOVS[1]["chave"] and m1["categoria"] is None
    assert m1["vincular_id"] == LANC
    assert m2["categoria"] == PLANO_PADRAO.codigo_por_nome()[RECEITA]
    assert "vincular_id" not in m2
    assert set(banco["uids"]) == {DONO}


def test_importar_sem_marcar_o_par_nao_vincula(banco):
    corpo = _corpo(categorias=[{"indice": 1, "categoria": SEM_CATEGORIA},
                               {"indice": 2, "categoria": SEM_CATEGORIA}],
                   vincular=[], assinatura=_assinatura())
    assert cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN).status_code == 200
    assert all("vincular_id" not in m for m in banco["importou"][0]["movs"])


def test_categoria_fora_da_lista_e_recusada(banco):
    corpo = _corpo(categorias=[{"indice": 1, "categoria": "Inventada"},
                               {"indice": 2, "categoria": SEM_CATEGORIA}],
                   vincular=[], assinatura=_assinatura())
    r = cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422 and r.json()["detail"] == cnpj.CATEGORIA_DESCONHECIDA
    assert banco["importou"] == []


def test_movimentos_novos_diferentes_da_previa_sao_recusados(banco):
    corpo = _corpo(categorias=[{"indice": 2, "categoria": SEM_CATEGORIA}],
                   vincular=[], assinatura=_assinatura())
    r = cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422 and r.json()["detail"] == cnpj.ARQUIVO_MUDOU
    assert banco["importou"] == []


def test_par_que_nao_foi_proposto_e_recusado(banco):
    corpo = _corpo(categorias=[{"indice": 1, "categoria": SEM_CATEGORIA},
                               {"indice": 2, "categoria": SEM_CATEGORIA}],
                   vincular=[2], assinatura=_assinatura())
    r = cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422 and r.json()["detail"] == cnpj.VINCULO_DESCONHECIDO
    assert banco["importou"] == []


def test_pares_que_mudaram_desde_a_conferencia_barram_a_gravacao(banco):
    assinatura = _assinatura()
    banco["ctx"]["vinculos"] = {1: {**banco["ctx"]["vinculos"][1], "transaction_id": "outro"}}
    corpo = _corpo(categorias=[{"indice": 1, "categoria": SEM_CATEGORIA},
                               {"indice": 2, "categoria": SEM_CATEGORIA}],
                   vincular=[1], assinatura=assinatura)
    r = cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 422 and r.json()["detail"] == cnpj.CONCILIACAO_MUDOU
    assert banco["importou"] == []


def test_sem_conciliacao_par_marcado_nao_grava(banco):
    assinatura = _assinatura()
    banco["ctx"] = {**banco["ctx"], "ok": False}
    corpo = _corpo(categorias=[{"indice": 1, "categoria": SEM_CATEGORIA},
                               {"indice": 2, "categoria": SEM_CATEGORIA}],
                   vincular=[1], assinatura=assinatura)
    r = cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 503 and r.json()["detail"] == cnpj.SEM_REVALIDAR
    assert banco["importou"] == []


def test_sem_movimento_novo_grava_so_o_saldo(banco):
    banco["ctx"] = {"ok": True, "ja_importadas": {m["chave"] for m in MOVS},
                    "regras": {}, "vinculos": {}}
    corpo = _corpo(categorias=[], vincular=[], assinatura=_assinatura())
    r = cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN)
    assert r.status_code == 200
    assert banco["importou"][0]["movs"] == []
    assert banco["importou"][0]["saldo"]["valor"] == 9800.0


def test_recusa_do_ambiente_vira_frase_neutra(banco):
    banco["resposta"] = {"ok": False, "message": "erro técnico com detalhe interno"}
    r = _importar(banco).json()
    assert r == {"ok": False, "mensagem": cnpj.FALHA_IMPORTACAO}


def test_falha_do_banco_e_503_neutro(banco, monkeypatch):
    def explode(_movs):
        raise RuntimeError("conexão recusada em host interno")

    monkeypatch.setattr(repo, "preparar_importacao", explode)
    r = cliente.post(f"{BASE}/previa", json=_corpo(), headers=COM_TOKEN)
    assert r.status_code == 503 and r.json()["detail"] == cnpj.FALHA_BANCO


def test_sem_dono_e_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.post(f"{BASE}/previa", json=_corpo(), headers=COM_TOKEN)
    assert r.status_code == 503


@pytest.mark.parametrize("rota", ["previa", "conciliacao", "importar"])
def test_post_exige_token(banco, rota):
    assert cliente.post(f"{BASE}/{rota}", json=_corpo()).status_code in (401, 403)


def test_campo_a_mais_e_recusado(banco):
    r = cliente.post(f"{BASE}/previa", json=_corpo(linhas=[]), headers=COM_TOKEN)
    assert r.status_code == 422


def test_assinatura_e_obrigatoria(banco):
    corpo = _corpo(categorias=[], vincular=[])
    assert cliente.post(f"{BASE}/importar", json=corpo, headers=COM_TOKEN).status_code == 422
