import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from api.dashboard_payload import DashboardIndisponivel  # noqa: E402
from api.telas import dashboard_geral  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")


def test_rota_devolve_o_que_montar_dashboard_monta(monkeypatch):
    monkeypatch.setattr(dashboard_geral, "montar_dashboard", lambda: {"meta": {"periodo": "Dez 2026"}, "avisos": []})
    r = cliente.get("/api/dashboard")
    assert r.status_code == 200
    assert r.json()["meta"]["periodo"] == "Dez 2026"


def test_fonte_base_fora_do_ar_vira_503_com_mensagem(monkeypatch):
    def quebra():
        raise DashboardIndisponivel("Visão geral indisponível (X).")
    monkeypatch.setattr(dashboard_geral, "montar_dashboard", quebra)
    r = cliente.get("/api/dashboard")
    assert r.status_code == 503
    assert "Visão geral indisponível" in r.json()["detail"]


def test_saude():
    assert cliente.get("/api/saude").json() == {"ok": True}


def test_sem_cors_nenhuma_outra_origem_le_a_resposta(monkeypatch):
    """A tela e a API têm a mesma origem (o Vite repassa /api; o túnel, idem)."""
    monkeypatch.setattr(dashboard_geral, "montar_dashboard", lambda: {})
    for origem in ("http://127.0.0.1:5173", "https://site-qualquer.example"):
        r = cliente.get("/api/dashboard", headers={"Origin": origem})
        assert "access-control-allow-origin" not in r.headers


def test_so_escuta_em_localhost():
    assert main.HOST == "127.0.0.1"


def test_a_api_nao_expoe_metodos_de_escrita():
    r = cliente.post("/api/dashboard", json={})
    assert r.status_code == 405


def test_host_estranho_leva_400_contra_dns_rebinding(monkeypatch):
    monkeypatch.setattr(dashboard_geral, "montar_dashboard", lambda: {})
    for rota in ("/api/dashboard", "/api/saude"):
        assert cliente.get(rota, headers={"Host": "evil.example"}).status_code == 400
        assert cliente.get(rota, headers={"Host": "localhost:8000"}).status_code == 200
        assert cliente.get(rota).status_code == 200


def test_o_roteador_do_dashboard_e_so_leitura():
    metodos = {m for r in dashboard_geral.router.routes for m in getattr(r, "methods", set())}
    assert metodos and metodos <= {"GET", "HEAD", "OPTIONS"}


def test_main_registra_o_roteador_do_dashboard():
    assert dashboard_geral.router in main.ROTEADORES


def test_erro_interno_vira_500_em_json_e_nao_derruba_o_503(monkeypatch):
    def quebra():
        raise RuntimeError("detalhe-que-nao-pode-vazar")
    monkeypatch.setattr(dashboard_geral, "montar_dashboard", quebra)
    origem = {"Origin": "http://127.0.0.1"}
    r = cliente.get("/api/dashboard", headers=origem)
    assert r.status_code == 500
    assert r.json() == {"detail": "Erro interno na API local. Veja o terminal onde ela roda."}
    assert "detalhe-que-nao-pode-vazar" not in r.text

    def indisponivel():
        raise DashboardIndisponivel("Visão geral indisponível (X).")
    monkeypatch.setattr(dashboard_geral, "montar_dashboard", indisponivel)
    r503 = cliente.get("/api/dashboard", headers=origem)
    assert r503.status_code == 503


def test_openapi_e_docs_desligados():
    # Fora de /api, todo caminho cai na tela (api/estaticos.py): o que importa é
    # que nem o esquema nem o Swagger saiam.
    for caminho in ("/openapi.json", "/docs", "/redoc"):
        r = cliente.get(caminho)
        assert "openapi" not in r.text.lower(), caminho
        assert "swagger" not in r.text.lower(), caminho
