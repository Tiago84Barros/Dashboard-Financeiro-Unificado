"""Retorno ajustado ao risco contra o CDI: Sortino (principal) e Sharpe (apoio).

Módulo puro, sem banco. Recebe séries de retorno por período (já líquidas de
custos, como as do backtest) e o CDI diário publicado (% ao dia, como devolve
``core.rentabilidade.ler_cdi_publicado``), e mede:

- ``cdi_por_periodo``: CDI composto entre datas de corte (um retorno datado D
  cobre o intervalo (data anterior, D]).
- ``excesso_sobre_cdi``: retorno do período menos o CDI do mesmo período.
- ``sortino`` / ``sharpe``: anualizados por sqrt(periodos_por_ano). O Sortino
  usa a semidesvio abaixo de zero sobre TODAS as observações (alvo = CDI).
- ``bootstrap_estacionario``: intervalo de confiança por bootstrap de blocos de
  tamanho geométrico (Politis & Romano, 1994), que preserva a autocorrelação de
  séries mensais. Com duas séries, reamostra os MESMOS índices nas duas
  (bootstrap pareado), para medir a diferença entre carteira e referência.

O que este módulo não faz: escolher a carteira, cobrar custo ou IR. Ele mede o
que recebe; quem chama responde pela série estar fora da amostra e pós-custos.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable, Mapping, Sequence

import numpy as np
import pandas as pd

__all__ = [
    "cdi_por_periodo",
    "excesso_sobre_cdi",
    "sortino",
    "sharpe",
    "bootstrap_estacionario",
    "IntervaloBootstrap",
]


def cdi_por_periodo(cdi_diario: Mapping[date, float], datas_corte: Sequence, *,
                    lacuna_max_dias: int = 7,
                    intervalo_max_dias: int | None = None) -> pd.Series:
    """CDI composto em cada intervalo (corte anterior, corte].

    ``cdi_diario`` está em % ao dia. O primeiro corte usa o mês-calendário que
    termina nele quando não há corte anterior (série mensal); para séries de
    outra periodicidade, passe também a data inicial como primeiro corte e
    descarte o primeiro valor.

    Intervalo que o CDI publicado não cobre por inteiro vira NaN, nunca zero
    nem composto parcial: sem nenhum dia, ou com mais de ``lacuna_max_dias``
    corridos sem CDI (contando do início e até o fim do intervalo; feriado
    prolongado com fim de semana cabe em 7). ``intervalo_max_dias`` recusa
    intervalo mais longo que um período (ex.: 45 numa série mensal), para que
    um mês faltando na série de retornos não faça o mês seguinte descontar
    dois meses de CDI.
    """
    serie = pd.Series([float(v) for v in cdi_diario.values()],
                      index=pd.DatetimeIndex([pd.Timestamp(k) for k in cdi_diario]),
                      dtype=float).sort_index()
    cortes = [pd.Timestamp(d) for d in datas_corte]
    saida: dict[pd.Timestamp, float] = {}
    for i, fim in enumerate(cortes):
        inicio = cortes[i - 1] if i > 0 else (fim - pd.offsets.MonthEnd(1))
        janela = serie[(serie.index > inicio) & (serie.index <= fim)]
        if janela.empty or (intervalo_max_dias is not None
                            and (fim - inicio).days > intervalo_max_dias):
            saida[fim] = float("nan")
            continue
        pontos = pd.DatetimeIndex([inicio]).append(janela.index).append(pd.DatetimeIndex([fim]))
        if (pontos[1:] - pontos[:-1]).days.max() > lacuna_max_dias:
            saida[fim] = float("nan")
            continue
        saida[fim] = float(np.expm1(np.log(1.0 + janela / 100.0).sum()))
    return pd.Series(saida, dtype=float)


def excesso_sobre_cdi(retornos: pd.Series, cdi: pd.Series) -> pd.Series:
    """Retorno menos CDI, alinhado pela data. Datas sem CDI saem da série."""
    r = pd.Series(retornos, dtype=float)
    r.index = pd.to_datetime(r.index)
    c = pd.Series(cdi, dtype=float)
    c.index = pd.to_datetime(c.index)
    alinhado = pd.concat({"r": r, "c": c}, axis=1, join="inner").dropna()
    return alinhado["r"] - alinhado["c"]


def _arr(x) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    return a[np.isfinite(a)]


def sortino(excesso, periodos_por_ano: int = 12) -> float:
    """Média do excesso sobre o semidesvio abaixo de zero, anualizado.

    Semidesvio = sqrt(média(min(x, 0)^2)) sobre todas as observações. Sem
    nenhum período negativo o índice não é definido: devolve NaN (e não
    infinito), para não premiar série curta demais.
    """
    a = _arr(excesso)
    if a.size < 2:
        return float("nan")
    semidesvio = float(np.sqrt(np.mean(np.minimum(a, 0.0) ** 2)))
    if semidesvio <= 0:
        return float("nan")
    return float(a.mean() / semidesvio * np.sqrt(periodos_por_ano))


def sharpe(excesso, periodos_por_ano: int = 12) -> float:
    """Média do excesso sobre o desvio-padrão amostral, anualizado."""
    a = _arr(excesso)
    if a.size < 2:
        return float("nan")
    dp = float(a.std(ddof=1))
    if dp <= 0:
        return float("nan")
    return float(a.mean() / dp * np.sqrt(periodos_por_ano))


@dataclass(frozen=True)
class IntervaloBootstrap:
    estimativa: float
    inferior: float
    superior: float
    nivel: float
    reamostras_validas: int
    bloco_medio: float
    prob_menor_ou_igual_zero: float

    @property
    def exclui_zero(self) -> bool:
        return bool(np.isfinite(self.inferior) and np.isfinite(self.superior)
                    and (self.inferior > 0 or self.superior < 0))


def _indices_estacionarios(n: int, bloco_medio: float, rng: np.random.Generator) -> np.ndarray:
    p = 1.0 / max(float(bloco_medio), 1.0)
    idx = np.empty(n, dtype=int)
    idx[0] = rng.integers(n)
    novos = rng.random(n) < p
    inicios = rng.integers(n, size=n)
    for t in range(1, n):
        idx[t] = inicios[t] if novos[t] else (idx[t - 1] + 1) % n
    return idx


def bootstrap_estacionario(
    estatistica: Callable[..., float],
    *series,
    reamostras: int = 5000,
    bloco_medio: float = 6.0,
    nivel: float = 0.95,
    semente: int = 20261214,
) -> IntervaloBootstrap:
    """IC percentil por bootstrap estacionário.

    ``series`` são arrays do mesmo tamanho, já alinhados; os mesmos índices são
    reamostrados em todas (pareado). ``estatistica(*amostras)`` devolve um
    número; reamostras que dão NaN são descartadas e contadas.
    """
    if not series:
        raise ValueError("bootstrap_estacionario precisa de ao menos uma série")
    arrays = [np.asarray(s, dtype=float) for s in series]
    n = arrays[0].size
    if n == 0:
        raise ValueError("bootstrap_estacionario recebeu série vazia: nada a medir")
    if any(a.size != n for a in arrays):
        raise ValueError("séries do bootstrap pareado com tamanhos diferentes")
    if any(not np.all(np.isfinite(a)) for a in arrays):
        raise ValueError("séries do bootstrap com NaN: alinhe e limpe antes")
    estimativa = float(estatistica(*arrays))
    rng = np.random.default_rng(semente)
    valores = []
    for _ in range(int(reamostras)):
        idx = _indices_estacionarios(n, bloco_medio, rng)
        v = float(estatistica(*[a[idx] for a in arrays]))
        if np.isfinite(v):
            valores.append(v)
    if not valores:
        nan = float("nan")
        return IntervaloBootstrap(estimativa, nan, nan, nivel, 0, bloco_medio, nan)
    v = np.asarray(valores)
    alfa = (1.0 - nivel) / 2.0
    return IntervaloBootstrap(
        estimativa=estimativa,
        inferior=float(np.quantile(v, alfa)),
        superior=float(np.quantile(v, 1.0 - alfa)),
        nivel=nivel,
        reamostras_validas=int(v.size),
        bloco_medio=float(bloco_medio),
        prob_menor_ou_igual_zero=float(np.mean(v <= 0)),
    )
