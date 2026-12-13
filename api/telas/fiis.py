"""Rotas da tela Seleção de FIIs (só leitura)."""
from typing import Annotated

from fastapi import APIRouter, Query

from api.fiis_payload import montar_busca, montar_disponiveis
from core.fii_tela import TAMANHO_PAGINA_DISPONIVEIS

router = APIRouter(prefix="/api")


@router.get("/fiis/disponiveis")
def fiis_disponiveis(
    categoria: Annotated[str, Query(max_length=80)] = "",
    tipo: Annotated[str, Query(max_length=40)] = "",
    dy_min: Annotated[float, Query(ge=0.0, le=20.0)] = 0.0,
    pvp_max: Annotated[float, Query(ge=0.5, le=1.5)] = 1.3,
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA_DISPONIVEIS,
) -> dict:
    """Cabeçalho e aba FIIs Disponíveis; categoria/tipo vazios são "todos"."""
    return montar_disponiveis(categoria=categoria or None, tipo=tipo or None,
                              dy_min=dy_min, pvp_max=pvp_max, limite=limite)


@router.get("/fiis/busca")
def fiis_busca(ticker: Annotated[str, Query(max_length=16)] = "") -> dict:
    """Aba Busca de ativo; sem ticker (ou fora da vitrine), o FII de maior Score."""
    return montar_busca(ticker or None)
