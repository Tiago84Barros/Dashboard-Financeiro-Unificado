"""Rotas do editor da alocação-alvo da Carteira Global. A rota POST exige o token.

As funções moram em ``api.editor_alocacao``; aqui só a forma do pedido e o
código HTTP de cada recusa: 422 para o que o core recusa (soma zero, classe
desconhecida) e 503 quando o banco não respondeu ou não há dono configurado.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import configuracoes_importacao as imp
from api import editor_alocacao as ed
from api.seguranca_escrita import exigir_token
from api.telas.configuracoes_geral import SEM_DONO
from core import portfolio_global_tela as tela

router = APIRouter(prefix="/api/configuracoes/portfolio-global")

T = TypeVar("T")

Classe = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,20}$")]
Peso = Annotated[float, Field(allow_inf_nan=False, ge=0, le=tela.PESO_MAX_PCT)]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except imp.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except imp.Indisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


class CorpoAlocacao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pesos: Annotated[dict[Classe, Peso], Field(max_length=20)]
    renda_fixa_pct: Annotated[float, Field(allow_inf_nan=False, ge=0, le=tela.RENDA_FIXA_MAX_PCT)] = 0.0
    total_brl: Annotated[float, Field(allow_inf_nan=False, ge=0, le=1e12)] | None = None


@router.get("/alocacao")
def alocacao() -> dict[str, Any]:
    return _rodar(ed.montar)


@router.post("/alocacao/salvar", dependencies=[Depends(exigir_token)])
def salvar_alocacao(corpo: CorpoAlocacao) -> dict[str, str]:
    return _rodar(lambda: ed.salvar(corpo.pesos, corpo.renda_fixa_pct, corpo.total_brl))
