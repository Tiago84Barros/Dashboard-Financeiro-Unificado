"""Roteador da ⚙️ Configurações (`views/configuracoes.py`). Só leitura.

Por ora, as abas 🗺️ Mapa do App, 🎯 Grau de Confiança (a última medição
gravada, sem remedir) e 🧭 Restrições (a fila de lacunas, sem decidir). As
abas que gravam (Geral, importações, pipeline,
schema, Segurança, decisões de Restrições, "Medir agora") seguem no Streamlit
até a decisão de segurança do usuário.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from api.configuracoes_payload import (
    NATUREZA_PADRAO,
    SITUACAO_PADRAO,
    FiltroInvalido,
    limpar_cache_restricoes,
    montar_confianca,
    montar_mapa,
    montar_restricoes,
)

router = APIRouter(prefix="/api")


@router.get("/configuracoes/mapa")
def mapa() -> dict:
    return montar_mapa()


@router.get("/configuracoes/confianca")
def confianca() -> dict:
    return montar_confianca()


@router.get("/configuracoes/restricoes")
def restricoes(
    natureza: str = Query(NATUREZA_PADRAO, max_length=80),
    situacao: str = Query(SITUACAO_PADRAO, max_length=80),
    tela: str = Query("Todas", max_length=120),
    busca: str = Query("", max_length=200),
    recarregar: bool = False,
) -> dict:
    # "↻ Recarregar" do Streamlit: relê o log local e o da nuvem, ignorando
    # o cache. Só lê de novo; nada é gravado.
    if recarregar:
        limpar_cache_restricoes()
    try:
        return montar_restricoes(natureza, situacao, tela, busca)
    except FiltroInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
