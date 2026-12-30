"""A carteira do estudo para fora do Brasil: três fundos de índice.

O estudo da divisão 30/20/40/10 (28/12/2026) não comprou empresas americanas
uma a uma. Comprou SPY, IEFA e IEMG, com 60%, 20% e 20%. Este módulo monta essa
carteira no formato de ``save_us_portfolio_model``. A tela Streamlit e a web
leem daqui.

Puro: sem Streamlit, sem banco. Fundo de índice não tem balanço próprio, então
não recebe nota de empresa.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

from core.estrategia.carteira_referencia import (
    CLASSE_DO_MERCADO,
    DIVISAO,
    ETFS,
    NOME_ETF,
    etfs_no_total,
)

#: Nome gravado em ``params.metodo`` da carteira-modelo.
METODO_ID = "fundos_indice_estudo_v1"

#: Setor gravado nos itens. É por ele que a leitura reconhece o fundo.
SETOR = "Fundo de índice"

TITULO = "📚 Carteira do estudo: três fundos de índice"

LEGENDA = (
    "Para fora do Brasil, o estudo comprou três fundos de índice (ETFs) no lugar "
    "de empresas escolhidas uma a uma. Cada fundo reúne centenas de empresas."
)

LIMITES: tuple[str, ...] = (
    "A escolha é aceitável, não provada: o estudo não mostrou que ela ganha do "
    "mercado com segurança.",
    "Os fundos são negociados em dólar. O valor em reais sobe e desce com o câmbio.",
    "O resultado do estudo vale só para estes fundos. Não vale para as empresas "
    "escolhidas mais abaixo nesta tela.",
)

#: Cabeçalho das colunas de ``tabela``.
COLUNAS = {"ticker": "Fundo", "nome": "O que reúne", "carteira_pct": "Parte da carteira",
           "patrimonio_pct": "Parte do patrimônio total"}

SALVAR_BOTAO = "💾 Salvar os três fundos como carteira padrão"
SALVAR_AJUDA = (
    "Grava os três fundos como a sua carteira de Empresas Americanas. Ela toma o "
    "lugar da carteira ativa. A anterior fica guardada no histórico."
)

NOTA_CARTAO = ("Os três fundos de índice do estudo da divisão 30/20/40/10. "
               "É uma escolha aceitável, não provada.")

AVISO_IA = (
    "ATENÇÃO: esta carteira tem só fundos de índice (ETFs), escolhidos pelo "
    "estudo da divisão 30/20/40/10. Não são empresas: não têm nota, balanço nem "
    "tese própria. A falta de nota não é defeito nem lacuna do dado."
)


def tabela() -> list[dict[str, Any]]:
    """Ticker, o que o fundo reúne, e a parte dele na carteira e no patrimônio."""
    no_total = dict(etfs_no_total(DIVISAO[CLASSE_DO_MERCADO["us"]]))
    return [{"ticker": t, "nome": NOME_ETF[t], "carteira_pct": float(pct),
             "patrimonio_pct": float(no_total[t])} for t, pct in ETFS]


def secao() -> dict[str, Any]:
    """O bloco pronto para a tela, igual no Streamlit e na web."""
    return {"titulo": TITULO, "legenda": LEGENDA, "colunas": dict(COLUNAS), "tabela": tabela(),
            "limites": list(LIMITES),
            "salvar": {"botao": SALVAR_BOTAO, "ajuda": SALVAR_AJUDA}}


def payload(hoje: date | None = None) -> dict[str, Any]:
    """Itens, parâmetros, métricas e nome para ``save_us_portfolio_model``."""
    ano = (hoje or date.today()).year
    return {
        "items": [{"symbol": t, "name": NOME_ETF[t], "sector_group": SETOR,
                   "industry_group": NOME_ETF[t], "weight": pct / 100}
                  for t, pct in ETFS],
        "params": {"metodo": METODO_ID, "ano_compra": ano},
        "metrics": {"num_items": len(ETFS)},
        "name": f"Fundos de índice do estudo {ano}",
    }


def e_do_estudo(model: Mapping[str, Any] | None) -> bool:
    """A carteira salva é a dos três fundos?"""
    params = (model or {}).get("params_json")
    return isinstance(params, Mapping) and params.get("metodo") == METODO_ID
