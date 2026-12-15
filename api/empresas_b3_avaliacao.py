"""Payload da aba 🧠 Avaliação de Portfólio de Empresas B3 (etapa 6d1).

Só leitura. A regra mora em ``core.avaliacao_portfolio_b3``, a mesma que o
``views.analise_portfolio_b3`` do Streamlit chama: a carteira salva em
cartões e itens, a cobertura de documentos CVM e o cenário macro. O bloco do
portão da Inteligência dos Ativos na criação sai de
``core.portao_inteligencia_texto.salvo``.

A análise qualitativa por LLM e o relatório por empresa vêm de
``api.empresas_b3_analise_llm``, pelo botão 🚀 Executar Análise LLM. O chat da
aba é ``api.chat_portfolio_b3``. A API não registra lacuna: o que o Streamlit manda para a aba Restrições
vai aqui em ``avisos`` e ``detalhes``.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import core.avaliacao_portfolio_b3 as apb3
import core.portao_inteligencia_texto as portao
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _com_cache
from api.investimentos_payload import _json_seguro
from core.empresas_b3_setores import logo_url
from core.portfolio_staleness import texto_defasagem

_log = logging.getLogger("api")
proteger_logger(_log)

NOTA_STREAMLIT = ("A análise qualitativa por LLM e os relatórios por empresa saem do "
                  "botão 🚀 Executar Análise LLM, abaixo. Cada execução consulta a LLM "
                  "uma vez por empresa e mais uma para o relatório consolidado.")

_TTL_S = 60.0
_cache: dict[tuple, tuple[float, Any]] = {}


def _limpar_cache_avaliacao() -> None:
    from api.empresas_americanas_criacao import _trava
    with _trava:
        _cache.clear()


def _modelo() -> dict:
    from core.b3_portfolio_model import load_active_b3_portfolio_model
    return _com_cache(_cache, ("modelo",), _TTL_S, load_active_b3_portfolio_model) or {}


def _macro_hist() -> dict:
    import core.b3_data as db
    return _com_cache(_cache, ("macro",), _TTL_S, db.load_macro_history) or {}


def _cobertura(tickers: tuple[str, ...]) -> dict[str, int]:
    from core.rag_b3 import get_cobertura_docs
    return _com_cache(_cache, ("cobertura", tickers), _TTL_S,
                      lambda: get_cobertura_docs(tickers)) or {}


def _base(estado: str) -> dict[str, Any]:
    return {"titulo": apb3.TITULO, "intro": apb3.TEXTO_INTRO, "estado": estado,
            "mensagem": None, "nota": NOTA_STREAMLIT, "avisos": [], "detalhes": [],
            "carteira": None, "portao": None, "macro": None}


def _carteira(model: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    from core.inteligencia_ativos import veredito

    itens = []
    for it in apb3.itens_por_peso(model.get("items") or []):
        tk = str(it.get("ticker") or "")
        itens.append({"ticker": tk, "nome": str(it.get("nome") or ""),
                      "setor": str(it.get("setor") or ""),
                      "segmento": str(it.get("segmento") or ""),
                      "peso": apb3.texto_peso(float(it.get("weight") or 0)),
                      "logo": logo_url(tk) if tk else None})
    carteira = {"nome": apb3.nome_da_carteira(model),
                "cards": apb3.cards_carteira(model), "itens": itens}
    return carteira, portao.salvo(veredito.log_do_payload(model.get("params_json")), "b3")


def montar_avaliacao() -> dict[str, Any]:
    """A aba inteira: estado da carteira salva, cartões, itens, portão e macro."""
    try:
        model = _modelo()
    except Exception:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao carregar a carteira B3 salva", exc_info=True)
        out = _base("falha")
        out["mensagem"] = apb3.TEXTO_FALHA_CARTEIRA
        return _json_seguro(out)
    if not model or not model.get("items"):
        out = _base("sem_carteira")
        out["mensagem"] = apb3.TEXTO_SEM_CARTEIRA
        return _json_seguro(out)
    if model.get("is_stale"):
        out = _base("defasada")
        out["mensagem"] = texto_defasagem(model)
        return _json_seguro(out)

    out = _base("ok")
    items = list(model.get("items") or [])
    out["carteira"], out["portao"] = _carteira(model)

    tickers = tuple(sorted(str(it.get("ticker") or "") for it in items))
    try:
        cobertura = _cobertura(tickers)
    except Exception:  # noqa: BLE001
        _log.warning("Falha ao ler a cobertura de documentos CVM", exc_info=True)
        cobertura = {}
    out["detalhes"].append(apb3.texto_cobertura_rag(cobertura, len(items)))

    try:
        hist = _macro_hist()
    except Exception:  # noqa: BLE001
        _log.warning("Falha ao ler o histórico macro", exc_info=True)
        hist = {}
    cenario = apb3.cenario_macro(hist)
    if cenario is None:
        out["avisos"].append(apb3.TEXTO_MACRO_INDISPONIVEL)
    out["macro"] = cenario
    return _json_seguro(out)
