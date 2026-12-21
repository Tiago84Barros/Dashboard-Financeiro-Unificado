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
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import configuracoes_cnpj as cnpj
from api import configuracoes_csv as csv_
from api import configuracoes_extrato as ext
from api import configuracoes_importacao as imp
from api import configuracoes_investimentos as inv
from api.seguranca_escrita import exigir_token
from api.telas.configuracoes_geral import SEM_DONO

router = APIRouter(prefix="/api/configuracoes/importacao")

T = TypeVar("T")

#: base64 de 5 MB cabe em 7 milhões de caracteres.
Conteudo = Annotated[str, StringConstraints(min_length=1, max_length=7_000_000)]
Nome = Annotated[str, StringConstraints(min_length=1, max_length=255)]
Conta = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]
Banco = Annotated[str, StringConstraints(min_length=1, max_length=64)]
#: Valor em reais: finito e com teto, para nenhum número absurdo chegar ao banco.
Reais = Annotated[float, Field(allow_inf_nan=False, ge=-1e12, le=1e12)]
#: Um extrato de um mês tem centenas de linhas; o teto só barra abuso.
MAX_LINHAS = 5000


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


class Edicao(Corpo):
    """O que a pessoa pode mudar numa linha da prévia, como no Streamlit."""

    descricao: Annotated[str, StringConstraints(max_length=1000)]
    direcao: Literal["entrada", "saida"]
    valor: Reais
    categoria: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class ExtratoPrevia(Corpo):
    banco: Banco
    nome: Nome
    conteudo: Conteudo


class ExtratoEditado(ExtratoPrevia):
    edicoes: Annotated[list[Edicao], Field(min_length=1, max_length=MAX_LINHAS)]
    data_saldo: date | None = None
    valor_saldo: Reais | None = None


class ExtratoConciliacao(ExtratoEditado):
    #: Índices que a pessoa desmarcou. Como as caixas do Streamlit, todo par
    #: proposto nasce marcado; um índice que deixou de ter par (a edição mudou
    #: o valor) não faz mal e é ignorado.
    desmarcar: Annotated[list[Annotated[int, Field(ge=0)]], Field(max_length=MAX_LINHAS)] = []


class ExtratoImportar(ExtratoEditado):
    vincular: Annotated[list[Annotated[int, Field(ge=0)]], Field(max_length=MAX_LINHAS)]
    #: A assinatura da conciliação que a tela mostrou; ``null`` quando ela não veio.
    assinatura: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None


def _edicoes(corpo: ExtratoEditado) -> list[dict]:
    return [e.model_dump() for e in corpo.edicoes]


@router.get("/extrato")
def extrato() -> dict[str, Any]:
    return _rodar(ext.contexto)


@router.post("/extrato/previa", dependencies=[Depends(exigir_token)])
def extrato_previa(corpo: ExtratoPrevia) -> dict[str, Any]:
    return _rodar(lambda: ext.montar_previa(corpo.banco, corpo.nome, corpo.conteudo))


@router.post("/extrato/conciliacao", dependencies=[Depends(exigir_token)])
def extrato_conciliacao(corpo: ExtratoConciliacao) -> dict[str, Any]:
    return _rodar(lambda: ext.montar_conciliacao(
        corpo.banco, corpo.nome, corpo.conteudo, _edicoes(corpo),
        corpo.data_saldo, corpo.valor_saldo, corpo.desmarcar))


@router.post("/extrato/importar", dependencies=[Depends(exigir_token)])
def extrato_importar(corpo: ExtratoImportar) -> dict[str, Any]:
    return _rodar(lambda: ext.importar(
        corpo.banco, corpo.nome, corpo.conteudo, _edicoes(corpo),
        corpo.data_saldo, corpo.valor_saldo, corpo.vincular, corpo.assinatura))


class CnpjPrevia(Corpo):
    nome: Nome
    conteudo: Conteudo


class CnpjConciliacao(CnpjPrevia):
    #: Pares que a pessoa desmarcou (posição do movimento no arquivo).
    desmarcar: Annotated[list[Annotated[int, Field(ge=0)]], Field(max_length=MAX_LINHAS)] = []


class CnpjCategoria(Corpo):
    indice: Annotated[int, Field(ge=0)]
    categoria: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class CnpjImportar(CnpjPrevia):
    categorias: Annotated[list[CnpjCategoria], Field(max_length=MAX_LINHAS)]
    vincular: Annotated[list[Annotated[int, Field(ge=0)]], Field(max_length=MAX_LINHAS)]
    #: Resumo dos pares que a conciliação mostrou; obrigatório, nulo só se ela
    #: não pôde rodar.
    assinatura: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")] | None


@router.get("/cnpj")
def cnpj_contexto() -> dict[str, Any]:
    return _rodar(cnpj.contexto)


@router.post("/cnpj/previa", dependencies=[Depends(exigir_token)])
def cnpj_previa(corpo: CnpjPrevia) -> dict[str, Any]:
    return _rodar(lambda: cnpj.montar_previa(corpo.nome, corpo.conteudo))


@router.post("/cnpj/conciliacao", dependencies=[Depends(exigir_token)])
def cnpj_conciliacao(corpo: CnpjConciliacao) -> dict[str, Any]:
    return _rodar(lambda: cnpj.montar_conciliacao(corpo.nome, corpo.conteudo, corpo.desmarcar))


@router.post("/cnpj/importar", dependencies=[Depends(exigir_token)])
def cnpj_importar(corpo: CnpjImportar) -> dict[str, Any]:
    return _rodar(lambda: cnpj.importar(
        corpo.nome, corpo.conteudo, [c.model_dump() for c in corpo.categorias],
        corpo.vincular, corpo.assinatura))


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


class Arquivo(Corpo):
    nome: Nome
    conteudo: Conteudo


class InvestimentosLote(Corpo):
    #: Qual lote: extratos da B3 (com XP e Rico) ou do Tesouro Direto.
    lote: Literal["b3", "tesouro"]
    arquivos: Annotated[list[Arquivo], Field(min_length=1, max_length=inv.MAX_ARQUIVOS_LOTE)]


class InvestimentosNomad(Corpo):
    arquivos: Annotated[list[Arquivo], Field(min_length=1, max_length=inv.MAX_ARQUIVOS_NOMAD)]


class Recalcular(Corpo):
    #: Refaz todas as posições da carteira: a tela pede confirmação explícita.
    confirmar: Literal[True]


def _pares(arquivos: list[Arquivo]) -> list[tuple[str, str]]:
    return [(a.nome, a.conteudo) for a in arquivos]


@router.get("/investimentos")
def investimentos() -> dict[str, Any]:
    return _rodar(inv.contexto)


@router.post("/investimentos/importar", dependencies=[Depends(exigir_token)])
def investimentos_importar(corpo: InvestimentosLote) -> dict[str, Any]:
    return _rodar(lambda: inv.importar_lote(corpo.lote, _pares(corpo.arquivos)))


@router.post("/investimentos/nomad", dependencies=[Depends(exigir_token)])
def investimentos_nomad(corpo: InvestimentosNomad) -> dict[str, Any]:
    return _rodar(lambda: inv.importar_nomad(_pares(corpo.arquivos)))


@router.post("/investimentos/recalcular", dependencies=[Depends(exigir_token)])
def investimentos_recalcular(corpo: Recalcular) -> dict[str, Any]:
    return _rodar(inv.recalcular)


# ── Importar arquivo (CSV/Excel genérico) ────────────────────────────────────
class ArquivoCsv(Corpo):
    #: Que dado o arquivo traz: receitas e despesas, operações ou proventos.
    tipo: Literal["transacoes", "operacoes", "proventos"]
    nome: Nome
    conteudo: Conteudo


@router.get("/csv")
def csv_contexto() -> dict[str, Any]:
    return _rodar(csv_.contexto)


@router.post("/csv/simular", dependencies=[Depends(exigir_token)])
def csv_simular(corpo: ArquivoCsv) -> dict[str, Any]:
    return _rodar(lambda: csv_.simular(corpo.tipo, corpo.nome, corpo.conteudo))


@router.post("/csv/importar", dependencies=[Depends(exigir_token)])
def csv_importar(corpo: ArquivoCsv) -> dict[str, Any]:
    return _rodar(lambda: csv_.importar(corpo.tipo, corpo.nome, corpo.conteudo))
