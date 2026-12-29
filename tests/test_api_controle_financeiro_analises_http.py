"""Rota HTTP da aba Análises: o roteador entrega o que o montador monta.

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
ROTA = "/api/controle-financeiro/analises"


@pytest.fixture
def chamadas(monkeypatch):
    vistas: dict[str, tuple] = {}

    def espiao(*a, **k):
        vistas["montar_analises"] = (a, k)
        return {"rota": "analises", "avisos": []}

    monkeypatch.setattr(tela, "montar_analises", espiao)
    return vistas


def test_analises_devolve_200_e_repassa_so_ano_e_mes_quando_os_anos_faltam(chamadas):
    r = cliente.get(f"{ROTA}?ano=2026&mes=12")
    assert r.status_code == 200 and r.json()["rota"] == "analises"
    assert chamadas["montar_analises"][0] == (2026, 12, None, None)


def test_analises_repassa_os_anos_dos_seletores(chamadas):
    r = cliente.get(f"{ROTA}?ano=2026&mes=12&ano_categorias=2024&ano_cartao=2025")
    assert r.status_code == 200
    assert chamadas["montar_analises"][0] == (2026, 12, 2024, 2025)


@pytest.mark.parametrize("query", [
    "mes=13&ano=2026", "mes=0&ano=2026", "ano=1999&mes=1", "ano=2101&mes=1",
    "mes=12", "ano=2026", "", "ano=abc&mes=1", "ano=2026&mes=x",
    "ano=2026&mes=1&ano_categorias=1999", "ano=2026&mes=1&ano_categorias=2101",
    "ano=2026&mes=1&ano_cartao=abc", "ano=2026&mes=1&ano_cartao=1999",
])
def test_parametro_invalido_ou_faltando_da_422_sem_chamar_o_montador(chamadas, query):
    r = cliente.get(f"{ROTA}?{query}")
    assert r.status_code == 422
    assert "montar_analises" not in chamadas


def test_fonte_base_fora_do_ar_vira_503_com_mensagem_sem_detalhe(monkeypatch):
    def quebra(*_a, **_k):
        raise TelaIndisponivel("Não foi possível carregar os lançamentos do mês.")

    monkeypatch.setattr(tela, "montar_analises", quebra)
    r = cliente.get(f"{ROTA}?ano=2026&mes=12")
    assert r.status_code == 503
    assert r.json() == {"detail": "Não foi possível carregar os lançamentos do mês."}


def test_so_leitura_post_put_delete_dao_405(chamadas):
    for metodo in (cliente.post, cliente.put, cliente.delete, cliente.patch):
        assert metodo(f"{ROTA}?ano=2026&mes=12").status_code == 405


def test_o_roteador_so_tem_rotas_get():
    metodos = {m for r in tela.router.routes for m in r.methods}
    assert metodos == {"GET"}
    assert {r.path for r in tela.router.routes} == {
        "/api/controle-financeiro/base", "/api/controle-financeiro/dashboard",
        "/api/controle-financeiro/analises", "/api/controle-financeiro/tabelas",
        "/api/controle-financeiro/conciliacao", "/api/controle-financeiro/extratos",
        "/api/controle-financeiro/cartao", "/api/controle-financeiro/ipca-pessoal-v2"}


def test_pedido_de_ponta_a_ponta_com_fontes_trocadas_serializa_em_json(monkeypatch):
    """Sem espião: o montador real roda e a resposta sai como JSON válido."""
    import api.controle_financeiro_payload as cf
    from tests.test_api_controle_financeiro_analises_payload import (
        _controle,
        _hist_anual,
    )

    monkeypatch.setattr(cf, "get_controle", lambda a, m: _controle())
    monkeypatch.setattr(cf, "get_cashflow_mensal_estrito", lambda: [])
    monkeypatch.setattr(cf, "get_historico_anual", lambda: _hist_anual())
    monkeypatch.setattr(cf, "get_gastos_categoria_anual_estrito", lambda a: [])
    monkeypatch.setattr(cf, "get_gastos_cartao_mensal_estrito", lambda a: [])
    r = cliente.get(f"{ROTA}?ano=2026&mes=12")
    assert r.status_code == 200
    assert set(r.json()) == {"meta", "kpis", "categorias_ano", "comparativo", "cartao",
                             "renda_12m", "despesa_12m", "investimentos_12m", "despesa_dia_12m",
                             "patrimonio", "avisos"}


def test_erro_inesperado_vira_500_sem_vazar_detalhe(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("senha=segredo")

    monkeypatch.setattr(tela, "montar_analises", quebra)
    r = cliente.get(f"{ROTA}?ano=2026&mes=12")
    assert r.status_code == 500 and "segredo" not in r.text
