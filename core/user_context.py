"""Identidade por sessão; nunca altera o proprietário global do processo."""
from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

#: Quem age numa chamada da API web. Fora do bloco de
#: ``como_dono_do_servidor`` vale ``None`` e a identidade é a da sessão do
#: Streamlit, como sempre foi.
_PRINCIPAL_DO_SERVIDOR: ContextVar[dict | None] = ContextVar(
    "app4_principal_do_servidor", default=None)


@contextmanager
def como_dono_do_servidor() -> Iterator[str]:
    """Age como o dono deste computador dentro do bloco, numa chamada da API web.

    A web roda no computador do dono e o login dela só aceita o dono
    (``api/sessao.py``): quem grava é sempre ``settings.OWNER_USER_ID``, o
    mesmo dono que os chats da web já usam. A identidade nunca vem do cliente. Sem o dono configurado, recusa
    antes de chegar ao banco.

    As funções de ``core/`` que perguntam ``require_user()`` passam a
    responder por esse dono só aqui dentro; ao sair, volta o que havia.
    """
    from core.config import settings

    uid = str(settings.OWNER_USER_ID or "").strip()
    if not uid:
        raise PermissionError("OWNER_USER_ID não configurado.")
    marca = _PRINCIPAL_DO_SERVIDOR.set({"id": uid, "expires_at": float("inf")})
    try:
        yield uid
    finally:
        _PRINCIPAL_DO_SERVIDOR.reset(marca)


def principal() -> dict:
    servidor = _PRINCIPAL_DO_SERVIDOR.get()
    if servidor is not None:
        return dict(servidor)
    value = st.session_state.get("_app4_user", {})
    if not isinstance(value, dict) or value.get("expires_at", 0) <= time.time():
        return {}
    return value


def current_owner(legacy_owner: str = "") -> str:
    if _PRINCIPAL_DO_SERVIDOR.get() is not None:
        return str(principal().get("id", ""))
    if get_script_run_ctx(suppress_warning=True) is not None:
        return str(principal().get("id", ""))
    # Jobs de manutenção não têm sessão de navegador.
    return legacy_owner


def require_user() -> str:
    user_id = str(principal().get("id", ""))
    if not user_id:
        raise PermissionError("Entre na sua conta para continuar.")
    return user_id


def web_owner() -> str | None:
    """None só em jobs/CLI; navegador sem login é sempre recusado."""
    if _PRINCIPAL_DO_SERVIDOR.get() is not None:
        return require_user()
    if get_script_run_ctx(suppress_warning=True) is None:
        return None
    return require_user()


def is_admin() -> bool:
    from core.config import settings
    return bool(principal() and principal().get("id") == settings.ADMIN_USER_ID)


def require_admin() -> str:
    user_id = require_user()
    if not is_admin():
        raise PermissionError("Acesso exclusivo do administrador.")
    return user_id


def user_cache_data(**options):
    """Inclui dono e modo de dados na chave de todos os caches pessoais.

    O spinner do cache vem desligado por padrão: ligado, ele imprime na tela a
    tarja "Running <função>(...)" -- e o nome que aparece é o da closure interna
    (`user_cache_data.<locals>.decorate.<locals>.cached`), detalhe de
    implementação que não diz nada a quem usa o app. Quem quiser o aviso passa
    `show_spinner=` explicitamente e o valor do chamador vence.
    """
    options.setdefault("show_spinner", False)

    def decorate(function):
        @st.cache_data(**options)
        def cached(identity, function_key, mock_mode, args, kwargs):
            return function(*args, **kwargs)

        @wraps(function)
        def wrapped(*args, **kwargs):
            from core.config import settings
            return cached(settings.OWNER_USER_ID,
                          f"{function.__module__}.{function.__qualname__}",
                          settings.MOCK_MODE, args, kwargs)

        wrapped.clear = cached.clear
        return wrapped
    return decorate
