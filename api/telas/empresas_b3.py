"""Rotas da tela Empresas B3 (só leitura)."""
from typing import Annotated

from fastapi import APIRouter, Path, Query

from api.empresas_b3_payload import buscar_empresa, montar_empresa, montar_setores
from core.empresas_por_setor import TAMANHO_PAGINA

router = APIRouter(prefix="/api")


@router.get("/empresas-b3/setores")
def empresas_b3_setores(
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA,
) -> dict:
    """Empresas B3 por setor (só ações); ``limite``: cards visíveis."""
    return montar_setores(limite)


@router.get("/empresas-b3/empresa")
def empresas_b3_busca(busca: Annotated[str, Query(max_length=120)] = "") -> dict:
    """Busca por ticker ou nome: um candidato abre direto, vários viram escolha."""
    return buscar_empresa(busca)


@router.get("/empresas-b3/empresa/{ticker}")
def empresas_b3_empresa(ticker: Annotated[str, Path(max_length=12)]) -> dict:
    """Análise da empresa: cotação, preço, fundamentos e indicadores."""
    return montar_empresa(ticker)
