"""Roteador do Controle CNPJ (`views/controle_cnpj.py`). Só leitura.

Falha da fonte base sobe como ``TelaIndisponivel`` -> 503 (``api.comum``).
Parâmetro de tipo errado ou fora da faixa dá 422 antes de chegar ao montador.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from api.controle_cnpj_payload import (
    montar_balanco,
    montar_base,
    montar_dre,
    montar_impostos,
    montar_lancamentos,
    montar_previstos,
    montar_visao_geral,
)

router = APIRouter(prefix="/api")

_ANO = {"ge": 2000, "le": 2100}


@router.get("/controle-cnpj/base")
def base() -> dict:
    return montar_base()


@router.get("/controle-cnpj/visao-geral")
def visao_geral() -> dict:
    return montar_visao_geral()


@router.get("/controle-cnpj/lancamentos")
def lancamentos(
    ano: int | None = Query(None, **_ANO),
    mes: int | None = Query(None, ge=1, le=12),
    categorias: str | None = Query(None, max_length=1000, description="Códigos separados por vírgula; '-' é sem categoria."),
    busca: str = Query("", max_length=200),
) -> dict:
    _exigir_ano_e_mes_juntos(ano, mes)
    codigos = [c for c in (categorias or "").split(",") if c] or None
    return montar_lancamentos(ano, mes, codigos, busca)


def _exigir_ano_e_mes_juntos(ano: int | None, mes: int | None) -> None:
    if (ano is None) != (mes is None):
        raise HTTPException(status_code=422, detail="Informe ano e mês juntos, ou nenhum dos dois.")


@router.get("/controle-cnpj/previstos")
def previstos() -> dict:
    return montar_previstos()


@router.get("/controle-cnpj/dre")
def dre(
    ano: int | None = Query(None, **_ANO),
    mes: int | None = Query(None, ge=1, le=12),
    periodo: Literal["mes", "ano", "12m"] = "mes",
) -> dict:
    _exigir_ano_e_mes_juntos(ano, mes)
    return montar_dre(ano, mes, periodo)


@router.get("/controle-cnpj/balanco")
def balanco(data: date | None = None) -> dict:
    return montar_balanco(data)


@router.get("/controle-cnpj/impostos")
def impostos(
    ano: int | None = Query(None, **_ANO),
    mes: int | None = Query(None, ge=1, le=12),
) -> dict:
    _exigir_ano_e_mes_juntos(ano, mes)
    return montar_impostos(ano, mes)
