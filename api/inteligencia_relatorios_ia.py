"""Resumo dos relatórios por IA de um ativo da Inteligência dos Ativos (etapa 4g5).

O botão "Resumir os relatórios com IA" do Streamlit
(``views/inteligencia_ativos_relatorios.render``) chega à web: a regra é a
mesma ``leitura_relatorios.gerar`` (prompt, bloco de mercado, validação dos
números) e os textos do cartão saem de
``core.inteligencia_ativos_detalhe.resumo_relatorios``, os mesmos do
``cartao`` do Streamlit.

Cada pedido chama a LLM paga uma vez: a rota exige o token de escrita e só
aceita um resumo por vez. O resumo não é guardado no servidor; a tela guarda
a cópia do navegador, como o ``st.session_state`` guardava.

A API não registra lacuna. O que o Streamlit manda para ``detalhe_tecnico``
vai em ``detalhes``; erro da LLM sai só com a classe, nunca com o texto,
nem na resposta nem no log.
"""
from __future__ import annotations

import logging
import threading
from typing import Any

import core.inteligencia_ativos_detalhe as detalhe
from api.comum import TelaIndisponivel, proteger_logger
from api.investimentos_payload import _carteira, _json_seguro
from core.estrategia import portao
from core.inteligencia_ativos import leitura_relatorios as lr

_log = logging.getLogger("api")
proteger_logger(_log)

OCUPADA = ("O resumo dos relatórios já está rodando. Espere ele terminar "
           "para pedir de novo.")
PORTAO_FECHADO = ("A Inteligência dos Ativos depende da estratégia "
                  "configurada. Configure-a antes de pedir o resumo.")
ATIVO_FORA = "Este ativo não está na análise da carteira."
SEM_TRECHOS = "Este ativo não tem trechos de relatório para resumir."
FALHA_ANALISE = ("Não foi possível analisar a carteira agora. Tente de novo "
                 "em instantes.")
TRECHOS_MUDARAM = ("Os trechos dos relatórios deste ativo mudaram desde que a "
                   "página abriu. Recarregue a análise para resumir o que "
                   "está na tela.")

_rodando = threading.Lock()


class FalhaDoProvedor(RuntimeError):
    """O erro da LLM só com a classe: o texto do provedor pode trazer
    credencial, e ``lr.gerar`` registra a exceção que recebe no log."""


def _analise_do_ativo(ticker: str):
    """A análise já calculada do ativo, pelo mesmo cache da página."""
    from api import inteligencia_payload as ip

    liberacao = portao.verificar()
    if not liberacao.disponivel:
        raise TelaIndisponivel(PORTAO_FECHADO)
    carteira = _carteira()
    try:
        resultado = ip._analisar(liberacao, carteira)
    except Exception as exc:  # noqa: BLE001
        _log.warning("Análise da carteira falhou (%s)", type(exc).__name__)
        raise TelaIndisponivel(FALHA_ANALISE) from None
    if not resultado.get("analysis_available"):
        raise TelaIndisponivel(FALHA_ANALISE)
    alvo = ticker.strip().upper()
    for a in resultado.get("analises") or []:
        if str(a.ativo.ticker or "").strip().upper() == alvo:
            return a
    raise TelaIndisponivel(ATIVO_FORA)


def _gerar(analise, rel) -> lr.Resumo:
    """``lr.gerar`` com o provedor padrão, sem o texto do erro da LLM."""
    from core.llm_b3 import pedido_interativo, ultimo_modelo

    erro: dict[str, str] = {}

    def chamar(msgs: list[dict]) -> str:
        try:
            bruto = lr._chamar_padrao(msgs)
        except Exception as exc:
            erro["tipo"] = type(exc).__name__
            raise FalhaDoProvedor(erro["tipo"]) from None
        chamar.modelo = ultimo_modelo()  # type: ignore[attr-defined]
        return bruto

    with pedido_interativo():
        resumo = lr.gerar(analise, rel, chamar=chamar)
    if erro:
        return lr.falha(f"A LLM não respondeu ({erro['tipo']}).")
    return resumo


def resumir(ticker: str, versao: str) -> dict[str, Any]:
    """Pede o resumo de um ativo da carteira e devolve o cartão da tela.
    ``versao`` é a de ``lr.versao`` que a tela recebeu: se os trechos
    mudaram depois disso, a rota recusa em vez de resumir outros textos."""
    from api.chat_payload import _llm_disponivel

    if not _rodando.acquire(blocking=False):
        raise TelaIndisponivel(OCUPADA)
    try:
        analise = _analise_do_ativo(ticker)
        rel = lr.relatorios_da_analise(analise)
        if rel is None or not rel.trechos:
            raise TelaIndisponivel(SEM_TRECHOS)
        if lr.versao(rel) != versao:
            raise TelaIndisponivel(TRECHOS_MUDARAM)
        if not _llm_disponivel():
            raise TelaIndisponivel(detalhe.INDISPONIVEL_RELATORIOS_IA)
        try:
            resumo = _gerar(analise, rel)
        except Exception as exc:  # noqa: BLE001 - o bloco de mercado não derruba a rota
            _log.warning("Resumo dos relatórios falhou (%s)", type(exc).__name__)
            resumo = lr.falha(f"O resumo falhou ({type(exc).__name__}).")
        return _json_seguro(detalhe.resumo_relatorios(resumo))
    finally:
        _rodando.release()
