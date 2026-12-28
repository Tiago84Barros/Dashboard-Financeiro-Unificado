"""Rota da aba "Imóveis e dívidas" de Investimentos. Só leitura: a aba não grava nada."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter

from api import imoveis_dividas_payload as tela

router = APIRouter()


@router.get("/api/imoveis-dividas")
def ler() -> dict[str, Any]:
    return tela.montar(date.today())
