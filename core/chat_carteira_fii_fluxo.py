"""Chat "Tire dúvidas sobre os FIIs e a seleção" da Carteira-modelo de FIIs.

Regra única do chat, sem Streamlit: a tela do Streamlit (``views.fiis``) e a
API da web (``api.chat_carteira_fii``) montam o mesmo contexto e pedem a mesma
resposta por aqui.

O contexto tem a seleção montada (itens, universo pontuado, metodologia,
resultado, cenário, explicações e preços), o detalhe do armazém local dos
fundos citados, a conjuntura de ``core.contexto_mercado`` e o veredito da
Inteligência dos Ativos, conferido na resposta.
"""
from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from core.chat_memory import conversation_key
from core.fii_methodology import MacroScenario
from core.inteligencia_ativos import veredito
from core.llm_context_fii import (
    build_fii_chat_context,
    get_warehouse_detail_context,
    tickers_para_detalhe,
)
from core.llm_fii import chat_com_fiis
from core.llm_grounding import aviso_ancoragem

TITULO = "💬 Tire dúvidas sobre os FIIs e a seleção"
CARTAO_TITULO = "Chat especializado em FIIs"
INTRO = ("Pergunte por que um fundo entrou, compare pares, avalie riscos de vacância, "
         "crédito, indexadores, concentração, liquidez ou o efeito do cenário macro. A "
         "resposta usa os dados da seleção atual e explicita quando uma informação não "
         "está disponível.")
SEM_PROVEDOR = "O chat não está disponível no momento."
SUGESTOES = (
    "Quais são os principais riscos desta seleção?",
    "Quais FIIs se destacam em renda sem depender apenas do DY?",
    "Como o cenário de juros afeta tijolo, papel e FoFs desta carteira?",
)
PLACEHOLDER = "Pergunte sobre os FIIs ou sobre a carteira…"
ESPERA = "Consultando seleção, pares, cenário e qualidade dos dados…"
REINICIADO = "O histórico foi reiniciado porque a seleção ou o cenário mudou."
CONTEXTO_FALHA = "chat da Seleção de FIIs"


def assinatura(items: Iterable[dict], scenario: MacroScenario) -> str:
    """Seleção (ticker, peso) e cenário: mudou um, a conversa é outra."""
    return repr((
        tuple(sorted((str(item.get("ticker")), round(float(item.get("weight") or 0), 6))
                     for item in items)),
        tuple(sorted(scenario.__dict__.items())),
    ))


def chave_conversa(items: Iterable[dict], scenario: MacroScenario) -> str:
    """Chave da conversa salva. Streamlit e web leem o mesmo histórico."""
    return conversation_key("fii_portfolio", assinatura(items, scenario))


def contexto(pergunta: str, *, items: list[dict], scored: list[dict],
             methodology_rows: list[dict], result: dict, scenario: MacroScenario,
             reports: list[dict], prices: pd.DataFrame,
             scenario_provenance: dict[str, str] | None = None) -> tuple[str, dict]:
    """Contexto completo de uma pergunta: (texto, avaliações do veredito)."""
    from core.contexto_mercado import bloco_contexto_mercado

    texto = build_fii_chat_context(
        user_question=pergunta,
        selected_items=items,
        scored_rows=scored,
        methodology_rows=methodology_rows,
        portfolio_result=result,
        scenario=scenario,
        reports=reports,
        prices=prices,
        scenario_provenance=scenario_provenance,
    )
    alvos = tickers_para_detalhe(pergunta, items)
    detalhe = get_warehouse_detail_context(alvos)
    if detalhe:
        texto = texto + "\n\n" + detalhe
    texto = texto + "\n\n" + bloco_contexto_mercado(tickers_movimento=alvos)
    # Citados primeiro, depois a seleção por peso: o mesmo veredito da
    # Inteligência dos Ativos, conferido na resposta.
    return veredito.anexar(texto, [{"ticker": t} for t in alvos], mercado="fii")


def responder(context: str, history: list[dict], pergunta: str,
              avaliacoes: dict) -> tuple[str, str]:
    """(resposta conferida contra o veredito, aviso de ancoragem)."""
    resposta = veredito.responder_coerente(
        lambda h, msg: chat_com_fiis(context, h, msg), history, pergunta, avaliacoes)
    return resposta, aviso_ancoragem(resposta, context, pergunta)
