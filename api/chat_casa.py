"""Chat da aba "Casa financiada" do Controle Financeiro.

A leitura é a mesma da tela (``api.casa_financiada_payload.ler``) e a regra mora em
``core.chat_casa_fluxo``. Memória, travas e falhas são as dos outros chats.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from api import casa_financiada_payload as tela
from api import chat_payload as cp
from api.comum import TelaIndisponivel
from core import chat_carteira_fluxo as fluxo
from core import chat_casa_fluxo as fluxo_casa

SEM_CASA = "Cadastre a casa para conversar sobre ela."


def montar() -> dict[str, Any]:
    """Textos do chat. Não relê a casa: a aba só o mostra quando há uma."""
    disponivel = cp._llm_disponivel()
    historico, _, lido = cp._historico(fluxo_casa.chave(), cp._dono())
    return {
        "titulo": fluxo_casa.TITULO, "tem_posicoes": True,
        "disponivel": disponivel, "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": [], "placeholder": fluxo_casa.PLACEHOLDER,
        "espera": fluxo_casa.ESPERA, "lembradas": len(historico),
        "aviso_memoria": None if lido else fluxo.MEMORIA_INDISPONIVEL,
        "aviso_ia": cp.aviso_ia(disponivel)}


def responder(pergunta: str, hoje: date) -> dict[str, Any]:
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    leitura = tela.ler(hoje)
    if not leitura.registros:
        raise TelaIndisponivel(SEM_CASA)

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        contexto = fluxo_casa.contexto(leitura.registros, leitura.soltos, leitura.tr, hoje, leitura.avisos)
        resposta, aviso = fluxo_casa.responder(contexto, historico, pergunta)
        return resposta, aviso or None

    return cp.conversar(fluxo_casa.chave(), uid, pergunta, gerar, "Chat da casa não respondeu")


def limpar() -> dict[str, Any]:
    cp.apagar(fluxo_casa.chave(), cp._dono())
    return {"ok": True}
