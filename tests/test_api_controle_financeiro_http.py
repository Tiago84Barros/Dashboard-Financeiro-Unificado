"""Rotas HTTP do Controle Financeiro: o roteador entrega o que o montador monta.

O montador é trocado por um espião; aqui só se confere o que é do roteador
(caminho, parâmetros, validação, 503, só leitura).
"""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.comum import TelaIndisponivel  # noqa: E402
from api.telas import controle_financeiro as tela  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")


@pytest.fixture
def chamadas(monkeypatch):
    vistas: dict[str, tuple] = {}

    def espiao_base(*a, **k):
        vistas["montar_base"] = (a, k)
        return {"rota": "base", "avisos": []}

    def espiao_dashboard(*a, **k):
        vistas["montar_dashboard"] = (a, k)
        return {"rota": "dashboard", "avisos": []}

    monkeypatch.setattr(tela, "montar_base", espiao_base)
    monkeypatch.setattr(tela, "montar_dashboard", espiao_dashboard)
    return vistas


def test_base_devolve_200(chamadas):
    r = cliente.get("/api/controle-financeiro/base")
    assert r.status_code == 200 and r.json() == {"rota": "base", "avisos": []}


def test_dashboard_devolve_200_e_repassa_ano_e_mes(chamadas):
    r = cliente.get("/api/controle-financeiro/dashboard?ano=2026&mes=12")
    assert r.status_code == 200 and r.json()["rota"] == "dashboard"
    assert chamadas["montar_dashboard"][0] == (2026, 12)


@pytest.mark.parametrize("query", [
    "mes=13&ano=2026", "mes=0&ano=2026", "ano=1999&mes=1", "ano=2101&mes=1",
    "mes=12", "ano=2026", "", "ano=abc&mes=1", "ano=2026&mes=x",
])
def test_parametro_invalido_ou_faltando_da_422_sem_chamar_o_montador(chamadas, query):
    r = cliente.get(f"/api/controle-financeiro/dashboard?{query}")
    assert r.status_code == 422
    assert "montar_dashboard" not in chamadas


@pytest.mark.parametrize("rota", ["base", "dashboard?ano=2026&mes=12"])
def test_fonte_base_fora_do_ar_vira_503_com_mensagem_em_portugues(monkeypatch, rota):
    def quebra(*_a, **_k):
        raise TelaIndisponivel("Não foi possível carregar os lançamentos do mês.")
    monkeypatch.setattr(tela, "montar_base", quebra)
    monkeypatch.setattr(tela, "montar_dashboard", quebra)
    r = cliente.get(f"/api/controle-financeiro/{rota}")
    assert r.status_code == 503
    assert "lançamentos" in r.json()["detail"]


@pytest.mark.parametrize("rota", ["base", "dashboard?ano=2026&mes=12"])
def test_so_leitura_post_put_delete_dao_405(chamadas, rota):
    for metodo in (cliente.post, cliente.put, cliente.delete):
        assert metodo(f"/api/controle-financeiro/{rota}").status_code == 405


def test_o_roteador_so_tem_rotas_get():
    metodos = {m for r in tela.router.routes for m in r.methods}
    assert metodos == {"GET"}
    assert len(tela.router.routes) == 8  # base, dashboard, analises, tabelas, conciliacao, extratos, cartao, ipca-pessoal-v2


def test_main_registra_o_roteador():
    assert tela.router in main.ROTEADORES
