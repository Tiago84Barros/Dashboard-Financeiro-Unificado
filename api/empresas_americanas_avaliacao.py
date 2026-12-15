"""Payload da aba 🧠 Avaliação de Portfólio de Empresas Americanas (etapa 5d).

Só leitura. A regra mora em ``core.avaliacao_portfolio_eua``, a mesma que o
``views.analise_portfolio_us`` do Streamlit chama: a carteira salva em
cartões e itens, a procedência da base, o câmbio, o cenário macro (observado
ou ajustado nos controles) e a avaliação quantitativa determinística. O bloco
do portão da Inteligência dos Ativos na criação sai de
``core.portao_inteligencia_texto.salvo``.

A análise qualitativa por LLM e o relatório por empresa vêm de
``api.empresas_americanas_analise_llm``, pelo botão 🚀 Executar Análise LLM. O
chat mora em ``api.chat_portfolio_eua``. A API não registra lacuna: o que o Streamlit manda para a aba Restrições
vai aqui em ``avisos`` e ``detalhes``.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import pandas as pd

import core.avaliacao_portfolio_eua as apf
import core.portao_inteligencia_texto as portao
import core.us_data as us
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _com_cache, _universo
from api.investimentos_payload import _json_seguro
from core.market_companies import us_logo_url
from core.portfolio_staleness import texto_defasagem

_log = logging.getLogger("api")
proteger_logger(_log)

TITULO = "🧠 Avaliação de Portfólio — Estados Unidos"
NOTA_STREAMLIT = ("A análise qualitativa por LLM e os relatórios por empresa saem do "
                  "botão 🚀 Executar Análise LLM, abaixo. Cada execução consulta a LLM "
                  "uma vez por empresa e mais uma para o relatório consolidado.")

_TTL_S = 60.0
_CAMBIO_TTL_S = 1800.0
_cache: dict[tuple, tuple[float, Any]] = {}


def _limpar_cache_avaliacao() -> None:
    from api.empresas_americanas_criacao import _trava
    with _trava:
        _cache.clear()


def _modelo() -> dict:
    from core.us_portfolio_model import load_active_us_portfolio_model
    return _com_cache(_cache, ("modelo",), _TTL_S, load_active_us_portfolio_model) or {}


def _cambio() -> tuple[float | None, Any]:
    return _com_cache(_cache, ("cambio",), _CAMBIO_TTL_S, apf.usd_brl_da_base) or (None, None)


def _macro_observado() -> dict:
    return _com_cache(_cache, ("macro",), _TTL_S, us.macro_observado) or {}


def _base(estado: str) -> dict[str, Any]:
    return {"titulo": TITULO, "intro": apf.TEXTO_INTRO, "estado": estado,
            "mensagem": None, "nota": NOTA_STREAMLIT, "avisos": [], "detalhes": [],
            "carteira": None, "portao": None, "cambio": None, "macro": None,
            "quantitativa": None}


def _carteira(model: Mapping[str, Any]) -> dict[str, Any]:
    from core.inteligencia_ativos import veredito

    itens = []
    for it in apf.itens_por_peso(model.get("items") or []):
        tk = apf.ticker_do_item(it)
        itens.append({"ticker": tk, "nome": str(it.get("nome") or ""),
                      "setor": str(it.get("setor") or ""),
                      "industria": str(it.get("industria") or ""),
                      "peso": apf.texto_peso(float(it.get("weight") or 0)),
                      "logo": us_logo_url(tk)})
    return {"nome": apf.nome_da_carteira(model), "cards": apf.cards_carteira(model),
            "itens": itens}, portao.salvo(veredito.log_do_payload(model.get("params_json")),
                                          "us")


def _macro(observado: Mapping[str, Any], escolhido: Mapping[str, float] | None,
           out: dict[str, Any]) -> dict[str, Any]:
    if observado:
        out["detalhes"].append(apf.texto_macro_observado(observado.get("as_of")))
    else:
        out["avisos"].append(apf.TEXTO_MACRO_PREMISSA)
    macro = apf.avaliar_macro(observado, escolhido)
    controles = apf.controles_macro(observado)
    valores = macro.get("inputs") or {}
    out["macro"] = {
        "titulo": apf.TITULO_MACRO, "selo": apf.selo_macro(macro),
        "cards": apf.cards_macro(macro),
        "legenda_setores": apf.LEGENDA_SETORES,
        "impulsos": apf.impulsos_por_setor(macro),
        "controles": {"titulo": apf.TITULO_CONTROLES,
                      "texto": apf.TEXTO_CENARIO_HIPOTETICO,
                      "campos": [{**c, "atual": float(valores.get(c["chave"], c["valor"]))}
                                 for c in controles]},
        "ajustado": bool(escolhido),
    }
    return macro


def montar_avaliacao(brutos: Mapping[str, object] | None = None) -> dict[str, Any]:
    """A aba inteira para o cenário macro da query (vazio = cenário observado).

    ``ValueError`` de controle fora da faixa sobe para a rota (422)."""
    escolhido = apf.validar_escolha(brutos or {})
    try:
        model = _modelo()
    except Exception:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao carregar a carteira EUA salva", exc_info=True)
        out = _base("falha")
        out["mensagem"] = apf.TEXTO_FALHA_CARTEIRA
        return _json_seguro(out)
    if not model or not model.get("items"):
        out = _base("sem_carteira")
        out["mensagem"] = apf.TEXTO_SEM_CARTEIRA
        return _json_seguro(out)
    if model.get("is_stale"):
        out = _base("defasada")
        out["mensagem"] = texto_defasagem(model)
        return _json_seguro(out)

    out = _base("ok")
    items = [dict(it) for it in model.get("items") or []]
    apf.traduzir_itens(items)
    model = {**model, "items": items}
    out["carteira"], out["portao"] = _carteira(model)

    try:
        status = us.data_status() or {}
    except Exception:  # noqa: BLE001
        _log.warning("Falha ao ler o estado do armazém americano", exc_info=True)
        status = {}
    out["detalhes"] += [apf.texto_base(status), apf.TEXTO_SEM_BASE_DOCUMENTAL]

    try:
        taxa, data = _cambio()
    except Exception:  # noqa: BLE001
        _log.warning("Falha ao ler o USD/BRL da base", exc_info=True)
        taxa, data = None, None
    if not taxa:
        out["avisos"].append(apf.TEXTO_SEM_CAMBIO)
    out["cambio"] = {"titulo": apf.CAMBIO_TITULO, "texto": apf.CAMBIO_TEXTO,
                     "referencia": apf.referencia_cambio(taxa, data)}

    try:
        observado = _macro_observado()
    except Exception:  # noqa: BLE001
        _log.warning("Falha ao ler o macro americano observado", exc_info=True)
        observado = {}
    macro = _macro(observado, escolhido, out)

    try:
        scored = _universo()
    except Exception:  # noqa: BLE001
        _log.warning("Falha ao ler o universo americano pontuado", exc_info=True)
        scored = pd.DataFrame()
    avaliacao = apf.avaliacao_quantitativa(items, scored, macro)
    sem = apf.texto_sem_pontuacao(avaliacao)
    out["quantitativa"] = {"titulo": apf.TITULO_QUANTITATIVA,
                           "cards": apf.cards_avaliacao(avaliacao),
                           "sem_pontuacao": sem}
    out["detalhes"] += [str(a) for a in apf.alertas_avaliacao(avaliacao)]
    if sem:
        out["avisos"].append(sem)
    return _json_seguro(out)
