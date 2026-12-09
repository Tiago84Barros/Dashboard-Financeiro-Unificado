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


def test_excecao_nao_tratada_vira_500_em_portugues_sem_vazar_detalhe(caplog):
    from api.comum import MENSAGEM_ERRO_INTERNO, registrar_captura_de_erros

    app = FastAPI()
    registrar_captura_de_erros(app)

    @app.get("/x")
    def x() -> dict:
        raise RuntimeError("segredo-interno-123")

    with caplog.at_level("ERROR", logger="api"):
        r = TestClient(app).get("/x")
    assert r.status_code == 500
    assert r.json() == {"detail": MENSAGEM_ERRO_INTERNO}
    assert "segredo-interno-123" not in r.text
    assert "segredo-interno-123" in caplog.text  # o traceback vai para o terminal
