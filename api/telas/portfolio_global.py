"""Rotas da tela Portfólio Global (só leitura)."""
from typing import Annotated, Literal

from fastapi import APIRouter, Query

from api.portfolio_global_payload import montar_aporte_payload, montar_portfolio_global
from core.portfolio_global_aporte import APORTE_MAXIMO

router = APIRouter(prefix="/api")


@router.get("/portfolio-global")
def portfolio_global(alvo_motor: Literal["tilt", "bl"] = "tilt") -> dict:
    """``alvo_motor``: alvo das recomendações do motor (tilt, o padrão, ou bl)."""
    return montar_portfolio_global(alvo_motor)


@router.get("/portfolio-global/aporte")
def portfolio_global_aporte(
    aporte: Annotated[float, Query(ge=0, le=APORTE_MAXIMO, allow_inf_nan=False)] = 0.0,
) -> dict:
    """Plano de aporte para ``aporte`` reais (0 a um trilhão; sem inf/nan)."""
    return montar_aporte_payload(aporte)
