"""Por que a carteira de FIIs perde para o IFIX? Três hipóteses, cada uma com teste.

Só lê o armazém local (``market.fii_backtest_*`` e os retornos mensais que o
próprio backtest monta, ``data_pipeline.market.fii_pit``). Não grava nada.

Hipóteses (cada uma tenta ser refutada pelo teste que a acompanha):

H1. A escolha dos fundos não ganha do IFIX nem antes de custo e IR.
    Teste: retorno BRUTO das posições gravadas (peso x retorno do mês de
    execução) menos o IFIX, com IC por bootstrap estacionário pareado.
H2. Os pesos do otimizador não acrescentam nada aos fundos escolhidos.
    Teste: os MESMOS fundos de cada decisão com peso igual, contra os pesos
    gravados e contra o IFIX.
H3. A perda líquida é só giro: girar menos fecharia a distância.
    Teste: seguir as decisões gravadas, mas rebalancear só a cada k meses,
    deixando os pesos derivarem entre um rebalanceamento e outro; custo
    (corretagem + slippage do run) cobrado sobre o giro de fato, com a
    convenção do backtest (``core.fii_validation``): giro de mão única x
    custo, uma vez só.
    O IR não entra neste teste (o rastreador de IR do backtest precisa da
    separação preço/provento por lote): o resultado é "após custos", não
    líquido de IR, e por isso favorece o rebalanceamento menos frequente.
H4. O índice bruto não é investível; contra o fundo que replica o IFIX
    (XFIX11, com taxa e erro de réplica já no preço) a carteira empataria.
    Teste: retorno do XFIX11 por período, do preço de fechamento do COTAHIST
    no último pregão até cada corte. O fundo reinveste os proventos, então o
    preço é o retorno total (conferido pela correlação com o IFIX). Compara a
    carteira líquida (custo e IR) com o fundo e mede o Sortino contra o CDI.

Uso:
    python scripts/estudo_fii_contra_ifix.py [--run 71] [--reamostras 3000]

O IFIX do backtest é o índice bruto (``b3_official_ifix``): ninguém o compra
sem custo. A comparação favorece o índice, o que vale para as três hipóteses.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

FUNDO_DO_IFIX = "XFIX11"
# Série mensal: corte a mais que isto do anterior vem depois de um mês faltando.
INTERVALO_MAX_DIAS = 45

from core.risco_ajustado_cdi import (  # noqa: E402
    IntervaloBootstrap,
    bootstrap_estacionario,
)


def retorno_das_posicoes(pesos: pd.Series, retornos_do_mes: pd.Series, *,
                         peso_igual: bool = False) -> float:
    """Retorno do mês de uma carteira. Fundo sem retorno no mês rende zero.

    Rende zero, e não sai da conta: tirar o fundo e renormalizar os outros
    daria a ele o retorno médio dos que sobraram.
    """
    w = pesos[pesos > 0].astype(float)
    if w.empty:
        return float("nan")
    w = pd.Series(1.0, index=w.index) if peso_igual else w
    w = w / w.sum()
    r = retornos_do_mes.reindex(w.index).astype(float).fillna(0.0)
    return float((w * r).sum())


def giro(anterior: pd.Series, alvo: pd.Series) -> float:
    """Giro de mão única: metade da soma das diferenças absolutas de peso."""
    idx = anterior.index.union(alvo.index)
    return float((alvo.reindex(idx, fill_value=0.0)
                  - anterior.reindex(idx, fill_value=0.0)).abs().sum() / 2.0)


def completar_meses(decisoes: list[tuple[pd.Timestamp, pd.Series]]
                    ) -> list[tuple[pd.Timestamp, pd.Series]]:
    """Insere os fins de mês que a rodada omitiu, com alvo vazio (manter).

    ``robust_optimizer_point_in_time_backtest`` pula decisão sem insumo. Sem
    a grade completa, o simulador não deriva os pesos no mês pulado e
    ``a_cada`` contaria observações gravadas, não meses.
    """
    saida: list[tuple[pd.Timestamp, pd.Series]] = []
    for data, alvo in decisoes:
        data = pd.Timestamp(data)
        if saida:
            for faltando in pd.date_range(saida[-1][0], data, freq="ME")[1:]:
                if faltando < data:
                    saida.append((faltando, pd.Series(dtype=float)))
        saida.append((data, alvo))
    return saida


def simular_rebalanceamento(decisoes: list[tuple[pd.Timestamp, pd.Series]],
                            retornos: pd.DataFrame, *, a_cada: int,
                            custo: float) -> pd.DataFrame:
    """Segue as decisões, mas só rebalanceia a cada ``a_cada`` meses.

    ``decisoes``: lista ordenada de (data de execução, pesos-alvo). Pesos-alvo
    vazios (período em caixa no backtest) mantêm a carteira atual. Entre
    rebalanceamentos os pesos derivam com o retorno de cada fundo. O custo é
    ``custo`` x giro de mão única, a mesma conta do backtest de FIIs
    (``core.fii_validation``: ``gross - turn * (transaction_cost + slippage)``,
    com giro 1,0 na entrada inicial). Mês que a rodada omitiu entra na grade
    com alvo vazio (``completar_meses``): os pesos derivam com o retorno dele.
    """
    if a_cada < 1:
        raise ValueError("a_cada precisa ser >= 1")
    atual = pd.Series(dtype=float)
    linhas = []
    for i, (data, alvo) in enumerate(completar_meses(decisoes)):
        g = 0.0
        alvo = alvo[alvo > 0]
        if (i % a_cada == 0 or atual.empty) and not alvo.empty:
            novo = alvo / alvo.sum()
            # entrada inicial: giro 1,0, como o backtest (fii_validation)
            g = giro(atual, novo) if not atual.empty else 1.0
            atual = novo
        if atual.empty:
            continue
        r = (retornos.loc[data].reindex(atual.index) if data in retornos.index
             else pd.Series(0.0, index=atual.index)).astype(float).fillna(0.0)
        bruto = float((atual * r).sum())
        linhas.append((data, bruto, bruto - g * custo, g))
        cresceu = atual * (1.0 + r)
        atual = cresceu / cresceu.sum() if cresceu.sum() > 0 else atual
    return pd.DataFrame(linhas, columns=["data", "bruto", "apos_custos", "giro"]
                        ).set_index("data")


def retorno_por_periodo(precos: pd.Series, cortes, *,
                        tolerancia_dias: int = 7,
                        intervalo_max_dias: int | None = None) -> pd.Series:
    """Retorno do preço entre cortes consecutivos: (corte anterior, corte].

    Usa o último fechamento até cada corte. Corte sem pregão nos
    ``tolerancia_dias`` anteriores (fundo ainda não listado, buraco na série)
    vira NaN, nunca preço velho; o primeiro corte também é NaN. Com
    ``intervalo_max_dias``, o corte que vem depois de um período faltando
    (intervalo maior que isso) também vira NaN: não acumula dois meses do
    fundo contra um mês da carteira.
    """
    precos = precos.dropna().sort_index()
    cortes = [pd.Timestamp(c) for c in cortes]
    nivel = []
    for c in cortes:
        ate = precos[precos.index <= c]
        ok = not ate.empty and (c - ate.index[-1]).days <= tolerancia_dias
        nivel.append(float(ate.iloc[-1]) if ok else np.nan)
    serie = pd.Series(nivel, index=pd.DatetimeIndex(cortes), dtype=float)
    ret = serie / serie.shift(1) - 1.0
    if intervalo_max_dias is not None and len(cortes) > 1:
        idx = pd.DatetimeIndex(cortes)
        longo = np.r_[False, (idx[1:] - idx[:-1]).days > intervalo_max_dias]
        ret[longo] = np.nan
    return ret


def periodos_com_fundo_sumido(cobertura: pd.Series) -> pd.Series:
    """Períodos em que um fundo escolhido ficou sem retorno (``coverage`` < 1).

    O backtest (A-118) faz a fatia dele render zero, mas grava os pesos já
    renormalizados entre os sobreviventes e não grava ``peso_ausente``. Nesses
    períodos o bruto não se reconstrói pelas posições gravadas.
    """
    return cobertura.astype(float) < 1.0 - 1e-9


BENCHMARK_OFICIAL = "IFIX_official"


def exigir_ifix_oficial(run: int, benchmark: str) -> None:
    """O estudo compara contra o IFIX: rodada com benchmark substituto é recusada.

    ``carregar_benchmark_fii`` cai para XFIX11 ou mediana do universo quando
    falta o IFIX oficial, e a rodada guarda o nome real em ``benchmark_name``.
    """
    if benchmark != BENCHMARK_OFICIAL:
        raise SystemExit(f"rodada {run} usa benchmark {benchmark!r}, não o IFIX "
                         f"oficial; este estudo só compara contra o IFIX.")


def diferenca_media(a: pd.Series, b: pd.Series, *, reamostras: int) -> IntervaloBootstrap:
    par = pd.concat({"a": a, "b": b}, axis=1).dropna()
    return bootstrap_estacionario(lambda x: float(np.mean(x)),
                                  (par["a"] - par["b"]).values, reamostras=reamostras)


def _linha(nome: str, iv: IntervaloBootstrap) -> str:
    return (f"{nome:<38} {100 * iv.estimativa:+.3f} p.p./mês  IC95 "
            f"[{100 * iv.inferior:+.3f}; {100 * iv.superior:+.3f}]  "
            f"P(<=0) {iv.prob_menor_ou_igual_zero:.2f}")


def _carregar(run: int | None):
    import sqlalchemy as sa

    from data_pipeline.market import fii_pit as fp
    from scripts.publish_fii_selection_from_local import _warehouse_url
    eng = sa.create_engine(_warehouse_url())
    try:
        with eng.connect() as c:
            run = run or c.execute(sa.text(
                "SELECT max(backtest_run_id) FROM market.fii_backtest_periods")).scalar()
            meta = c.execute(sa.text(
                "SELECT transaction_cost, slippage, benchmark_name "
                "FROM market.fii_backtest_runs "
                "WHERE id = :r"), {"r": run}).one()
            per = pd.read_sql(sa.text(
                "SELECT decision_date, execution_date, portfolio_return, benchmark_return, "
                "turnover, coverage FROM market.fii_backtest_periods "
                "WHERE backtest_run_id = :r "
                "ORDER BY execution_date"), c, params={"r": run})
            pos = pd.read_sql(sa.text(
                "SELECT decision_date, ticker, weight FROM market.fii_backtest_positions "
                "WHERE backtest_run_id = :r"), c, params={"r": run})
            prices, dividends, observations, _exp, _funds = fp._load_frames(c)
            fita = fp._load_fita_mensal(c)
            rets = fp._monthly_returns(prices, dividends, fita=fita,
                                       vpa=fp._vpa_mensal(observations))
            fundo = pd.read_sql(sa.text(
                "SELECT date, close FROM market.historical_prices "
                "WHERE ticker = :t AND source = 'b3_cotahist' ORDER BY date"),
                c, params={"t": FUNDO_DO_IFIX})
            c.rollback()
    finally:
        eng.dispose()
    rets["date"] = pd.to_datetime(rets["date"])
    m = rets.pivot_table(index="date", columns="ticker", values="total_return", aggfunc="last")
    for col in ("decision_date", "execution_date"):
        per[col] = pd.to_datetime(per[col])
    pos["decision_date"] = pd.to_datetime(pos["decision_date"])
    fundo = fundo.assign(date=pd.to_datetime(fundo["date"])).set_index("date")["close"]
    exigir_ifix_oficial(run, meta[2])
    return run, float(meta[0]) + float(meta[1]), per, pos, m, fundo.astype(float)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=int)
    ap.add_argument("--reamostras", type=int, default=3000)
    args = ap.parse_args(argv)
    run, custo, per, pos, m, fundo = _carregar(args.run)
    pesos = pos.pivot_table(index="decision_date", columns="ticker", values="weight",
                            aggfunc="sum").fillna(0.0)
    vazio = pd.Series(dtype=float)
    linhas = []
    for p in per.itertuples():
        w = pesos.loc[p.decision_date] if p.decision_date in pesos.index else vazio
        r = m.loc[p.execution_date] if p.execution_date in m.index else vazio
        linhas.append((p.execution_date, retorno_das_posicoes(w, r),
                       retorno_das_posicoes(w, r, peso_igual=True),
                       p.portfolio_return, p.benchmark_return, p.turnover))
    t = pd.DataFrame(linhas, columns=["data", "bruto", "peso_igual", "liquido", "ifix",
                                      "giro"]).set_index("data").astype(float)
    sumido = periodos_com_fundo_sumido(per.set_index("execution_date")["coverage"])
    t.loc[sumido[sumido].index, ["bruto", "peso_igual"]] = np.nan
    if sumido.any():
        print(f"{int(sumido.sum())} períodos com fundo escolhido sem retorno: fora do "
              f"bruto reconstruído (o peso original dele não foi gravado)")
    print(f"rodada {run}: {len(t)} períodos, {t['bruto'].notna().sum()} com carteira; "
          f"custo+slippage {custo:.2%} sobre o giro")
    print(f"médias p.p./mês: bruto {100 * t.bruto.mean():.3f} | líquido "
          f"{100 * t.liquido.mean():.3f} | IFIX {100 * t.ifix.mean():.3f}")
    print(f"custo médio de giro (giro x custo): "
          f"{100 * (t.giro * custo).mean():.3f} p.p./mês")
    R = args.reamostras
    print("\nH1 escolha dos fundos, antes de custo e IR")
    print(_linha("  bruto - IFIX", diferenca_media(t.bruto, t.ifix, reamostras=R)))
    print(_linha("  líquido - IFIX", diferenca_media(t.liquido, t.ifix, reamostras=R)))
    print("H2 pesos do otimizador (mesmos fundos, peso igual)")
    print(_linha("  peso igual - pesos gravados", diferenca_media(t.peso_igual, t.bruto,
                                                                  reamostras=R)))
    print(_linha("  peso igual - IFIX", diferenca_media(t.peso_igual, t.ifix, reamostras=R)))
    print("H3 girar menos (após custos, sem IR)")
    if sumido.any():
        print("  não medido: a simulação partiria de pesos sem a fatia do fundo sumido.")
    else:
        decisoes = [(p.execution_date,
                     pesos.loc[p.decision_date] if p.decision_date in pesos.index else vazio)
                    for p in per.itertuples()]
        ifix = per.set_index("execution_date")["benchmark_return"].astype(float)
        for k in (1, 2, 3, 6, 12):
            s = simular_rebalanceamento(decisoes, m, a_cada=k, custo=custo)
            print(_linha(f"  a cada {k:>2} meses (giro {12 * s.giro.mean():.1f}x/ano) - IFIX",
                         diferenca_media(s.apos_custos, ifix, reamostras=R)))
    print(f"H4 contra o fundo que replica o IFIX ({FUNDO_DO_IFIX}, preço COTAHIST)")
    xf = retorno_por_periodo(fundo, t.index, intervalo_max_dias=INTERVALO_MAX_DIAS)
    comum = pd.concat({"x": xf, "i": t.ifix}, axis=1).dropna()
    if len(comum) < 12:
        print(f"  {FUNDO_DO_IFIX}: só {len(comum)} períodos com preço; nada medido.")
        return 0
    print(f"  {len(comum)} períodos ({comum.index.min().date()} a {comum.index.max().date()}); "
          f"correlação fundo x IFIX {comum.x.corr(comum.i):.3f}; "
          f"fundo - IFIX {100 * (comum.x - comum.i).mean():+.3f} p.p./mês")
    sub = t.loc[comum.index]
    print(_linha("  bruto - fundo", diferenca_media(sub.bruto, comum.x, reamostras=R)))
    print(_linha("  líquido - fundo", diferenca_media(sub.liquido, comum.x, reamostras=R)))
    from scripts.medir_risco_ajustado_cdi import medir
    medir(sub.liquido, comum.x, reamostras=R, rotulo_ref=FUNDO_DO_IFIX)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
