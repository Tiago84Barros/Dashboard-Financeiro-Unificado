"""Dossiê da empresa americana na web (só leitura).

Rota separada da análise: o dossiê não atrasa a tela da empresa. A regra é a
de ``core.eua_dossie_empresa``, a mesma do expander "📄 Dossiê, classificação
e critérios avançados" do Streamlit.

A API não grava lacuna. O que o Streamlit registra com ``aviso_lacuna``
(dossiê indisponível, bandeira de cobertura) vai na lista ``avisos``.
"""
from __future__ import annotations

import logging
from typing import Any

import core.us_data as us
from api.empresas_americanas_payload import (
    SIMBOLO_VALIDO,
    VAZIO_OFFLINE_EMPRESA,
    _offline,
)
from api.investimentos_payload import _json_seguro
from core.eua_dossie_empresa import MSG_INDISPONIVEL, bloco_dossie

_log = logging.getLogger("api")

# Tipo do selo (``badge_status``) → tom do kit da web.
_TOM_DO_SELO = {"sucesso": "positivo", "info": "info", "neutro": "neutro",
                "alerta": "alerta", "erro": "negativo"}


def _base(symbol: str) -> dict[str, Any]:
    return {"symbol": symbol, "disponivel": False, "vazio": None, "avisos": [],
            "detalhes": [], "selo": None, "classificacao": "",
            "flags": {"risco": [], "contexto": []}, "tese": [], "invalidacao": []}


def montar_dossie(symbol: str) -> dict[str, Any]:
    """Selo, motivo, bandeiras e notas do dossiê de ``symbol``."""
    symbol = (symbol or "").strip().upper()
    out = _base(symbol)
    if not SIMBOLO_VALIDO.fullmatch(symbol):
        out["vazio"] = MSG_INDISPONIVEL
        return out
    if _offline():
        out["vazio"] = VAZIO_OFFLINE_EMPRESA
        return out
    try:
        bloco = bloco_dossie(us.dossie(symbol))
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao montar o dossiê de %s", symbol, exc_info=True)
        out["vazio"] = MSG_INDISPONIVEL
        out["detalhes"].append(f"Dossiê: {type(exc).__name__}.")
        return out
    if not bloco["disponivel"]:
        out["vazio"] = MSG_INDISPONIVEL
        out["avisos"].append(f"Dossiê indisponível para {symbol}: {bloco['erro']}")
        if bloco["varredura"]:
            out["avisos"].append(bloco["varredura"])
        return out
    selo = bloco["selo"]
    out.update({
        "disponivel": True,
        "selo": {"rotulo": selo["rotulo"], "tom": _TOM_DO_SELO.get(selo["tipo"], "neutro")},
        "classificacao": bloco["classificacao"],
        "flags": {"risco": bloco["flags"]["risco"], "contexto": bloco["flags"]["contexto"]},
        "avisos": list(bloco["flags"]["cobertura"]),
        "tese": bloco["tese"], "invalidacao": bloco["invalidacao"],
    })
    return _json_seguro(out)
