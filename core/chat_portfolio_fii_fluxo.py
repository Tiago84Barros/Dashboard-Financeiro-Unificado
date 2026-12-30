"""Chat da Avaliação de Portfólio de FIIs: contexto e resposta, sem HTTP.

O contexto tem a Carteira-modelo salva (pesos, números e cenário gravados), a
ficha de cada fundo na vitrine, o detalhe do armazém local dos fundos em
questão, a conjuntura de ``core.contexto_mercado`` e o veredito da Inteligência
dos Ativos, conferido na resposta.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import core.avaliacao_portfolio_fii as apfii
from core.analise_portfolio_fii_llm import linha_do_item
from core.avaliacao_portfolio_b3 import itens_por_peso, metricas_salvas
from core.chat_memory import conversation_key
from core.inteligencia_ativos import veredito
from core.llm_context_fii import (
    _fund_block,
    get_warehouse_detail_context,
    tickers_para_detalhe,
)
from core.llm_fii import chat_com_fiis
from core.llm_grounding import aviso_ancoragem

TITULO = "💬 Tire Dúvidas sobre o Portfólio"
INTRO = "Pergunte sobre a carteira salva, os fundos dela e o cenário."
PLACEHOLDER = "Pergunte sobre a carteira de FIIs…"
ESPERA = "Consultando a carteira, os fundos e o cenário…"
SEM_FICHA = "ficha indisponível: o fundo não está na vitrine de FIIs."


def tickers_da_carteira(model: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(sorted(str(it.get("ticker") or "").upper() for it in model.get("items") or []))


def chave_conversa(model: Mapping[str, Any]) -> str:
    """Mudaram os fundos, a conversa é outra."""
    return conversation_key("apfii", ",".join(tickers_da_carteira(model)))


def texto_carteira(model: Mapping[str, Any], linhas: Mapping[str, Mapping[str, Any]]) -> str:
    """A carteira salva e a ficha de cada fundo, por peso."""
    params = model.get("params_json") or {}
    if isinstance(params, str):
        params = json.loads(params)
    partes = [
        f"CARTEIRA-MODELO DE FIIs SALVA: {apfii.nome_da_carteira(model)} "
        f"(gravada em {model.get('created_at') or 'data não registrada'})",
        "Números da carteira: " + "; ".join(
            f"{c['rotulo']}={c['valor']} ({c['sub']})" for c in apfii.cards_carteira(model)),
        "Métricas gravadas: " + json.dumps(metricas_salvas(model), ensure_ascii=False, default=str),
        "Método, cenário e ressalvas gravados: " + json.dumps(
            {k: params.get(k) for k in ("metodo", "publication_status", "publication_blockers",
                                        "scenario", "regime", "macro_as_of") if params.get(k)},
            ensure_ascii=False, default=str),
        "FUNDOS DA CARTEIRA:",
    ]
    for it in itens_por_peso(model.get("items") or []):
        tk = str(it.get("ticker") or "").upper()
        peso = float(it.get("weight") or 0) * 100
        linha = linha_do_item(it, linhas)
        partes.append(f"[{tk}] peso na carteira={peso:.1f}%")
        partes.append(_fund_block(linha, True) if linha else f"  {SEM_FICHA}")
    return "\n".join(partes)


def contexto(model: Mapping[str, Any], pergunta: str,
             linhas: Mapping[str, Mapping[str, Any]]) -> tuple[str, dict]:
    """Contexto completo de uma pergunta: (texto, avaliações do veredito)."""
    from core.contexto_mercado import conjuntura_da_carteira

    items = list(model.get("items") or [])
    alvos = tickers_para_detalhe(pergunta, items)
    partes = [texto_carteira(model, linhas)]
    detalhe = get_warehouse_detail_context(alvos)
    if detalhe:
        partes.append(detalhe)
    # A carteira inteira e o fundo citado de fora dela: notícia e pregão de cada um.
    proprios = set(tickers_da_carteira(model))
    citados = [{"ticker": t, "segmento": (linhas.get(t) or {}).get("segmento")} for t in alvos if t not in proprios]
    partes.append(conjuntura_da_carteira("fii", items + citados))
    return veredito.anexar("\n\n".join(partes), [{"ticker": t} for t in alvos], mercado="fii")


def responder(context: str, history: list[dict], pergunta: str,
              avaliacoes: dict) -> tuple[str, str]:
    """(resposta conferida contra o veredito, aviso de ancoragem)."""
    resposta = veredito.responder_coerente(
        lambda h, msg: chat_com_fiis(context, h, msg), history, pergunta, avaliacoes)
    return resposta, aviso_ancoragem(resposta, context, pergunta)
