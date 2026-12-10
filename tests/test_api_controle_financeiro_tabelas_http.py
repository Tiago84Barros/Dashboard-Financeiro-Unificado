"""Rotas HTTP da aba Tabelas: o roteador entrega o que o montador monta.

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
TABELAS = "/api/controle-financeiro/tabelas"
CONCILIACAO = "/api/controle-financeiro/conciliacao"
EXTRATOS = "/api/controle-financeiro/extratos"
ROTAS = (TABELAS, CONCILIACAO, EXTRATOS)


@pytest.fixture
def chamadas(monkeypatch):
    vistas: dict[str, tuple] = {}

    def espiao(nome):
        def _f(*a, **k):
            vistas[nome] = (a, k)
            return {"rota": nome, "avisos": []}
        return _f

    for nome in ("montar_tabelas", "montar_conciliacao", "montar_extratos"):
        monkeypatch.setattr(tela, nome, espiao(nome))
    return vistas


# ── /tabelas ─────────────────────────────────────────────────────────────────

def test_tabelas_sem_parametros_usa_os_padroes(chamadas):
    r = cliente.get(TABELAS)
    assert r.status_code == 200 and r.json()["rota"] == "montar_tabelas"
    # tipo, categoria, ano (None = o mais recente), mes, dia, texto, incluir_fatura
    assert chamadas["montar_tabelas"][0] == ("Todos", "Todas", None, None, None, "", False)


def test_tabelas_repassa_todos_os_filtros(chamadas):
    r = cliente.get(TABELAS, params={"tipo": "Despesas", "categoria": "Mercado", "ano": "2025",
                                     "mes": "11", "dia": "30", "texto": "café com açúcar",
                                     "incluir_fatura": "true"})
    assert r.status_code == 200
    assert chamadas["montar_tabelas"][0] == (
        "Despesas", "Mercado", 2025, 11, 30, "café com açúcar", True)


def test_tabelas_ano_todos_vira_a_sentinela_e_mes_dia_todos_viram_none(chamadas):
    r = cliente.get(f"{TABELAS}?ano=todos&mes=todos&dia=TODOS")
    assert r.status_code == 200
    assert chamadas["montar_tabelas"][0] == ("Todos", "Todas", "todos", None, None, "", False)


@pytest.mark.parametrize("query", [
    "tipo=Outro", "tipo=despesas", "tipo=",
    "ano=abc", "ano=1999", "ano=2101", "ano=2026.5", "ano=",
    "mes=0", "mes=13", "mes=x", "mes=-1",
    "dia=0", "dia=32", "dia=x",
    f"texto={'a' * 201}", f"categoria={'a' * 201}",
])
def test_parametro_invalido_da_422_sem_chamar_o_montador(chamadas, query):
    r = cliente.get(f"{TABELAS}?{query}")
    assert r.status_code == 422
    assert "montar_tabelas" not in chamadas


# ── /conciliacao ─────────────────────────────────────────────────────────────

def test_conciliacao_repassa_ano_e_mes(chamadas):
    r = cliente.get(f"{CONCILIACAO}?ano=2026&mes=12")
    assert r.status_code == 200 and r.json()["rota"] == "montar_conciliacao"
    assert chamadas["montar_conciliacao"][0] == (2026, 12)


@pytest.mark.parametrize("query", [
    "", "ano=2026", "mes=12", "ano=1999&mes=1", "ano=2101&mes=1", "ano=2026&mes=0",
    "ano=2026&mes=13", "ano=abc&mes=1", "ano=2026&mes=x", "ano=todos&mes=1",
])
def test_conciliacao_exige_ano_e_mes_validos(chamadas, query):
    assert cliente.get(f"{CONCILIACAO}?{query}").status_code == 422
    assert "montar_conciliacao" not in chamadas


# ── /extratos ────────────────────────────────────────────────────────────────

def test_extratos_sem_parametros_usa_os_padroes(chamadas):
    r = cliente.get(EXTRATOS)
    assert r.status_code == 200 and r.json()["rota"] == "montar_extratos"
    assert chamadas["montar_extratos"][0] == ("Todos", None, None, "Todos", "Todos", "Todas")


def test_extratos_repassa_todos_os_filtros(chamadas):
    r = cliente.get(EXTRATOS, params={"status": "sugerida", "ano": "2026", "mes": "12",
                                      "banco": "Banco A", "direcao": "saida",
                                      "categoria": "Mercado"})
    assert r.status_code == 200
    assert chamadas["montar_extratos"][0] == (
        "sugerida", 2026, 12, "Banco A", "saida", "Mercado")


@pytest.mark.parametrize("query", [
    "status=Pendente", "status=outro", "status=", "ano=1999", "ano=2101", "ano=x",
    "mes=0", "mes=13", "mes=x", f"banco={'a' * 201}",
])
def test_extratos_parametro_invalido_da_422(chamadas, query):
    assert cliente.get(f"{EXTRATOS}?{query}").status_code == 422
    assert "montar_extratos" not in chamadas


@pytest.mark.parametrize("status", ["Todos", "pendente", "sugerida", "confirmada"])
def test_extratos_aceita_os_quatro_status(chamadas, status):
    assert cliente.get(f"{EXTRATOS}?status={status}").status_code == 200


# ── comum às três ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("rota,nome", [(TABELAS, "montar_tabelas"),
                                       (CONCILIACAO + "?ano=2026&mes=12", "montar_conciliacao"),
                                       (EXTRATOS, "montar_extratos")])
def test_fonte_fora_do_ar_vira_503_com_mensagem_fixa_sem_detalhe(monkeypatch, rota, nome):
    def quebra(*_a, **_k):
        raise TelaIndisponivel("Não foi possível carregar os lançamentos.")

    monkeypatch.setattr(tela, nome, quebra)
    r = cliente.get(rota)
    assert r.status_code == 503
    assert r.json() == {"detail": "Não foi possível carregar os lançamentos."}


@pytest.mark.parametrize("rota", [TABELAS, CONCILIACAO + "?ano=2026&mes=12", EXTRATOS])
def test_so_leitura_post_put_delete_patch_dao_405(chamadas, rota):
    for metodo in (cliente.post, cliente.put, cliente.delete, cliente.patch):
        assert metodo(rota).status_code == 405


@pytest.mark.parametrize("rota,nome", [(TABELAS, "montar_tabelas"),
                                       (CONCILIACAO + "?ano=2026&mes=12", "montar_conciliacao"),
                                       (EXTRATOS, "montar_extratos")])
def test_erro_inesperado_vira_500_sem_vazar_detalhe(monkeypatch, rota, nome):
    def quebra(*_a, **_k):
        raise RuntimeError("senha=segredo")

    monkeypatch.setattr(tela, nome, quebra)
    r = cliente.get(rota)
    assert r.status_code == 500 and "segredo" not in r.text


def test_o_roteador_so_tem_rotas_get_e_as_oito_do_controle_financeiro():
    metodos = {m for r in tela.router.routes for m in r.methods}
    assert metodos == {"GET"}
    assert {r.path for r in tela.router.routes} == {
        "/api/controle-financeiro/base", "/api/controle-financeiro/dashboard",
        "/api/controle-financeiro/analises", TABELAS, CONCILIACAO, EXTRATOS,
        "/api/controle-financeiro/cartao", "/api/controle-financeiro/ipca-pessoal-v2"}


# ── de ponta a ponta, com fontes trocadas (sem espião) ───────────────────────

def test_pedidos_de_ponta_a_ponta_serializam_em_json(monkeypatch):
    from datetime import date

    import api.controle_financeiro_payload as cf
    from core.controle import _filtrar_transacoes
    from tests.test_api_controle_financeiro_payload import _controle
    from tests.test_api_controle_financeiro_tabelas_payload import (
        _lanc,
        _lancamentos,
        _par,
    )

    txs = _lancamentos()
    monkeypatch.setattr(
        cf, "get_transacoes_filtradas_estrito",
        lambda tipo="Todos", categoria="Todas", ano=None, mes=None, dia=None, texto="",
        incluir_fatura_cartao=False: _filtrar_transacoes(
            txs, tipo, categoria, ano, mes, dia, texto, incluir_fatura_cartao))
    monkeypatch.setattr(cf, "get_controle",
                        lambda a, m: _controle(transacoes=_par(1) + [_lanc(9, data=date(2026, 12, 9))]))
    monkeypatch.setattr(cf, "_leitor_extratos", lambda: (lambda **k: []))

    t = cliente.get(TABELAS)
    c = cliente.get(f"{CONCILIACAO}?ano=2026&mes=12")
    e = cliente.get(EXTRATOS)
    assert (t.status_code, c.status_code, e.status_code) == (200, 200, 200)
    assert t.json()["total"] == 5
    assert len(c.json()["pares"]) == 1
    assert e.json()["disponivel"] is True and e.json()["linhas"] == []
