"""Rotas da tela Empresas Americanas (só leitura)."""
from typing import Annotated

from fastapi import APIRouter, Path, Query

from api.empresas_americanas_payload import (
    buscar_empresa,
    montar_empresa,
    montar_setores,
)
from core.empresas_por_setor import TAMANHO_PAGINA

router = APIRouter(prefix="/api")


@router.get("/empresas-americanas/setores")
def empresas_americanas_setores(
    busca: Annotated[str, Query(max_length=120)] = "",
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA,
) -> dict:
    """Empresas por setor. ``busca``: ticker, nome ou setor; ``limite``: cards visíveis."""
    return montar_setores(busca, limite)


@router.get("/empresas-americanas/empresa")
def empresas_americanas_busca(busca: Annotated[str, Query(max_length=120)] = "") -> dict:
    """Botão Analisar: ticker ou nome; um candidato abre direto, vários viram escolha."""
    return buscar_empresa(busca)


@router.get("/empresas-americanas/empresa/{symbol}")
def empresas_americanas_empresa(symbol: Annotated[str, Path(max_length=12)]) -> dict:
    """Análise de uma empresa americana do universo pontuado."""
    return montar_empresa(symbol)
