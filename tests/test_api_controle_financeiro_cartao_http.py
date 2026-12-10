"""Rota HTTP da aba Cartão de Crédito: o roteador entrega o que o montador monta.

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
CARTAO = "/api/controle-financeiro/cartao"
BASE = "?ref_ano=2026&ref_mes=12"


@pytest.fixture
def chamadas(monkeypatch):
    vistas: dict[str, tuple] = {}

    def espiao(*a, **k):
        vistas["montar_cartao"] = (a, k)
        return {"rota": "montar_cartao", "avisos": []}

    monkeypatch.setattr(tela, "montar_cartao", espiao)
    return vistas


def test_sem_filtros_usa_os_padroes(chamadas):
    r = cliente.get(CARTAO + BASE)
    assert r.status_code == 200 and r.json()["rota"] == "montar_cartao"
    # ref_ano, ref_mes, ano, mes (None = padrão), final, categoria, tipo, texto, parceladas, valor_minimo
    assert chamadas["montar_cartao"][0] == (
        2026, 12, None, None, "Todos", "Todas", "Todos", "", False, 0.0)


def test_repassa_todos_os_filtros(chamadas):
    r = cliente.get(CARTAO, params={
        "ref_ano": "2026", "ref_mes": "11", "ano": "2025", "mes": "3", "final": "1111",
        "categoria": "Mercado", "tipo": "compra", "texto": "café com açúcar",
        "parceladas": "true", "valor_minimo": "150.5"})
    assert r.status_code == 200
    assert chamadas["montar_cartao"][0] == (
        2026, 11, 2025, 3, "1111", "Mercado", "compra", "café com açúcar", True, 150.5)


def test_ano_e_mes_todos_viram_a_sentinela(chamadas):
    assert cliente.get(f"{CARTAO}{BASE}&ano=todos&mes=TODOS").status_code == 200
    a = chamadas["montar_cartao"][0]
    assert (a[2], a[3]) == ("todos", "todos")


@pytest.mark.parametrize("tipo", ["Todos", "compra", "tarifa", "estorno", "pagamento", "ajuste"])
def test_aceita_os_seis_tipos(chamadas, tipo):
    assert cliente.get(f"{CARTAO}{BASE}&tipo={tipo}").status_code == 200


@pytest.mark.parametrize("query", [
    "", "ref_ano=2026", "ref_mes=12",
    "ref_ano=1999&ref_mes=12", "ref_ano=2101&ref_mes=12", "ref_ano=abc&ref_mes=12",
    "ref_ano=2026&ref_mes=0", "ref_ano=2026&ref_mes=13", "ref_ano=2026&ref_mes=x",
    "ref_ano=todos&ref_mes=12", "ref_ano=2026&ref_mes=todos",
    f"{BASE[1:]}&ano=abc", f"{BASE[1:]}&ano=1999", f"{BASE[1:]}&ano=2101",
    f"{BASE[1:]}&ano=2026.5", f"{BASE[1:]}&ano=",
    f"{BASE[1:]}&mes=0", f"{BASE[1:]}&mes=13", f"{BASE[1:]}&mes=x", f"{BASE[1:]}&mes=-1",
    f"{BASE[1:]}&valor_minimo=-1", f"{BASE[1:]}&valor_minimo=abc",
    f"{BASE[1:]}&valor_minimo=nan", f"{BASE[1:]}&valor_minimo=inf",
    f"{BASE[1:]}&parceladas=talvez",
    f"{BASE[1:]}&texto={'a' * 201}", f"{BASE[1:]}&final={'a' * 201}",
    f"{BASE[1:]}&categoria={'a' * 201}",
])
def test_parametro_invalido_ou_faltando_da_422_sem_chamar_o_montador(chamadas, query):
    r = cliente.get(f"{CARTAO}?{query}")
    assert r.status_code == 422
    assert "montar_cartao" not in chamadas


@pytest.mark.parametrize("tipo", ["Outro", "Compra", ""])
def test_tipo_desconhecido_nao_da_422_e_a_api_trata_como_todos(chamadas, tipo):
    r = cliente.get(f"{CARTAO}{BASE}&tipo={tipo}")
    assert r.status_code == 200
    assert "montar_cartao" in chamadas


def test_texto_de_200_caracteres_passa(chamadas):
    assert cliente.get(f"{CARTAO}{BASE}&texto={'a' * 200}").status_code == 200


def test_fonte_fora_do_ar_vira_503_com_mensagem_fixa_sem_detalhe(monkeypatch):
    def quebra(*_a, **_k):
        raise TelaIndisponivel("Não foi possível carregar os lançamentos do cartão de crédito.")

    monkeypatch.setattr(tela, "montar_cartao", quebra)
    r = cliente.get(CARTAO + BASE)
    assert r.status_code == 503
    assert r.json() == {"detail": "Não foi possível carregar os lançamentos do cartão de crédito."}


def test_so_leitura_post_put_delete_patch_dao_405(chamadas):
    for metodo in (cliente.post, cliente.put, cliente.delete, cliente.patch):
        assert metodo(CARTAO + BASE).status_code == 405


def test_erro_inesperado_vira_500_sem_vazar_detalhe(monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("senha=segredo")

    monkeypatch.setattr(tela, "montar_cartao", quebra)
    r = cliente.get(CARTAO + BASE)
    assert r.status_code == 500 and "segredo" not in r.text


def test_base_marca_cartao_credito_como_disponivel(monkeypatch):
    import api.controle_financeiro_payload as cf

    monkeypatch.setattr(cf, "get_cashflow_mensal_estrito", lambda: [])
    secoes = {s["id"]: s["disponivel"] for s in cliente.get("/api/controle-financeiro/base").json()["secoes"]}
    assert secoes["cartao_credito"] is True
    assert secoes["ipca_pessoal_v2"] is False


def test_de_ponta_a_ponta_serializa_em_json(monkeypatch):
    import api.controle_financeiro_payload as cf
    from tests.test_api_controle_financeiro_cartao_payload import _txs

    monkeypatch.setattr(cf, "get_transacoes_cartao_credito_estrito", _txs)
    monkeypatch.setattr(cf.settings, "MOCK_MODE", False)
    r = cliente.get(f"{CARTAO}?ref_ano=2026&ref_mes=5&mes=todos&tipo=compra&valor_minimo=10")
    assert r.status_code == 200
    j = r.json()
    assert j["vazio"] is False and j["filtros"]["mes"] is None
    assert j["kpis"]["total_compras"]["valor"] == 800.0
    assert [x["ano_mes"] for x in j["evolucao"]] == ["2026-04", "2026-05"]


def test_leitor_falhando_de_ponta_a_ponta_da_503(monkeypatch):
    import api.controle_financeiro_payload as cf

    def quebra():
        raise RuntimeError("senha=segredo")

    monkeypatch.setattr(cf, "get_transacoes_cartao_credito_estrito", quebra)
    r = cliente.get(CARTAO + BASE)
    assert r.status_code == 503 and "segredo" not in r.text
    assert r.json() == {"detail": cf.CARTAO_INDISPONIVEL}
