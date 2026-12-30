"""Payload da aba 🧠 Avaliação de Portfólio da Seleção de FIIs.

Só leitura, no molde de ``api.empresas_b3_avaliacao``. A regra mora em
``core.avaliacao_portfolio_fii``: a Carteira-modelo salva em cartões e itens.
O bloco do portão da Inteligência dos Ativos sai de
``core.portao_inteligencia_texto.salvo`` e o cenário macro é o mesmo da B3.

A análise qualitativa vem de ``api.fiis_analise_llm`` e o chat da aba de
``api.chat_portfolio_fii``.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import core.avaliacao_portfolio_b3 as apb3
import core.avaliacao_portfolio_fii as apfii
import core.portao_inteligencia_texto as portao
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _com_cache
from api.investimentos_payload import _json_seguro
from core.fii_tela import fii_logo_url

_log = logging.getLogger("api")
proteger_logger(_log)

NOTA = ("A análise qualitativa por LLM e os relatórios por fundo saem do botão "
        "🚀 Executar Análise LLM, abaixo. Cada execução consulta a LLM uma vez "
        "por fundo e mais uma para o relatório consolidado.")

_TTL_S = 60.0
_cache: dict[tuple, tuple[float, Any]] = {}


def _limpar_cache_avaliacao() -> None:
    from api.empresas_americanas_criacao import _trava
    with _trava:
        _cache.clear()


def _modelo() -> dict:
    from core.fii_portfolio_model import load_active_fii_portfolio_model
    return _com_cache(_cache, ("modelo",), _TTL_S, load_active_fii_portfolio_model) or {}


def _macro_hist() -> dict:
    import core.b3_data as db
    return _com_cache(_cache, ("macro",), _TTL_S, db.load_macro_history) or {}


def _base(estado: str) -> dict[str, Any]:
    return {"titulo": apfii.TITULO, "intro": apfii.TEXTO_INTRO, "estado": estado,
            "mensagem": None, "nota": NOTA, "avisos": [], "detalhes": [],
            "carteira": None, "portao": None, "macro": None}


def _carteira(model: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    from core.inteligencia_ativos import veredito

    itens = []
    for it in apb3.itens_por_peso(model.get("items") or []):
        tk = str(it.get("ticker") or "")
        itens.append({"ticker": tk, "nome": str(it.get("nome") or ""),
                      "setor": str(it.get("tipo") or ""),
                      "segmento": str(it.get("segmento") or ""),
                      "peso": apb3.texto_peso(float(it.get("weight") or 0)),
                      "logo": fii_logo_url(tk) if tk else None})
    carteira = {"nome": apfii.nome_da_carteira(model),
                "cards": apfii.cards_carteira(model), "itens": itens}
    return carteira, portao.salvo(veredito.log_do_payload(model.get("params_json")), "fii")


def montar_avaliacao() -> dict[str, Any]:
    """A aba inteira: estado da carteira salva, cartões, itens, portão e macro."""
    try:
        model = _modelo()
    except Exception:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao carregar a Carteira-modelo de FIIs", exc_info=True)
        out = _base("falha")
        out["mensagem"] = apb3.TEXTO_FALHA_CARTEIRA
        return _json_seguro(out)
    if not model or not model.get("items"):
        out = _base("sem_carteira")
        out["mensagem"] = apfii.TEXTO_SEM_CARTEIRA
        return _json_seguro(out)
    if not apfii.integra(model):
        out = _base("defasada")
        out["mensagem"] = apfii.TEXTO_DEFASADA
        motivos = (model.get("integrity") or {}).get("reasons") or []
        out["detalhes"].extend(str(m) for m in motivos)
        return _json_seguro(out)

    out = _base("ok")
    out["carteira"], out["portao"] = _carteira(model)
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
