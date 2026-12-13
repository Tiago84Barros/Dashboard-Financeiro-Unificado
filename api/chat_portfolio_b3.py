"""Chat "Tire Dúvidas sobre o Portfólio" da Avaliação de Portfólio B3 na web.

A regra mora em ``core.chat_portfolio_b3_fluxo``, a mesma do Streamlit: o
contexto da carteira salva (seis seções, camada ampla do universo B3,
conjuntura e veredito da Inteligência dos Ativos) e a resposta conferida.

Memória, gravação, travas e tratamento de falha são os dos outros chats
(``api.chat_payload.conversar``/``apagar``): o dono vem do servidor, a chave
sai dos tickers da carteira salva e a pergunta sem resposta não é gravada.
Os gráficos que a LLM pede ficam no Streamlit; a web mostra só o texto.
"""
from __future__ import annotations

import logging
from typing import Any

import core.chat_portfolio_b3_fluxo as fluxo_b3
from api import chat_payload as cp
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fluxo as fluxo

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_CARTEIRA = "Sem carteira B3 salva para conversar."


def _modelo() -> dict:
    from api.empresas_b3_avaliacao import _modelo as modelo_salvo
    return modelo_salvo()


def _insumos(model: dict) -> tuple[dict, dict]:
    """(histórico macro, cobertura de documentos), como a tela lê."""
    from api.empresas_b3_avaliacao import _cobertura, _macro_hist
    macro = cp._tentar("Histórico macro", _macro_hist, {}) or {}
    cobertura = cp._tentar(
        "Cobertura de documentos",
        lambda: _cobertura(fluxo_b3.tickers_da_carteira(model)), {}) or {}
    return macro, cobertura


def _carteira_valida(model: dict) -> bool:
    return bool(model.get("items")) and not model.get("is_stale")


def montar_chat() -> dict[str, Any]:
    """Textos do chat, se há provedor e quantas mensagens a conversa lembra."""
    base: dict[str, Any] = {
        "titulo": fluxo_b3.TITULO,
        "intro": fluxo_b3.INTRO,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": [],
        "placeholder": fluxo_b3.PLACEHOLDER,
        "espera": fluxo_b3.ESPERA,
        "lembradas": 0,
        "aviso_memoria": None,
    }
    model = cp._tentar("Carteira B3 salva", _modelo, {}) or {}
    if not _carteira_valida(model):
        return base
    base["tem_posicoes"] = True
    base["disponivel"] = cp._llm_disponivel()
    historico, _, lido = cp._historico(fluxo_b3.chave_conversa(model), cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def responder(pergunta: str) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    model = cp._tentar("Carteira B3 salva", _modelo, {}) or {}
    if not _carteira_valida(model):
        raise TelaIndisponivel(SEM_CARTEIRA)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        macro, cobertura = _insumos(model)
        contexto, avaliacoes, _ = fluxo_b3.contexto(
            model, pergunta, historico, macro, cobertura)
        resposta, _, aviso = fluxo_b3.responder(contexto, historico, pergunta, avaliacoes)
        return resposta, aviso

    return cp.conversar(fluxo_b3.chave_conversa(model), uid, pergunta, gerar,
                        "Chat do Portfólio B3 não respondeu")


def limpar() -> dict[str, Any]:
    """Apaga a conversa da carteira B3 salva."""
    uid = cp._dono()
    model = cp._tentar("Carteira B3 salva", _modelo, {}) or {}
    if model.get("items"):
        cp.apagar(fluxo_b3.chave_conversa(model), uid)
    return {"ok": True}
