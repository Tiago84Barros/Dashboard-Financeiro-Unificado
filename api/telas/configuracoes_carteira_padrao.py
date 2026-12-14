"""Rotas do histórico e da restauração da carteira-modelo (B3, FII e EUA).

As funções moram em ``api.carteira_padrao``; aqui só a forma do pedido e o
código HTTP de cada recusa: 422 para o que o core recusa (versão de outro
usuário, integridade que falhou) e 503 quando o banco não respondeu ou não há
dono configurado. A restauração é irreversível pela tela: o corpo exige
``confirmar: true`` e a rota exige o token.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from api import carteira_padrao as cp
from api import configuracoes_importacao as imp
from api.seguranca_escrita import exigir_token
from api.telas.configuracoes_geral import SEM_DONO

router = APIRouter(prefix="/api/configuracoes/carteira-padrao")

T = TypeVar("T")

Classe = Literal["b3", "fii", "us"]
IdVersao = Annotated[str, StringConstraints(
    pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except imp.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except imp.Indisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


class CorpoRestaurar(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_id: IdVersao
    confirmar: Literal[True]


@router.get("/{classe}/versoes")
def versoes(classe: Classe) -> dict[str, Any]:
    return _rodar(lambda: cp.listar(classe))


@router.post("/{classe}/restaurar", dependencies=[Depends(exigir_token)])
def restaurar(classe: Classe, corpo: CorpoRestaurar) -> dict[str, str]:
    return _rodar(lambda: cp.restaurar(classe, corpo.model_id))
