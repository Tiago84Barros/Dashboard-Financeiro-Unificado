"""Roteador do Controle Financeiro (`views/controle_financeiro.py`), aba Dashboard. Só leitura.

Falha da fonte base sobe como ``TelaIndisponivel`` -> 503 (``api.comum``).
Parâmetro de tipo errado ou fora da faixa dá 422 antes de chegar ao montador.
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from api.controle_financeiro_payload import montar_base, montar_dashboard

router = APIRouter(prefix="/api")


@router.get("/controle-financeiro/base")
def base() -> dict:
    return montar_base()


@router.get("/controle-financeiro/dashboard")
def dashboard(
    ano: int = Query(..., ge=2000, le=2100),
    mes: int = Query(..., ge=1, le=12),
) -> dict:
    return montar_dashboard(ano, mes)
