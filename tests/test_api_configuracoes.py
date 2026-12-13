"""API da ⚙️ Configurações: aba 🗺️ Mapa do App (só leitura)."""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.configuracoes_payload as payload  # noqa: E402
import api.main as main  # noqa: E402
from design import mapa_app  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")

_SINTETICO = {
    "nome": "App Teste",
    "explicacao": "Raiz.",
    "data_mapa": "01/12/2026",
    "campo_estranho": "fora",
    "filhos": [
        {"nome": "Tela A", "resumo": "Resumo A", "cor": 1, "grupo": "Grupo 1", "so_admin": False,
         "filhos": [
             {"nome": "Parte A1", "explicacao": "Folha.", "so_admin": True, "html": "<b>x</b>", "filhos": []},
             {"nome": "Parte A2", "filhos": [{"nome": "Parte A2a", "so_admin": True}]},
         ]},
        {"nome": "Bastidores", "bastidores": True, "cor": 9, "filhos": [{"nome": "Rotina"}]},
    ],
}


def _todos(no):
    yield no
    for f in no["filhos"]:
        yield from _todos(f)


def test_rota_devolve_a_arvore_com_os_numeros_do_cabecalho(monkeypatch):
    monkeypatch.setattr(payload, "dados_mapa", lambda: _SINTETICO)
    r = cliente.get("/api/configuracoes/mapa")
    assert r.status_code == 200
    d = r.json()
    assert d["data_mapa"] == "01/12/2026"
    assert d["numeros"] == {"telas": 1, "partes": 6, "so_admin": 2}
    raiz = d["raiz"]
    assert raiz["nome"] == "App Teste"
    assert [f["nome"] for f in raiz["filhos"]] == ["Tela A", "Bastidores"]
    assert raiz["filhos"][1]["bastidores"] is True
    a1 = raiz["filhos"][0]["filhos"][0]
    assert a1 == {"nome": "Parte A1", "explicacao": "Folha.", "so_admin": True, "bastidores": False, "filhos": []}


def test_so_os_campos_do_desenho_saem_da_api(monkeypatch):
    monkeypatch.setattr(payload, "dados_mapa", lambda: _SINTETICO)
    d = cliente.get("/api/configuracoes/mapa").json()
    permitidos = {"nome", "resumo", "explicacao", "so_admin", "bastidores", "cor", "grupo", "filhos"}
    for no in _todos(d["raiz"]):
        assert set(no) <= permitidos
        assert isinstance(no["so_admin"], bool) and isinstance(no["bastidores"], bool)


def test_le_o_mesmo_mapa_json_do_iframe_do_streamlit():
    """Sem mock: a árvore da API tem os mesmos nomes, na mesma ordem, do mapa.json."""
    d = cliente.get("/api/configuracoes/mapa").json()
    bruto = mapa_app.dados_mapa()

    def nomes(no):
        return [no["nome"], [nomes(f) for f in no.get("filhos") or []]]

    assert nomes(d["raiz"]) == nomes(bruto)
    assert d["data_mapa"] == bruto["data_mapa"]
    nos = list(_todos(d["raiz"]))
    assert d["numeros"]["partes"] == len(nos) - 1
    assert d["numeros"]["so_admin"] == sum(1 for n in nos if n["so_admin"])
    assert d["numeros"]["telas"] == sum(1 for f in bruto["filhos"] if not f.get("bastidores"))


def test_iframe_e_api_usam_o_mesmo_leitor():
    mapa_app._dados_embutidos.cache_clear()
    try:
        assert '"nome":"' + mapa_app.dados_mapa()["nome"] + '"' in mapa_app._dados_embutidos()
    finally:
        mapa_app._dados_embutidos.cache_clear()


def test_mapa_ilegivel_vira_503_com_a_fonte_nomeada(monkeypatch):
    def quebra():
        raise ValueError("json quebrado")
    monkeypatch.setattr(payload, "dados_mapa", quebra)
    r = cliente.get("/api/configuracoes/mapa")
    assert r.status_code == 503
    assert "Mapa do App indisponível (ValueError)" in r.json()["detail"]


def test_mapa_nao_aceita_escrita():
    assert cliente.post("/api/configuracoes/mapa", json={}).status_code == 405
