"""Rotas de gravação do Controle CNPJ (lançamentos, categorias, previstos, empresa).

Toda POST exige o token de escrita e corpo fechado (``extra="forbid"``). A
identidade vem do servidor (``como_dono``), nunca do cliente. Excluir pede
``confirmar: true`` no corpo.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import controle_cnpj_gravacao as grav
from api.seguranca_escrita import exigir_token

router = APIRouter(prefix="/api/configuracoes/controle-cnpj")
T = TypeVar("T")

SEM_DONO = ("Dono não configurado: defina OWNER_USER_ID no .env da API local "
            "e reinicie a API.")

Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Codigo = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Descricao = Annotated[str, StringConstraints(max_length=300)]
Nome = Annotated[str, StringConstraints(max_length=60)]
Data = Annotated[date, Field(ge=date(1990, 1, 1), le=date(2100, 12, 31))]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except grav.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/opcoes")
def opcoes() -> dict[str, Any]:
    return _rodar(lambda: grav.montar_opcoes(date.today()))


class Corpo(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NovoLancamento(Corpo):
    tipo: Literal["entrada", "saida"]
    data: Data
    valor: float
    descricao: Descricao = ""
    categoria: Codigo | None = None
    situacao: Literal["pago", "previsto"] = "pago"
    repeticoes: int = Field(1, ge=1, le=grav.MAX_REPETICOES)


class Escolha(Corpo):
    id: Id
    categoria: Codigo


class Classificacao(Corpo):
    escolhas: list[Escolha] = Field(min_length=1, max_length=grav.MAX_PENDENTES)


class Correcao(Corpo):
    id: Id
    categoria: Codigo | None = None
    lembrar: bool = True


class Exclusao(Corpo):
    id: Id
    confirmar: Literal[True]


class Baixa(Corpo):
    id: Id
    data_pagamento: Data
    valor_pago: float


class NovaCategoria(Corpo):
    nome: Nome
    grupo: Annotated[str, StringConstraints(max_length=40)]


class Renomeacao(Corpo):
    codigo: Codigo
    novo_nome: Nome


class ExclusaoCategoria(Corpo):
    codigo: Codigo
    confirmar: Literal[True]


class Empresa(Corpo):
    cnpj: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] = ""
    razao_social: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    anexo: Annotated[str, StringConstraints(max_length=4)]


@router.post("/lancamento/criar", dependencies=[Depends(exigir_token)])
def criar_lancamento(corpo: NovoLancamento) -> dict[str, Any]:
    return _rodar(lambda: grav.criar_lancamento(
        entrada=corpo.tipo == "entrada", data=corpo.data, valor=corpo.valor,
        descricao=corpo.descricao, categoria=corpo.categoria,
        previsto=corpo.situacao == "previsto", repeticoes=corpo.repeticoes))


@router.post("/lancamento/classificar", dependencies=[Depends(exigir_token)])
def classificar(corpo: Classificacao) -> dict[str, Any]:
    return _rodar(lambda: grav.classificar([(e.id, e.categoria) for e in corpo.escolhas]))


@router.post("/lancamento/corrigir", dependencies=[Depends(exigir_token)])
def corrigir(corpo: Correcao) -> dict[str, Any]:
    return _rodar(lambda: grav.corrigir(lancamento_id=corpo.id, categoria=corpo.categoria,
                                        lembrar=corpo.lembrar))


@router.post("/lancamento/excluir", dependencies=[Depends(exigir_token)])
def excluir_lancamento(corpo: Exclusao) -> dict[str, Any]:
    return _rodar(lambda: grav.excluir_lancamento(corpo.id))


@router.post("/previsto/baixa", dependencies=[Depends(exigir_token)])
def dar_baixa(corpo: Baixa) -> dict[str, Any]:
    return _rodar(lambda: grav.dar_baixa(lancamento_id=corpo.id,
                                         data_pagamento=corpo.data_pagamento,
                                         valor_pago=corpo.valor_pago))


@router.post("/previsto/excluir", dependencies=[Depends(exigir_token)])
def excluir_previsto(corpo: Exclusao) -> dict[str, Any]:
    return _rodar(lambda: grav.excluir_previsto(corpo.id))


@router.post("/categoria/criar", dependencies=[Depends(exigir_token)])
def criar_categoria(corpo: NovaCategoria) -> dict[str, Any]:
    return _rodar(lambda: grav.criar_categoria(nome=corpo.nome, grupo=corpo.grupo))


@router.post("/categoria/renomear", dependencies=[Depends(exigir_token)])
def renomear_categoria(corpo: Renomeacao) -> dict[str, Any]:
    return _rodar(lambda: grav.renomear_categoria(codigo=corpo.codigo,
                                                  novo_nome=corpo.novo_nome))


@router.post("/categoria/excluir", dependencies=[Depends(exigir_token)])
def excluir_categoria(corpo: ExclusaoCategoria) -> dict[str, Any]:
    return _rodar(lambda: grav.excluir_categoria(corpo.codigo))


@router.post("/empresa/salvar", dependencies=[Depends(exigir_token)])
def salvar_empresa(corpo: Empresa) -> dict[str, Any]:
    return _rodar(lambda: grav.salvar_empresa(cnpj=corpo.cnpj, razao_social=corpo.razao_social,
                                              anexo=corpo.anexo))
