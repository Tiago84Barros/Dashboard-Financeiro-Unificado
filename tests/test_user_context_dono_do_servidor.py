"""``como_dono_do_servidor``: a identidade da API web vem só de settings."""
import threading
import time

import pytest

import core.user_context as context
from core.config import settings

DONO = "33333333-3333-3333-3333-333333333333"
OUTRO = "44444444-4444-4444-4444-444444444444"


@pytest.fixture
def sessao(monkeypatch):
    estado = {}
    monkeypatch.setattr(context.st, "session_state", estado)
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)
    monkeypatch.setattr(settings, "ADMIN_USER_ID", OUTRO)
    return estado


def test_fora_do_bloco_nada_muda_no_streamlit(sessao, monkeypatch):
    monkeypatch.setattr(context, "get_script_run_ctx", lambda **kw: object())
    assert context.principal() == {}
    with pytest.raises(PermissionError):
        context.require_user()
    sessao["_app4_user"] = {"id": OUTRO, "expires_at": time.time() + 60}
    assert context.require_user() == OUTRO
    assert context.current_owner("legado") == OUTRO


def test_fora_do_bloco_job_sem_sessao_continua_sem_dono(sessao):
    assert context.web_owner() is None
    assert context.current_owner("legado") == "legado"


def test_dentro_do_bloco_o_dono_vem_de_settings(sessao):
    with context.como_dono_do_servidor() as uid:
        assert uid == DONO
        assert context.require_user() == DONO
        assert context.web_owner() == DONO
        assert context.current_owner("legado") == DONO
        assert context.is_admin() is False
    assert context.principal() == {}


def test_sessao_do_streamlit_nao_vence_o_dono_dentro_do_bloco(sessao):
    sessao["_app4_user"] = {"id": OUTRO, "expires_at": time.time() + 60}
    with context.como_dono_do_servidor():
        assert context.require_user() == DONO
    assert context.require_user() == OUTRO


def test_admin_quando_o_dono_e_o_admin(sessao, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_USER_ID", DONO)
    with context.como_dono_do_servidor():
        assert context.is_admin() is True
        assert context.require_admin() == DONO


def test_sem_dono_configurado_recusa(sessao, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "  ")
    with pytest.raises(PermissionError, match="OWNER_USER_ID"):
        with context.como_dono_do_servidor():
            pass  # pragma: no cover
    assert context.principal() == {}


def test_excecao_no_bloco_devolve_o_estado(sessao):
    with pytest.raises(RuntimeError):
        with context.como_dono_do_servidor():
            raise RuntimeError("falhou")
    assert context.principal() == {}


def test_outra_thread_nao_herda_o_dono(sessao):
    visto = {}

    def outra():
        visto["principal"] = context._PRINCIPAL_DO_SERVIDOR.get()

    with context.como_dono_do_servidor():
        t = threading.Thread(target=outra)
        t.start()
        t.join()
    assert visto["principal"] is None


def test_principal_devolve_copia(sessao):
    with context.como_dono_do_servidor():
        context.principal()["id"] = OUTRO
        assert context.require_user() == DONO
