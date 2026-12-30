"""Chat "Tire Dúvidas sobre o Portfólio" da Avaliação de Portfólio de FIIs.

A regra mora em ``core.chat_portfolio_fii_fluxo``. Memória, gravação, travas e
tratamento de falha são os dos outros chats (``api.chat_payload``).
"""
from __future__ import annotations

import logging
from typing import Any

import core.avaliacao_portfolio_fii as apfii
import core.chat_portfolio_fii_fluxo as fluxo_fii
from api import chat_payload as cp
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fluxo as fluxo

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_CARTEIRA = "Sem carteira de FIIs salva para conversar."
_FONTE = "Carteira-modelo de FIIs"


def _modelo() -> dict:
    from api.fiis_avaliacao import _modelo as modelo_salvo
    return modelo_salvo()


def _linhas() -> dict[str, dict]:
    from api.fiis_analise_llm import linhas_da_vitrine
    return cp._tentar("Vitrine de FIIs", linhas_da_vitrine, {}) or {}


def _carteira_valida(model: dict) -> bool:
    return bool(model.get("items")) and apfii.integra(model)


def montar_chat() -> dict[str, Any]:
    """Textos do chat, se há provedor e quantas mensagens a conversa lembra."""
    base: dict[str, Any] = {
        "titulo": fluxo_fii.TITULO,
        "intro": fluxo_fii.INTRO,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": [],
        "placeholder": fluxo_fii.PLACEHOLDER,
        "espera": fluxo_fii.ESPERA,
        "lembradas": 0,
        "aviso_memoria": None,
    }
    model = cp._tentar(_FONTE, _modelo, {}) or {}
    if not _carteira_valida(model):
        return base
    base["tem_posicoes"] = True
    base["disponivel"] = cp._llm_disponivel()
    historico, _, lido = cp._historico(fluxo_fii.chave_conversa(model), cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def responder(pergunta: str) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    model = cp._tentar(_FONTE, _modelo, {}) or {}
    if not _carteira_valida(model):
        raise TelaIndisponivel(SEM_CARTEIRA)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, avaliacoes = fluxo_fii.contexto(model, pergunta, _linhas())
        return fluxo_fii.responder(contexto, historico, pergunta, avaliacoes)

    return cp.conversar(fluxo_fii.chave_conversa(model), uid, pergunta, gerar,
                        "Chat do Portfólio de FIIs não respondeu")


def limpar() -> dict[str, Any]:
    """Apaga a conversa da carteira de FIIs salva."""
    uid = cp._dono()
    model = cp._tentar(_FONTE, _modelo, {}) or {}
    if model.get("items"):
        cp.apagar(fluxo_fii.chave_conversa(model), uid)
    return {"ok": True}
