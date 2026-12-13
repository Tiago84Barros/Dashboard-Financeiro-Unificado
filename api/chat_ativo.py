"""Chat "💬 Converse sobre {ticker}" da análise de uma empresa, na web.

A regra mora em ``core.chat_ativo_fluxo``, a mesma da barra do Streamlit
(``design.chat_ativo``): os mesmos textos, a mesma chave de memória (uma
conversa por ativo), a conjuntura de ``core.contexto_mercado``, o veredito da
Inteligência dos Ativos e a resposta conferida.

O contexto do ativo é o que a tela do Streamlit monta: para a empresa
americana, ``build_us_ativo_context`` com a linha da vitrine, as
demonstrações e o preço de ``core.analise_empresa_eua.montar_analise`` (os
mesmos números da aba 🔍 Empresa) e o texto do relatório do analista. O
relatório que falha é nomeado no contexto, nunca some.

Memória, gravação, travas e tratamento de falha são os dos outros chats
(``api.chat_payload.conversar``/``apagar``): o dono vem do servidor e a
pergunta sem resposta não é gravada.
"""
from __future__ import annotations

import logging
from typing import Any

from api import chat_payload as cp
from api.comum import TelaIndisponivel, proteger_logger
from core import chat_ativo_fluxo as fluxo
from core import chat_carteira_fluxo as fluxo_carteira

_log = logging.getLogger("api")
proteger_logger(_log)

MERCADOS = ("us",)
NAO_RESPONDEU = "Chat do ativo não respondeu"


def _simbolo(mercado: str, ticker: str) -> str:
    """Símbolo normalizado; vazio quando o mercado ou o formato não vale."""
    from api.empresas_americanas_payload import SIMBOLO_VALIDO

    tk = str(ticker or "").strip().upper()
    if mercado not in MERCADOS or not SIMBOLO_VALIDO.fullmatch(tk):
        return ""
    return tk


def _relatorio(tk: str, nome: str, mercado: str) -> str:
    """Texto do relatório do analista para o contexto, como o Streamlit monta
    (sem setor, como o portão da Inteligência lê o ativo americano)."""
    from core.inteligencia_ativos import relatorio_analista as ra

    try:
        return ra.texto(ra.montar_relatorio(tk, nome or None, None, mercado=mercado))
    except Exception as exc:  # noqa: BLE001 - o contexto segue com a falha nomeada
        cp._avisar("Relatório do analista indisponível para o chat", exc)
        return ra.texto_de_falha(tk, exc)


def _empresa_us(tk: str) -> tuple[Any, dict]:
    """Linha da vitrine e análise da empresa, como ``montar_empresa`` lê.

    Sem a empresa não há contexto: a falha vira mensagem da tela (503)."""
    import core.us_data as us
    from api import empresas_americanas_payload as eua
    from core.analise_empresa_eua import (
        MSG_FORA_DA_VITRINE,
        MSG_SEM_UNIVERSO,
        montar_analise,
    )
    from core.market_companies import localize_us_company_frame

    if eua._offline():
        raise TelaIndisponivel(eua.VAZIO_OFFLINE_EMPRESA)
    try:
        universo = eua._universo()
    except Exception as exc:  # noqa: BLE001
        cp._avisar("Universo americano indisponível para o chat", exc)
        raise TelaIndisponivel(eua.AVISO_FALHA_EMPRESA) from exc
    if universo.empty:
        raise TelaIndisponivel(MSG_SEM_UNIVERSO)
    match = universo[universo["symbol"] == tk]
    if match.empty:
        raise TelaIndisponivel(MSG_FORA_DA_VITRINE)
    row = localize_us_company_frame(match).iloc[0]
    try:
        analise = montar_analise(tk, row, us.company_financials(tk),
                                 us.company_market_data(tk))
    except Exception as exc:  # noqa: BLE001
        cp._avisar("Análise da empresa indisponível para o chat", exc)
        raise TelaIndisponivel(eua.AVISO_FALHA_EMPRESA) from exc
    return row, analise


def montar_chat(mercado: str, ticker: str) -> dict[str, Any]:
    """Textos do chat do ativo, se há provedor e quantas mensagens ele lembra."""
    tk = _simbolo(mercado, ticker)
    base: dict[str, Any] = {
        "titulo": fluxo.titulo(tk),
        "intro": fluxo.INTRO,
        "tem_posicoes": False,
        "disponivel": False,
        "mensagem_indisponivel": fluxo.SEM_PROVEDOR,
        "sugestoes": [],
        "placeholder": fluxo.placeholder(mercado, tk),
        "espera": fluxo.espera(tk),
        "lembradas": 0,
        "aviso_memoria": None,
    }
    if not tk:
        return base
    base["tem_posicoes"] = True
    base["sugestoes"] = list(fluxo.sugestoes(mercado))
    base["disponivel"] = cp._llm_disponivel()
    historico, _, lido = cp._historico(fluxo.chave_conversa(mercado, tk), cp._dono())
    base["lembradas"] = len(historico)
    base["aviso_memoria"] = None if lido else fluxo_carteira.MEMORIA_INDISPONIVEL
    return base


def responder(mercado: str, ticker: str, pergunta: str) -> dict[str, Any]:
    """Pergunta → resposta conferida; grava a conversa só no sucesso.

    Símbolo fora do formato ou mercado sem chat sobem como ``ValueError``
    (a rota devolve 422)."""
    tk = _simbolo(mercado, ticker)
    if not tk:
        raise ValueError("Ativo inválido para o chat.")
    uid = cp._dono()
    if not cp._llm_disponivel():
        raise TelaIndisponivel(fluxo.SEM_PROVEDOR)
    row, analise = _empresa_us(tk)
    nome = str(row.get("name", "") or "")

    def gerar(historico: list[dict[str, str]]) -> tuple[str, str | None]:
        from core.llm_context_ativo import build_us_ativo_context

        base = build_us_ativo_context(
            tk, user_question=pergunta, row=row, financials=analise["financials"],
            current_price=analise["preco_atual"],
            relatorio=_relatorio(tk, nome, mercado))
        contexto, avaliacoes = fluxo.contexto(base, mercado=mercado, tk=tk, nome=nome)
        return fluxo.responder(contexto, historico, pergunta, avaliacoes,
                               mercado=mercado, tk=tk)

    return cp.conversar(fluxo.chave_conversa(mercado, tk), uid, pergunta, gerar,
                        NAO_RESPONDEU)


def limpar(mercado: str, ticker: str) -> dict[str, Any]:
    """Apaga a conversa salva deste ativo."""
    tk = _simbolo(mercado, ticker)
    if not tk:
        raise ValueError("Ativo inválido para o chat.")
    cp.apagar(fluxo.chave_conversa(mercado, tk), cp._dono())
    return {"ok": True}
