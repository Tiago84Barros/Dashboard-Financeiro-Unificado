"""Rotas da tela Empresas B3 (só leitura)."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query, Request

from api.empresas_b3_avaliacao import montar_avaliacao
from api.empresas_b3_carteira20 import montar_carteira20
from api.empresas_b3_criacao import montar_perfil, montar_spec, rodar
from api.empresas_b3_payload import buscar_empresa, montar_empresa, montar_setores
from api.empresas_b3_score import montar_score
from api.empresas_b3_trajetoria import montar_trajetoria
from api.progresso_portfolio import consultar
from api.relatorio_analista import montar as montar_relatorio
from api.tarefa_longa import executar
from api.telas.empresas_americanas import _controles
from core.empresas_por_setor import TAMANHO_PAGINA

router = APIRouter(prefix="/api")


@router.get("/empresas-b3/setores")
def empresas_b3_setores(
    limite: Annotated[int, Query(ge=1, le=10000)] = TAMANHO_PAGINA,
) -> dict:
    """Empresas B3 por setor (só ações); ``limite``: cards visíveis."""
    return montar_setores(limite)


@router.get("/empresas-b3/empresa")
def empresas_b3_busca(busca: Annotated[str, Query(max_length=120)] = "") -> dict:
    """Busca por ticker ou nome: um candidato abre direto, vários viram escolha."""
    return buscar_empresa(busca)


@router.get("/empresas-b3/empresa/{ticker}")
def empresas_b3_empresa(ticker: Annotated[str, Path(max_length=12)]) -> dict:
    """Análise da empresa: cotação, preço, fundamentos e indicadores."""
    return montar_empresa(ticker)


@router.get("/empresas-b3/empresa/{ticker}/score")
def empresas_b3_empresa_score(ticker: Annotated[str, Path(max_length=12)]) -> dict:
    """Score e critérios de avaliação: pontuação contra os pares, selo, radar e dossiê."""
    return montar_score(ticker)


@router.get("/empresas-b3/empresa/{ticker}/relatorio")
def empresas_b3_empresa_relatorio(ticker: Annotated[str, Path(max_length=12)]) -> dict:
    """🧭 Relatório do analista: limite, leituras, tese, riscos, faixas e gatilhos."""
    try:
        return montar_relatorio("b3", ticker)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-b3/criacao")
def empresas_b3_criacao() -> dict:
    """Controles, perfis medidos e textos da aba Criação de Portfólio."""
    return montar_spec()


@router.get("/empresas-b3/criacao/perfil")
def empresas_b3_criacao_perfil(request: Request) -> dict:
    """Selo do perfil e quadro de aprovação para os valores atuais dos controles."""
    try:
        return montar_perfil(_controles(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-b3/criacao/rodar")
def empresas_b3_criacao_rodar(request: Request, acompanhamento: UUID | None = None) -> dict:
    """Gerar portfólio B3 com os controles da query (só leitura: nada é gravado)."""
    try:
        controles = _controles(request)
        controles.pop("acompanhamento", None)
        chave = str(acompanhamento) if acompanhamento else None
        return executar(request, acompanhamento, lambda: rodar(controles, chave))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-b3/criacao/progresso/{chave}")
def progresso_criacao(chave: UUID) -> dict:
    return consultar(str(chave))


@router.get("/empresas-b3/criacao/trajetoria")
def empresas_b3_criacao_trajetoria(
    request: Request,
    execucao: Annotated[str, Query(min_length=32, max_length=32)],
    acompanhamento: UUID | None = None,
) -> dict:
    """Sensibilidade dos pesos da Líder ao histórico macro (só leitura)."""
    try:
        return executar(request, acompanhamento, lambda: montar_trajetoria(execucao))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/empresas-b3/avaliacao")
def empresas_b3_avaliacao() -> dict:
    """Carteira salva, portão na criação, cobertura CVM e cenário macro."""
    return montar_avaliacao()


@router.get("/empresas-b3/carteira20")
def empresas_b3_carteira20() -> dict:
    """Carteira 20: registro, carteira vigente, desempenho, medição e histórico."""
    return montar_carteira20()
