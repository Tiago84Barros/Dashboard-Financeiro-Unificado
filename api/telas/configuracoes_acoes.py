"""Rotas que gravam em 🔄 Dados de mercado e 🗄️ Banco de dados. Toda rota exige o token.

As funções moram em ``api.diagnosticos_acoes``; aqui só a forma do pedido e o
código HTTP de cada recusa: 409 quando outra execução está rodando, 422 para
pedido que a tela não ofereceu, 503 quando o banco não respondeu.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from api import diagnosticos_acoes as acoes
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes")

T = TypeVar("T")


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except acoes.Ocupado as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except acoes.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except acoes.Indisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Criar(Corpo):
    #: Criar tabela muda o schema do banco: a tela pede confirmação explícita.
    confirmar: Literal[True]


class Executar(Corpo):
    #: ``None`` roda tudo; um ``job_name`` roda só aquela fonte, sempre forçada.
    fonte: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_]{1,64}$")] | None = None
    forcar: bool = False


@router.post("/dados-mercado/inicializar", dependencies=[Depends(exigir_token)])
def inicializar(_corpo: Criar) -> dict[str, Any]:
    return _rodar(acoes.inicializar_pipeline)


@router.post("/dados-mercado/executar", dependencies=[Depends(exigir_token)])
def executar(corpo: Executar) -> dict[str, Any]:
    return _rodar(lambda: acoes.executar(corpo.fonte, corpo.forcar))


@router.post("/banco/criar-tabelas", dependencies=[Depends(exigir_token)])
def criar_tabelas(_corpo: Criar) -> dict[str, Any]:
    return _rodar(acoes.criar_tabelas)
