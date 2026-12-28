"""API do bloco "Imóveis e dívidas": payload, token, recusas e falhas.

Os testes com PostgreSQL pulam sem ``APP4_USERS_TEST_DATABASE_URL``.
"""
import os
from datetime import date
from decimal import Decimal as D
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api import identidade
from api import imoveis_dividas_payload as tela
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import imoveis_dividas_banco as banco
from core import imoveis_dividas_quadro as qd
from core.config import settings
from tests.lote_exemplo import (
    AVALIACAO,
    HOJE,
    IPCA,
    MES,
    MES_ANTERIOR,
    banco_descartavel,
    financiado,
    lancar,
    linha_saldo,
    linha_solta,
    registro,
    semear,
)

DONO, IMOVEL, PAGAMENTO = (str(uuid4()) for _ in range(3))
BASE = "/api/configuracoes/imoveis-dividas"
COM_TOKEN = {CABECALHO: TOKEN}
CORPOS = {
    "gasto": {"imovel_id": IMOVEL, "lancamento_id": PAGAMENTO, "papel": "condominio"},
    "parcela": {"imovel_id": IMOVEL, "lancamento_id": PAGAMENTO},
    "saldo": {"imovel_id": IMOVEL, "em": "2030-04-10", "saldo": 50000, "da_construtora": True},
    "valor": {"imovel_id": IMOVEL, "em": "2030-04-10", "baixo": 60000, "alto": 70000,
              "fonte": "corretor"}}
GRAVADORES = {"gasto": "confirmar_gasto", "parcela": "confirmar_parcela", "saldo": "informar_saldo",
              "valor": "informar_valor"}


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "MOCK_MODE", False)
    monkeypatch.setattr(identidade, "ESTADO", {})
    monkeypatch.setattr(tela, "get_engine", lambda: object())
    monkeypatch.setattr(banco, "ipca_mensal", lambda: IPCA)
    return TestClient(app, base_url="http://127.0.0.1")


def ler(monkeypatch, reg, soltos=(), hoje=HOJE):
    monkeypatch.setattr(banco, "ler_registros", lambda e, u, h: ([reg], list(soltos)))
    return tela.montar(hoje)


def por_rotulo(corpo):
    imovel = corpo["imoveis"][0]
    ns = [imovel["liquido"], *imovel["numeros"]]
    return {n["rotulo"]: n for n in ns} | {d["rotulo"]: d for n in ns for d in n["detalhes"]}


def test_payload_do_lote_exemplo(cliente, monkeypatch):
    corpo = ler(monkeypatch, registro())
    n = por_rotulo(corpo)
    assert {k: (v["baixo"], v["alto"]) for k, v in n.items()} == {
        "Valor de mercado": (60_000, 70_000), "Saldo devedor": (50_000, None),
        "Com desconto para quitar": (47_500, None), "Taxa de venda": (3_000, 3_500),
        "Líquido estimado": (7_000, 16_500), "Custo mensal de 04/2030": (1_250, None),
        "Virou patrimônio": (490, None), "Foi custo": (760, None)}
    assert n["Saldo devedor"]["selo"] == {
        "rotulo": "Estimativa · calculado das parcelas · 10/04/2030", "tom": "info"}
    assert n["Líquido estimado"]["aviso"] == tela.AVISO_LIQUIDO
    assert "saldo devedor cheio" in tela.AVISO_LIQUIDO  # a conta não usa o saldo com desconto
    assert not any(v["desatualizado"] for v in n.values())
    imovel = corpo["imoveis"][0]
    assert (imovel["tipo"], imovel["area_m2"]) == ("Terreno", 300)
    assert [(p["rotulo"], p["tom"], p["valor"], p["pct"]) for p in imovel["barra"]] == [
        ("Dívida", "neutro", 50_000, 83.33), ("Taxa de venda", "alerta", 3_000, 5),
        ("Líquido", "positivo", 7_000, 11.67)]
    assert (corpo["aviso"], corpo["avisos"]) == (tela.AVISO, [])


def test_taxa_sobre_a_compra_sai_como_valor_unico_e_diz_a_base(cliente, monkeypatch):
    n = por_rotulo(ler(monkeypatch, financiado()))
    taxa = n["Taxa de venda"]
    assert (taxa["baixo"], taxa["alto"], taxa["nota"]) == (2_500, None, qd.TAXA_SOBRE_COMPRA)
    assert (n["Líquido estimado"]["baixo"], n["Líquido estimado"]["alto"]) == (7_500, 17_500)
    n = por_rotulo(ler(monkeypatch, registro()))
    assert n["Taxa de venda"]["nota"] == qd.TAXA_SOBRE_MERCADO


def test_vencido_negativo_e_faltando(cliente, monkeypatch):
    baixa = {**AVALIACAO, "value_low": D(40_000), "value_high": D(50_000)}
    corpo = ler(monkeypatch, registro(avaliacao=baixa), hoje=date(2031, 1, 1))
    n = por_rotulo(corpo)
    assert [(p["rotulo"], p["valor"]) for p in corpo["imoveis"][0]["barra"]] == [
        ("Valor do imóvel", 40_000), ("Falta para cobrir a dívida e a taxa", 12_000)]
    assert (n["Líquido estimado"]["baixo"], n["Líquido estimado"]["tom"]) == (-12_000, "negativo")
    assert all(n[r]["desatualizado"] for r in ("Valor de mercado", "Saldo devedor", "Líquido estimado"))
    corpo = ler(monkeypatch, registro(avaliacao=None, dividas=[], saldos=[], vinculos=[]))
    n = por_rotulo(corpo)
    assert corpo["imoveis"][0]["barra"] == []
    for v in n.values():
        assert (v["baixo"], v["alto"], v["selo"]["rotulo"]) == (None, None, "Faltando")
        assert v["falta"].startswith("Falta: ")


def test_sugestao_e_ipca_fora_do_ar(cliente, monkeypatch):
    antes = registro(saldos=[linha_saldo(MES_ANTERIOR, 990, 51)], vinculos=[])
    soltos = [linha_solta(PAGAMENTO, -950, MES)]
    corpo = ler(monkeypatch, antes, soltos)
    assert corpo["imoveis"][0]["sugestoes"] == [
        {"lancamento_id": PAGAMENTO, "papel": "parcela", "rotulo": "Parcela", "data": "2030-04-10",
         "descricao": "Pagamento", "valor": 950}]
    assert corpo["pagamentos"][0]["valor"] == 950

    def quebra():
        raise RuntimeError("segredo")
    monkeypatch.setattr(banco, "ipca_mensal", quebra)
    corpo = ler(monkeypatch, antes, soltos)
    assert corpo["imoveis"][0]["sugestoes"] == [] and corpo["avisos"] == [tela.AVISO_SEM_IPCA]


def test_sem_imovel_e_mock_devolvem_lista_vazia(cliente, monkeypatch):
    monkeypatch.setattr(banco, "ler_registros", lambda e, u, h: ([], []))
    assert cliente.get("/api/imoveis-dividas").json()["imoveis"] == []
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    monkeypatch.setattr(banco, "ler_registros", None)
    corpo = cliente.get("/api/imoveis-dividas").json()
    assert (corpo["imoveis"], corpo["gravacao_desligada"]) == ([], tela.MSG_MOCK)


def test_falha_de_leitura_vira_503_sem_vazar(cliente, monkeypatch):
    def quebra(*a):
        raise RuntimeError("SELECT segredo")
    monkeypatch.setattr(banco, "ler_registros", quebra)
    r = cliente.get("/api/imoveis-dividas")
    assert r.status_code == 503 and "segredo" not in r.text and tela.MSG_LEITURA in r.text
    monkeypatch.setattr(tela, "get_engine", lambda: None)
    assert cliente.get("/api/imoveis-dividas").status_code == 503


def test_sem_dono_nao_le_nem_grava(cliente, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    assert cliente.get("/api/imoveis-dividas").status_code == 503
    r = cliente.post(f"{BASE}/gasto", json=CORPOS["gasto"], headers=COM_TOKEN)
    assert r.status_code == 503


@pytest.mark.parametrize("rota", CORPOS)
def test_gravacao_exige_token_e_usa_o_dono(cliente, monkeypatch, rota):
    chamadas = []

    def gravar(engine, user_id, imovel_id, *a, **k):
        chamadas.append((user_id, imovel_id))
        return banco.Gravacao(True, "Gravado.")
    monkeypatch.setattr(banco, GRAVADORES[rota], gravar)
    url, corpo = f"{BASE}/{rota}", CORPOS[rota]
    assert cliente.post(url, json=corpo).status_code == 403
    assert cliente.post(url, json={**corpo, "user_id": DONO}, headers=COM_TOKEN).status_code == 422
    assert cliente.post(url, json={**corpo, "imovel_id": "x"}, headers=COM_TOKEN).status_code == 422
    assert chamadas == []
    r = cliente.post(url, json=corpo, headers=COM_TOKEN)
    assert r.json() == {"ok": True, "mensagem": "Gravado.", "pode_aceitar": False}
    assert chamadas == [(DONO, IMOVEL)]
    monkeypatch.setattr(settings, "MOCK_MODE", True)
    assert cliente.post(url, json=corpo, headers=COM_TOKEN).json()["mensagem"] == tela.MSG_MOCK
    assert len(chamadas) == 1


@pytest.mark.parametrize(("erro", "mensagem"), [
    (banco.Recusa("Imóvel não encontrado."), "Imóvel não encontrado."),
    (RuntimeError("INSERT segredo"), tela.MSG_FALHA)])
def test_recusa_vai_a_tela_e_erro_de_banco_nao(cliente, monkeypatch, erro, mensagem):
    def quebra(*a, **k):
        raise erro
    monkeypatch.setattr(banco, "confirmar_gasto", quebra)
    r = cliente.post(f"{BASE}/gasto", json=CORPOS["gasto"], headers=COM_TOKEN)
    assert r.json() == {"ok": False, "mensagem": mensagem, "pode_aceitar": False}


def test_parcela_a_conferir_nao_e_sucesso(cliente, monkeypatch):
    monkeypatch.setattr(banco, "confirmar_parcela",
                        lambda *a, **k: banco.Gravacao(False, "Conferir parcela: x.", True))
    r = cliente.post(f"{BASE}/parcela", json=CORPOS["parcela"], headers=COM_TOKEN)
    assert r.json() == {"ok": False, "mensagem": "Conferir parcela: x.", "pode_aceitar": True}


def test_pela_api_com_banco_de_verdade(cliente, monkeypatch):
    url = os.environ.get("APP4_USERS_TEST_DATABASE_URL")
    if not url:
        pytest.skip("PostgreSQL descartável não configurado")
    with banco_descartavel(url) as engine:
        ids, outro = semear(engine, user_id=DONO), semear(engine)
        monkeypatch.setattr(tela, "get_engine", lambda: engine)
        p = lancar(engine, ids, -950, MES)

        def post(imovel):
            return cliente.post(f"{BASE}/parcela", headers=COM_TOKEN,
                                json={"imovel_id": imovel, "lancamento_id": p}).json()
        assert not post(outro["a"])["ok"]
        assert post(ids["a"])["mensagem"] == "Parcela confirmada e saldo atualizado."
        assert "Nada mudou" in post(ids["a"])["mensagem"]
        corpo = cliente.get("/api/imoveis-dividas").json()
        assert [i["id"] for i in corpo["imoveis"]] == [ids["a"]]
        assert por_rotulo(corpo)["Saldo devedor"]["baixo"] == 50_000
