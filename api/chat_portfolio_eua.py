"""Chat "Tire Dúvidas sobre o Portfólio" da Avaliação de Portfólio EUA na web.

A regra mora em ``core.chat_portfolio_eua_fluxo``, a mesma do Streamlit: o
contexto da carteira salva (composição, portão, empresas), a camada ampla do
universo americano, a conjuntura e o veredito da Inteligência dos Ativos, e a
resposta conferida.

O cenário macro é o da aba: a web manda os controles mexidos (vazio = cenário
observado), conferidos pela mesma ``validar_escolha`` da avaliação. A análise
qualitativa por LLM fica no Streamlit; aqui o contexto diz que ela não foi
executada, como a tela diz quando ainda não rodou.

Memória, gravação, travas e tratamento de falha são os dos outros chats
(``api.chat_payload.conversar``/``apagar``): o dono vem do servidor, a chave
sai dos tickers da carteira salva e a pergunta sem resposta não é gravada.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import core.avaliacao_portfolio_eua as apf
import core.chat_portfolio_eua_fluxo as fluxo_eua
from api import chat_payload as cp
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fluxo as fluxo

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_CARTEIRA = "Sem carteira EUA salva para conversar."


def _modelo() -> dict:
    from api.empresas_americanas_avaliacao import _modelo as modelo_salvo
    return modelo_salvo()


def _macro(escolhido: Mapping[str, float]) -> dict:
    """Regime macro do cenário da aba, como a avaliação calcula."""
    from api.empresas_americanas_avaliacao import _macro_observado
    observado = cp._tentar("Macro observado dos EUA", _macro_observado, {}) or {}
    return apf.avaliar_macro(observado, escolhido or None)


def _carteira_valida(model: dict) -> bool:
    return bool(model.get("items")) and not model.get("is_stale")


def montar_chat() -> dict[str, Any]:
    """Textos do chat, se há provedor e quantas mensagens a conversa lembra."""
    base: dict[str, Any] = {
        "titulo": fluxo_eua.TITULO,
        "intro": fluxo_eua.INTRO,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": [],
        "placeholder": fluxo_eua.PLACEHOLDER,
        "espera": fluxo_eua.ESPERA,
        "lembradas": 0,
        "aviso_memoria": None,
    }
    model = cp._tentar("Carteira EUA salva", _modelo, {}) or {}
    if not _carteira_valida(model):
        return base
    base["tem_posicoes"] = True
    base["disponivel"] = cp._llm_disponivel()
    historico, _, lido = cp._historico(fluxo_eua.chave_conversa(model), cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def responder(pergunta: str, cenario: Mapping[str, object] | None = None) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso.

    ``ValueError`` de controle macro fora da faixa sobe para a rota (422)."""
    escolhido = apf.validar_escolha(cenario or {})
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    model = cp._tentar("Carteira EUA salva", _modelo, {}) or {}
    if not _carteira_valida(model):
        raise TelaIndisponivel(SEM_CARTEIRA)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, avaliacoes = fluxo_eua.contexto(model, {}, _macro(escolhido), pergunta)
        return fluxo_eua.responder(contexto, historico, pergunta, avaliacoes)

    return cp.conversar(fluxo_eua.chave_conversa(model), uid, pergunta, gerar,
                        "Chat do Portfólio EUA não respondeu")


def limpar() -> dict[str, Any]:
    """Apaga a conversa da carteira EUA salva."""
    uid = cp._dono()
    model = cp._tentar("Carteira EUA salva", _modelo, {}) or {}
    if model.get("items"):
        cp.apagar(fluxo_eua.chave_conversa(model), uid)
    return {"ok": True}
