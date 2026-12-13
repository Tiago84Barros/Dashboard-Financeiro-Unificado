"""Chat "Tire dúvidas sobre os FIIs e a seleção" da Carteira-modelo de FIIs na web.

A regra mora em ``core.chat_carteira_fii_fluxo``, a mesma do Streamlit: o
contexto da seleção montada, o detalhe do armazém local dos fundos citados, a
conjuntura de ``core.contexto_mercado`` e o veredito da Inteligência dos
Ativos, e a resposta conferida.

A seleção é a da aba Seleção integrada com os critérios que a web manda: a
mesma montagem de ``api.fiis_carteira_integrada`` entrega os insumos que a
tela passa a ``_render_fii_chat``. Sem seleção montada, não há chat, como na
tela.

A web manda também a ``conversa`` que a montagem mostrada devolveu (a chave
da seleção e do cenário que a tela exibe). Se os dados mudaram desde então e
a remontagem dá outra seleção, o chat não responde sobre a carteira errada:
pede para montar de novo. Limpar usa essa chave e não depende de remontar.

Memória, gravação, travas e tratamento de falha são os dos outros chats
(``api.chat_payload.conversar``/``apagar``): o dono vem do servidor, a chave
sai da seleção e do cenário (a mesma do Streamlit) e a pergunta sem resposta
não é gravada.
"""
from __future__ import annotations

import logging
from typing import Any

from api import chat_payload as cp
from api import fiis_carteira_integrada as integrada
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fii_fluxo as fluxo_fii
from core import chat_carteira_fluxo as fluxo

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_SELECAO = "Sem seleção de FIIs montada para conversar."
SELECAO_MUDOU = ("Os dados da seleção mudaram desde a montagem. Monte a carteira de novo "
                 "para conversar sobre a seleção atual.")
# A chave de ``fluxo_fii.chave_conversa``: só conversas da Carteira-modelo de FIIs.
CONVERSA = r"^fii_portfolio:[0-9a-f]{24}$"


def _insumos(preferences: dict) -> dict | None:
    """Insumos da seleção montada; ``None`` sem seleção ou se a montagem falhou."""
    insumos = cp._tentar("Seleção integrada de FIIs",
                         lambda: integrada.insumos_do_chat(preferences), None)
    return insumos if insumos and insumos.get("items") else None


def _chave(insumos: dict) -> str:
    return fluxo_fii.chave_conversa(insumos["items"], insumos["scenario"])


def montar_chat(preferences: dict, conversa: str) -> dict[str, Any]:
    """Textos do chat, se há provedor e quantas mensagens a conversa lembra."""
    base: dict[str, Any] = {
        "titulo": fluxo_fii.TITULO,
        "intro": fluxo_fii.INTRO,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo_fii.SEM_PROVEDOR,
        "sugestoes": list(fluxo_fii.SUGESTOES),
        "placeholder": fluxo_fii.PLACEHOLDER,
        "espera": fluxo_fii.ESPERA,
        "lembradas": 0,
        "aviso_memoria": None,
    }
    insumos = _insumos(preferences)
    if insumos is None:
        return base
    base["tem_posicoes"] = True
    if _chave(insumos) != conversa:
        base["mensagem_indisponivel"] = SELECAO_MUDOU
        return base
    base["disponivel"] = cp._llm_disponivel()
    historico, _, lido = cp._historico(conversa, cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def responder(pergunta: str, preferences: dict, conversa: str) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo_fii.SEM_PROVEDOR)
    insumos = _insumos(preferences)
    if insumos is None:
        raise TelaIndisponivel(SEM_SELECAO)
    if _chave(insumos) != conversa:
        raise TelaIndisponivel(SELECAO_MUDOU)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, avaliacoes = fluxo_fii.contexto(pergunta, **insumos)
        return fluxo_fii.responder(contexto, historico, pergunta, avaliacoes)

    return cp.conversar(conversa, uid, pergunta, gerar,
                        "Chat da Carteira-modelo de FIIs não respondeu")


def limpar(conversa: str) -> dict[str, Any]:
    """Apaga a conversa da seleção mostrada; falha da memória vira 503, não "ok"."""
    cp.apagar(conversa, cp._dono())
    return {"ok": True}
