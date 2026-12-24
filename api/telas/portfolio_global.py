"""Rotas da tela Portfólio Global (só leitura)."""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request

from api.portfolio_global_payload import montar_aporte_payload, montar_portfolio_global
from api.progresso_portfolio import acompanhar, consultar
from api.tarefa_longa import executar
from core.portfolio_global_aporte import APORTE_MAXIMO

router = APIRouter(prefix="/api")


@router.get("/portfolio-global")
def portfolio_global(request: Request, alvo_motor: Literal["tilt", "bl"] = "tilt",
                     acompanhamento: UUID | None = None) -> dict:
    """``alvo_motor``: alvo das recomendações do motor (tilt, o padrão, ou bl)."""
    def criar() -> dict:
        with acompanhar(acompanhamento, "global",
                        "Carregando as carteiras de B3, FIIs e EUA") as progresso:
            resultado = montar_portfolio_global(alvo_motor)
            if resultado.get("leitura") and resultado.get("analise"):
                progresso.concluir()
            return resultado

    return executar(request, acompanhamento, criar)


@router.get("/portfolio-global/progresso/{chave}")
def progresso_global(chave: UUID) -> dict:
    return consultar(str(chave))


@router.get("/portfolio-global/aporte")
def portfolio_global_aporte(
    aporte: Annotated[float, Query(ge=0, le=APORTE_MAXIMO, allow_inf_nan=False)] = 0.0,
) -> dict:
    """Plano de aporte para ``aporte`` reais (0 a um trilhão; sem inf/nan)."""
    return montar_aporte_payload(aporte)
