"""Grava a série dos backtests e o resumo da régua comum.

A série (``market.regua_series``, migration 092) mora só no armazém local:
data, pesos, retorno e proventos de cada período de cada rodada. O resumo
(``market.regua_resumo``, 093) tem uma linha por estratégia, índice e modo,
e é o que cabe no Supabase. Este módulo só monta as linhas e grava na engine
que receber; quem escolhe a engine é o chamador. Nenhum caminho daqui
escreve no Supabase por conta própria.

Sem a tabela (migration não aplicada), ``gravar`` não falha em silêncio:
devolve ``{"gravadas": 0, "motivo": ...}`` e o chamador mantém o JSON.
"""

from __future__ import annotations

import json
import math
from typing import Iterable, Mapping

import pandas as pd
from sqlalchemy import text

from core.regua_portfolio import VERSAO

TABELA_SERIES = "market.regua_series"
TABELA_RESUMO = "market.regua_resumo"

_COLUNAS_SERIES = ("classe", "estrategia", "rodada", "data_inicio", "data_fim",
                   "periodicidade", "retorno", "proventos", "pesos", "caixa",
                   "benchmark_nome", "benchmark_retorno", "modo_disponibilidade",
                   "versao_regua")
_COLUNAS_RESUMO = ("classe", "estrategia", "rodada", "indice", "modo", "periodos",
                   "periodos_por_ano", "retorno_aa", "volatilidade_aa", "queda_maxima",
                   "dy_aa", "indice_retorno_aa", "excesso_aa", "ic_baixo_aa",
                   "ic_alto_aa", "t", "information_ratio", "dsr", "n_variantes",
                   "testavel", "versao_regua")


def _num(v):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _data(v):
    return pd.Timestamp(v).date().isoformat() if v is not None else None


def linha_de_periodo(*, classe: str, estrategia: str, rodada: str, inicio, fim,
                     retorno, periodicidade: str = "mensal", proventos=None,
                     pesos: Mapping | None = None, caixa=None,
                     benchmark_nome: str | None = None, benchmark_retorno=None,
                     modo: str | None = None) -> dict:
    """Uma linha de ``market.regua_series``; NaN vira NULL, nunca zero."""
    if periodicidade not in ("mensal", "anual"):
        raise ValueError(f"periodicidade desconhecida: {periodicidade!r}")
    if pd.Timestamp(fim) < pd.Timestamp(inicio):
        raise ValueError("fim antes do início")
    return {
        "classe": classe, "estrategia": estrategia, "rodada": str(rodada),
        "data_inicio": _data(inicio), "data_fim": _data(fim),
        "periodicidade": periodicidade, "retorno": _num(retorno),
        "proventos": _num(proventos),
        "pesos": json.dumps({str(k): _num(v) for k, v in (pesos or {}).items()},
                            sort_keys=True) if pesos is not None else None,
        "caixa": _num(caixa), "benchmark_nome": benchmark_nome,
        "benchmark_retorno": _num(benchmark_retorno),
        "modo_disponibilidade": modo, "versao_regua": VERSAO,
    }


def _renda_coberta(it: Mapping):
    cob = it.get("cobertura_renda")
    if cob is not None and float(cob) < 1.0 - 1e-9:
        return None
    return it.get("renda_caixa")


def linhas_de_comparacao_b3(payload: Mapping, *, rodada: str) -> list[dict]:
    """Linhas a partir do JSON de ``comparar_estrategias_b3.py --series-saida``.

    ``payload["series"]``: ``{estrategia: [{safra, inicio, fim, pesos, caixa,
    liquido, renda_caixa, equal_weight, ...}]}``. O retorno gravado é o líquido;
    a renda vai em ``proventos`` e o equal-weight em ``benchmark_retorno``.

    ``cobertura_renda`` < 1 (algum papel sem provento ou preço) deixa
    ``proventos`` vazio: a renda renormalizada sobre quem tem dado não passa
    por renda da carteira inteira, e `regua_portfolio.medir` nomeia o período
    sem provento nos limites. JSON antigo, sem o campo, mantém a renda.
    """
    linhas = []
    for estrategia, itens in (payload.get("series") or {}).items():
        for it in itens or []:
            linhas.append(linha_de_periodo(
                classe="b3", estrategia=estrategia, rodada=rodada,
                inicio=it["inicio"], fim=it["fim"], periodicidade="anual",
                retorno=it.get("liquido"), proventos=_renda_coberta(it),
                pesos=it.get("pesos"), caixa=it.get("caixa"),
                benchmark_nome="equal_weight", benchmark_retorno=it.get("equal_weight")))
    return linhas


def linha_de_resumo(medida: Mapping, *, classe: str, estrategia: str, rodada: str,
                    indice: str, modo: str = "nao_filtrado") -> dict | None:
    """Uma linha de ``market.regua_resumo`` a partir de ``regua_portfolio.medir``."""
    if medida.get("status") != "ok":
        return None
    ppa = int(medida.get("periodos_por_ano") or 12)
    car, ind, exc = medida["carteira"], medida["indice"], medida["excesso"]
    ic = exc.get("ic_t") or (None, None)
    dsr = (medida.get("sharpe_deflacionado") or {})
    return {
        "classe": classe, "estrategia": estrategia, "rodada": str(rodada),
        "indice": indice, "modo": modo, "periodos": int(medida["meses"]),
        "periodos_por_ano": ppa,
        "retorno_aa": _num(car.get("retorno_composto_aa")),
        "volatilidade_aa": _num(car.get("volatilidade_aa")),
        "queda_maxima": _num(car.get("queda_maxima")),
        "dy_aa": _num(car.get("dy_realizado_aa")),
        "indice_retorno_aa": _num(ind.get("retorno_composto_aa")),
        "excesso_aa": _num(exc.get("media_aa")),
        "ic_baixo_aa": _num(ic[0] * ppa) if ic[0] is not None else None,
        "ic_alto_aa": _num(ic[1] * ppa) if ic[1] is not None else None,
        "t": _num(exc.get("t")), "information_ratio": _num(exc.get("information_ratio")),
        "dsr": _num(dsr.get("dsr")), "n_variantes": dsr.get("n_variantes"),
        "testavel": bool(exc.get("testavel")), "versao_regua": VERSAO,
    }


def _upsert(engine, tabela: str, colunas: tuple, chave: tuple, linhas: Iterable[dict]) -> dict:
    linhas = [lin for lin in linhas if lin]
    if not linhas:
        return {"gravadas": 0, "motivo": "nada a gravar"}
    with engine.begin() as con:
        if con.execute(text("SELECT to_regclass(:t)"), {"t": tabela}).scalar() is None:
            return {"gravadas": 0, "motivo": f"{tabela} não existe (migration não aplicada)"}
        sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in colunas if c not in chave)
        cast = {"pesos": "CAST(:pesos AS JSONB)"}
        valores = ", ".join(cast.get(c, f":{c}") for c in colunas)
        sql = (f"INSERT INTO {tabela} ({', '.join(colunas)}, medido_em) "
               f"VALUES ({valores}, NOW()) ON CONFLICT ({', '.join(chave)}) "
               f"DO UPDATE SET {sets}, medido_em = NOW()")
        con.execute(text(sql), [{c: lin.get(c) for c in colunas} for lin in linhas])
    return {"gravadas": len(linhas), "motivo": None}


def gravar_series(engine, linhas: Iterable[dict]) -> dict:
    return _upsert(engine, TABELA_SERIES, _COLUNAS_SERIES,
                   ("classe", "estrategia", "rodada", "data_inicio"), linhas)


def gravar_resumo(engine, linhas: Iterable[dict]) -> dict:
    return _upsert(engine, TABELA_RESUMO, _COLUNAS_RESUMO,
                   ("classe", "estrategia", "rodada", "indice", "modo"), linhas)
