"""Roteador do Dashboard Geral (`views/dashboard_geral.py`)."""
from __future__ import annotations

from fastapi import APIRouter

from api.dashboard_payload import montar_dashboard

router = APIRouter(prefix="/api")


@router.get("/dashboard")
def dashboard() -> dict:
    # Falha da fonte base sobe como DashboardIndisponivel -> 503 (api.comum).
    return montar_dashboard()
