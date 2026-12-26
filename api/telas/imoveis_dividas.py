"""Rotas do bloco "Imóveis e dívidas" do Dashboard Geral.

Toda gravação exige o token e recusa campo a mais (422). Quem lê e grava é sempre
o dono deste computador; o corpo nunca traz usuário.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import imoveis_dividas_payload as tela
from api.seguranca_escrita import exigir_token

router = APIRouter()
_GRAVAR = "/api/configuracoes/imoveis-dividas"

Data = Annotated[date, Field(ge=date(1990, 1, 1), le=date(2100, 12, 31))]
Dinheiro = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
Nota = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    imovel_id: UUID


class Gasto(Corpo):
    lancamento_id: UUID
    papel: Literal["condominio", "iptu", "manutencao"]


class Parcela(Corpo):
    lancamento_id: UUID
    vencimento: Data | None = None
    atrasado: bool = False
    multa: Dinheiro | None = None
    aceitar_diferenca: bool = False


class Saldo(Corpo):
    em: Data
    saldo: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
    parcela: Dinheiro | None = None
    restantes: Annotated[int, Field(ge=0, le=1200)] | None = None
    da_construtora: bool
    nota: Nota | None = None
    lancamento_id: UUID | None = None


class Valor(Corpo):
    em: Data
    baixo: Dinheiro
    alto: Dinheiro
    fonte: Literal["anuncio", "avaliacao", "corretor", "dono", "outro"]
    nota: Nota | None = None


def _rodar(acao: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=tela.SEM_DONO) from None


@router.get("/api/imoveis-dividas")
def ler() -> dict[str, Any]:
    return tela.montar(date.today())


@router.post(f"{_GRAVAR}/gasto", dependencies=[Depends(exigir_token)])
def gasto(c: Gasto) -> dict[str, Any]:
    return _rodar(lambda: tela.confirmar_gasto(str(c.imovel_id), str(c.lancamento_id), c.papel))


@router.post(f"{_GRAVAR}/parcela", dependencies=[Depends(exigir_token)])
def parcela(c: Parcela) -> dict[str, Any]:
    return _rodar(lambda: tela.confirmar_parcela(
        str(c.imovel_id), str(c.lancamento_id), vencimento=c.vencimento, atrasado=c.atrasado,
        multa=c.multa, aceitar_diferenca=c.aceitar_diferenca))


@router.post(f"{_GRAVAR}/saldo", dependencies=[Depends(exigir_token)])
def saldo(c: Saldo) -> dict[str, Any]:
    return _rodar(lambda: tela.informar_saldo(
        str(c.imovel_id), date.today(), em=c.em, saldo=c.saldo, parcela=c.parcela,
        restantes=c.restantes, da_construtora=c.da_construtora, nota=c.nota or None,
        lancamento_id=str(c.lancamento_id) if c.lancamento_id else None))


@router.post(f"{_GRAVAR}/valor", dependencies=[Depends(exigir_token)])
def valor(c: Valor) -> dict[str, Any]:
    return _rodar(lambda: tela.informar_valor(
        str(c.imovel_id), date.today(), em=c.em, baixo=c.baixo, alto=c.alto, fonte=c.fonte,
        nota=c.nota or None))
