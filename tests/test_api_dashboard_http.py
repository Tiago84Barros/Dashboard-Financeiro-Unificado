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


def test_cors_libera_so_a_origem_local_do_vite(monkeypatch):
    monkeypatch.setattr(dashboard_geral, "montar_dashboard", lambda: {})
    ok = cliente.get("/api/dashboard", headers={"Origin": "http://127.0.0.1:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    fora = cliente.get("/api/dashboard", headers={"Origin": "https://site-qualquer.example"})
    assert "access-control-allow-origin" not in fora.headers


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


def test_todas_as_rotas_da_etapa_1_sao_so_leitura():
    metodos = {m for r in main.app.routes for m in getattr(r, "methods", set())}
    assert metodos <= {"GET", "HEAD", "OPTIONS"}


def test_main_registra_o_roteador_do_dashboard():
    assert dashboard_geral.router in main.ROTEADORES
