"""Rotas da tela Investimentos (etapas 4a a 4f), só GET."""
from fastapi import APIRouter

from api.inteligencia_payload import montar_inteligencia
from api.investimentos_payload import (
    montar_analise_acoes,
    montar_analise_alertas,
    montar_analise_desempenho,
    montar_analise_exterior,
    montar_analise_fiis,
    montar_analise_posicoes,
    montar_analise_stress,
    montar_analise_tesouro,
    montar_analise_valuation_portfolio,
    montar_analise_visao_geral,
    montar_atribuicao,
    montar_base,
    montar_correlacao,
    montar_dashboard,
    montar_dependencias,
    montar_historico,
    montar_macro,
    montar_proventos_ativo,
    montar_risco,
)
from api.ir_payload import montar_ir

router = APIRouter(prefix="/api")


@router.get("/investimentos/base")
def base() -> dict:
    return montar_base()


@router.get("/investimentos/dashboard")
def dashboard() -> dict:
    return montar_dashboard()


@router.get("/investimentos/macro")
def macro() -> dict:
    return montar_macro()


@router.get("/investimentos/dependencias")
def dependencias() -> dict:
    return montar_dependencias()


@router.get("/investimentos/correlacao")
def correlacao() -> dict:
    return montar_correlacao()


@router.get("/investimentos/historico")
def historico() -> dict:
    return montar_historico()


@router.get("/investimentos/historico/proventos-ativo")
def proventos_ativo(situacao: str | None = None, periodo: str | None = None,
                    agrup: str | None = None, ativos: str | None = None) -> dict:
    return montar_proventos_ativo(situacao, periodo, agrup, ativos)


@router.get("/investimentos/risco")
def risco() -> dict:
    return montar_risco()


@router.get("/investimentos/atribuicao")
def atribuicao() -> dict:
    return montar_atribuicao()


@router.get("/investimentos/analise/visao-geral")
def analise_visao_geral() -> dict:
    return montar_analise_visao_geral()


@router.get("/investimentos/analise/stress")
def analise_stress() -> dict:
    return montar_analise_stress()


@router.get("/investimentos/analise/desempenho")
def analise_desempenho(periodo: str | None = None, subaba: str | None = None) -> dict:
    return montar_analise_desempenho(periodo, subaba)


@router.get("/investimentos/analise/posicoes")
def analise_posicoes() -> dict:
    return montar_analise_posicoes()


@router.get("/investimentos/analise/exterior")
def analise_exterior() -> dict:
    return montar_analise_exterior()


@router.get("/investimentos/analise/tesouro")
def analise_tesouro() -> dict:
    return montar_analise_tesouro()


@router.get("/investimentos/analise/acoes")
def analise_acoes() -> dict:
    return montar_analise_acoes()


@router.get("/investimentos/analise/fiis")
def analise_fiis() -> dict:
    return montar_analise_fiis()


@router.get("/investimentos/analise/alertas")
def analise_alertas() -> dict:
    return montar_analise_alertas()


@router.get("/investimentos/analise/valuation-portfolio")
def analise_valuation_portfolio() -> dict:
    return montar_analise_valuation_portfolio()


@router.get("/investimentos/ir")
def imposto_renda(ano: str | None = None) -> dict:
    return montar_ir(ano)


@router.get("/investimentos/inteligencia")
def inteligencia() -> dict:
    return montar_inteligencia()
