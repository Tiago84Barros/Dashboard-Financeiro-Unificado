"""Rotas da importação de arquivos em ⚙️ Configurações. Toda rota POST exige o token.

As funções moram em ``api.configuracoes_importacao``; aqui só a forma do
pedido e o código HTTP de cada recusa: 422 para pedido que a tela não ofereceu
(arquivo inválido, conta desconhecida) e 503 quando o banco não respondeu ou
não há dono configurado.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from api import configuracoes_importacao as imp
from api.seguranca_escrita import exigir_token
from api.telas.configuracoes_geral import SEM_DONO

router = APIRouter(prefix="/api/configuracoes/importacao")

T = TypeVar("T")

#: base64 de 5 MB cabe em 7 milhões de caracteres.
Conteudo = Annotated[str, StringConstraints(min_length=1, max_length=7_000_000)]
Nome = Annotated[str, StringConstraints(min_length=1, max_length=255)]
Conta = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except imp.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except imp.Indisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Previa(Corpo):
    nome: Nome
    conteudo: Conteudo
    #: Sem vencimento, vale a data do nome do arquivo (ou hoje, dia até 28).
    vencimento: date | None = None


class Importar(Corpo):
    nome: Nome
    conteudo: Conteudo
    vencimento: date
    conta: Conta


class Corrigir(Corpo):
    conta: Conta


class Limpar(Corpo):
    conta: Conta
    vencimento: date
    #: Apaga os lançamentos CSV da fatura: a tela pede confirmação explícita.
    confirmar: Literal[True]


@router.get("/fatura")
def fatura() -> dict[str, Any]:
    return _rodar(imp.montar_fatura)


@router.post("/fatura/previa", dependencies=[Depends(exigir_token)])
def previa(corpo: Previa) -> dict[str, Any]:
    return _rodar(lambda: imp.montar_previa(corpo.nome, corpo.conteudo, corpo.vencimento))


@router.post("/fatura/importar", dependencies=[Depends(exigir_token)])
def importar(corpo: Importar) -> dict[str, Any]:
    return _rodar(lambda: imp.importar(corpo.conteudo, corpo.vencimento, corpo.conta))


@router.post("/fatura/corrigir-pagamentos", dependencies=[Depends(exigir_token)])
def corrigir(corpo: Corrigir) -> dict[str, Any]:
    return _rodar(lambda: imp.corrigir_pagamentos(corpo.conta))


@router.post("/fatura/limpar", dependencies=[Depends(exigir_token)])
def limpar(corpo: Limpar) -> dict[str, Any]:
    return _rodar(lambda: imp.limpar(corpo.conta, corpo.vencimento))
