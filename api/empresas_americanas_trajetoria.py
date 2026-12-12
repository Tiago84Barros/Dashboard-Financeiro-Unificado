"""Sensibilidade dos pesos ao histórico macro (Criação de Portfólio dos EUA).

É o expander "🕰️ Sensibilidade dos pesos ao histórico macro" que o Streamlit
desenha abaixo do contexto macro da criação (``views.empresas_americanas`` →
``design.macro_portfolio.render_historical_macro_path``). Textos, datas de corte
e tabela por ano saem do mesmo núcleo (``core.trajetoria_macro``); a carteira
de partida é a do botão Rodar, com os mesmos controles.

Só leitura: o banco macro é o Docker local e nada é gravado. Nenhum registro
de lacuna é feito: o que o Streamlit manda para ``aviso_lacuna`` e
``detalhe_tecnico`` vai aqui em ``avisos`` e ``detalhes``.
"""
from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime, timezone
from functools import partial
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

import core.criacao_portfolio_eua as cr
import core.trajetoria_macro as tm
from api.empresas_americanas_criacao import (
    _do_cache,
    _guardar,
    _offline,
    _trava,
    chave_resultado,
    resultado,
)
from api.investimentos_payload import _json_seguro

_log = logging.getLogger("api")

_TTL_S = 3600.0
_TETO = 8
_cache: dict[tuple, tuple[float, Any]] = {}


def _limpar_cache_trajetoria() -> None:
    with _trava:
        _cache.clear()


def _base() -> dict[str, Any]:
    return {
        "titulo": tm.TITULO, "legenda": tm.LEGENDA,
        "detalhes": [tm.DETALHE_VIES, tm.DETALHE_CALIBRACAO],
        "botao": tm.BOTAO, "rotulo_ano": tm.ROTULO_ANO,
        "colunas": [{"chave": c, "rotulo": r} for c, r in tm.COLUNAS],
        "anos": [], "por_ano": {}, "avisos": [], "erro": None,
    }


def _indisponivel(out: dict[str, Any], detalhe: str) -> dict[str, Any]:
    out["erro"] = tm.INDISPONIVEL
    out["detalhes"].append(detalhe)
    return _json_seguro(out)


def montar_trajetoria(brutos: Mapping[str, object], *,
                      agora: datetime | None = None) -> dict[str, Any]:
    """Botão **Calcular trajetória desde 2010** para os controles da query.

    ``ValueError`` de controle fora da especificação sobe para a rota (422)."""
    valores = cr.normalizar_valores(brutos)
    params = cr.params_de_valores(valores)
    macro_mode = valores["us_create_macro_mode"]
    out = _base()
    if _offline():
        return _indisponivel(out, cr.SEM_DADOS)
    try:
        calculado = resultado(params, macro_mode)
    except Exception as exc:  # noqa: BLE001 - falha nomeada, nunca some
        _log.warning("Falha ao montar a carteira da trajetória macro", exc_info=True)
        return _indisponivel(out, f"Criação de portfólio: {type(exc).__name__}.")
    if calculado is None:
        return _indisponivel(out, cr.SEM_SCORE)
    result, _painel = calculado
    snapshot = result.get("macro_snapshot")
    if (snapshot is None or result.get("review_portfolio") is not None
            or result.get("blocking_error") or result.get("history_required_unavailable")):
        # O Streamlit só abre a seção quando a carteira saiu com contexto macro.
        return _indisponivel(out, cr.MACRO_INDISPONIVEL)

    agora = agora or datetime.now(timezone.utc)
    mode = str((result.get("macro") or {}).get("mode"))
    # A assinatura do Streamlit: controles, modo, carteira, snapshot e o dia (UTC).
    chave = (*chave_resultado(params, macro_mode), mode,
             tm.impressao_carteira(result.get("holdings")), snapshot.snapshot_id,
             agora.date().isoformat())
    path = _do_cache(_cache, chave, _TTL_S)
    if path is None:
        from core.macro_data.database import get_local_macro_engine
        from core.us_portfolio_creation import apply_us_macro

        engine = get_local_macro_engine()
        if engine is None:
            return _indisponivel(out, tm.LACUNA_SEM_BANCO)
        try:
            path = tm.calcular(
                engine, asset_class="us", holdings=result.get("holdings"),
                symbol_column="symbol", sector_column="sector_group",
                score_column="entry_score", mode=mode,
                rebuild=partial(apply_us_macro, params=params), agora=agora)
        except (SQLAlchemyError, ValueError):
            _log.warning("Trajetória macro indisponível", exc_info=True)
            return _indisponivel(out, tm.LACUNA_INDISPONIVEL)
        except Exception as exc:  # noqa: BLE001 - falha nomeada, nunca some
            _log.warning("Falha na trajetória macro", exc_info=True)
            return _indisponivel(out, f"Trajetória macro: {type(exc).__name__}.")
        finally:
            descartar = getattr(engine, "dispose", None)
            if callable(descartar):
                descartar()
        _guardar(_cache, chave, _TTL_S, path, _TETO)

    out["por_ano"] = tm.linhas_por_ano(path)
    out["anos"] = [int(a) for a in out["por_ano"]]
    return _json_seguro(out)
