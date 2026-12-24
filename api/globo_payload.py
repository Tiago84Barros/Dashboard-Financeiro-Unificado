"""Localização das empresas para o globo das telas de criação de portfólio.

Lê só o arquivo publicado (``scripts/gerar_globo_empresas.py``): nada de banco.
O globo é enfeite informativo; arquivo ausente ou quebrado vira ``disponivel:
False`` e a tela segue como era.
"""
from __future__ import annotations

import gzip
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Literal

ARQUIVO = Path(__file__).resolve().parents[1] / "data" / "public" / "globo_empresas.json.gz"
Mercado = Literal["eua", "b3", "fiis"]

logger = logging.getLogger(__name__)


@lru_cache(maxsize=2)
def _carregar(caminho: str, _modificado: int) -> dict:
    with gzip.open(caminho, "rt", encoding="utf-8") as arq:
        return json.load(arq)


def montar_globo(mercado: Mercado) -> dict:
    try:
        corpo = _carregar(str(ARQUIVO), ARQUIVO.stat().st_mtime_ns)
        dado = corpo["mercados"][mercado]
        return {"disponivel": True, "gerado_em": corpo["gerado_em"], **dado}
    except (OSError, EOFError, ValueError, KeyError, TypeError) as exc:
        logger.warning("globo indisponível: %s", type(exc).__name__)
        return {"disponivel": False}
