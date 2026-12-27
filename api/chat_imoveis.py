"""Chat da aba "Imóveis e dívidas" de Investimentos.

A leitura é a mesma da tela (``api.imoveis_dividas_payload.ler``) e a regra mora em
``core.chat_imoveis_fluxo``. Memória, travas e falhas são as dos outros chats.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from api import chat_payload as cp
from api import imoveis_dividas_payload as tela
from api.comum import TelaIndisponivel
from core import chat_carteira_fluxo as fluxo
from core import chat_imoveis_fluxo as fluxo_im

SEM_IMOVEL = "Cadastre um imóvel para conversar sobre ele."


def montar() -> dict[str, Any]:
    """Textos do chat. Não relê os imóveis: a aba só o mostra quando há algum."""
    disponivel = cp._llm_disponivel()
    historico, _, lido = cp._historico(fluxo_im.chave(), cp._dono())
    return {
        "titulo": fluxo_im.TITULO, "intro": fluxo_im.INTRO, "tem_posicoes": True,
        "disponivel": disponivel, "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": list(fluxo_im.SUGESTOES), "placeholder": fluxo_im.PLACEHOLDER,
        "espera": fluxo_im.ESPERA, "lembradas": len(historico),
        "aviso_memoria": None if lido else fluxo.MEMORIA_INDISPONIVEL,
        "aviso_ia": cp.aviso_ia(disponivel)}


def responder(pergunta: str, hoje: date) -> dict[str, Any]:
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    leitura = tela.ler(hoje)
    if not leitura.registros:
        raise TelaIndisponivel(SEM_IMOVEL)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto = fluxo_im.contexto(leitura.registros, leitura.soltos, leitura.ipca, hoje,
                                     leitura.avisos)
        resposta, aviso = fluxo_im.responder(contexto, historico, pergunta)
        return resposta, aviso or None

    return cp.conversar(fluxo_im.chave(), uid, pergunta, gerar, "Chat dos imóveis não respondeu")


def limpar() -> dict[str, Any]:
    cp.apagar(fluxo_im.chave(), cp._dono())
    return {"ok": True}
