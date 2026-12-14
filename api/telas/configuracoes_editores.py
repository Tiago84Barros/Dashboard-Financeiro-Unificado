"""Rotas dos editores de preço médio e de posição anterior. Toda rota POST exige o token.

As funções moram em ``api.editores_investimentos``; aqui só a forma do pedido
e o código HTTP de cada recusa: 422 para pedido que a tela não ofereceu (ativo
fora das opções, valor que o core recusa) e 503 quando o banco não respondeu
ou não há dono configurado. Apagar pede ``confirmar: true``, como o descarte
da estratégia.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import configuracoes_importacao as imp
from api import editores_investimentos as ed
from api.seguranca_escrita import exigir_token
from api.telas.configuracoes_geral import SEM_DONO

router = APIRouter(prefix="/api/configuracoes/investimentos")

T = TypeVar("T")

# O código vem das opções que a própria tela recebeu (a carteira tem "XXX-B",
# títulos com espaço e "+"); quem barra é a checagem de pertencer às opções no
# servidor. Aqui só tamanho e nada de caractere de controle.
Ticker = Annotated[str, StringConstraints(pattern=r"^[^\x00-\x1f\x7f]{1,60}$")]
Numero = Annotated[float, Field(allow_inf_nan=False, ge=-1e12, le=1e12)]
Texto = Annotated[str, StringConstraints(max_length=2000)]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except imp.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except imp.Indisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


class CorpoAtivo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: Ticker


class CorpoApagar(CorpoAtivo):
    confirmar: Literal[True]


class CorpoPrecoMedio(CorpoAtivo):
    preco_medio: Numero
    nota: Texto = ""


class CorpoPosicao(CorpoAtivo):
    quantidade: Numero
    custo_total: Numero
    nota: Texto = ""


@router.get("/preco-medio")
def preco_medio() -> dict[str, Any]:
    return _rodar(ed.montar_preco_medio)


@router.post("/preco-medio/salvar", dependencies=[Depends(exigir_token)])
def salvar_preco_medio(corpo: CorpoPrecoMedio) -> dict[str, str]:
    return _rodar(lambda: ed.salvar_preco_medio(corpo.ticker, corpo.preco_medio, corpo.nota))


@router.post("/preco-medio/apagar", dependencies=[Depends(exigir_token)])
def apagar_preco_medio(corpo: CorpoApagar) -> dict[str, str]:
    return _rodar(lambda: ed.apagar_preco_medio(corpo.ticker))


@router.get("/posicao-anterior")
def posicao_anterior() -> dict[str, Any]:
    return _rodar(ed.montar_posicao_anterior)


@router.post("/posicao-anterior/salvar", dependencies=[Depends(exigir_token)])
def salvar_posicao_anterior(corpo: CorpoPosicao) -> dict[str, str]:
    return _rodar(lambda: ed.salvar_posicao_anterior(
        corpo.ticker, corpo.quantidade, corpo.custo_total, corpo.nota))


@router.post("/posicao-anterior/apagar", dependencies=[Depends(exigir_token)])
def apagar_posicao_anterior(corpo: CorpoApagar) -> dict[str, str]:
    return _rodar(lambda: ed.apagar_posicao_anterior(corpo.ticker))
