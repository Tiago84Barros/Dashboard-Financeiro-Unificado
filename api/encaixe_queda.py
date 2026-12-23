"""Quanto de bolsa combina com a queda que a pessoa aguenta, na web.

Só leitura: os dados da tela saem de ``core.estrategia.encaixe_fluxo``, o mesmo
do Streamlit. Fica fora da rota da
estratégia para uma carteira lenta ou fora do ar não travar a entrevista. A
queda e a parte da renda fixa que oscila vêm da tela a cada pedido: sem
resposta, a conta pergunta em vez de supor.
"""
from __future__ import annotations

import logging
from typing import Any

from api.comum import TelaIndisponivel, proteger_logger
from api.configuracoes_estrategia import FALHA_LEITURA
from api.configuracoes_importacao import Indisponivel
from api.identidade import como_dono
from api.investimentos_payload import _carteira
from core.estrategia import encaixe_fluxo as fluxo
from core.estrategia import repositorio as repo
from core.portfolio.repository import load_allocation_targets

_log = logging.getLogger("api")
proteger_logger(_log)


def _estrategia() -> tuple[dict, Any]:
    """(política da edição aberta ou da versão concluída, rascunho aberto)."""
    try:
        estado = repo.carregar()
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001 - frase neutra; o log guarda só o tipo
        _log.warning("encaixe: falha ao ler a estratégia (%s)", type(exc).__name__)
        raise Indisponivel(FALHA_LEITURA) from None
    atual = estado.rascunho or estado.vigente
    return (atual.politica if atual else {}), estado.rascunho


def _ler_carteira() -> dict | None:
    try:
        return _carteira()
    except TelaIndisponivel:
        return None


def carregar() -> dict[str, Any]:
    def acao() -> dict[str, Any]:
        from core.estrategia import apresentacao as apr

        politica, rascunho = _estrategia()
        return {
            **fluxo.inicio(politica, _ler_carteira(), load_allocation_targets),
            "rascunho": {"id": rascunho.id, "revisao": apr.revisao(rascunho)} if rascunho else None,
        }
    return como_dono(acao)


def calcular(queda_pct: float | None, rf_oscila_pct: float | None) -> dict[str, Any]:
    """O plano e a carteira de hoje contra a queda. Não grava nada."""
    def acao() -> dict[str, Any]:
        politica, _ = _estrategia()
        return fluxo.conta(politica, _ler_carteira(), queda_pct, rf_oscila_pct)
    return como_dono(acao)
