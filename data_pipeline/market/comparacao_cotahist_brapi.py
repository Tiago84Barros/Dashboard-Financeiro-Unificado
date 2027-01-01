"""Compara a serie de preco da Brapi com o COTAHIST oficial da B3.

Para que serve
--------------
`market.historical_prices` (a serie que o app le, ~99% Brapi na nuvem) e o
COTAHIST (`market.b3_security_history` e `..._pre2010`, so no armazem local)
descrevem os mesmos papeis. Esta comparacao mede, nos mesmos tickers e datas,
quanto a Brapi difere da fonte oficial -- antes de qualquer decisao de trocar
a fonte da tela.

Cuidados de leitura
-------------------
* O COTAHIST e **bruto** (sem ajuste por provento ou desdobramento). A coluna
  `close` da Brapi pode vir ajustada. Por isso a comparacao separa tres casos:
  igual (ate 0,5%), perto (ate 2%, o tamanho tipico de um provento) e longe
  (fora de 0,5x--2x, o que nenhum provento explica: e erro ou desdobramento).
* Linha da Brapi em dia sem pregao (fim de semana, feriado, "dia 1o do mes")
  nao tem par na mesma data. Ela e comparada tambem com o ultimo pregao
  anterior (`asof`), que e o preco que de fato valia naquele dia.
* Funcao pura: recebe DataFrames, devolve um dicionario. Nao grava nada.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

IGUAL = 0.005
PERTO = 0.02


def _faixas(razao: pd.Series) -> dict[str, Any]:
    razao = razao.replace([np.inf, -np.inf], np.nan).dropna()
    razao = razao[razao > 0]
    n = int(len(razao))
    if n == 0:
        return {"pares": 0}
    desvio = (razao - 1.0).abs()
    return {
        "pares": n,
        "igual_ate_0_5pct": round(float((desvio <= IGUAL).mean()), 4),
        "perto_ate_2pct": round(float((desvio <= PERTO).mean()), 4),
        "longe_fora_0_5x_2x": round(float(((razao < 0.5) | (razao > 2)).mean()), 4),
        "razao_mediana": round(float(razao.median()), 4),
        "razao_p05": round(float(razao.quantile(0.05)), 4),
        "razao_p95": round(float(razao.quantile(0.95)), 4),
    }


def comparar(brapi: pd.DataFrame, cotahist: pd.DataFrame) -> dict[str, Any]:
    """Compara as duas series.

    brapi: colunas ticker, date, close, adjusted_close, volume, source,
        availability_quality.
    cotahist: colunas ticker, trade_date, close_unitario, quantity.
    """
    b = brapi.copy()
    b["date"] = pd.to_datetime(b["date"])
    c = cotahist.copy()
    c["trade_date"] = pd.to_datetime(c["trade_date"])
    c = c.dropna(subset=["close_unitario"])
    c = c[c["close_unitario"] > 0]
    # Um pregao pode trazer o mesmo ticker mais de uma vez (mudanca de ISIN no
    # dia); fica o de maior quantidade negociada.
    c = (c.sort_values("quantity", ascending=False)
          .drop_duplicates(["ticker", "trade_date"])
          .sort_values(["ticker", "trade_date"]))
    pregoes = set(c["trade_date"].unique())

    b = b.sort_values(["ticker", "date"]).reset_index(drop=True)
    anterior = b.groupby("ticker")["close"].shift(1)
    vol = pd.to_numeric(b["volume"], errors="coerce")
    meses = b["date"].dt.to_period("M")
    resumo_brapi = {
        "linhas": int(len(b)),
        "tickers": int(b["ticker"].nunique()),
        "de": b["date"].min().date().isoformat() if len(b) else None,
        "ate": b["date"].max().date().isoformat() if len(b) else None,
        "linhas_por_ticker_mes_mediana": (
            float(b.groupby(["ticker", meses]).size().median()) if len(b) else None),
        "sem_volume": round(float((vol.isna() | (vol == 0)).mean()), 4) if len(b) else None,
        "em_dia_sem_pregao": round(float((~b["date"].isin(pregoes)).mean()), 4) if len(b) else None,
        "preco_repetido_do_registro_anterior": (
            round(float((b["close"] == anterior)[anterior.notna()].mean()), 4)
            if anterior.notna().any() else None),
        "por_qualidade": {str(k): int(v) for k, v in
                          b["availability_quality"].value_counts().items()},
    }

    # Cobertura: para cada ticker presente nas duas fontes, quantos pregoes o
    # COTAHIST tem no mesmo intervalo de datas em que a Brapi tem linhas.
    comuns = sorted(set(b["ticker"]) & set(c["ticker"]))
    janela = b[b["ticker"].isin(comuns)].groupby("ticker")["date"].agg(["min", "max"])
    cj = c[c["ticker"].isin(comuns)].join(janela, on="ticker")
    cj = cj[(cj["trade_date"] >= cj["min"]) & (cj["trade_date"] <= cj["max"])]
    linhas_brapi_comuns = int(b["ticker"].isin(comuns).sum())
    cobertura = {
        "tickers_brapi": int(b["ticker"].nunique()),
        "tickers_tambem_no_cotahist": len(comuns),
        "linhas_brapi_nesses_tickers": linhas_brapi_comuns,
        "pregoes_cotahist_no_mesmo_intervalo": int(len(cj)),
        "multiplo_cotahist_sobre_brapi": (
            round(len(cj) / linhas_brapi_comuns, 2) if linhas_brapi_comuns else None),
    }

    # Mesma data.
    par = b.merge(c, left_on=["ticker", "date"], right_on=["ticker", "trade_date"],
                  how="inner")
    q = pd.to_numeric(par["quantity"], errors="coerce")
    v = pd.to_numeric(par["volume"], errors="coerce")
    com_vol = v.notna() & (v > 0) & q.notna() & (q > 0)
    mesma_data = {
        "close": _faixas(par["close"] / par["close_unitario"]),
        "close_por_qualidade": {
            str(qual): _faixas(g["close"] / g["close_unitario"])
            for qual, g in par.groupby("availability_quality")},
        "adjusted_close": _faixas(par["adjusted_close"] / par["close_unitario"]),
        "volume_igual_a_quantidade": (
            round(float((v[com_vol] == q[com_vol]).mean()), 4) if com_vol.any() else None),
        "volume_ate_1pct_da_quantidade": (
            round(float(((v[com_vol] / q[com_vol] - 1).abs() <= 0.01).mean()), 4)
            if com_vol.any() else None),
    }

    # Ultimo pregao ate a data da linha da Brapi (inclusive).
    bb = b[b["ticker"].isin(comuns)].sort_values("date")
    cc = c[c["ticker"].isin(comuns)][["ticker", "trade_date", "close_unitario"]] \
        .sort_values("trade_date")
    asof = pd.merge_asof(bb, cc, left_on="date", right_on="trade_date", by="ticker",
                         direction="backward", tolerance=pd.Timedelta(days=10))
    por_qualidade = {}
    for qual, grupo in asof.groupby("availability_quality"):
        por_qualidade[str(qual)] = _faixas(grupo["close"] / grupo["close_unitario"])
    ultimo_pregao = {
        "close": _faixas(asof["close"] / asof["close_unitario"]),
        "close_por_qualidade": por_qualidade,
    }

    return {
        "brapi": resumo_brapi,
        "cobertura": cobertura,
        "mesma_data": mesma_data,
        "ultimo_pregao_ate_a_data": ultimo_pregao,
    }
