"""Payload da ⚙️ Configurações no app web. Só leitura.

Por ora, só a aba 🗺️ Mapa do App: o mesmo ``docs/mapa_app/mapa.json`` que o
iframe do Streamlit lê (``design.mapa_app.dados_mapa``), devolvido como dado
para o React desenhar sem iframe nem HTML injetado.

O mapa só descreve o app: não lê banco nem conta de ninguém. Por isso não há
guarda de administrador, como na aba do Streamlit.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from design.mapa_app import dados_mapa

_log = logging.getLogger("api")
proteger_logger(_log)

#: Campos que o desenho usa. Qualquer outro campo do JSON fica de fora.
_CAMPOS_NO = ("nome", "resumo", "explicacao", "so_admin", "bastidores", "cor", "grupo")


def _no(bruto: dict[str, Any]) -> dict[str, Any]:
    no: dict[str, Any] = {campo: bruto[campo] for campo in _CAMPOS_NO if campo in bruto}
    no["so_admin"] = bool(no.get("so_admin"))
    no["bastidores"] = bool(no.get("bastidores"))
    no["filhos"] = [_no(f) for f in bruto.get("filhos") or []]
    return no


def _contar(no: dict[str, Any]) -> tuple[int, int]:
    """(nós, nós só de administrador) da árvore, contando o próprio nó."""
    total, admin = 1, int(no["so_admin"])
    for filho in no["filhos"]:
        t, a = _contar(filho)
        total, admin = total + t, admin + a
    return total, admin


def montar_mapa() -> dict[str, Any]:
    """Árvore do Mapa do App e os três números do cabeçalho do modelo.html.

    Os números são os do ``modelo.html``: telas do menu (raiz sem os
    bastidores), partes no mapa (todos os nós menos a raiz) e partes só de
    administrador.
    """
    try:
        bruto = dados_mapa()
    except (OSError, ValueError) as exc:
        _log.warning("Mapa do App: mapa.json ilegível (%s).", type(exc).__name__)
        raise TelaIndisponivel(f"Mapa do App indisponível ({type(exc).__name__}).") from exc
    raiz = _no(bruto)
    total, admin = _contar(raiz)
    return {
        "raiz": raiz,
        "data_mapa": bruto.get("data_mapa") or None,
        "numeros": {
            "telas": sum(1 for f in raiz["filhos"] if not f["bastidores"]),
            "partes": total - 1,
            "so_admin": admin,
        },
    }
