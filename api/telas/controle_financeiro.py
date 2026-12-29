"""Roteador do Controle Financeiro (`views/controle_financeiro.py`), abas Dashboard, Análises, Tabelas, Cartão de Crédito e IPCA Pessoal v2. Só leitura.

A aba Casa financiada tem rota própria: ``api/telas/casa_financiada.py``.

Falha da fonte base sobe como ``TelaIndisponivel`` -> 503 (``api.comum``).
Parâmetro de tipo errado ou fora da faixa dá 422 antes de chegar ao montador.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from api.controle_financeiro_payload import (
    STATUS_EXTRATO,
    montar_analises,
    montar_base,
    montar_cartao,
    montar_conciliacao,
    montar_dashboard,
    montar_extratos,
    montar_ipca_pessoal_v2,
    montar_tabelas,
)
from core.controle_financeiro_painel import ANO_TODOS, TIPOS_CONSULTA

router = APIRouter(prefix="/api")


def _invalido(nome: str) -> HTTPException:
    return HTTPException(status_code=422, detail=f"Parâmetro inválido: {nome}.")


def _inteiro_ou_todos(valor: str | None, nome: str, minimo: int, maximo: int) -> int | None:
    """``None`` e "todos" (sem filtro) viram ``None``; inteiro fora da faixa ou texto é 422."""
    if valor is None or valor.strip().lower() == ANO_TODOS:
        return None
    try:
        n = int(valor)
    except ValueError:
        raise _invalido(nome) from None
    if not minimo <= n <= maximo:
        raise _invalido(nome)
    return n


def _inteiro_ou_padrao(valor: str | None, nome: str, minimo: int, maximo: int) -> int | str | None:
    """Ausente = ``None`` (o padrão da tela); "todos" = sem filtro; inteiro fora da faixa ou texto é 422."""
    if valor is None:
        return None
    if valor.strip().lower() == ANO_TODOS:
        return ANO_TODOS
    try:
        n = int(valor)
    except ValueError:
        raise _invalido(nome) from None
    if not minimo <= n <= maximo:
        raise _invalido(nome)
    return n


@router.get("/controle-financeiro/base")
def base() -> dict:
    return montar_base()


@router.get("/controle-financeiro/dashboard")
def dashboard(
    ano: int = Query(..., ge=2000, le=2100),
    mes: int = Query(..., ge=1, le=12),
) -> dict:
    return montar_dashboard(ano, mes)


@router.get("/controle-financeiro/analises")
def analises(
    ano: int = Query(..., ge=2000, le=2100),
    mes: int = Query(..., ge=1, le=12),
    ano_categorias: int | None = Query(None, ge=2000, le=2100),
    ano_cartao: int | None = Query(None, ge=2000, le=2100),
) -> dict:
    return montar_analises(ano, mes, ano_categorias, ano_cartao)


@router.get("/controle-financeiro/tabelas")
def tabelas(
    tipo: str = Query("Todos", max_length=40),
    categoria: str = Query("Todas", max_length=200),
    ano: str | None = Query(None, max_length=10),
    mes: str | None = Query(None, max_length=10),
    dia: str | None = Query(None, max_length=10),
    texto: str = Query("", max_length=200),
    incluir_fatura: bool = False,
) -> dict:
    if tipo not in TIPOS_CONSULTA:
        raise _invalido("tipo")
    # ``ano`` omitido = o mais recente; "todos" = sem filtro (``ANO_TODOS``).
    ano_ok: int | str | None = (ANO_TODOS if ano is not None and ano.strip().lower() == ANO_TODOS
                                else _inteiro_ou_todos(ano, "ano", 2000, 2100))
    return montar_tabelas(
        tipo, categoria, ano_ok, _inteiro_ou_todos(mes, "mes", 1, 12),
        _inteiro_ou_todos(dia, "dia", 1, 31), texto, incluir_fatura)


@router.get("/controle-financeiro/conciliacao")
def conciliacao(
    ano: int = Query(..., ge=2000, le=2100),
    mes: int = Query(..., ge=1, le=12),
) -> dict:
    return montar_conciliacao(ano, mes)


@router.get("/controle-financeiro/extratos")
def extratos(
    status: str = Query("Todos", max_length=20),
    ano: int | None = Query(None, ge=2000, le=2100),
    mes: int | None = Query(None, ge=1, le=12),
    banco: str = Query("Todos", max_length=200),
    direcao: str = Query("Todos", max_length=200),
    categoria: str = Query("Todas", max_length=200),
) -> dict:
    if status not in STATUS_EXTRATO:
        raise _invalido("status")
    return montar_extratos(status, ano, mes, banco, direcao, categoria)


@router.get("/controle-financeiro/cartao")
def cartao(
    ref_ano: int = Query(..., ge=2000, le=2100),
    ref_mes: int = Query(..., ge=1, le=12),
    ano: str | None = Query(None, max_length=10),
    mes: str | None = Query(None, max_length=10),
    final: str = Query("Todos", max_length=200),
    categoria: str = Query("Todas", max_length=200),
    tipo: str = Query("Todos", max_length=200),
    texto: str = Query("", max_length=200),
    parceladas: bool = False,
    valor_minimo: float = Query(0.0, ge=0, allow_inf_nan=False),
) -> dict:
    return montar_cartao(
        ref_ano, ref_mes, _inteiro_ou_padrao(ano, "ano", 2000, 2100),
        _inteiro_ou_padrao(mes, "mes", 1, 12), final, categoria, tipo, texto, parceladas,
        valor_minimo)


@router.get("/controle-financeiro/ipca-pessoal-v2")
def ipca_pessoal_v2() -> dict:
    return montar_ipca_pessoal_v2()
