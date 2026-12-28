"""Rotas da 🎯 Estratégia de Investimentos. Toda rota POST exige o token.

As funções moram em ``api.configuracoes_estrategia``; aqui só a forma do
pedido e o código HTTP de cada recusa: 422 para pedido que a tela não ofereceu
(rascunho que já não está aberto, campo desconhecido, IA indisponível) e 503
quando o banco não respondeu ou não há dono configurado.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import aporte_tempo, carteira_referencia, encaixe_queda
from api import configuracoes_estrategia as est
from api import configuracoes_importacao as imp
from api.seguranca_escrita import exigir_token
from api.telas.configuracoes_geral import SEM_DONO
from core.estrategia.aporte_tempo import ANOS_MAX
from core.estrategia.aporte_tempo_fluxo import VALOR_MAX

router = APIRouter(prefix="/api/configuracoes/estrategia")

T = TypeVar("T")

RascunhoId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]
#: A resposta da entrevista é conversa; o teto só barra abuso.
Resposta = Annotated[str, StringConstraints(min_length=1, max_length=4000)]
Chave = Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,64}$")]
Numero = Annotated[float, Field(allow_inf_nan=False, ge=-1e12, le=1e12)]
Percentual = Annotated[float, Field(allow_inf_nan=False, ge=0, le=100)]
Reais = Annotated[float, Field(allow_inf_nan=False, ge=0, le=VALOR_MAX)]
Anos = Annotated[float, Field(allow_inf_nan=False, ge=0, le=ANOS_MAX)]
Texto = Annotated[str, StringConstraints(max_length=2000)]
Opcao = Annotated[str, StringConstraints(max_length=64)]
#: Um valor do formulário, como o widget do Streamlit o devolve: escolha ou
#: texto, número, sim/não, várias opções ou um número por classe.
Valor = Union[bool, Numero, Texto, list[Opcao], dict[Opcao, Union[Numero, None]], None]


def _rodar(acao: Callable[[], T]) -> T:
    try:
        return acao()
    except PermissionError:
        raise HTTPException(status_code=503, detail=SEM_DONO) from None
    except imp.PedidoInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except imp.Indisponivel as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


class CorpoVazio(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CorpoRascunho(CorpoVazio):
    rascunho_id: RascunhoId


class CorpoMensagem(CorpoRascunho):
    texto: Resposta


class CorpoRespostas(CorpoRascunho):
    # Sem padrão: o formulário tem de dizer qual rascunho mostrou.
    revisao: str | None = Field(max_length=64)
    valores: dict[Chave, Valor] = Field(max_length=64)


class CorpoEncaixe(CorpoVazio):
    # Sem padrão: None é "ainda não respondi", e a tela tem de dizer isso.
    queda_pct: Percentual | None
    rf_oscila_pct: Percentual | None


class CorpoAporte(CorpoVazio):
    # Sem padrão, como no encaixe: None é "ainda não respondi".
    inicial: Reais | None
    aporte: Reais | None
    anos: Anos | None


class CorpoDescarte(CorpoRascunho):
    confirmar: Literal[True]


@router.get("")
def estrategia() -> dict[str, Any]:
    return _rodar(est.carregar)


@router.get("/encaixe")
def encaixe() -> dict[str, Any]:
    return _rodar(encaixe_queda.carregar)


@router.post("/encaixe", dependencies=[Depends(exigir_token)])
def calcular_encaixe(corpo: CorpoEncaixe) -> dict[str, Any]:
    """Só calcula; é POST para a resposta da pessoa não ir na URL."""
    return _rodar(lambda: encaixe_queda.calcular(corpo.queda_pct, corpo.rf_oscila_pct))


@router.get("/aporte-tempo")
def aporte_e_tempo() -> dict[str, Any]:
    return _rodar(aporte_tempo.carregar)


@router.post("/aporte-tempo", dependencies=[Depends(exigir_token)])
def calcular_aporte(corpo: CorpoAporte) -> dict[str, Any]:
    """Só calcula; é POST para os valores da pessoa não irem na URL."""
    return _rodar(lambda: aporte_tempo.calcular(corpo.inicial, corpo.aporte, corpo.anos))


@router.get("/divisao")
def divisao_da_carteira() -> dict[str, Any]:
    """A carteira contra o alvo que vale hoje e contra a divisão dos estudos."""
    return _rodar(carteira_referencia.progresso)


@router.get("/divisao/edicao")
def divisao_na_edicao() -> dict[str, Any]:
    """A mesma conta com a estratégia aberta na tela, que ainda pode mudar."""
    return _rodar(carteira_referencia.na_edicao)


@router.get("/divisao/criacao/{mercado}")
def divisao_na_criacao(mercado: Literal["b3", "fii", "us"]) -> dict[str, Any]:
    return _rodar(lambda: carteira_referencia.na_criacao(mercado))


@router.post("/iniciar", dependencies=[Depends(exigir_token)])
def iniciar(_corpo: CorpoVazio) -> dict[str, Any]:
    return _rodar(est.iniciar)


@router.post("/mensagem", dependencies=[Depends(exigir_token)])
def mensagem(corpo: CorpoMensagem) -> dict[str, Any]:
    return _rodar(lambda: est.responder(corpo.rascunho_id, corpo.texto))


@router.post("/respostas", dependencies=[Depends(exigir_token)])
def respostas(corpo: CorpoRespostas) -> dict[str, Any]:
    return _rodar(lambda: est.salvar_respostas(corpo.rascunho_id, corpo.revisao, corpo.valores))


@router.post("/concluir", dependencies=[Depends(exigir_token)])
def concluir(corpo: CorpoRascunho) -> dict[str, Any]:
    return _rodar(lambda: est.concluir(corpo.rascunho_id))


@router.post("/descartar", dependencies=[Depends(exigir_token)])
def descartar(corpo: CorpoDescarte) -> dict[str, Any]:
    return _rodar(lambda: est.descartar(corpo.rascunho_id))
