"""Leitura de Portfolio Fit por LLM de um ativo da carteira (etapa 4g6).

É o botão "Gerar leitura de Portfolio Fit" de
``views/inteligencia_ativos_fit.render``: a mesma análise da carteira, o
mesmo ``leitura_llm.gerar`` com a referência do modelo e o confronto do
ativo, e os cartões em dados por ``core.inteligencia_ativos_detalhe
.leitura_fit``.

Diferenças em relação ao Streamlit, de propósito:

- a web não grava a foto da leitura no histórico da Inteligência
  (``tela_painel.registrar_leitura_llm``): a rota só lê e chama a LLM;
- a API não registra lacuna: as lacunas que a LLM declarou voltam no
  cartão, para a tela mostrar;
- uma leitura por vez no servidor (a LLM é paga), e só do contexto que a
  tela mostrou (``versao``): se ele mudou, a rota pede para recarregar.

O erro da LLM sai só com a classe: o texto do provedor pode trazer
credencial.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import core.inteligencia_ativos_detalhe as detalhe
from api.comum import TelaIndisponivel, proteger_logger
from api.investimentos_payload import _carteira, _json_seguro
from core.estrategia import portao
from core.inteligencia_ativos import leitura_llm
from core.inteligencia_ativos import portfolio_fit as pf

_log = logging.getLogger("api")
proteger_logger(_log)

OCUPADA = ("A leitura de Portfolio Fit já está rodando. Espere ela terminar "
           "para pedir de novo.")
PORTAO_FECHADO = ("A Inteligência dos Ativos depende da estratégia "
                  "configurada. Configure-a antes de pedir a leitura.")
ATIVO_FORA = "Este ativo não está na análise da carteira."
SEM_CONTEXTO = ("A leitura por LLM precisa do contexto do investidor, que não "
                "está disponível agora.")
FALHA_ANALISE = ("Não foi possível analisar a carteira agora. Tente de novo "
                 "em instantes.")
CONTEXTO_MUDOU = ("O contexto do ativo mudou desde que a tela foi carregada. "
                  "Recarregue a análise para pedir a leitura do que está na "
                  "tela.")

_rodando = threading.Lock()


def _analise_do_ativo(ticker: str) -> tuple[Any, Any, dict]:
    """(análise do ativo, contexto do investidor, referência para a LLM),
    pela mesma análise da carteira que a página mostra."""
    from api import inteligencia_payload as ip

    liberacao = portao.verificar()
    if not liberacao.disponivel:
        raise TelaIndisponivel(PORTAO_FECHADO)
    carteira = _carteira()
    try:
        resultado = ip._analisar(liberacao, carteira)
    except Exception as exc:  # noqa: BLE001 - vira mensagem, não 500
        _log.warning("Análise da carteira falhou (%s)", type(exc).__name__)
        raise TelaIndisponivel(FALHA_ANALISE) from None
    if not resultado.get("analysis_available"):
        raise TelaIndisponivel(FALHA_ANALISE)
    ctx = resultado.get("contexto")
    if ctx is None:
        raise TelaIndisponivel(SEM_CONTEXTO)
    alvo = ticker.strip().upper()
    for a in resultado.get("analises") or []:
        if str(a.ativo.ticker or "").strip().upper() == alvo:
            ref = detalhe.referencia_fit(
                ip._referencia(carteira), ip._confronto(resultado, carteira),
                a.ativo.ticker)
            return a, ctx, ref
    raise TelaIndisponivel(ATIVO_FORA)


def _gerar(analise, ctx, ref: dict) -> pf.Leitura:
    from core.llm_b3 import pedido_interativo

    with pedido_interativo():
        return leitura_llm.gerar(analise, ctx, referencia_modelo=ref)


def ler(ticker: str, versao: str) -> dict:
    """A leitura de Portfolio Fit por LLM do ativo, em cartões. Recusa
    (``TelaIndisponivel``) quando outra está rodando, sem provedor, sem
    estratégia, sem o ativo ou quando o contexto mudou."""
    from api.chat_payload import _llm_disponivel

    if not _rodando.acquire(blocking=False):
        raise TelaIndisponivel(OCUPADA)
    try:
        analise, ctx, ref = _analise_do_ativo(ticker)
        if detalhe.versao_fit(analise, ctx, ref) != versao:
            raise TelaIndisponivel(CONTEXTO_MUDOU)
        if not _llm_disponivel():
            raise TelaIndisponivel(detalhe.INDISPONIVEL_FIT_IA)
        try:
            leitura = _gerar(analise, ctx, ref)
        except Exception as exc:  # noqa: BLE001 - vira leitura rejeitada
            _log.warning("Leitura de Portfolio Fit falhou (%s)",
                         type(exc).__name__)
            leitura = pf.falha(f"A leitura falhou ({type(exc).__name__}).")
        return _json_seguro(detalhe.leitura_fit(leitura, ctx))
    finally:
        _rodando.release()
