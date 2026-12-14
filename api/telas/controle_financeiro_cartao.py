"""Rotas da edição da fatura do cartão e da categorização do Controle Financeiro.

Toda gravação exige o token e recusa campo a mais (422). Quem grava é sempre o
dono deste computador (``settings.OWNER_USER_ID``); o corpo nunca traz usuário.
A lógica mora em ``api/controle_financeiro_cartao.py``.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import controle_financeiro_cartao as cc
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes/controle-financeiro/cartao")

T = TypeVar("T")
SEM_DONO = ("Dono não configurado: defina OWNER_USER_ID no .env da API local "
            "e reinicie a API.")

Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Descricao = Annotated[str, StringConstraints(max_length=500)]
Rotulo = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Parcela = Annotated[int, Field(ge=1, le=999)]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except cc.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/opcoes")
def opcoes() -> dict[str, Any]:
    return _rodar(cc.montar_opcoes)


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EdicaoCartao(Corpo):
    id: Id
    descricao: Descricao
    valor: float
    vencimento: date
    compra: date | None = None
    categoria_id: Id | None = None
    conta_id: Id
    parcela_atual: Parcela = 1
    parcela_total: Parcela = 1
    status: Rotulo


class ItemCategorizacao(Corpo):
    id: Id
    categoria: Rotulo
    criar_regra: bool = True


class Categorizacao(Corpo):
    itens: list[ItemCategorizacao] = Field(max_length=500)


@router.post("/editar", dependencies=[Depends(exigir_token)])
def editar(corpo: EdicaoCartao) -> dict[str, Any]:
    return _rodar(lambda: cc.editar(
        tx_id=corpo.id, descricao=corpo.descricao, valor=corpo.valor,
        vencimento=corpo.vencimento, compra=corpo.compra,
        categoria_id=corpo.categoria_id, conta_id=corpo.conta_id,
        parcela_atual=corpo.parcela_atual, parcela_total=corpo.parcela_total,
        status=corpo.status))


@router.post("/categorizar", dependencies=[Depends(exigir_token)])
def categorizar(corpo: Categorizacao) -> dict[str, Any]:
    return _rodar(lambda: cc.categorizar([i.model_dump() for i in corpo.itens]))
