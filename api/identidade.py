"""Quem age na API web e o que essa pessoa escolheu ver no menu.

A web roda no computador do dono e só o dono entra (login em
``api/sessao.py``): quem lê e quem grava é ``settings.OWNER_USER_ID``, por
``core.user_context.como_dono_do_servidor``. A identidade nunca vem do cliente.

``ESTADO`` faz aqui o papel do ``st.session_state`` para o cache das seções
ocultas de ``core/secoes_app.py``: a mesma regra, a mesma espera depois de uma
leitura que falhou, um só processo. Toda chamada passa o ``ESTADO`` explícito;
a API nunca toca no ``st.session_state``.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from typing import TypeVar

from api.comum import proteger_logger
from core import secoes_app
from core.user_context import como_dono_do_servidor

_log = logging.getLogger("api")
proteger_logger(_log)

T = TypeVar("T")

#: O cache das seções ocultas da API (o ``st.session_state`` do Streamlit).
ESTADO: dict = {}
_TRAVA = threading.RLock()


def como_dono(acao: Callable[[], T]) -> T:
    """Roda ``acao`` como o dono deste computador. Sem dono, PermissionError."""
    with como_dono_do_servidor():
        return acao()


def secoes_ocultas(*, reler: bool = False) -> tuple[frozenset[str], bool]:
    """``(ocultas, leitura_falhou)`` do dono, lidas uma vez por processo.

    Sem dono configurado, nada fica oculto: o menu completo é o lado seguro,
    como no Streamlit sem login. ``reler`` descarta o cache antes (o "Ler de
    novo" e a abertura da aba Geral).
    """
    def ler() -> tuple[frozenset[str], bool]:
        if reler:
            secoes_app.esquecer_leitura(ESTADO)
        ocultas = secoes_app.ocultas_da_sessao(ESTADO)
        return ocultas, secoes_app.leitura_falhou(ESTADO)

    with _TRAVA:
        try:
            return como_dono(ler)
        except PermissionError:
            return frozenset(), False


def areas_visiveis() -> frozenset[str]:
    """Os módulos que o menu e o Dashboard Geral mostram ao dono."""
    return secoes_app.visiveis(secoes_ocultas()[0])


def gravar_secoes(ocultas: Iterable[object]) -> tuple[bool, str]:
    """Grava a escolha pelo mesmo ``secoes_app.gravar`` do Streamlit."""
    with _TRAVA:
        return como_dono(lambda: secoes_app.gravar(ocultas, ESTADO))
