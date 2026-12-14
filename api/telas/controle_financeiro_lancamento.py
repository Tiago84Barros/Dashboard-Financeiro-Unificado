"""Rotas do lançamento manual e da edição de lançamentos do Controle Financeiro.

Toda gravação exige o token e recusa campo a mais (422). Quem grava é sempre o
dono deste computador (``settings.OWNER_USER_ID``); o corpo nunca traz usuário.
A lógica mora em ``api/controle_financeiro_lancamento.py``.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import controle_financeiro_lancamento as lanc
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes/controle-financeiro/lancamento")

T = TypeVar("T")
SEM_DONO = ("Dono não configurado: defina OWNER_USER_ID no .env da API local "
            "e reinicie a API.")

Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Descricao = Annotated[str, StringConstraints(max_length=500)]
Data = Annotated[date, Field(ge=date(1990, 1, 1), le=date(2100, 12, 31))]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except lanc.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/opcoes")
def opcoes(ano: int | None = Query(None, ge=1990, le=2100),
           mes: int | None = Query(None, ge=1, le=12)) -> dict[str, Any]:
    return _rodar(lambda: lanc.montar_opcoes(date.today(), ano, mes))


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NovoLancamento(Corpo):
    tipo: Literal["entrada", "saida", "investimento"]
    categoria_id: Id
    data: Data
    valor: float
    descricao: Descricao = ""


class EdicaoLancamento(Corpo):
    id: Id
    tipo: Literal["entrada", "saída", "investimento", "transferência"]
    categoria_id: Id | None = None
    data: Data
    valor: float
    descricao: Descricao = ""
    conta_id: Id


@router.post("/criar", dependencies=[Depends(exigir_token)])
def criar(corpo: NovoLancamento) -> dict[str, Any]:
    return _rodar(lambda: lanc.criar(
        tipo=corpo.tipo, categoria_id=corpo.categoria_id, data=corpo.data,
        valor=corpo.valor, descricao=corpo.descricao))


@router.post("/atualizar", dependencies=[Depends(exigir_token)])
def atualizar(corpo: EdicaoLancamento) -> dict[str, Any]:
    return _rodar(lambda: lanc.atualizar(
        tx_id=corpo.id, tipo=corpo.tipo, categoria_id=corpo.categoria_id,
        data=corpo.data, valor=corpo.valor, descricao=corpo.descricao,
        conta_id=corpo.conta_id))
