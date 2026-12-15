"""Estudo FII: o score serve para cortar os piores? (H5 FII, protocolo no cofre)

Pergunta: entre os FIIs elegíveis de cada mês, tirar os 20% de pior score e
pôr peso igual no resto (C20) rende mais, contra o CDI, que peso igual em
todos os elegíveis (EW)? Mesma pergunta que passou na B3 e no EUA.

Dado: armazém local. Snapshots PIT reconstruídos pelo mesmo motor e na mesma
janela da validação (``run_pit_validation``: 10 anos, proventos só os
gravados até a decisão); elegibilidade integrada da produção (8% fixos);
score = ``type_score`` do snapshot; retornos mensais do motor (fita +
proventos). Decisão no fim do mês, retorno do mês seguinte. Fundo sem
retorno no mês rende zero (A-118). Custo 0,25% × giro de mão única entre os
alvos (giro 1,0 na entrada), IR de 20% sobre ganho de capital pelo
``RastreadorIR`` do backtest. Mês com menos de ``MIN_ELEGIVEIS`` elegíveis
fica fora da conta nos dois braços.

Critério fixado antes de medir (as três condições):

1. Sortino contra o CDI de C20 maior que o de EW, com o IC90 da diferença
   (bootstrap estacionário pareado, bloco médio 6) acima de zero;
2. mesmo sinal da diferença de Sortino nas duas metades do período;
3. C20 acima do percentil 90 de cortes sorteados do mesmo tamanho, pela
   diferença média mensal líquida contra EW.

Informativo: C10, C40 e C20 contra o XFIX11 (preço COTAHIST, retorno total).

Uso::

    python scripts/estudo_fii_corte_score.py [--sorteios 500] [--cache arquivo.pkl]
"""
from __future__ import annotations

import argparse
import pickle
import sys
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.backtest_liquido import (  # noqa: E402
    IR_FII_GANHO,
    RastreadorIR,
    renda_reinvestida,
)
from core.rentabilidade import ler_cdi_publicado  # noqa: E402
from core.risco_ajustado_cdi import (  # noqa: E402
    bootstrap_estacionario,
    cdi_por_periodo,
    excesso_sobre_cdi,
    sharpe,
    sortino,
)
from scripts.estudo_fii_contra_ifix import (  # noqa: E402
    FUNDO_DO_IFIX,
    _linha,
    diferenca_media,
    retorno_por_periodo,
)

CORTE_PRINCIPAL = 0.20
CORTES_INFORMATIVOS = (0.10, 0.40)
MIN_ELEGIVEIS = 10
CUSTO = 0.0015 + 0.0010   # o mesmo transaction_cost + slippage da validação
SEMENTE = 20261214
INTERVALO_MAX_DIAS = 45


# ── regras puras ────────────────────────────────────────────────────────────

def corte_pelo_score(scores: Mapping[str, float], fracao: float) -> list[str]:
    """Tira os ``floor(fracao × n)`` de menor score; devolve o resto, ordenado.

    Empate no score decide pelo ticker, para o corte não depender da ordem de
    leitura. Score ausente ou não finito conta como o pior: o fundo sem nota
    é o primeiro a sair, nunca o que escapa do corte.
    """
    def chave(item):
        ticker, valor = item
        v = float(valor) if valor is not None else float("nan")
        return (v if np.isfinite(v) else -np.inf, str(ticker))

    itens = sorted(scores.items(), key=chave)
    k = quantos_cortar(len(itens), fracao)
    return sorted(str(t) for t, _ in itens[k:])


def quantos_cortar(n: int, fracao: float) -> int:
    if not 0.0 <= float(fracao) < 1.0:
        raise ValueError("fração do corte fora de [0, 1)")
    return int(np.floor(float(fracao) * int(n) + 1e-9))


def corte_sorteado(tickers: Sequence[str], fracao: float,
                   rng: np.random.Generator) -> list[str]:
    """Placebo: tira o mesmo número de fundos, escolhidos ao acaso."""
    tickers = sorted(str(t) for t in tickers)
    k = quantos_cortar(len(tickers), fracao)
    if k == 0:
        return tickers
    fora = set(rng.choice(len(tickers), size=k, replace=False).tolist())
    return [t for i, t in enumerate(tickers) if i not in fora]


def giro_entre(anterior: Mapping[str, float] | None, atual: Mapping[str, float]) -> float:
    """Giro de mão única entre dois alvos; 1,0 na entrada (sem carteira antes)."""
    if not anterior:
        return 1.0
    nomes = set(anterior) | set(atual)
    return 0.5 * float(sum(abs(atual.get(t, 0.0) - anterior.get(t, 0.0)) for t in nomes))


def simular(alvos: Iterable[tuple[pd.Timestamp, Sequence[str]]],
            total: pd.DataFrame, preco: pd.DataFrame | None = None, *,
            custo: float = CUSTO, com_ir: bool = True) -> pd.DataFrame:
    """Peso igual em cada alvo, mês a mês, com custo de giro e IR.

    ``alvos`` são (data de execução, tickers) em ordem; ``total`` e ``preco``
    têm uma linha por data de execução e uma coluna por fundo. Fundo sem
    retorno no mês rende zero (A-118) e fica parado no IR.
    """
    rastreador = RastreadorIR(IR_FII_GANHO)
    anterior: dict[str, float] | None = None
    linhas = []
    for data, tickers in alvos:
        tickers = list(tickers)
        if not tickers:
            raise ValueError(f"alvo vazio em {data}: o chamador deve tirar o mês")
        w = {t: 1.0 / len(tickers) for t in tickers}
        linha_total = total.loc[data] if data in total.index else pd.Series(dtype=float)
        r = {t: _finito(linha_total.get(t)) for t in tickers}
        bruto = float(sum(w[t] * (r[t] if r[t] is not None else 0.0) for t in tickers))
        giro = giro_entre(anterior, w)
        ir = 0.0
        if com_ir:
            ir = rastreador.rebalancear(w)
            linha_preco = (preco.loc[data] if preco is not None and data in preco.index
                           else pd.Series(dtype=float))
            renda = {}
            for t in tickers:
                if r[t] is None:
                    continue
                valor = renda_reinvestida([r[t]], [_finito(linha_preco.get(t))])
                if valor is not None:
                    renda[t] = valor
            rastreador.evoluir({t: (r[t] or 0.0) for t in tickers}, renda)
        linhas.append({"data": data, "bruto": bruto, "giro": giro, "ir": ir,
                       "liquido": bruto - giro * custo - ir, "n": len(tickers)})
        anterior = w
    return pd.DataFrame(linhas).set_index("data") if linhas else pd.DataFrame(
        columns=["bruto", "giro", "ir", "liquido", "n"])


def percentil_no_sorteio(observado: float, sorteados: Sequence[float]) -> float:
    """Percentual dos sorteios com valor menor ou igual ao observado."""
    s = np.asarray([v for v in sorteados if np.isfinite(v)], dtype=float)
    if s.size == 0:
        return float("nan")
    return float(100.0 * np.mean(s <= observado))


def metades(indice: pd.Index) -> tuple[pd.Index, pd.Index]:
    meio = len(indice) // 2
    return indice[:meio], indice[meio:]


def _finito(valor) -> float | None:
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return None
    return v if np.isfinite(v) else None


# ── dado ────────────────────────────────────────────────────────────────────

def _coletar() -> dict:
    """Elegíveis com score em cada decisão e a matriz de retornos do motor."""
    import sqlalchemy as sa

    from core.fii_integrated_model import (
        ColunasDeElegibilidadeAusentes,
        IntegratedEligibilityPolicy,
        apply_integrated_eligibility,
    )
    from core.fii_piso_renda import politica_com_piso
    from core.fii_validation import (
        linhas_pit_na_data,
        preparar_snapshots,
        ultimo_snapshot_na_data,
    )
    from data_pipeline.market import fii_pit as fp
    from scripts.publish_fii_selection_from_local import _warehouse_url

    eng = sa.create_engine(_warehouse_url())
    try:
        with eng.connect() as c:
            prices, dividends, observations, exposures, funds = fp._load_frames(c)
            fita = fp._load_fita_mensal(c)
            rets = fp._monthly_returns(prices, dividends, fita=fita,
                                       vpa=fp._vpa_mensal(observations))
            end = pd.to_datetime(rets["date"]).max().date()
            start = (pd.Timestamp(end) - pd.DateOffset(years=10)).date()
            snaps = pd.DataFrame(fp.reconstruct_snapshots(
                prices, dividends, observations, exposures, funds, start=start, end=end,
                fita=fita, fita_diaria=fp._load_fita_diaria(c),
                dividendos_gravados=fp._load_dividendos_gravados(c)))
            decisoes = sorted(pd.to_datetime(snaps["reference_date"]).dt.normalize().unique())
            cen = fp._macro_scenarios(c, [pd.Timestamp(d) for d in decisoes])
            fundo = pd.read_sql(sa.text(
                "SELECT date, close FROM market.historical_prices "
                "WHERE ticker = :t AND source = 'b3_cotahist' ORDER BY date"),
                c, params={"t": FUNDO_DO_IFIX})
            c.rollback()
    finally:
        eng.dispose()

    rets["date"] = pd.to_datetime(rets["date"]).dt.normalize()
    datas_ret = sorted(rets["date"].unique())
    s = preparar_snapshots(snaps)
    decisao_por_execucao: dict[pd.Timestamp, dict[str, float]] = {}
    tipo_por_execucao: dict[pd.Timestamp, dict[str, str]] = {}
    # Universo inteiro do snapshot (não só os elegíveis) e a data da decisão
    # de cada execução: base dos estudos de macro e relatórios (H10/H11 FII).
    universo_por_execucao: dict[pd.Timestamp, dict[str, dict]] = {}
    decisao_da_execucao: dict[pd.Timestamp, pd.Timestamp] = {}
    falhas: dict[str, str] = {}
    for d in decisoes:
        d = pd.Timestamp(d)
        posteriores = [x for x in datas_ret if x > d]
        if not posteriores:
            continue
        linhas = linhas_pit_na_data(ultimo_snapshot_na_data(s, d))
        execucao = pd.Timestamp(posteriores[0])
        decisao_da_execucao[execucao] = d
        universo_por_execucao[execucao] = {
            str(row["ticker"]): {"tipo": str(row.get("tipo") or ""),
                                 "liquidez_diaria": _finito(row.get("liquidez_diaria"))}
            for row in linhas}
        selic = (cen.get(d.date().isoformat()) or {}).get("selic")
        try:
            eleg, _info = apply_integrated_eligibility(
                linhas, politica_com_piso(IntegratedEligibilityPolicy(), selic, None))
        except ColunasDeElegibilidadeAusentes as exc:
            falhas[d.date().isoformat()] = str(exc)
            continue
        decisao_por_execucao[pd.Timestamp(posteriores[0])] = {
            str(row["ticker"]): row.get("type_score") for row in eleg}
        tipo_por_execucao[pd.Timestamp(posteriores[0])] = {
            str(row["ticker"]): str(row.get("tipo") or "") for row in eleg}
    total = rets.pivot_table(index="date", columns="ticker", values="total_return",
                             aggfunc="last")
    preco = rets.pivot_table(index="date", columns="ticker", values="price_return",
                             aggfunc="last")
    fundo = fundo.assign(date=pd.to_datetime(fundo["date"])).set_index("date")["close"]
    return {"elegiveis": decisao_por_execucao, "tipos": tipo_por_execucao,
            "universo": universo_por_execucao, "decisao": decisao_da_execucao,
            "total": total, "preco": preco,
            "xfix": fundo.astype(float), "falhas": falhas}


# ── medição ─────────────────────────────────────────────────────────────────

def _sortino_contra_cdi(series: dict[str, pd.Series]) -> tuple[dict[str, pd.Series], pd.Series]:
    indice = next(iter(series.values())).index
    cdi = cdi_por_periodo(ler_cdi_publicado(), indice, intervalo_max_dias=INTERVALO_MAX_DIAS)
    if cdi.isna().all():
        raise SystemExit("CDI publicado vazio ou sem cobertura: nada medido.")
    excessos = {k: excesso_sobre_cdi(v, cdi) for k, v in series.items()}
    comum = None
    for e in excessos.values():
        comum = e.index if comum is None else comum.intersection(e.index)
    return {k: e.loc[comum] for k, e in excessos.items()}, cdi


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sorteios", type=int, default=500)
    ap.add_argument("--reamostras", type=int, default=3000)
    ap.add_argument("--cache", type=Path, help="pickle local do dado coletado (fora do repo)")
    args = ap.parse_args(argv)

    if args.cache and args.cache.exists():
        dado = pickle.loads(args.cache.read_bytes())
    else:
        dado = _coletar()
        if args.cache:
            args.cache.write_bytes(pickle.dumps(dado))
    eleg: dict[pd.Timestamp, dict[str, float]] = dado["elegiveis"]
    total, preco = dado["total"], dado["preco"]
    if dado["falhas"]:
        print(f"decisões sem as colunas da elegibilidade (fora): {len(dado['falhas'])}")
    meses = [d for d in sorted(eleg) if len(eleg[d]) >= MIN_ELEGIVEIS]
    poucos = len(eleg) - len(meses)
    sem_score = sum(1 for d in meses for v in eleg[d].values() if _finito(v) is None)
    n_eleg = [len(eleg[d]) for d in meses]
    print(f"meses medidos: {len(meses)} ({meses[0].date()} a {meses[-1].date()}); "
          f"fora por menos de {MIN_ELEGIVEIS} elegíveis: {poucos}")
    print(f"elegíveis por mês: mediana {int(np.median(n_eleg))}, mín {min(n_eleg)}, "
          f"máx {max(n_eleg)}; elegível sem score (conta como pior): {sem_score}")

    def braco(fracao: float) -> pd.DataFrame:
        return simular([(d, corte_pelo_score(eleg[d], fracao)) for d in meses], total, preco)

    ew = braco(0.0)
    bracos = {"C20": braco(CORTE_PRINCIPAL)}
    for f in CORTES_INFORMATIVOS:
        bracos[f"C{int(round(100 * f))}"] = braco(f)
    print(f"giro médio: EW {ew['giro'].iloc[1:].mean():.3f} | "
          + " | ".join(f"{k} {v['giro'].iloc[1:].mean():.3f}" for k, v in bracos.items()))

    # 1) Sortino contra o CDI, IC90 da diferença
    excessos, _cdi = _sortino_contra_cdi({"EW": ew["liquido"],
                                          **{k: v["liquido"] for k, v in bracos.items()}})
    print(f"\nperíodos com CDI do mês inteiro: {len(excessos['EW'])}")
    for nome, e in excessos.items():
        so = bootstrap_estacionario(sortino, e.values, reamostras=args.reamostras, nivel=0.90)
        sh = bootstrap_estacionario(sharpe, e.values, reamostras=args.reamostras, nivel=0.90)
        print(f"{nome:>4}: Sortino {so.estimativa:+.3f} IC90 [{so.inferior:+.3f}; "
              f"{so.superior:+.3f}] | Sharpe {sh.estimativa:+.3f}")
    resultado = {}
    for nome in bracos:
        d = bootstrap_estacionario(lambda a, b: sortino(a) - sortino(b),
                                   excessos[nome].values, excessos["EW"].values,
                                   reamostras=args.reamostras, nivel=0.90)
        resultado[nome] = d
        print(f"  Sortino {nome} - EW: {d.estimativa:+.3f} IC90 [{d.inferior:+.3f}; "
              f"{d.superior:+.3f}] P(<=0) {d.prob_menor_ou_igual_zero:.3f}")
        print("  " + _linha(f"líquido {nome} - EW (média mensal)",
                            diferenca_media(bracos[nome]["liquido"], ew["liquido"],
                                            reamostras=args.reamostras)))

    # 2) duas metades
    print("\nmetades (Sortino contra o CDI):")
    sinais = []
    for rotulo, idx in zip(("1ª", "2ª"), metades(excessos["EW"].index)):
        a, b = sortino(excessos["C20"].loc[idx].values), sortino(excessos["EW"].loc[idx].values)
        sinais.append(np.sign(a - b))
        print(f"  {rotulo} metade ({idx[0].date()} a {idx[-1].date()}): "
              f"C20 {a:+.3f} | EW {b:+.3f} | diferença {a - b:+.3f}")

    # 3) cortes sorteados do mesmo tamanho
    obs = float((bracos["C20"]["liquido"] - ew["liquido"]).mean())
    rng = np.random.default_rng(SEMENTE)
    sorteados = []
    for _ in range(int(args.sorteios)):
        sim = simular([(d, corte_sorteado(list(eleg[d]), CORTE_PRINCIPAL, rng)) for d in meses],
                      total, preco)
        sorteados.append(float((sim["liquido"] - ew["liquido"]).mean()))
    pct = percentil_no_sorteio(obs, sorteados)
    print(f"\ncorte sorteado ({len(sorteados)}x): C20 - EW observado {100 * obs:+.3f} p.p./mês; "
          f"sorteio mediana {100 * np.median(sorteados):+.3f}, p90 "
          f"{100 * np.quantile(sorteados, 0.9):+.3f}; percentil do C20 {pct:.1f}")

    # informativo: contra o XFIX11
    xfix = retorno_por_periodo(dado["xfix"], list(ew.index),
                               intervalo_max_dias=INTERVALO_MAX_DIAS)
    print("\ninformativo, contra o XFIX11 (janela comum):")
    for nome, serie in (("EW", ew["liquido"]), ("C20", bracos["C20"]["liquido"])):
        print("  " + _linha(f"líquido {nome} - XFIX11", diferenca_media(
            serie, xfix, reamostras=args.reamostras)))

    d20 = resultado["C20"]
    passa = [d20.inferior > 0, len(set(sinais)) == 1 and sinais[0] > 0, pct > 90.0]
    print(f"\ncondições: IC90 acima de zero {passa[0]} | metades no mesmo sinal positivo "
          f"{passa[1]} | acima do p90 do sorteio {passa[2]}")
    print("VEREDITO:", "PASSA" if all(passa) else "NÃO PASSA")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
