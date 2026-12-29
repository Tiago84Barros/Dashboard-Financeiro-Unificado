"""Rota da aba "Casa financiada" do Controle Financeiro. Só leitura."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter

from api import casa_financiada_payload as tela

router = APIRouter()


@router.get("/api/casa-financiada")
def ler() -> dict[str, Any]:
    return tela.montar(date.today())
