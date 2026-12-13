"""Chat "Converse com a IA sobre este patrimônio" do Portfólio Global na web.

A regra mora em ``core.chat_portfolio_global_fluxo``, a mesma do Streamlit:
o contexto do patrimônio consolidado (alocação, correlação, risco, papéis,
recomendações do motor, a camada macro das carteiras e o Black-Litterman), a
conjuntura de ``core.contexto_mercado``, o detalhe do armazém local dos ativos
citados e o veredito da Inteligência dos Ativos, e a resposta conferida.

Os insumos são os que ``render()`` do Streamlit passa a ``_painel_chat``,
montados por ``fluxo_chat.insumos`` com as mesmas funções dos painéis; o alvo
do motor (``tilt`` ou ``bl``) é o que a tela mostra.

A web manda a ``conversa`` que a tela devolveu (a chave das posições
mostradas). Se as carteiras mudaram desde então, o chat não responde sobre o
patrimônio errado: pede para recarregar. Limpar usa essa chave e não depende
de remontar nada.

Memória, gravação, travas e tratamento de falha são os dos outros chats
(``api.chat_payload.conversar``/``apagar``): o dono vem do servidor e a
pergunta sem resposta não é gravada. A API só lê as carteiras e a alocação:
não grava alocação, carteira nem lacuna.
"""
from __future__ import annotations

import logging
from typing import Any

from api import chat_payload as cp
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_carteira_fluxo as fluxo
from core import chat_portfolio_global_fluxo as fluxo_chat
from core import portfolio_global_tela as tela
from core.portfolio.repository import load_active_snapshots, load_allocation_targets

_log = logging.getLogger("api")
proteger_logger(_log)

SEM_CARTEIRA = "Sem patrimônio consolidado para conversar."
CARTEIRA_MUDOU = ("As carteiras mudaram desde que a tela foi aberta. Recarregue o "
                  "Portfólio Global para conversar sobre o patrimônio atual.")
FALHA = "Chat do Portfólio Global não respondeu"
# A chave de ``fluxo_chat.chave_conversa``: só conversas do Portfólio Global.
CONVERSA = r"^portfolio_global:[0-9a-f]{24}$"


def _carregar() -> tuple[dict, dict]:
    """Snapshots das três carteiras e a alocação salva, só leitura."""
    return tela.carregar_snapshots(load_active_snapshots), load_allocation_targets()


def _posicoes():
    """As posições consolidadas; ``None`` sem carteira ou se a leitura falhou."""
    return cp._tentar("Portfólio Global", lambda: fluxo_chat.posicoes(*_carregar()), None)


def _insumos(alvo_motor: str) -> dict | None:
    """Os insumos do chat; ``None`` sem carteira ou se a montagem falhou."""
    return cp._tentar("Insumos do chat do Portfólio Global",
                      lambda: fluxo_chat.insumos(*_carregar(), alvo_motor=alvo_motor),
                      None)


def montar_chat(conversa: str) -> dict[str, Any]:
    """Textos do chat, se há provedor e quantas mensagens a conversa lembra."""
    base: dict[str, Any] = {
        "titulo": fluxo_chat.TITULO,
        "intro": fluxo_chat.INTRO,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": [],
        "placeholder": fluxo_chat.PLACEHOLDER,
        "espera": fluxo_chat.ESPERA,
        "lembradas": 0,
        "aviso_memoria": None,
    }
    df = _posicoes()
    if df is None:
        return base
    base["tem_posicoes"] = True
    if fluxo_chat.chave_conversa(df) != conversa:
        base["mensagem_indisponivel"] = CARTEIRA_MUDOU
        return base
    base["disponivel"] = cp._llm_disponivel()
    historico, _, lido = cp._historico(conversa, cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def responder(pergunta: str, conversa: str, alvo_motor: str = "tilt") -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    insumos = _insumos(alvo_motor)
    if insumos is None:
        raise TelaIndisponivel(SEM_CARTEIRA)
    if fluxo_chat.chave_conversa(insumos["df"]) != conversa:
        raise TelaIndisponivel(CARTEIRA_MUDOU)
    df = insumos.pop("df")

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto, avaliacoes = fluxo_chat.contexto(df, pergunta, **insumos)
        return fluxo_chat.responder(contexto, historico, pergunta, avaliacoes)

    return cp.conversar(conversa, uid, pergunta, gerar, FALHA)


def limpar(conversa: str) -> dict[str, Any]:
    """Apaga a conversa mostrada; falha da memória vira 503, não "ok"."""
    cp.apagar(conversa, cp._dono())
    return {"ok": True}
