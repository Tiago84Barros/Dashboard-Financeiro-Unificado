"""Rotas da tela Empresas Americanas (só leitura)."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query, Request

from api.empresas_americanas_avaliacao import montar_avaliacao
from api.empresas_americanas_criacao import montar_perfil, montar_spec, rodar
from api.empresas_americanas_dossie import montar_dossie
from api.empresas_americanas_payload import (
    buscar_empresa,
    montar_empresa,
    montar_setores,
)
from api.empresas_americanas_trajetoria import montar_trajetoria
from api.empresas_americanas_validacao import montar_validacao
from api.progresso_portfolio import acompanhar, consultar
from api.relatorio_analista import montar as montar_relatorio
from api.tarefa_longa import executar
from core.empresas_por_setor import TAMANHO_PAGINA

router = APIRouter(prefix="/api")


@router.get("/empresas-americanas/setores")
def empresas_americanas_setores(
    busca: Annotated[str, Query(max_length=120)] = "",
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA,
) -> dict:
    """Empresas por setor. ``busca``: ticker, nome ou setor; ``limite``: cards visíveis."""
    return montar_setores(busca, limite)


@router.get("/empresas-americanas/empresa")
def empresas_americanas_busca(busca: Annotated[str, Query(max_length=120)] = "") -> dict:
    """Botão Analisar: ticker ou nome; um candidato abre direto, vários viram escolha."""
    return buscar_empresa(busca)


@router.get("/empresas-americanas/empresa/{symbol}")
def empresas_americanas_empresa(symbol: Annotated[str, Path(max_length=12)]) -> dict:
    """Análise de uma empresa americana do universo pontuado."""
    return montar_empresa(symbol)


@router.get("/empresas-americanas/empresa/{symbol}/dossie")
def empresas_americanas_dossie(symbol: Annotated[str, Path(max_length=12)]) -> dict:
    """Dossiê da empresa: classificação, bandeiras, tese e condições de invalidação."""
    return montar_dossie(symbol)


@router.get("/empresas-americanas/empresa/{symbol}/relatorio")
def empresas_americanas_relatorio(symbol: Annotated[str, Path(max_length=12)]) -> dict:
    """🧭 Relatório do analista: limite, leituras, tese, riscos, faixas e gatilhos."""
    try:
        return montar_relatorio("us", symbol)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


# Valor de controle: opção, número ou lógico; nada maior que isto é válido.
_TAMANHO_MAX_VALOR = 40


def _controles(request: Request) -> dict[str, str]:
    """Os controles da criação vindos da query; chave repetida ou valor longo é 422."""
    brutos: dict[str, str] = {}
    for chave, valor in request.query_params.multi_items():
        if chave in brutos:
            raise HTTPException(status_code=422, detail=f"controle repetido: {chave}")
        if len(valor) > _TAMANHO_MAX_VALOR:
            raise HTTPException(status_code=422, detail=f"{chave}: valor longo demais")
        brutos[chave] = valor
    return brutos


@router.get("/empresas-americanas/criacao")
def empresas_americanas_criacao() -> dict:
    """Controles, perfis medidos e textos da aba Criação de Portfólio."""
    return montar_spec()


@router.get("/empresas-americanas/criacao/perfil")
def empresas_americanas_criacao_perfil(request: Request) -> dict:
    """Selo e alertas do perfil para os valores atuais dos controles."""
    try:
        return montar_perfil(_controles(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-americanas/criacao/rodar")
def empresas_americanas_criacao_rodar(request: Request, acompanhamento: UUID | None = None) -> dict:
    """Roda a criação com os controles da query (só leitura: nada é gravado)."""
    try:
        controles = _controles(request)
        controles.pop("acompanhamento", None)

        def criar() -> dict:
            with acompanhar(acompanhamento, "us", "Carregando empresas americanas") as progresso:
                resultado = rodar(controles)
                if resultado.get("resumo") and resultado.get("execucao"):
                    progresso.concluir()
                return resultado

        return executar(request, acompanhamento, criar)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-americanas/criacao/progresso/{chave}")
def progresso_criacao(chave: UUID) -> dict:
    return consultar(str(chave))


@router.get("/empresas-americanas/criacao/validacao")
def empresas_americanas_criacao_validacao(request: Request,
                                          acompanhamento: UUID | None = None) -> dict:
    """Validação histórica (backtest PIT) com Top N, ponderação e benchmark da query."""
    try:
        controles = _controles(request)
        controles.pop("acompanhamento", None)
        return executar(request, acompanhamento, lambda: montar_validacao(controles))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-americanas/criacao/trajetoria")
def empresas_americanas_criacao_trajetoria(request: Request,
                                           acompanhamento: UUID | None = None) -> dict:
    """Sensibilidade dos pesos ao histórico macro para os controles da query."""
    try:
        controles = _controles(request)
        controles.pop("acompanhamento", None)
        return executar(request, acompanhamento, lambda: montar_trajetoria(controles))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-americanas/avaliacao")
def empresas_americanas_avaliacao(request: Request) -> dict:
    """Avaliação da carteira salva no cenário macro da query (vazio = observado)."""
    try:
        return montar_avaliacao(_controles(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
