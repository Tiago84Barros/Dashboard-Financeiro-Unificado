"""Rotas da tela Empresas Americanas (só leitura)."""
from typing import Annotated

from fastapi import APIRouter, Query

from api.empresas_americanas_payload import montar_setores
from core.empresas_por_setor import TAMANHO_PAGINA

router = APIRouter(prefix="/api")


@router.get("/empresas-americanas/setores")
def empresas_americanas_setores(
    busca: Annotated[str, Query(max_length=120)] = "",
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA,
) -> dict:
    """Empresas por setor. ``busca``: ticker, nome ou setor; ``limite``: cards visíveis."""
    return montar_setores(busca, limite)
