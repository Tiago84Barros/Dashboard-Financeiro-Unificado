"""Rotas da edição e da confirmação dos extratos importados do Controle Financeiro.

Toda gravação exige o token e recusa campo a mais (422). Quem grava é sempre o
dono deste computador (``settings.OWNER_USER_ID``); o corpo nunca traz usuário.
A lógica mora em ``api/controle_financeiro_extrato.py``.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from api import controle_financeiro_extrato as ext
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes/controle-financeiro/extrato")

T = TypeVar("T")
SEM_DONO = ("Dono não configurado: defina OWNER_USER_ID no .env da API local "
            "e reinicie a API.")

Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Descricao = Annotated[str, StringConstraints(max_length=500)]
Palavra = Annotated[str, StringConstraints(max_length=160)]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except ext.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/opcoes")
def opcoes() -> dict[str, Any]:
    return _rodar(ext.montar_opcoes)


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EdicaoMovimento(Corpo):
    id: Id
    descricao: Descricao = ""
    direcao: Literal["entrada", "saida"]
    valor: float
    categoria_id: Id | None = None


class ConfirmacaoMovimento(Corpo):
    id: Id
    categoria_id: Id
    salvar_regra: bool = True
    palavra_chave: Palavra = ""


@router.post("/editar", dependencies=[Depends(exigir_token)])
def editar(corpo: EdicaoMovimento) -> dict[str, Any]:
    return _rodar(lambda: ext.editar(
        movimento_id=corpo.id, descricao=corpo.descricao, direcao=corpo.direcao,
        valor=corpo.valor, categoria_id=corpo.categoria_id))


@router.post("/confirmar", dependencies=[Depends(exigir_token)])
def confirmar(corpo: ConfirmacaoMovimento) -> dict[str, Any]:
    return _rodar(lambda: ext.confirmar(
        movimento_id=corpo.id, categoria_id=corpo.categoria_id,
        salvar_regra=corpo.salvar_regra, palavra_chave=corpo.palavra_chave))
