"""Rota do globo das telas de criação de portfólio (só leitura)."""
from fastapi import APIRouter

from api.globo_payload import Mercado, montar_globo

router = APIRouter(prefix="/api")


@router.get("/globo/{mercado}")
def globo(mercado: Mercado) -> dict:
    """Empresas, lugares e setores de um mercado, para desenhar os pontos."""
    return montar_globo(mercado)
