"""Rotas da ⚙️ Configurações → Geral na web. Toda gravação exige o token.

Quem grava é sempre o dono deste computador (``settings.OWNER_USER_ID``); o
corpo do pedido nunca traz usuário. Corpo com campo a mais leva 422.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import configuracoes_geral as geral
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes")

T = TypeVar("T")
SEM_DONO = ("Dono não configurado: defina OWNER_USER_ID no .env da API local "
            "e reinicie a API.")

Tipo = Literal["entrada", "saida", "investimento"]
Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except geral.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except geral.EscolhaNaoLida as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


# -- leitura --------------------------------------------------------------------

@router.get("/geral")
def tela_geral() -> dict[str, Any]:
    return _rodar(geral.montar_geral)


@router.get("/secoes")
def secoes() -> dict[str, Any]:
    """O que o menu lateral esconde. Usa o cache do processo, sem reler."""
    return _rodar(geral.montar_secoes)


@router.get("/geral/categorias")
def categorias(tipo: Tipo = Query("saida")) -> dict[str, Any]:
    return _rodar(lambda: geral.montar_categorias(tipo))


# -- gravação -------------------------------------------------------------------

class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Secoes(Corpo):
    ocultas: list[Annotated[str, StringConstraints(max_length=80)]] = Field(max_length=40)


class NovaCategoria(Corpo):
    nome: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                           max_length=200)]
    tipo: Tipo


class RetirarCategorias(Corpo):
    ids: list[Id] = Field(min_length=1, max_length=200)
    tipo: Tipo


class DevolverCategorias(Corpo):
    ids: list[Id] = Field(min_length=1, max_length=200)


class Orcamento(Corpo):
    limites: dict[Id, float] = Field(max_length=500)


class LimparMemoria(Corpo):
    secao: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    # Apagar não tem volta: o cliente precisa dizer que viu o aviso.
    confirmar: Literal[True]


@router.post("/geral/secoes", dependencies=[Depends(exigir_token)])
def gravar_secoes(corpo: Secoes) -> dict[str, Any]:
    return _rodar(lambda: geral.salvar_secoes(corpo.ocultas))


@router.post("/geral/categorias/criar", dependencies=[Depends(exigir_token)])
def criar_categoria(corpo: NovaCategoria) -> dict[str, Any]:
    return _rodar(lambda: geral.criar_categoria(corpo.nome, corpo.tipo))


@router.post("/geral/categorias/retirar", dependencies=[Depends(exigir_token)])
def retirar_categorias(corpo: RetirarCategorias) -> dict[str, Any]:
    return _rodar(lambda: geral.retirar_categorias(corpo.ids, corpo.tipo))


@router.post("/geral/categorias/devolver", dependencies=[Depends(exigir_token)])
def devolver_categorias(corpo: DevolverCategorias) -> dict[str, Any]:
    return _rodar(lambda: geral.devolver_categorias(corpo.ids))


@router.post("/geral/orcamento", dependencies=[Depends(exigir_token)])
def gravar_orcamento(corpo: Orcamento) -> dict[str, Any]:
    return _rodar(lambda: geral.salvar_orcamento(corpo.limites))


@router.post("/geral/memoria/limpar", dependencies=[Depends(exigir_token)])
def limpar_memoria(corpo: LimparMemoria) -> dict[str, Any]:
    return _rodar(lambda: geral.limpar_memoria(corpo.secao))
