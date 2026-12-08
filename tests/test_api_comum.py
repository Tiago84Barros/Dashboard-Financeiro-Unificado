import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.comum import TelaIndisponivel, registrar_erros  # noqa: E402
from api.dashboard_payload import DashboardIndisponivel  # noqa: E402


def test_tela_indisponivel_vira_503_com_a_mensagem():
    app = FastAPI()
    registrar_erros(app)

    @app.get("/x")
    def x() -> dict:
        raise TelaIndisponivel("Fonte X fora do ar.")

    r = TestClient(app).get("/x")
    assert r.status_code == 503
    assert r.json() == {"detail": "Fonte X fora do ar."}


def test_dashboard_indisponivel_e_uma_tela_indisponivel():
    assert issubclass(DashboardIndisponivel, TelaIndisponivel)
