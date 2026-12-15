"""Seção 🏆 Score e critérios de avaliação da aba 🔍 Análise de Empresa da B3.

A conta é a de ``core.b3_score_empresa.bloco_score_b3``, a mesma que a tela do
Streamlit (``views/empresas_b3.py::_render_b3_score_dashboard``) desenha. A
seção tem rota própria porque a pontuação contra os pares e o dossiê pesam: a
análise da empresa abre sem esperar por eles.

A API não grava nada: o que o Streamlit registra como lacuna (``aviso_lacuna``)
vai em ``avisos``; o que ele guarda em ``detalhe_tecnico``, em ``detalhes``.
"""
from __future__ import annotations

import logging
from typing import Any

import core.b3_data as _db
from api.empresas_americanas_criacao import _com_cache
from api.empresas_americanas_payload import _TOM_DO_SELO
from api.empresas_b3_payload import (
    TICKER_VALIDO,
    _reserva,
    _setores,
    conferir_volta_do_armazem,
)
from api.investimentos_payload import _json_seguro
from core.b3_score_empresa import bloco_score_b3
from core.busca_empresa import normalizar_ticker
from core.fonte_b3 import geracao
from design.componentes import AVISO_ESCALA_NAO_COMPARAVEL

_log = logging.getLogger("api")

AVISO_FALHA_SCORE = "A pontuação desta empresa não pôde ser calculada agora."
MSG_TICKER_INVALIDO = "Ticker inválido."

# Dez minutos, como a análise da empresa: a pontuação lê o mesmo banco. A
# geração de ``core.fonte_b3`` entra na chave para a volta do armazém valer.
_SCORE_TTL_S = 600.0
_score_cache: dict[tuple, tuple[float, Any]] = {}
# Quinze minutos para o contexto do motor, como ``api.fiis_payload``.
_CONTEXTO_TTL_S = 900.0
_contexto_cache: dict[tuple, tuple[float, Any]] = {}


def _base(ticker: str) -> dict[str, Any]:
    return {"ticker": ticker, "vazio": None, "avisos": [], "detalhes": [],
            "aviso_escala": AVISO_ESCALA_NAO_COMPARAVEL}


def _validacao() -> str | None:
    """``validacao_b3().texto`` (A-152); falha vira detalhe, nunca derruba a seção."""
    def ler() -> str | None:
        from core.validacao_motor import validacao_b3
        return validacao_b3().texto

    return _com_cache(_contexto_cache, ("validacao", geracao()), _CONTEXTO_TTL_S, ler)


def _cobertura_universo() -> str | None:
    """Por quantos ativos a nota fala (A-154), como ``aviso_cobertura_do_universo("b3")``."""
    def ler() -> str | None:
        import core.universo_decisao as ud
        return ud.universo_b3().texto_cobertura()

    return _com_cache(_contexto_cache, ("cobertura", geracao()), _CONTEXTO_TTL_S, ler)


def _contexto(out: dict[str, Any]) -> None:
    for nome, ler in (("Validação do motor", _validacao),
                      ("Cobertura do universo", _cobertura_universo)):
        try:
            texto = ler()
        except Exception as exc:  # noqa: BLE001 - contexto não derruba a seção
            _log.warning("Falha ao ler %s da B3", nome, exc_info=True)
            out["detalhes"].append(f"{nome}: {type(exc).__name__}.")
            continue
        if texto:
            out["detalhes"].append(texto)


def _montar(tk: str) -> dict[str, Any]:
    bloco = bloco_score_b3(tk, _db.load_multiplos(tk), _setores())
    selo = dict(bloco["selo"])
    selo["tom"] = _TOM_DO_SELO.get(selo["tipo"], "neutro")
    out = _base(tk)
    out["avisos"].extend(d for d in bloco["degradacoes"] if d)
    if bloco["atualidade"]:
        out["avisos"].append(bloco["atualidade"])
    out["detalhes"].extend([bloco["metodologia"], bloco["cobertura_da_nota"]])
    out.update({
        "selo": selo,
        "cards": bloco["cards"],
        "radar": bloco["radar"],
        "referencia": bloco["referencia"],
        "dossie": {
            "classificacao": f"Classificação quantitativa relativa a {bloco['referencia']}.",
            "erro": bloco["dossie_erro"],
            "flags": bloco["flags"],
            "pontos_fortes": bloco["pontos_fortes"],
            "invalidacao": bloco["invalidacao"],
            "criterios": bloco["criterios"],
            "juros": bloco["juros"],
            "eventos": bloco["eventos"],
        },
    })
    return _json_seguro(out)


def montar_score(ticker: str) -> dict[str, Any]:
    """Pontuação, selo, radar e dossiê de ``ticker``, os da tela do Streamlit."""
    tk = normalizar_ticker(ticker or "")
    out = _base(tk)
    if not tk or not TICKER_VALIDO.fullmatch(tk):
        out["vazio"] = MSG_TICKER_INVALIDO
        return out
    conferir_volta_do_armazem()
    try:
        res = _com_cache(_score_cache, (tk, geracao()), _SCORE_TTL_S, lambda: _montar(tk))
    except Exception as exc:  # noqa: BLE001 - fonte nomeada, nunca some
        _log.warning("Falha ao pontuar %s", tk, exc_info=True)
        out["vazio"] = AVISO_FALHA_SCORE
        out["detalhes"].append(f"Score da empresa: {type(exc).__name__}.")
        _reserva(out)
        return out
    res = dict(res)
    res["avisos"] = list(res["avisos"])
    res["detalhes"] = list(res["detalhes"])
    _contexto(res)
    _reserva(res)
    return res
