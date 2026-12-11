"""Payload da aba Inteligência dos Ativos (etapa 4g1), só leitura.

Portão fechado: o cartão do onboarding. Portão aberto: a página resumida
(cenário, reserva, renda fixa e uma caixa por ativo), montada pelo mesmo
núcleo do Streamlit (``core.inteligencia_ativos_tela``).

Fica no Streamlit, e a nota da tela diz isso: configurar ou alterar a
estratégia, o confronto com o modelo, a visão geral, a análise detalhada e
o Portfolio Fit (LLM). A API não grava nada: nem lacuna, nem histórico do
painel, nem leitura de LLM. Avisos e detalhes técnicos vão nas listas do
payload.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

import core.inteligencia_ativos_tela as web
from api.comum import TelaIndisponivel
from api.investimentos_payload import _carteira, _guardar_no_cache, _json_seguro
from core import inteligencia_ativos as servico
from core.estrategia import portao
from core.inteligencia_ativos import destaques_relatorios as dr
from core.investimentos_painel import ROTULO_INTELIGENCIA

_log = logging.getLogger("api")

TITULO = f"🧠 {ROTULO_INTELIGENCIA}"
NOTA = ("Na web, esta aba só lê. Configurar ou alterar a estratégia, o "
        "confronto com o modelo, a visão geral, a análise detalhada e o "
        "Portfolio Fit continuam no Streamlit por enquanto.")
FALHA_ANALISE = "Não foi possível analisar a carteira agora. Tente de novo em instantes."

# Mesmos prazos do Streamlit: a análise e o noticiário geral em 900 s
# (``_ANALISE_MEMO_TTL`` e ``st.cache_data(ttl=900)``), os destaques dos
# relatórios em 3600 s (``_destaques_crus``).
_ANALISE_TTL_S = 900.0
_GERAIS_TTL_S = 900.0
_DESTAQUES_TTL_S = 3600.0
_trava = threading.Lock()
_analise_cache: dict[tuple, tuple[float, dict]] = {}
_gerais_cache: dict[tuple, tuple[float, tuple[list[dict], str]]] = {}
_destaques_cache: dict[tuple, tuple[float, tuple]] = {}


def _limpar_cache_inteligencia() -> None:
    with _trava:
        _analise_cache.clear()
        _gerais_cache.clear()
        _destaques_cache.clear()


def _do_cache(cache: dict, chave: tuple, ttl: float) -> Any:
    with _trava:
        achado = cache.get(chave)
        if achado is not None and time.monotonic() - achado[0] < ttl:
            return achado[1]
    return None


def _guardar(cache: dict, chave: tuple, ttl: float, valor: Any) -> None:
    with _trava:
        _guardar_no_cache(cache, chave, time.monotonic(), ttl, valor)


def chave_analise(liberacao: portao.Liberacao, carteira: dict) -> tuple:
    """A chave do ``_chave_analise`` do Streamlit: política e carteira inteira."""
    reg = liberacao.politica
    assinatura = hashlib.sha1(json.dumps(
        carteira, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    return (getattr(reg, "id", None), getattr(reg, "version", None),
            str(getattr(reg, "updated_at", None)), liberacao.status,
            assinatura)


def _analisar(liberacao: portao.Liberacao, carteira: dict) -> dict:
    """``servico.analisar_carteira`` lembrado até a política ou a carteira mudar."""
    chave = chave_analise(liberacao, carteira)
    achado = _do_cache(_analise_cache, chave, _ANALISE_TTL_S)
    if achado is not None:
        return achado
    resultado = servico.analisar_carteira(carteira=carteira, liberacao=liberacao)
    if resultado.get("analysis_available"):
        _guardar(_analise_cache, chave, _ANALISE_TTL_S, resultado)
    return resultado


def _gerais() -> tuple[list[dict], str]:
    """Noticiário geral cru; falha vira lista vazia com a fonte nomeada (sem cache)."""
    achado = _do_cache(_gerais_cache, ("gerais",), _GERAIS_TTL_S)
    if achado is not None:
        return achado
    try:
        from core.contexto_mercado import itens_gerais
        lido = itens_gerais()
    except Exception as exc:  # noqa: BLE001 - fonte fora do ar não derruba a página
        _log.warning("Noticiário geral indisponível", exc_info=True)
        return [], f"leitura falhou ({type(exc).__name__})"
    _guardar(_gerais_cache, ("gerais",), _GERAIS_TTL_S, lido)
    return lido


def _destaques(ticker: str) -> tuple[dr.Destaque, ...]:
    """Frases de fato dos documentos do ativo; falha vira vazio (sem cache)."""
    achado = _do_cache(_destaques_cache, (ticker,), _DESTAQUES_TTL_S)
    if achado is not None:
        return achado
    try:
        lido = tuple(dr.ler(ticker))
    except Exception:  # noqa: BLE001 - corpus ilegível não derruba a página
        _log.warning("Destaques de %s indisponíveis", ticker, exc_info=True)
        return ()
    _guardar(_destaques_cache, (ticker,), _DESTAQUES_TTL_S, lido)
    return lido


def _base() -> dict[str, Any]:
    return {"titulo": TITULO, "nota": NOTA, "liberada": False, "info": None,
            "onboarding": None, "resumida": None, "avisos": [], "detalhes": []}


def montar_inteligencia() -> dict[str, Any]:
    out = _base()
    col = web.Coletor()
    liberacao = portao.verificar()  # falha fecha: vira ESTRATEGIA_INDISPONIVEL
    if not liberacao.disponivel:
        ob = web.onboarding(liberacao, col)
        out["info"], out["onboarding"] = ob["info"], ob["cartao"]
    else:
        out["liberada"] = True
        carteira = _carteira()
        col.detalhe(f"Premissa: estratégia versão {liberacao.politica.version}")
        if not carteira.get("posicoes"):
            out["info"] = web.SEM_ATIVOS
        else:
            try:
                resultado = _analisar(liberacao, carteira)
            except Exception as exc:  # noqa: BLE001
                _log.warning("Análise da carteira falhou", exc_info=True)
                raise TelaIndisponivel(FALHA_ANALISE) from exc
            if not resultado.get("analysis_available"):
                out["info"] = web.ESTRATEGIA_MUDOU
            else:
                reg = liberacao.politica
                politica = reg.politica if reg else None
                out["resumida"] = web.resumida(
                    resultado["analises"], resultado["contexto"], politica, col,
                    gerais=_gerais, destaques=_destaques)
    out["avisos"] = list(col.avisos)
    out["detalhes"] = list(col.detalhes)
    return _json_seguro(out)
