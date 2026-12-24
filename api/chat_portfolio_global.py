"""Chat "Converse com a IA sobre este patrimônio" do Portfólio Global na web.

A regra mora em ``core.chat_portfolio_global_fluxo``, a mesma do Streamlit:
o contexto do patrimônio consolidado (alocação, correlação, risco, papéis,
recomendações do motor, a camada macro das carteiras e o Black-Litterman), a
conjuntura de ``core.contexto_mercado``, o detalhe do armazém local dos ativos
citados e o veredito da Inteligência dos Ativos, e a resposta conferida.

Os insumos são os que ``render()`` do Streamlit passa a ``_painel_chat``,
montados por ``fluxo_chat.insumos`` com as mesmas funções dos painéis; o alvo
do motor (``tilt`` ou ``bl``) é o que a tela mostra.

A web manda a ``conversa`` (a chave das posições mostradas, que guarda o
histórico) e a ``versao`` (a impressão digital de pesos, valores e alocação)
que a tela devolveu. Se as carteiras ou a alocação mudaram desde então, o chat
não responde sobre um patrimônio que a pessoa não está vendo: pede para
recarregar. Limpar usa só a conversa e não depende de remontar nada.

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
CARTEIRA_MUDOU = ("As carteiras ou a alocação mudaram desde que a tela foi aberta. "
                  "Recarregue o Portfólio Global para conversar sobre o patrimônio atual.")
FALHA = "Chat do Portfólio Global não respondeu"
# A chave de ``fluxo_chat.chave_conversa``: só conversas do Portfólio Global.
CONVERSA = r"^portfolio_global:[0-9a-f]{24}$"
# A impressão digital de ``fluxo_chat.versao_tela``.
VERSAO = r"^[0-9a-f]{24}$"


def _carregar() -> tuple[dict, dict]:
    """Snapshots das três carteiras e a alocação salva, só leitura."""
    return tela.carregar_snapshots(load_active_snapshots), load_allocation_targets()


def _versao(df, alocacao: dict) -> str:
    """A ``versao_tela`` com os mesmos argumentos que o payload da tela usa."""
    return fluxo_chat.versao_tela(df, alocacao.get("targets") or {},
                                  alocacao.get("total_brl"), alocacao.get("renda_fixa"))


def _posicoes():
    """``(posições, versão)``; ``None`` sem carteira ou se a leitura falhou."""
    def ler():
        snapshots, alocacao = _carregar()
        df = fluxo_chat.posicoes(snapshots, alocacao)
        return None if df is None else (df, _versao(df, alocacao))

    return cp._tentar("Portfólio Global", ler, None)


def _insumos(alvo_motor: str):
    """``(insumos, versão)``; ``None`` sem carteira ou se a montagem falhou."""
    def montar():
        snapshots, alocacao = _carregar()
        insumos = fluxo_chat.insumos(snapshots, alocacao, alvo_motor=alvo_motor)
        return None if insumos is None else (insumos, _versao(insumos["df"], alocacao))

    return cp._tentar("Insumos do chat do Portfólio Global", montar, None)


def _mesma_tela(df, versao_atual: str, conversa: str, versao: str) -> bool:
    """A conversa e a versão que a tela devolveu ainda são o patrimônio atual."""
    return fluxo_chat.chave_conversa(df) == conversa and versao_atual == versao


def montar_chat(conversa: str, versao: str) -> dict[str, Any]:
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
        "aviso_ia": None,
    }
    mostrado = _posicoes()
    if mostrado is None:
        return base
    base["tem_posicoes"] = True
    if not _mesma_tela(*mostrado, conversa, versao):
        base["mensagem_indisponivel"] = CARTEIRA_MUDOU
        return base
    base["disponivel"] = cp._llm_disponivel()
    base["aviso_ia"] = cp.aviso_ia(base["disponivel"])
    historico, _, lido = cp._historico(conversa, cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo.MEMORIA_INDISPONIVEL
    return base


def responder(pergunta: str, conversa: str, versao: str,
              alvo_motor: str = "tilt") -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso."""
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    montado = _insumos(alvo_motor)
    if montado is None:
        raise TelaIndisponivel(SEM_CARTEIRA)
    insumos, versao_atual = montado
    if not _mesma_tela(insumos["df"], versao_atual, conversa, versao):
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
