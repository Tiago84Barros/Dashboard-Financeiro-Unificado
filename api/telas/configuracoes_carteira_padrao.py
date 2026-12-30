"""Rotas do histórico, da restauração e da gravação da carteira-modelo.

As funções moram em ``api.carteira_padrao``; aqui só a forma do pedido e o
código HTTP de cada recusa: 422 para o que o core recusa (versão de outro
usuário, integridade que falhou) e 503 quando o banco não respondeu ou não há
dono configurado. A restauração é irreversível pela tela: o corpo exige
``confirmar: true`` e a rota exige o token.

A gravação da carteira americana (``POST /us/salvar``) também exige o token.
Não pede ``confirmar``: a versão que ela substitui fica no histórico e volta
pela restauração. O corpo leva os controles da execução que a tela mostrou,
com os mesmos limites do GET ``/api/empresas-americanas/criacao/rodar``, e o
id que o Rodar devolveu. ``POST /us/salvar-estudo`` segue a mesma regra e não
leva corpo: grava os três fundos de índice do estudo, que são fixos.

A gravação da carteira-modelo de FIIs (``POST /fii/salvar``) segue a mesma
regra: exige o token, não pede ``confirmar`` e leva o id que a montagem
devolveu em ``gravacao``. ``ciente`` é a caixa de ciência (``ROTULO_CIENTE``);
com motivos de publicação, sem ela a gravação é recusada (422).

A gravação do portfólio padrão B3 (``POST /b3/salvar``) também: exige o
token, não pede ``confirmar`` e leva o id que a seção Líder da Criação
devolveu em ``salvar``. Carteira inviável ou com limites relaxados é recusada
(422), como o botão desabilitado da tela antiga.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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


#: Mesmos limites dos controles do GET da criação (``api.telas.empresas_americanas``).
ChaveControle = Annotated[str, StringConstraints(min_length=1, max_length=40)]
ValorControle = Annotated[str, StringConstraints(max_length=40)]
#: Id que o Rodar devolveu (``uuid4().hex``).
IdExecucao = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class CorpoSalvarUS(BaseModel):
    model_config = ConfigDict(extra="forbid")
    controles: dict[ChaveControle, ValorControle] = Field(max_length=64)
    execucao: IdExecucao


class CorpoSalvarFII(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execucao: IdExecucao
    ciente: bool = False


class CorpoSalvarB3(BaseModel):
    model_config = ConfigDict(extra="forbid")
    execucao: IdExecucao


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


@router.post("/us/salvar", dependencies=[Depends(exigir_token)])
def salvar_us(corpo: CorpoSalvarUS) -> dict[str, Any]:
    def acao() -> dict[str, Any]:
        try:
            return cp.salvar_us(corpo.controles, corpo.execucao)
        except ValueError as exc:
            raise imp.PedidoInvalido(str(exc)) from None
    return _rodar(acao)


@router.post("/us/salvar-estudo", dependencies=[Depends(exigir_token)])
def salvar_us_estudo() -> dict[str, Any]:
    return _rodar(cp.salvar_us_estudo)


@router.post("/fii/salvar", dependencies=[Depends(exigir_token)])
def salvar_fii(corpo: CorpoSalvarFII) -> dict[str, Any]:
    return _rodar(lambda: cp.salvar_fii(corpo.execucao, corpo.ciente))


@router.post("/b3/salvar", dependencies=[Depends(exigir_token)])
def salvar_b3(corpo: CorpoSalvarB3) -> dict[str, Any]:
    return _rodar(lambda: cp.salvar_b3(corpo.execucao))
