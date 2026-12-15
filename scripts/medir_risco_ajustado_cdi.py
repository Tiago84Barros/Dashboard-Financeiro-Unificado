"""Mede Sortino (principal) e Sharpe (apoio) contra o CDI, com IC por bootstrap.

Só lê: o armazém local (backtest de FIIs) ou um CSV, e o CDI publicado
(``core.rentabilidade.ler_cdi_publicado``). Não grava em banco nenhum.

Uso:
    # rodada do backtest de FIIs (padrão: a mais nova) contra o CDI e o IFIX
    python scripts/medir_risco_ajustado_cdi.py fii [--run 71] [--desde 2026-08-01]

    # qualquer série mensal pós-custos: CSV com colunas data,retorno[,referencia]
    python scripts/medir_risco_ajustado_cdi.py csv caminho.csv

Convenções:
- retorno datado D = retorno do mês que termina em D (o do backtest de FIIs,
  ``data_pipeline/market/fii_pit.py``); o CDI do período é o composto em
  (data anterior, D].
- o backtest de FIIs grava ``portfolio_return`` líquido de custo e IR; o
  ``benchmark_return`` (IFIX) é bruto, o que favorece a referência.
- ``--desde`` corta a série para medir só o trecho fora da amostra (depois da
  data em que a metodologia foi escolhida). Medir a série inteira de um
  backtest cuja regra foi escolhida olhando para ela NÃO é fora da amostra.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.rentabilidade import ler_cdi_publicado  # noqa: E402
from core.risco_ajustado_cdi import (  # noqa: E402
    bootstrap_estacionario,
    cdi_por_periodo,
    excesso_sobre_cdi,
    sharpe,
    sortino,
)

# Série mensal: intervalo entre datas maior que isto é um mês faltando.
INTERVALO_MAX_DIAS = 45


def _anual(r: pd.Series) -> float:
    """Retorno composto anualizado; mês sem dado devolve NaN, nunca vira zero."""
    if not len(r) or r.isna().any():
        return float("nan")
    return float((1 + r).prod() ** (12 / len(r)) - 1)


def medir(retorno: pd.Series, referencia: pd.Series | None, *, reamostras: int,
          rotulo_ref: str = "referência") -> None:
    """Mede carteira (e referência) contra o CDI numa amostra comum declarada.

    Entram só as datas com retorno, CDI do intervalo inteiro e, havendo
    referência, retorno da referência. Data recusada é contada e impressa.
    """
    retorno = retorno.sort_index()
    cdi = cdi_por_periodo(ler_cdi_publicado(), retorno.index,
                          intervalo_max_dias=INTERVALO_MAX_DIAS)
    if cdi.isna().all():
        raise SystemExit("CDI publicado vazio ou sem cobertura: nada medido.")
    validas = retorno.notna() & cdi.reindex(retorno.index).notna()
    if referencia is not None:
        validas &= referencia.reindex(retorno.index).notna()
    fora = int((~validas).sum())
    if fora:
        print(f"datas fora da amostra comum (sem retorno, CDI do intervalo inteiro"
              f"{' ou referência' if referencia is not None else ''}, ou depois de um mês faltando): {fora}")
    retorno = retorno[validas]
    if len(retorno) < 2:
        raise SystemExit("menos de 2 períodos com dado completo: nada medido.")
    ex = excesso_sobre_cdi(retorno, cdi)
    print(f"períodos: {len(ex)} ({ex.index.min().date()} a {ex.index.max().date()})")
    print(f"ao ano: carteira {_anual(retorno.loc[ex.index]):.2%} | CDI {_anual(cdi.loc[ex.index]):.2%}"
          + (f" | {rotulo_ref} {_anual(referencia.loc[ex.index]):.2%}" if referencia is not None else ""))
    series = [("carteira", ex)]
    if referencia is not None:
        series.append((rotulo_ref, excesso_sobre_cdi(referencia.loc[ex.index], cdi)))
    for nome, s in series:
        so = bootstrap_estacionario(sortino, s.values, reamostras=reamostras)
        sh = bootstrap_estacionario(sharpe, s.values, reamostras=reamostras)
        print(f"{nome:>12}: Sortino {so.estimativa:+.3f} IC95 [{so.inferior:+.3f}; {so.superior:+.3f}]"
              f" P(<=0) {so.prob_menor_ou_igual_zero:.3f} | Sharpe {sh.estimativa:+.3f}"
              f" [{sh.inferior:+.3f}; {sh.superior:+.3f}]")
    if referencia is not None:
        er = series[1][1]
        par = pd.concat({"c": ex, "r": er}, axis=1).dropna()
        d = bootstrap_estacionario(lambda a, b: sortino(a) - sortino(b),
                                   par["c"].values, par["r"].values, reamostras=reamostras)
        print(f"  diferença de Sortino carteira - {rotulo_ref}: {d.estimativa:+.3f}"
              f" IC95 [{d.inferior:+.3f}; {d.superior:+.3f}] P(<=0) {d.prob_menor_ou_igual_zero:.3f}")
    por_ano = ex.groupby(ex.index.year).mean()
    print("excesso médio mensal por ano:",
          ", ".join(f"{a}: {v:+.2%}" for a, v in por_ano.items()))


def rotulo_do_benchmark(nome: str | None) -> str:
    """Rótulo da referência pelo benchmark gravado na rodada.

    Só ``IFIX_official`` vira "IFIX"; um substituto (XFIX11, mediana do
    universo) aparece com o próprio nome, nunca como IFIX.
    """
    if nome == "IFIX_official":
        return "IFIX"
    return f"{nome or 'benchmark desconhecido'} (não é o IFIX oficial)"


def _fii(args) -> None:
    import sqlalchemy as sa

    from scripts.publish_fii_selection_from_local import _warehouse_url
    eng = sa.create_engine(_warehouse_url())
    try:
        with eng.connect() as c:
            run = args.run or c.execute(sa.text(
                "SELECT max(backtest_run_id) FROM market.fii_backtest_periods")).scalar()
            bench = c.execute(sa.text(
                "SELECT benchmark_name FROM market.fii_backtest_runs WHERE id = :r"),
                {"r": run}).scalar()
            linhas = c.execute(sa.text(
                "SELECT execution_date, portfolio_return, benchmark_return "
                "FROM market.fii_backtest_periods WHERE backtest_run_id = :r "
                "ORDER BY execution_date"), {"r": run}).fetchall()
    finally:
        eng.dispose()
    if not linhas:
        raise SystemExit(f"rodada {run} sem períodos no armazém.")
    p = pd.DataFrame(linhas, columns=["data", "ret", "ref"])
    p["data"] = pd.to_datetime(p["data"])
    p = p.set_index("data").astype(float)
    if args.desde:
        p = p[p.index >= pd.Timestamp(args.desde)]
    rotulo = rotulo_do_benchmark(bench)
    print(f"backtest de FIIs, rodada {run}; referência: {rotulo}")
    medir(p["ret"], p["ref"], reamostras=args.reamostras, rotulo_ref=rotulo)


def _csv(args) -> None:
    p = pd.read_csv(args.caminho, parse_dates=["data"]).set_index("data")
    if args.desde:
        p = p[p.index >= pd.Timestamp(args.desde)]
    ref = p["referencia"].astype(float) if "referencia" in p else None
    medir(p["retorno"].astype(float), ref, reamostras=args.reamostras)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="fonte", required=True)
    f = sub.add_parser("fii")
    f.add_argument("--run", type=int)
    c = sub.add_parser("csv")
    c.add_argument("caminho")
    for s in (f, c):
        s.add_argument("--desde")
        s.add_argument("--reamostras", type=int, default=5000)
    args = ap.parse_args(argv)
    (_fii if args.fonte == "fii" else _csv)(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
