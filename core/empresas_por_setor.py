"""Empresas por Setor (vitrines EUA e B3): busca e grade de setores, sem Streamlit.

Regra única para as duas telas que mostram a lista de empresas: o Streamlit
(``views/empresas_americanas.py`` e ``design.market_companies.render_sector_grid``)
e a API da web (``api/empresas_americanas_payload.py``) chamam estas funções.

- ``resolver_busca`` decide o que a busca mostra: a análise direto (ticker exato
  ou nome que aponta uma única empresa), os cards filtrados ou, quando nada
  casou literalmente, os nomes parecidos.
- ``ordenar_empresas`` e ``grupos_por_setor`` montam a grade: setores em ordem
  alfabética, sem setor por último, até ``limite`` cards, com o total de cada
  setor contado na lista inteira.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from core.busca_empresa import buscar_empresas
from core.market_companies import filter_market_companies

ROTULO_SEM_SETOR = "Sem classificação setorial"
TAMANHO_PAGINA = 160
SEM_RESULTADO = "Nenhuma empresa encontrada para o filtro atual."
NOTA_PARECIDOS = "Nenhuma correspondência exata — mostrando nomes parecidos."
COLUNAS_CARD = ("ticker", "company_name", "sector", "industry", "card_tag", "logo_url")
# Último caractere do plano básico: joga quem não tem setor para o fim da ordem.
_FIM_DA_ORDEM = "￿"


def resolver_busca(companies: pd.DataFrame, query: str) -> dict[str, Any]:
    """O que a busca ``query`` mostra sobre ``companies`` (já normalizado).

    Devolve ``empresas`` (o quadro filtrado), ``abrir`` (ticker que vai direto
    para a análise, ou ``None``) e ``parecidos`` (``True`` quando a lista são
    os nomes parecidos, não uma correspondência literal).

    Ticker exato ou nome que aponta uma única empresa abre a análise direto. O
    filtro de cards também casa setor/indústria; só pula para a análise quando
    ele concorda que sobrou uma empresa só — "software" não pode sumir com o
    setor inteiro por casar o nome de uma empresa.
    """
    if not query:
        return {"empresas": companies, "abrir": None, "parecidos": False}
    candidatos = buscar_empresas(query, companies, col_ticker="ticker",
                                 col_nome="company_name")
    filtradas = filter_market_companies(companies, query)
    exato = query.strip().upper() in set(companies["ticker"])
    abrir = None
    if exato or (len(candidatos) == 1 and len(filtradas) == 1
                 and filtradas["ticker"].iloc[0] == candidatos[0][0]):
        abrir = candidatos[0][0]
    parecidos = False
    if filtradas.empty and candidatos:
        # Nada casou literalmente, mas a busca aproximada achou (erro de
        # digitação no nome): mostra esses cards em vez de grade vazia.
        alvo = {tk for tk, _ in candidatos}
        filtradas = companies[companies["ticker"].isin(alvo)].reset_index(drop=True)
        parecidos = True
    return {"empresas": filtradas, "abrir": abrir, "parecidos": parecidos}


def ordenar_empresas(companies: pd.DataFrame) -> pd.DataFrame:
    """Cópia com as colunas do card garantidas, ordenada por setor, indústria e ticker."""
    df = companies.copy()
    for col in COLUNAS_CARD:
        if col not in df:
            df[col] = ""
    df["_sector_sort"] = df["sector"].fillna("").astype(str).str.strip()
    df["_sector_sort"] = df["_sector_sort"].where(df["_sector_sort"] != "", _FIM_DA_ORDEM)
    return df.sort_values(["_sector_sort", "industry", "ticker"], kind="stable")


def card(row: pd.Series) -> dict[str, str]:
    """Os textos de um card: ticker, nome (até 28 letras), etiqueta e logo."""
    ticker = str(row["ticker"])
    return {
        "ticker": ticker,
        "nome": str(row["company_name"] or ticker)[:28],
        "tag": str(row["card_tag"] or row["industry"] or "—"),
        "logo": str(row["logo_url"] or ""),
    }


def grupos_por_setor(df: pd.DataFrame, limite: int,
                     rotulo_sem_setor: str = ROTULO_SEM_SETOR) -> list[dict[str, Any]]:
    """Setores dos ``limite`` primeiros cards de ``df`` (já ordenado).

    Cada grupo traz ``titulo``, ``classificado``, ``total`` (contado na lista
    inteira, não só nos cards visíveis) e ``empresas`` (as linhas, na ordem).
    """
    visivel = df.head(limite)
    totais = df.groupby("sector", dropna=False)["ticker"].size().to_dict()
    grupos: list[dict[str, Any]] = []
    for setor, grupo in visivel.groupby("sector", sort=False, dropna=False):
        texto = str(setor).strip() if pd.notna(setor) else ""
        classificado = bool(texto)
        grupos.append({
            "titulo": texto if classificado else rotulo_sem_setor,
            "classificado": classificado,
            "total": int(totais.get(setor, len(grupo))),
            "empresas": grupo.reset_index(drop=True),
        })
    return grupos


def rotulo_total(total: int) -> str:
    """"1 empresa" / "N empresas"."""
    return f"{total} {'empresa' if total == 1 else 'empresas'}"
