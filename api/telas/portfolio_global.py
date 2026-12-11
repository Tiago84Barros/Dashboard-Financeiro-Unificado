"""Rota da tela Portfólio Global (só leitura)."""
from fastapi import APIRouter

from api.portfolio_global_payload import montar_portfolio_global

router = APIRouter(prefix="/api")


@router.get("/portfolio-global")
def portfolio_global() -> dict:
    return montar_portfolio_global()
