"""Rota da tela Portfólio Global (só leitura)."""
from typing import Literal

from fastapi import APIRouter

from api.portfolio_global_payload import montar_portfolio_global

router = APIRouter(prefix="/api")


@router.get("/portfolio-global")
def portfolio_global(alvo_motor: Literal["tilt", "bl"] = "tilt") -> dict:
    """``alvo_motor``: alvo das recomendações do motor (tilt, o padrão, ou bl)."""
    return montar_portfolio_global(alvo_motor)
