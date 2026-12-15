"""Estudo FII com macro e relatórios (H10 e H11 FII, protocolos no cofre)

H10 (macro): o corte pelo score (C20 da H5) ajuda quando a Selic está subindo?
Regime na data da decisão: Selic meta (SGS 432, ``macro_staging``) na decisão
menos a de seis meses antes; "alta" se a diferença é positiva, senão "queda ou
estável". Mesmos elegíveis, custo e IR da H5.

Critério da H10 (as três, fixadas antes de medir):

1. nos meses de alta, IC90 da diferença de Sortino contra o CDI C20 − EW
   acima de zero (bootstrap estacionário pareado, bloco médio 6);
2. diferença média mensal líquida C20 − EW na alta menos a da queda, IC90
   acima de zero (bootstrap estacionário independente em cada regime);
3. nos meses de alta, C20 acima do p90 de cortes sorteados do mesmo tamanho.

H11 (relatórios): tirar os fundos de tijolo cuja vacância física mais piorou
no informe trimestral da CVM ajuda? Universo de cada decisão: tipo tijolo no
snapshot PIT, liquidez diária PIT de ao menos R$ 1 milhão e dois informes
trimestrais com vacância conhecidos até a decisão (``knowledge_at``), o mais
recente de no máximo 200 dias antes. Sinal: vacância do último trimestre
conhecido menos a do anterior. V20 tira os 20% de maior piora; EW é peso
igual em todo o universo. Mês com menos de 10 fundos fica fora.

Critério da H11 (as três): IC90 da diferença de Sortino contra o CDI V20 − EW
acima de zero; mesmo sinal positivo nas duas metades; V20 acima do p90 de
cortes sorteados. Informativo: corte pelo nível da vacância, corte pela
inadimplência, V20 contra o XFIX11.

Notícias: o acervo começa em 07/2026 e não sustenta um teste mensal (H12
adiada no cofre).

Uso::

    python scripts/estudo_fii_macro_relatorios.py [--cache arquivo.pkl]
"""
from __future__ import annotations

import argparse
import pickle
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.risco_ajustado_cdi import (  # noqa: E402
    IntervaloBootstrap,
    _indices_estacionarios,
    bootstrap_estacionario,
    sortino,
)
from scripts.estudo_fii_contra_ifix import (  # noqa: E402
    _linha,
    diferenca_media,
    retorno_por_periodo,
)
from scripts.estudo_fii_corte_score import (  # noqa: E402
    CORTE_PRINCIPAL,
    INTERVALO_MAX_DIAS,
    MIN_ELEGIVEIS,
    SEMENTE,
    _coletar,
    _finito,
    _sortino_contra_cdi,
    corte_pelo_score,
    corte_sorteado,
    metades,
    percentil_no_sorteio,
    quantos_cortar,
    simular,
)

MESES_REGIME = 6
MIN_PERIODOS = 12                  # cada metade com ao menos 6 meses
LIQUIDEZ_MINIMA = 1_000_000.0      # o piso da elegibilidade de produção
IDADE_MAXIMA_INFORME_DIAS = 200
FONTE_TRIMESTRAL = "cvm_informe_trimestral"
ALTA, QUEDA = "alta", "queda_ou_estavel"


# ── regras puras ────────────────────────────────────────────────────────────

def regime_selic(selic: pd.Series, decisao: pd.Timestamp,
                 meses: int = MESES_REGIME) -> str | None:
    """"alta" se a Selic na decisão supera a de ``meses`` antes; senão "queda".

    ``selic`` é a meta diária indexada pela data. Vale o último valor conhecido
    até cada data (``<=``): a meta é pública no dia da reunião do Copom.
    Sem valor em alguma das duas datas, devolve ``None``.
    """
    serie = selic.dropna().sort_index()
    agora = serie.loc[:pd.Timestamp(decisao)]
    antes = serie.loc[:pd.Timestamp(decisao) - pd.DateOffset(months=int(meses))]
    if agora.empty or antes.empty:
        return None
    return ALTA if float(agora.iloc[-1]) - float(antes.iloc[-1]) > 0 else QUEDA


def informes_conhecidos(obs: pd.DataFrame, decisao: pd.Timestamp) -> pd.DataFrame:
    """Última versão conhecida até a decisão de cada (fundo, trimestre).

    ``obs`` tem ``ticker``, ``reference_date``, ``knowledge_at`` e ``valor``.
    Publicação posterior à decisão não entra; reapresentação conhecida até a
    decisão substitui a primeira versão.
    """
    vistos = obs[obs["knowledge_at"] <= pd.Timestamp(decisao)]
    vistos = vistos.dropna(subset=["valor"])
    vistos = vistos.sort_values(["ticker", "reference_date", "knowledge_at"], kind="mergesort")
    return vistos.drop_duplicates(["ticker", "reference_date"], keep="last")


def sinal_do_informe(obs: pd.DataFrame, decisao: pd.Timestamp, *,
                     idade_maxima_dias: int = IDADE_MAXIMA_INFORME_DIAS
                     ) -> dict[str, dict[str, float]]:
    """Nível e variação do último informe trimestral conhecido de cada fundo.

    Só entra fundo com ao menos dois trimestres conhecidos e com o mais recente
    a no máximo ``idade_maxima_dias`` da decisão. ``delta`` = último menos o
    trimestre conhecido imediatamente anterior.
    """
    vistos = informes_conhecidos(obs, decisao)
    limite = pd.Timestamp(decisao) - pd.Timedelta(days=int(idade_maxima_dias))
    saida: dict[str, dict[str, float]] = {}
    for ticker, g in vistos.groupby("ticker", sort=True):
        g = g.sort_values("reference_date")
        if len(g) < 2 or g["reference_date"].iloc[-1] < limite:
            continue
        ultimo, anterior = float(g["valor"].iloc[-1]), float(g["valor"].iloc[-2])
        saida[str(ticker)] = {"nivel": ultimo, "delta": ultimo - anterior}
    return saida


def universo_tijolo(universo: Mapping[str, Mapping], *,
                    liquidez_minima: float = LIQUIDEZ_MINIMA) -> list[str]:
    """Fundos de tijolo do snapshot com liquidez PIT no piso ou acima."""
    dentro = []
    for ticker, linha in universo.items():
        liq = _finito(linha.get("liquidez_diaria"))
        if linha.get("tipo") == "tijolo" and liq is not None and liq >= liquidez_minima:
            dentro.append(str(ticker))
    return sorted(dentro)


def periodos_suficientes(n: int, minimo: int = MIN_PERIODOS) -> bool:
    """Há meses para o bootstrap e para as duas metades?"""
    return int(n) >= int(minimo)


def regimes_sem_meses(idx: Mapping[str, Sequence]) -> list[str]:
    """Regimes sem nenhum mês: comparar dentro deles não é possível."""
    return [r for r, meses in idx.items() if len(meses) == 0]


def corte_pelo_maior(sinais: Mapping[str, float | None], fracao: float) -> list[str]:
    """Tira os ``floor(fracao × n)`` de maior sinal; devolve o resto.

    Fundo sem sinal fica (nunca é cortado por falta de dado): o corte para no
    número de fundos com sinal, mesmo que ``floor(fracao × n)`` peça mais.
    Empate pelo ticker, como em ``corte_pelo_score``.
    """
    k = quantos_cortar(len(sinais), fracao)
    com_sinal = sorted(((-float(v), str(t)) for t, v in sinais.items()
                        if _finito(v) is not None))
    cortados = {t for _, t in com_sinal[:k]}
    return sorted(str(t) for t in sinais if str(t) not in cortados)


def diferenca_entre_grupos(a: Sequence[float], b: Sequence[float], *,
                           reamostras: int = 3000, nivel: float = 0.90,
                           bloco_medio: float = 6.0,
                           semente: int = SEMENTE) -> IntervaloBootstrap:
    """IC da média de ``a`` menos a de ``b``, bootstrap estacionário independente."""
    xa, xb = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if xa.size == 0 or xb.size == 0:
        raise ValueError("grupo vazio: nada a comparar")
    if not (np.all(np.isfinite(xa)) and np.all(np.isfinite(xb))):
        raise ValueError("grupo com NaN: limpe antes")
    rng = np.random.default_rng(semente)
    valores = np.empty(int(reamostras))
    for i in range(int(reamostras)):
        ia = _indices_estacionarios(xa.size, bloco_medio, rng)
        ib = _indices_estacionarios(xb.size, bloco_medio, rng)
        valores[i] = xa[ia].mean() - xb[ib].mean()
    alfa = (1.0 - nivel) / 2.0
    return IntervaloBootstrap(
        estimativa=float(xa.mean() - xb.mean()),
        inferior=float(np.quantile(valores, alfa)),
        superior=float(np.quantile(valores, 1.0 - alfa)),
        nivel=nivel, reamostras_validas=int(valores.size), bloco_medio=float(bloco_medio),
        prob_menor_ou_igual_zero=float(np.mean(valores <= 0)))


# ── dado ────────────────────────────────────────────────────────────────────

def _carregar_externos() -> dict:
    """Selic meta diária e informes trimestrais (vacância e inadimplência)."""
    import sqlalchemy as sa

    from core.macro_data.database import get_local_macro_engine
    from scripts.publish_fii_selection_from_local import _warehouse_url

    url = sa.engine.make_url(_warehouse_url())
    eng = sa.create_engine(url)
    try:
        with eng.connect() as c:
            obs = pd.read_sql(sa.text("""
                SELECT ticker, metric_name, value_numeric AS valor, reference_date, knowledge_at
                FROM market.fii_metric_observations
                WHERE source = :fonte AND metric_name IN ('vacancia_fisica', 'delinquency')
                  AND quality_status IN ('observed', 'accepted')
                  AND availability_quality = 'verified_publication'
            """), c, params={"fonte": FONTE_TRIMESTRAL})
            c.rollback()
    finally:
        eng.dispose()
    # A mesma conexão que a ingestão macro usa (MACRO_LOCAL_DB_URL); sem ela, o
    # H10 sai como "sem Selic" e o H11 roda do mesmo jeito.
    eng = get_local_macro_engine()
    if eng is None:
        print("MACRO_LOCAL_DB_URL não configurada: H10 sem Selic")
        selic = pd.DataFrame({"data": [], "selic": []})
    else:
        try:
            with eng.connect() as c:
                selic = pd.read_sql(sa.text("""
                    SELECT reference_period AS data, value AS selic FROM macro_observations
                    WHERE provider = 'bcb_sgs' AND provider_code = '432'
                    ORDER BY reference_period
                """), c)
                c.rollback()
        finally:
            eng.dispose()
    obs["reference_date"] = pd.to_datetime(obs["reference_date"])
    obs["knowledge_at"] = (pd.to_datetime(obs["knowledge_at"], utc=True)
                           .dt.tz_convert(None).dt.normalize())
    obs["valor"] = pd.to_numeric(obs["valor"], errors="coerce")
    selic = pd.Series(pd.to_numeric(selic["selic"], errors="coerce").to_numpy(),
                      index=pd.to_datetime(selic["data"]), name="selic")
    return {"obs": obs, "selic": selic}


# ── medição ─────────────────────────────────────────────────────────────────

def _sortino_ic(a: pd.Series, b: pd.Series, reamostras: int) -> IntervaloBootstrap:
    return bootstrap_estacionario(lambda x, y: sortino(x) - sortino(y), a.values, b.values,
                                  reamostras=reamostras, nivel=0.90)


def _h10(dado: dict, selic: pd.Series, sorteios: int, reamostras: int) -> None:
    eleg, total, preco = dado["elegiveis"], dado["total"], dado["preco"]
    meses = [d for d in sorted(eleg) if len(eleg[d]) >= MIN_ELEGIVEIS]
    print("=== H10 FII: corte pelo score por regime da Selic ===")
    if not meses:
        print(f"  nenhum mês com {MIN_ELEGIVEIS} elegíveis: H10 INSUFICIENTE, nada medido\n")
        return
    regime = {d: regime_selic(selic, dado["decisao"][d]) for d in meses}
    print(f"meses: {len(meses)} ({meses[0].date()} a {meses[-1].date()}); "
          f"alta {sum(r == ALTA for r in regime.values())}, "
          f"queda ou estável {sum(r == QUEDA for r in regime.values())}, "
          f"sem regime {sum(r is None for r in regime.values())}")
    ew = simular([(d, corte_pelo_score(eleg[d], 0.0)) for d in meses], total, preco)
    c20 = simular([(d, corte_pelo_score(eleg[d], CORTE_PRINCIPAL)) for d in meses], total, preco)
    exc, _ = _sortino_contra_cdi({"EW": ew["liquido"], "C20": c20["liquido"]})
    idx = {r: exc["EW"].index[[regime.get(d) == r for d in exc["EW"].index]] for r in (ALTA, QUEDA)}
    faltando = regimes_sem_meses(idx)
    if faltando:
        print(f"  sem meses no regime {', '.join(faltando)}: H10 INSUFICIENTE, nada medido\n")
        return
    res = {}
    for r in (ALTA, QUEDA):
        i = idx[r]
        d = _sortino_ic(exc["C20"].loc[i], exc["EW"].loc[i], reamostras)
        res[r] = d
        print(f"  {r} ({len(i)} meses): Sortino C20 {sortino(exc['C20'].loc[i].values):+.3f} | "
              f"EW {sortino(exc['EW'].loc[i].values):+.3f} | diferença {d.estimativa:+.3f} "
              f"IC90 [{d.inferior:+.3f}; {d.superior:+.3f}] P(<=0) {d.prob_menor_ou_igual_zero:.3f}")
    dif = (c20["liquido"] - ew["liquido"]).loc[exc["EW"].index]
    entre = diferenca_entre_grupos(dif.loc[idx[ALTA]].values, dif.loc[idx[QUEDA]].values,
                                   reamostras=reamostras)
    print(f"  (C20 − EW na alta) − (C20 − EW na queda): {100 * entre.estimativa:+.3f} p.p./mês "
          f"IC90 [{100 * entre.inferior:+.3f}; {100 * entre.superior:+.3f}]")
    obs_alta = float(dif.loc[idx[ALTA]].mean())
    rng = np.random.default_rng(SEMENTE)
    sorteados = []
    for _ in range(int(sorteios)):
        sim = simular([(d, corte_sorteado(list(eleg[d]), CORTE_PRINCIPAL, rng)) for d in meses],
                      total, preco)
        sorteados.append(float((sim["liquido"] - ew["liquido"]).loc[idx[ALTA]].mean()))
    pct = percentil_no_sorteio(obs_alta, sorteados)
    print(f"  sorteio na alta ({len(sorteados)}x): C20 − EW {100 * obs_alta:+.3f} p.p./mês; "
          f"p90 do sorteio {100 * np.quantile(sorteados, 0.9):+.3f}; percentil {pct:.1f}")
    passa = [res[ALTA].inferior > 0, entre.inferior > 0, pct > 90.0]
    print(f"  condições: {passa} → H10 {'PASSA' if all(passa) else 'NÃO PASSA'}\n")


def _h11(dado: dict, obs: pd.DataFrame, sorteios: int, reamostras: int) -> None:
    total, preco = dado["total"], dado["preco"]
    vac = obs[obs["metric_name"] == "vacancia_fisica"]
    inad = obs[obs["metric_name"] == "delinquency"]
    universos: dict[pd.Timestamp, dict[str, dict[str, float]]] = {}
    inadimplencia: dict[pd.Timestamp, dict[str, float]] = {}
    for execucao in sorted(dado["universo"]):
        if execucao not in total.index:
            continue
        decisao = dado["decisao"][execucao]
        base = set(universo_tijolo(dado["universo"][execucao]))
        sinais = {t: v for t, v in sinal_do_informe(vac, decisao).items() if t in base}
        if len(sinais) < MIN_ELEGIVEIS:
            continue
        universos[execucao] = sinais
        conhecidos = informes_conhecidos(inad, decisao)
        conhecidos = conhecidos[conhecidos["ticker"].isin(list(sinais))]
        inadimplencia[execucao] = (conhecidos.sort_values("reference_date")
                                   .groupby("ticker")["valor"].last().to_dict())
    meses = sorted(universos)
    print("=== H11 FII: corte pela piora da vacância (tijolo líquido) ===")
    if not meses:
        print("  nenhum mês com o universo mínimo: nada medido\n")
        return
    n = [len(universos[d]) for d in meses]
    print(f"meses: {len(meses)} ({meses[0].date()} a {meses[-1].date()}); fundos por mês: "
          f"mediana {int(np.median(n))}, mín {min(n)}, máx {max(n)}")

    def braco(regra) -> pd.DataFrame:
        return simular([(d, regra(d)) for d in meses], total, preco)

    ew = braco(lambda d: sorted(universos[d]))
    bracos = {
        "V20": braco(lambda d: corte_pelo_maior(
            {t: s["delta"] for t, s in universos[d].items()}, CORTE_PRINCIPAL)),
        "N20 (nível)": braco(lambda d: corte_pelo_maior(
            {t: s["nivel"] for t, s in universos[d].items()}, CORTE_PRINCIPAL)),
        "I20 (inadimplência)": braco(lambda d: corte_pelo_maior(
            {t: inadimplencia[d].get(t) for t in universos[d]}, CORTE_PRINCIPAL)),
    }
    exc, _ = _sortino_contra_cdi({"EW": ew["liquido"],
                                  **{k: v["liquido"] for k, v in bracos.items()}})
    if not periodos_suficientes(len(exc["EW"])):
        print(f"  períodos com CDI: {len(exc['EW'])}, menos de {MIN_PERIODOS}: "
              "H11 INSUFICIENTE, nada medido\n")
        return
    print(f"  períodos com CDI: {len(exc['EW'])}; Sortino EW {sortino(exc['EW'].values):+.3f}")
    res = {}
    for nome in bracos:
        d = _sortino_ic(exc[nome], exc["EW"], reamostras)
        res[nome] = d
        print(f"  {nome}: Sortino {sortino(exc[nome].values):+.3f}; − EW {d.estimativa:+.3f} "
              f"IC90 [{d.inferior:+.3f}; {d.superior:+.3f}] P(<=0) {d.prob_menor_ou_igual_zero:.3f}")
        print("    " + _linha(f"líquido {nome} − EW (média mensal)",
                              diferenca_media(bracos[nome]["liquido"], ew["liquido"],
                                              reamostras=reamostras)))
    sinais = []
    for rotulo, i in zip(("1ª", "2ª"), metades(exc["EW"].index)):
        a, b = sortino(exc["V20"].loc[i].values), sortino(exc["EW"].loc[i].values)
        sinais.append(np.sign(a - b))
        print(f"  {rotulo} metade ({i[0].date()} a {i[-1].date()}): V20 {a:+.3f} | "
              f"EW {b:+.3f} | diferença {a - b:+.3f}")
    observado = float((bracos["V20"]["liquido"] - ew["liquido"]).mean())
    rng = np.random.default_rng(SEMENTE)
    sorteados = [float((braco(lambda d: corte_sorteado(list(universos[d]), CORTE_PRINCIPAL, rng))
                        ["liquido"] - ew["liquido"]).mean()) for _ in range(int(sorteios))]
    pct = percentil_no_sorteio(observado, sorteados)
    print(f"  sorteio ({len(sorteados)}x): V20 − EW {100 * observado:+.3f} p.p./mês; p90 "
          f"{100 * np.quantile(sorteados, 0.9):+.3f}; percentil {pct:.1f}")
    xfix = retorno_por_periodo(dado["xfix"], list(ew.index), intervalo_max_dias=INTERVALO_MAX_DIAS)
    for nome, serie in (("EW", ew["liquido"]), ("V20", bracos["V20"]["liquido"])):
        print("  informativo " + _linha(f"líquido {nome} − XFIX11",
                                        diferenca_media(serie, xfix, reamostras=reamostras)))
    passa = [res["V20"].inferior > 0, len(set(sinais)) == 1 and sinais[0] > 0, pct > 90.0]
    print(f"  condições: {passa} → H11 {'PASSA' if all(passa) else 'NÃO PASSA'}\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sorteios", type=int, default=500)
    ap.add_argument("--reamostras", type=int, default=3000)
    ap.add_argument("--cache", type=Path, help="pickle local do dado coletado (fora do repo)")
    args = ap.parse_args(argv)
    dado = None
    if args.cache and args.cache.exists():
        dado = pickle.loads(args.cache.read_bytes())
        if "universo" not in dado:
            print("cache sem o universo do snapshot: coletando de novo")
            dado = None
    if dado is None:
        dado = _coletar()
        if args.cache:
            args.cache.write_bytes(pickle.dumps(dado))
    externos = _carregar_externos()
    _h10(dado, externos["selic"], args.sorteios, args.reamostras)
    _h11(dado, externos["obs"], args.sorteios, args.reamostras)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
