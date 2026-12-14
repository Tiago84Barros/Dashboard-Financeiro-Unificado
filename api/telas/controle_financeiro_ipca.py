"""Rotas da criação da cesta do IPCA Pessoal v2 (Controle Financeiro).

A gravação exige o token e recusa campo a mais (422). Quem grava é sempre o dono
deste computador (``settings.OWNER_USER_ID``); o corpo nunca traz usuário. A lógica
mora em ``api/controle_financeiro_ipca.py``.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import controle_financeiro_ipca as ipca
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes/controle-financeiro/ipca-v2")

T = TypeVar("T")
SEM_DONO = ("Dono não configurado: defina OWNER_USER_ID no .env da API local "
            "e reinicie a API.")
#: Teto de sanidade: o catálogo do IPCA tem poucas centenas de subitens.
MAX_SUBITENS = 600

Codigo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16,
                                          pattern=r"^[0-9.]+$")]
Peso = Annotated[float, Field(allow_inf_nan=False, ge=0.0, le=1.0)]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except ipca.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/opcoes")
def opcoes() -> dict[str, Any]:
    return ipca.montar_opcoes()


class NovaCesta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pesos: dict[Codigo, Peso] = Field(max_length=MAX_SUBITENS)


@router.post("/cesta", dependencies=[Depends(exigir_token)])
def criar_cesta(corpo: NovaCesta) -> dict[str, Any]:
    return _rodar(lambda: ipca.criar_cesta(corpo.pesos))
