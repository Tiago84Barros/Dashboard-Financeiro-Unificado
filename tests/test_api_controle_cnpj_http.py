"""Rotas HTTP do Controle CNPJ: o roteador entrega o que o montador monta.

O montador é trocado por um espião; aqui só se confere o que é do roteador
(caminho, parâmetros, validação, 503, só leitura).
"""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from datetime import date  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.comum import TelaIndisponivel  # noqa: E402
from api.telas import controle_cnpj as tela  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")

ROTAS = {
    "base": "montar_base",
    "visao-geral": "montar_visao_geral",
    "lancamentos": "montar_lancamentos",
    "previstos": "montar_previstos",
    "dre": "montar_dre",
    "balanco": "montar_balanco",
    "impostos": "montar_impostos",
}


@pytest.fixture
def chamadas(monkeypatch):
    """Troca os sete montadores por espiões que guardam os argumentos."""
    vistas: dict[str, tuple] = {}
    for rota, nome in ROTAS.items():
        def espiao(*args, _nome=nome, **kw):
            vistas[_nome] = (args, kw)
            return {"rota": _nome, "avisos": []}
        monkeypatch.setattr(tela, nome, espiao)
    return vistas


@pytest.mark.parametrize("rota", ROTAS)
def test_cada_rota_devolve_200_com_o_que_o_montador_monta(chamadas, rota):
    r = cliente.get(f"/api/controle-cnpj/{rota}")
    assert r.status_code == 200
    assert r.json() == {"rota": ROTAS[rota], "avisos": []}


@pytest.mark.parametrize("rota", ROTAS)
def test_fonte_base_fora_do_ar_vira_503_com_a_mensagem(monkeypatch, rota):
    def quebra(*_a, **_k):
        raise TelaIndisponivel("Não foi possível ler o financeiro da empresa (X).")
    monkeypatch.setattr(tela, ROTAS[rota], quebra)
    r = cliente.get(f"/api/controle-cnpj/{rota}")
    assert r.status_code == 503
    assert "financeiro da empresa" in r.json()["detail"]


@pytest.mark.parametrize("rota", ROTAS)
def test_so_leitura_post_put_delete_dao_405(chamadas, rota):
    for metodo in (cliente.post, cliente.put, cliente.delete):
        assert metodo(f"/api/controle-cnpj/{rota}").status_code == 405


def test_o_roteador_so_tem_rotas_get():
    metodos = {m for r in tela.router.routes for m in r.methods}
    assert metodos == {"GET"}
    assert len(tela.router.routes) == 7


def test_main_registra_o_roteador():
    assert tela.router in main.ROTEADORES


# ── parâmetros ───────────────────────────────────────────────────────────────

def test_lancamentos_repassa_os_filtros(chamadas):
    r = cliente.get("/api/controle-cnpj/lancamentos",
                    params={"ano": 2026, "mes": 2, "categorias": "aluguel,-,software", "busca": "pix"})
    assert r.status_code == 200
    args, _ = chamadas["montar_lancamentos"]
    assert args == (2026, 2, ["aluguel", "-", "software"], "pix")


def test_lancamentos_sem_filtro_repassa_vazio(chamadas):
    cliente.get("/api/controle-cnpj/lancamentos")
    args, _ = chamadas["montar_lancamentos"]
    assert args == (None, None, None, "")


@pytest.mark.parametrize("rota", ["lancamentos", "dre", "impostos"])
@pytest.mark.parametrize("query", ["ano=2026", "mes=3"])
def test_so_ano_ou_so_mes_da_422(chamadas, rota, query):
    r = cliente.get(f"/api/controle-cnpj/{rota}?{query}")
    assert r.status_code == 422
    assert ROTAS[rota] not in chamadas


@pytest.mark.parametrize("rota", ["dre", "impostos"])
def test_ano_e_mes_juntos_passam(chamadas, rota):
    assert cliente.get(f"/api/controle-cnpj/{rota}?ano=2026&mes=3").status_code == 200


@pytest.mark.parametrize("rota,query", [
    ("dre", "periodo=xyz"),
    ("dre", "periodo=mes&mes=13"),
    ("dre", "periodo=mes&mes=0"),
    ("dre", "ano=abc"),
    ("balanco", "data=ontem"),
    ("balanco", "data=2026-13-40"),
    ("impostos", "mes=13"),
    ("impostos", "ano=dois"),
    ("lancamentos", "ano=2026&mes=0"),
])
def test_parametro_invalido_da_422_sem_chamar_o_montador(chamadas, rota, query):
    r = cliente.get(f"/api/controle-cnpj/{rota}?{query}")
    assert r.status_code == 422
    assert ROTAS[rota] not in chamadas


def test_dre_repassa_ano_mes_e_periodo(chamadas):
    cliente.get("/api/controle-cnpj/dre?ano=2026&mes=2&periodo=12m")
    args, _ = chamadas["montar_dre"]
    assert args == (2026, 2, "12m")


def test_dre_sem_parametros_usa_mes_e_deixa_ano_e_mes_ao_montador(chamadas):
    cliente.get("/api/controle-cnpj/dre")
    args, _ = chamadas["montar_dre"]
    assert args == (None, None, "mes")


def test_balanco_repassa_a_data_como_date(chamadas):
    cliente.get("/api/controle-cnpj/balanco?data=2026-02-28")
    args, _ = chamadas["montar_balanco"]
    assert args == (date(2026, 2, 28),)
    cliente.get("/api/controle-cnpj/balanco")
    assert chamadas["montar_balanco"][0] == (None,)


def test_impostos_repassa_ano_e_mes(chamadas):
    cliente.get("/api/controle-cnpj/impostos?ano=2025&mes=12")
    assert chamadas["montar_impostos"][0] == (2025, 12)
    cliente.get("/api/controle-cnpj/impostos")
    assert chamadas["montar_impostos"][0] == (None, None)


def test_erro_interno_vira_500_sem_vazar_detalhe(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("detalhe-que-nao-pode-vazar")
    monkeypatch.setattr(tela, "montar_previstos", quebra)
    r = cliente.get("/api/controle-cnpj/previstos")
    assert r.status_code == 500
    assert "detalhe-que-nao-pode-vazar" not in r.text
