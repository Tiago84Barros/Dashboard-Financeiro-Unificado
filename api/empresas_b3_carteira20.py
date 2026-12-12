"""Payload da aba 📒 Carteira 20 de Empresas B3 (etapa 6e).

Só leitura. A regra e os textos moram em ``core.carteira20_tela``, que o
``views.carteira20_b3`` do Streamlit também chama. A API só lê os três
arquivos publicados (o registro append-only, o desempenho diário e a medição
mensal) e o cadastro de setores para nome e setor de cada ação. Nada é
gravado: o registro só cresce por ``scripts/carteira20_revisao.py``.

A API não registra lacuna: o que o Streamlit manda para a aba Restrições vai
aqui em ``avisos``.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

import core.carteira20 as c20
import core.carteira20_tela as tela
from api.comum import proteger_logger
from api.empresas_americanas_criacao import _com_cache
from api.investimentos_payload import _json_seguro

_log = logging.getLogger("api")
proteger_logger(_log)

_TTL_S = 60.0
_cache: dict[tuple, tuple[float, Any]] = {}


def _limpar_cache_carteira20() -> None:
    from api.empresas_americanas_criacao import _trava
    with _trava:
        _cache.clear()


def _cadastro() -> dict[str, dict]:
    """Nome e setor por ticker; sem cadastro, os cartões mostram só o ticker."""
    def _ler() -> dict[str, dict]:
        from api.empresas_b3_payload import _setores
        df = _setores()
        if df is None or df.empty or "ticker" not in df.columns:
            return {}
        return tela.cadastro_por_ticker(df.to_dict("records"))
    try:
        return _com_cache(_cache, ("cadastro",), _TTL_S, _ler) or {}
    except Exception:  # noqa: BLE001 - sem cadastro a aba segue com o ticker
        _log.warning("Falha ao ler o cadastro de setores da B3", exc_info=True)
        return {}


def montar_carteira20(hoje: date | None = None) -> dict[str, Any]:
    """A aba inteira, com as lacunas do Streamlit em ``avisos``."""
    hoje = hoje or datetime.now(c20.FUSO_B3).date()
    registros = tela.ler_registro(c20.REGISTRO)
    desempenho = tela.ler_arquivo(tela.DESEMPENHO) if registros else None
    medicao = tela.ler_arquivo(tela.MEDICAO) if registros else None
    cadastro = _cadastro() if registros else {}
    out = tela.montar(registros, desempenho, medicao, hoje, cadastro)
    out["avisos"] = [lc["texto"] for lc in out.pop("lacunas")]
    return _json_seguro(out)
