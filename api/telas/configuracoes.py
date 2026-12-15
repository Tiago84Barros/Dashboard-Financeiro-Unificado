"""Roteador da ⚙️ Configurações (`views/configuracoes.py`): as abas que só leem.

Por ora, as abas 🗺️ Mapa do App, 🎯 Grau de Confiança (a última medição
gravada; o "Medir agora" é um POST à parte), 🧭 Restrições (a fila de lacunas, sem decidir, e o
pedido do atalho do Claude Code de um item),
🔄 Dados de mercado (as fontes do pipeline e o log),
🗄️ Banco de dados (conexão, capacidade e schema) e
📚 Documentação (o texto dos fluxogramas e a Visão geral). O que grava mora
em outros roteadores, atrás do token: a aba Geral em
``api/telas/configuracoes_geral.py``, a Segurança em
``api/telas/configuracoes_seguranca.py`` e os botões de Dados de mercado
(inicializar, rodar o pipeline), de Banco (criar tabelas) e o "Medir agora"
do Grau de Confiança em ``api/telas/configuracoes_acoes.py``, e as importações
em ``api/telas/configuracoes_importacao.py``. As decisões de Restrições seguem
no Streamlit por ora; a decisão de 13/12/2026 é levá-las à web.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from api.configuracoes_payload import (
    NATUREZA_PADRAO,
    SITUACAO_PADRAO,
    FiltroInvalido,
    ItemAusente,
    limpar_cache_restricoes,
    montar_claude_code,
    montar_confianca,
    montar_documentacao,
    montar_mapa,
    montar_restricoes,
    montar_visao_geral,
)
from api.diagnosticos_payload import montar_banco, montar_dados_mercado

router = APIRouter(prefix="/api")


@router.get("/configuracoes/mapa")
def mapa() -> dict:
    return montar_mapa()


@router.get("/configuracoes/confianca")
def confianca() -> dict:
    return montar_confianca()


@router.get("/configuracoes/restricoes")
def restricoes(
    natureza: str = Query(NATUREZA_PADRAO, max_length=80),
    situacao: str = Query(SITUACAO_PADRAO, max_length=80),
    tela: str = Query("Todas", max_length=120),
    busca: str = Query("", max_length=200),
    recarregar: bool = False,
) -> dict:
    # "↻ Recarregar" do Streamlit: relê o log local e o da nuvem, ignorando
    # o cache. Só lê de novo; nada é gravado.
    if recarregar:
        limpar_cache_restricoes()
    try:
        return montar_restricoes(natureza, situacao, tela, busca)
    except FiltroInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/configuracoes/restricoes/claude-code")
def restricoes_claude_code(
    impressao: str = Query(..., pattern=r"^[0-9a-f]{40}$"),
) -> dict:
    """O pedido de correção de um item e os links para o Claude Code. Só lê."""
    try:
        return montar_claude_code(impressao)
    except ItemAusente as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None


@router.get("/configuracoes/documentacao")
def documentacao() -> dict:
    return montar_documentacao()


@router.get("/configuracoes/documentacao/visao-geral")
def documentacao_visao_geral(tema: str = Query("dark", max_length=10)) -> dict:
    try:
        return montar_visao_geral(tema)
    except FiltroInvalido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/configuracoes/dados-mercado")
def dados_mercado() -> dict:
    return montar_dados_mercado()


@router.get("/configuracoes/banco")
def banco() -> dict:
    return montar_banco()
