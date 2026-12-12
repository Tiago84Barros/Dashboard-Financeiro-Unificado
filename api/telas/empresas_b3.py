"""Rotas da tela Empresas B3 (só leitura)."""
from typing import Annotated

from fastapi import APIRouter, Query

from api.empresas_b3_payload import montar_setores
from core.empresas_por_setor import TAMANHO_PAGINA

router = APIRouter(prefix="/api")


@router.get("/empresas-b3/setores")
def empresas_b3_setores(
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA,
) -> dict:
    """Empresas B3 por setor (só ações); ``limite``: cards visíveis."""
    return montar_setores(limite)
