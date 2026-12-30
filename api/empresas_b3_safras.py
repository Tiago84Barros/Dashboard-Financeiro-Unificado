"""Seção "🗂️ Desempenho safra a safra" da Criação de Portfólio B3 na web.

O mesmo que ``views.portfolio_b3_safras.render_safras`` mostra, lido de
``core.b3_safras_tela``: as safras já fechadas da rota de valor com até 20
empresas, a carteira desta aba, das medições gravadas no repositório.

A API não registra lacuna: o que a tela legada manda para a aba Restrições
(premissas, medição de outra versão, falta de medição) vai em ``detalhes``.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

import core.b3_safras_tela as st_

TITULO = "🗂️ Desempenho safra a safra"
FALHA = "O desempenho safra a safra não pôde ser montado agora."


def _valor(v: Any, casas: int | None) -> Any:
    if v is None or pd.isna(v):
        return None
    return v if casas is None else round(float(v), 4)


def _casas_medida(coluna: str) -> int | None:
    if coluna.endswith(("(%)", "(pp)")):
        return st_._CASAS_TABELA
    # "Safra" é ano: com casas, o navegador escreveria 2.017.
    return 0 if coluna == "Ações" else None


def _tabela(df: pd.DataFrame) -> dict[str, Any]:
    """Colunas e linhas da tabela de safras, na ordem do DataFrame."""
    colunas = [(c, _casas_medida(c)) for c in df.columns]
    return {
        "colunas": [{"chave": c, "rotulo": c, "casas": casas, "ajuda": None}
                    for c, casas in colunas],
        "linhas": [{c: _valor(ln[c], casas) for c, casas in colunas}
                   for ln in df.astype(object).to_dict("records")],
    }


def _topo(medidas: dict, tabela: pd.DataFrame) -> dict[str, Any]:
    resumo = st_.resumo_medido(tabela)
    return {
        "legenda": st_.legenda_tabela_medida(medidas, resumo),
        "cartoes": st_.cartoes_topo_medido(resumo),
        "tabela": _tabela(tabela),
        "rodape": [st_.legenda_colunas_medida()],
    }


def _grafico(medidas: dict) -> dict[str, Any]:
    ordem = [rotulo for _k, rotulo, _c in st_._SERIES_ACUMULADO]
    cores = {rotulo: cor for _k, rotulo, cor in st_._SERIES_ACUMULADO}
    barras = {
        "pontos": [{"safra": int(r["Safra"]), "serie": str(r["Série"]),
                    "valor": round(float(r["Retorno da safra (%)"]), 4)}
                   for r in st_.dados_das_barras_medidas(medidas).to_dict("records")],
        "ordem": ordem, "cores": cores,
        "legenda": st_.legenda_barras_medidas(medidas),
    }
    acum = st_.acumulado_medido(medidas)
    acumulado = None
    if acum["n"]:
        acumulado = {
            "pontos": [{"data": str(r["Data"]), "serie": str(r["Série"]),
                        "valor": round(float(r["Valor de R$ 1"]), 6)}
                       for r in st_.dados_da_curva_acumulada(acum).to_dict("records")],
            "ordem": ordem, "cores": cores,
            "legenda_linha": st_.LEGENDA_LINHA_ACUMULADA,
            "cartoes": st_.cartoes_acumulado(acum, medidas),
            "legenda": st_.legenda_medidas(acum, medidas),
        }
    return {"rotulo_ano": st_._VISAO_ANUAL, "rotulo_acumulado": st_._VISAO_ACUMULADA,
            "barras": barras, "acumulado": acumulado}


def vazia(motivo: str) -> dict[str, Any]:
    """A seção sem número nenhum, só com a frase."""
    return {"titulo": TITULO, "vazio": motivo, "topo": None, "grafico": None}


def secao(detalhes: list[str]) -> dict[str, Any]:
    """A seção inteira, pronta para a tela. ``detalhes`` é o do resultado."""
    medidas = st_._carregar_medidas()
    detalhes.extend(medidas["avisos"])
    tabela = st_.tabela_medida(medidas)
    if tabela.empty:
        detalhes.append("Desempenho safra a safra: a medição gravada da rota de "
                        "valor não está disponível.")
        return vazia(st_.VAZIO_SEM_MEDICAO)
    detalhes.append(st_.premissas_medidas(medidas))
    detalhes.append(st_.TEXTO_SEM_PRECO_MEDIDO)
    return {"titulo": TITULO, "vazio": None, "topo": _topo(medidas, tabela),
            "grafico": _grafico(medidas)}
