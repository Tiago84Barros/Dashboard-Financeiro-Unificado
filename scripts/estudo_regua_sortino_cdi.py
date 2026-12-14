"""Estudo 1: a régua comum dos portfólios (PR #934) medida por Sortino contra o CDI.

Pergunta: as conclusões e as escolhas de método da régua sobrevivem quando a
métrica é retorno ajustado ao risco -- Sortino (principal) e Sharpe (apoio) --
contra o CDI, depois de custos e fora da amostra?

Fontes (só leitura, nada é gravado em banco):
- ``market.regua_series`` (armazém local), rodada ``regua_b3_20261214``: 22
  estratégias B3, 9 safras anuais abr->mar, retorno já LÍQUIDO de custo de giro
  e IR (``core.backtest_liquido.liquido_safras_b3``).
- ``market.fii_backtest_periods`` (armazém local), rodada 71 da Seleção de FIIs:
  117 meses, retorno já líquido de custo (0,15% + 0,10% por unidade de giro).
- ``data/public/cdi_diario.json.gz``: BCB/SGS 12, CDI diário oficial.

Hipóteses testadas (cada uma com a tentativa de refutação no relatório):
- H1: o Sharpe deflacionado com taxa livre de risco zero (como o PR reporta)
  superestima a estratégia; contra o CDI ele cai.
- H2: o bootstrap de blocos de 3 períodos, aplicado à série ANUAL, não tem a
  cobertura de 95% que anuncia.
- H3: a ordem das estratégias pelo excesso (régua) não é a ordem pelo Sortino
  contra o CDI.
- H4: escolher a melhor variante pelo passado (walk-forward) não repete o
  resultado dentro da amostra.
- H5: com 9 safras, o corte |t| >= 3 quase nunca é alcançável: a série anual
  não decide nada, qualquer que seja a estratégia.

Uso:  python scripts/estudo_regua_sortino_cdi.py [--saida docs/estudos/...json]
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

RODADA_B3 = "regua_b3_20261214"
RODADA_FII = 71
SEMENTE = 20261214
N_REAMOSTRAS = 10_000


# ── CDI ─────────────────────────────────────────────────────────────────────

def carregar_cdi(caminho: Path = RAIZ / "data/public/cdi_diario.json.gz") -> pd.Series:
    d = json.load(gzip.open(caminho))
    s = pd.Series({pd.Timestamp(a): float(t) for a, t in d["serie"]}).sort_index()
    return s


FOLGA_CDI = pd.Timedelta(days=7)  # maior vão de dias úteis: Carnaval/feriadão ≤ 5 dias


def fator_cdi(cdi: pd.Series, inicio: date, fim_inclusivo: date) -> float | None:
    """Fator do CDI de ``inicio`` até ``fim_inclusivo`` (dias úteis com taxa).

    Devolve ``None`` -- nunca um fator parcial -- se a série não cobre a janela
    inteira: começa mais de 7 dias depois de ``inicio``, termina mais de 7 dias
    antes de ``fim_inclusivo`` ou tem um buraco de mais de 7 dias no meio. Um
    fator parcial subestimaria o CDI e inflaria o excesso (achado do Codex no
    PR #937).
    """
    ini, fim = pd.Timestamp(inicio), pd.Timestamp(fim_inclusivo)
    janela = cdi[(cdi.index >= ini) & (cdi.index <= fim)]
    if janela.empty:
        return None
    if janela.index.min() > ini + FOLGA_CDI or janela.index.max() < fim - FOLGA_CDI:
        return None
    if len(janela) > 1 and pd.Series(janela.index).diff().max() > FOLGA_CDI:
        return None
    return float((1.0 + janela / 100.0).prod())


# ── métricas ────────────────────────────────────────────────────────────────

def sortino(exc: np.ndarray, ppa: int) -> float:
    """Sortino com alvo = CDI: média do excesso / desvio de queda (alvo 0)."""
    exc = np.asarray(exc, dtype=float)
    dd = math.sqrt(np.mean(np.minimum(exc, 0.0) ** 2))
    if dd == 0:
        return math.inf if exc.mean() > 0 else math.nan
    return float(exc.mean() / dd * math.sqrt(ppa))


def sharpe(exc: np.ndarray, ppa: int) -> float:
    exc = np.asarray(exc, dtype=float)
    sd = exc.std(ddof=1)
    return float(exc.mean() / sd * math.sqrt(ppa)) if sd > 0 else math.nan


def _indices_bootstrap(n: int, bloco: int, rng) -> np.ndarray:
    b = max(1, min(bloco, n))
    k = math.ceil(n / b)
    inicios = rng.integers(0, n, size=(N_REAMOSTRAS, k))
    idx = (inicios[:, :, None] + np.arange(b)[None, None, :]) % n
    return idx.reshape(N_REAMOSTRAS, -1)[:, :n]


def ic_bootstrap_metrica(exc: np.ndarray, fn, ppa: int, bloco: int) -> dict:
    """IC 95% percentil da métrica; reamostra sem queda vira +inf (contado)."""
    rng = np.random.default_rng(SEMENTE)
    idx = _indices_bootstrap(len(exc), bloco, rng)
    vals = np.array([fn(exc[i], ppa) for i in idx])
    finitos = vals[np.isfinite(vals)]
    inf = int(np.isposinf(vals).sum())
    v = np.where(np.isposinf(vals), np.inf, vals)
    v = v[~np.isnan(v)]
    # inverted_cdf não interpola: com +inf na cauda o limite sai +inf, não nan.
    return {"ic95": [float(np.percentile(v, 2.5, method="inverted_cdf")),
                     float(np.percentile(v, 97.5, method="inverted_cdf"))],
            "p_menor_que_zero": float((v <= 0).mean()),
            "reamostras_sem_queda": inf, "reamostras_finitas": int(len(finitos))}


def medir(exc: np.ndarray, ppa: int, bloco: int) -> dict:
    return {
        "n": int(len(exc)),
        "excesso_cdi_medio_aa": float(exc.mean() * ppa),
        "sortino": sortino(exc, ppa),
        "sharpe": sharpe(exc, ppa),
        "sortino_ic": ic_bootstrap_metrica(exc, sortino, ppa, bloco),
        "sharpe_ic": ic_bootstrap_metrica(exc, sharpe, ppa, bloco),
        "t_excesso_cdi": float(exc.mean() / (exc.std(ddof=1) / math.sqrt(len(exc))))
        if exc.std(ddof=1) > 0 else None,
    }


def dsr(exc: np.ndarray, n_variantes: int) -> float | None:
    """Mesma fórmula de ``core.regua_portfolio.sharpe_deflacionado`` (PR #934)."""
    from core.laboratorio_limites import maximo_esperado_do_acaso
    x = np.asarray(exc, dtype=float)
    t = len(x)
    sd = x.std(ddof=1)
    if t < 4 or sd == 0:
        return None
    sr = x.mean() / sd
    g3 = float(stats.skew(x, bias=False))
    g4 = float(stats.kurtosis(x, fisher=False, bias=False))
    vf = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr ** 2
    if vf <= 0:
        return None
    ep = math.sqrt(vf / (t - 1))
    sr0 = maximo_esperado_do_acaso(int(n_variantes), ep) or 0.0
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(vf)))


# ── dados ───────────────────────────────────────────────────────────────────

def _engine():
    from sqlalchemy import create_engine

    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(_warehouse_url())


def carregar_b3(engine) -> pd.DataFrame:
    q = ("select estrategia, data_inicio, data_fim, retorno::float8 as retorno, "
         "benchmark_retorno::float8 as ew from market.regua_series "
         "where rodada = %(r)s and classe = 'b3' order by estrategia, data_inicio")
    return pd.read_sql(q, engine, params={"r": RODADA_B3})


def carregar_fii(engine) -> pd.DataFrame:
    q = ("select execution_date, portfolio_return::float8 as retorno, "
         "benchmark_return::float8 as ifix, turnover::float8 as giro "
         "from market.fii_backtest_periods where backtest_run_id = %(r)s "
         "order by execution_date")
    return pd.read_sql(q, engine, params={"r": RODADA_FII})


def excesso_cdi_b3(b3: pd.DataFrame, cdi: pd.Series) -> pd.DataFrame:
    fatores = {}
    for ini, fim in b3[["data_inicio", "data_fim"]].drop_duplicates().itertuples(index=False):
        fatores[ini] = fator_cdi(cdi, ini, fim)
    faltam = sorted(str(k) for k, v in fatores.items() if v is None)
    if faltam:
        # safra anual sem CDI completo: o estudo para em vez de medir contra CDI parcial
        raise ValueError(f"CDI não cobre as safras {faltam}")
    b3 = b3.copy()
    b3["cdi"] = b3["data_inicio"].map(lambda d: fatores[d] - 1.0)
    b3["exc"] = b3["retorno"] - b3["cdi"]
    return b3.pivot(index="data_inicio", columns="estrategia", values="exc"), \
        b3.drop_duplicates("data_inicio").set_index("data_inicio")["cdi"], \
        b3.pivot(index="data_inicio", columns="estrategia", values="retorno"), \
        b3.drop_duplicates("data_inicio").set_index("data_inicio")["ew"]


def excesso_cdi_fii(fii: pd.DataFrame, cdi: pd.Series) -> pd.DataFrame:
    fii = fii.copy()
    def _mes(d):
        d = pd.Timestamp(d)
        return fator_cdi(cdi, d.replace(day=1).date(), d.date())
    fii["cdi"] = fii["execution_date"].map(lambda d: (_mes(d) or np.nan) - 1.0)
    fii["exc"] = fii["retorno"] - fii["cdi"]
    fii["exc_ifix"] = fii["ifix"] - fii["cdi"]
    fora = fii["cdi"].isna()
    fii.attrs["meses_sem_cdi_completo"] = [str(d) for d in fii.loc[fora, "execution_date"]]
    return fii[~fora]


# ── H2: cobertura do bootstrap na série anual ───────────────────────────────

def cobertura_bootstrap(n: int = 9, blocos=(1, 3), sims: int = 2000, sd: float = 0.30,
                        caudas: str = "normal") -> dict:
    """Simula excesso anual i.i.d. de média 0,10 e mede a cobertura do IC 95%.

    ``caudas='t3'`` usa t de Student com 3 graus de liberdade (caudas gordas),
    reescalada para o mesmo desvio -- a tentativa de refutar com dado tipo bolsa.
    """
    rng = np.random.default_rng(SEMENTE)
    mu = 0.10
    out = {f"bloco_{b}": 0 for b in blocos}
    out["t_student"] = 0
    for _ in range(sims):
        if caudas == "t3":
            x = mu + sd * rng.standard_t(3, n) / math.sqrt(3.0)
        else:
            x = rng.normal(mu, sd, n)
        for b in blocos:
            r2 = np.random.default_rng(rng.integers(1 << 31))
            bb = max(1, min(b, n))
            k = math.ceil(n / bb)
            ini = r2.integers(0, n, size=(2000, k))
            idx = ((ini[:, :, None] + np.arange(bb)[None, None, :]) % n).reshape(2000, -1)[:, :n]
            m = x[idx].mean(axis=1)
            lo, hi = np.percentile(m, [2.5, 97.5])
            out[f"bloco_{b}"] += lo <= mu <= hi
        se = x.std(ddof=1) / math.sqrt(n)
        tc = stats.t.ppf(0.975, n - 1)
        out["t_student"] += (x.mean() - tc * se) <= mu <= (x.mean() + tc * se)
    return {k: v / sims for k, v in out.items()} | {"n": n, "simulacoes": sims}


# ── H5: poder do corte |t| >= 3 com 9 safras ────────────────────────────────

def poder_corte_t(n: int = 9, irs=(0.25, 0.5, 1.0, 1.5), sims: int = 20000) -> dict:
    """Fração de amostras com |t| >= 3 quando o IR anual verdadeiro é ``ir``."""
    rng = np.random.default_rng(SEMENTE)
    out = {}
    for ir in irs:
        x = rng.normal(ir, 1.0, size=(sims, n))
        t = x.mean(axis=1) / (x.std(axis=1, ddof=1) / math.sqrt(n))
        out[f"ir_{ir}"] = float((np.abs(t) >= 3).mean())
    return out


# ── H4: walk-forward da escolha da variante ─────────────────────────────────

def walk_forward(exc: pd.DataFrame, ppa: int, minimo: int, criterio: str = "sortino") -> dict:
    """Em cada período t escolhe a estratégia com maior métrica em [0, t) e guarda o excesso em t.

    É uma COSTURA IDEALIZADA, não um backtest executável: o retorno de cada
    safra é o líquido da variante escolhida calculado com o giro e o IR da
    PRÓPRIA variante (``core.backtest_liquido.liquido_safras_b3``), não com a
    carteira que o seletor de fato carregava. A troca de variante gira mais
    que a variante sozinha, então o custo real é maior: o Sortino fora da
    amostra daqui é um teto, não uma estimativa (achado do Codex no PR #937).
    O efeito do IR (prejuízo acumulado de outra trilha) pode ir nos dois
    sentidos e não é medido.
    """
    fn = sortino if criterio == "sortino" else lambda x, p: float(np.mean(x))
    escolhas, oos = [], []
    for t in range(minimo, len(exc)):
        passado = exc.iloc[:t]
        notas = {c: fn(passado[c].to_numpy(), ppa) for c in exc.columns}
        notas = {c: (1e9 if v == math.inf else v) for c, v in notas.items() if not math.isnan(v)}
        melhor = max(notas, key=notas.get)
        escolhas.append({"periodo": str(exc.index[t]), "escolhida": melhor})
        oos.append(float(exc.iloc[t][melhor]))
    return {"escolhas": escolhas, "excesso_oos": oos}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default=str(RAIZ / "docs/estudos/regua_sortino_cdi_resultado.json"))
    args = ap.parse_args()

    cdi = carregar_cdi()
    eng = _engine()
    b3_raw = carregar_b3(eng)
    fii_raw = carregar_fii(eng)
    exc_b3, cdi_safra, ret_b3, ew = excesso_cdi_b3(b3_raw, cdi)
    fii = excesso_cdi_fii(fii_raw, cdi)

    res: dict = {"fontes": {"b3": RODADA_B3, "fii": RODADA_FII,
                            "cdi": "BCB/SGS 12 (data/public/cdi_diario.json.gz)"},
                 "cdi_por_safra": {str(k): v for k, v in cdi_safra.items()}}

    # H3: tabela B3 por Sortino contra o CDI, com a ordem da régua ao lado
    tabela = {}
    for est in exc_b3.columns:
        e = exc_b3[est].to_numpy()
        m = medir(e, 1, bloco=1)
        m["excesso_ew_medio"] = float((ret_b3[est] - ew).mean())
        m["dsr_rf_zero_n77"] = dsr(ret_b3[est].to_numpy(), 77)
        m["dsr_cdi_n77"] = dsr(e, 77)
        tabela[est] = m
    res["b3"] = tabela
    ordem_ew = sorted(tabela, key=lambda k: -tabela[k]["excesso_ew_medio"])
    ordem_sortino = sorted(tabela, key=lambda k: -(tabela[k]["sortino"] if math.isfinite(tabela[k]["sortino"]) else 1e9))
    rho = stats.spearmanr([ordem_ew.index(k) for k in tabela], [ordem_sortino.index(k) for k in tabela])
    res["h3_ordem"] = {"por_excesso_ew": ordem_ew, "por_sortino_cdi": ordem_sortino,
                       "spearman": float(rho.statistic), "p": float(rho.pvalue)}
    # índice equal-weight (bruto) contra o CDI, como referência
    res["b3_ew_contra_cdi"] = medir((ew - cdi_safra).to_numpy(), 1, bloco=1)

    # H4: walk-forward
    wf = walk_forward(exc_b3, 1, minimo=3, criterio="sortino")
    wf_m = walk_forward(exc_b3, 1, minimo=3, criterio="media")
    jan = exc_b3.iloc[3:]
    res["h4_walk_forward"] = {
        "natureza": ("costura idealizada: custo e IR de cada variante, não do seletor; "
                     "Sortino fora da amostra é teto (troca de variante gira mais)"),
        "por_sortino": wf | {"sortino_oos": sortino(np.array(wf["excesso_oos"]), 1)},
        "por_media": wf_m | {"sortino_oos": sortino(np.array(wf_m["excesso_oos"]), 1)},
        "mesma_janela_rota_valor": sortino(jan["rota_valor"].to_numpy(), 1),
        "mesma_janela_melhor_ex_post": max(
            (sortino(jan[c].to_numpy(), 1), c) for c in jan.columns
            if math.isfinite(sortino(jan[c].to_numpy(), 1))),
        "mesma_janela_mediana_das_22": float(np.nanmedian(
            [sortino(jan[c].to_numpy(), 1) for c in jan.columns])),
    }

    # FII rodada 71, mensal
    e = fii["exc"].to_numpy()
    res["fii"] = medir(e, 12, bloco=3) | {
        "dsr_rf_zero_n40": dsr(fii["retorno"].to_numpy(), 40),
        "dsr_cdi_n40": dsr(e, 40),
        "giro_medio_mensal": float(fii["giro"].mean()),
        "meses_fora_por_cdi_incompleto": fii.attrs.get("meses_sem_cdi_completo", []),
        "meses": [str(fii["execution_date"].min()), str(fii["execution_date"].max())]}
    res["ifix_contra_cdi"] = medir(fii["exc_ifix"].to_numpy(), 12, bloco=3)
    # walk-forward simples em FII: metade 1 x metade 2
    h = len(e) // 2
    res["fii_metades"] = {"sortino_1a": sortino(e[:h], 12), "sortino_2a": sortino(e[h:], 12),
                          "ifix_1a": sortino(fii["exc_ifix"].to_numpy()[:h], 12),
                          "ifix_2a": sortino(fii["exc_ifix"].to_numpy()[h:], 12)}

    # H2 e H5
    res["h2_cobertura_bootstrap_n9"] = cobertura_bootstrap()
    res["h2_cobertura_bootstrap_n9_caudas_gordas"] = cobertura_bootstrap(caudas="t3")
    # controle: na série mensal de FII (n=117) o bloco de 3 deve cobrir perto de 95%
    res["h2_cobertura_bootstrap_n117"] = cobertura_bootstrap(n=117, sims=500, sd=0.05)
    res["h5_poder_t3_n9"] = poder_corte_t()

    Path(args.saida).parent.mkdir(parents=True, exist_ok=True)
    Path(args.saida).write_text(json.dumps(res, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    _imprimir(res)
    return 0


def _imprimir(res: dict) -> None:
    print("CDI por safra:", {k[:4]: round(v, 4) for k, v in res["cdi_por_safra"].items()})
    print(f"\n{'estrategia':34} {'exc_cdi':>8} {'sortino':>8} {'IC95':>18} {'P<=0':>5} {'sharpe':>7} {'dsr0':>5} {'dsrCDI':>6} {'exc_ew':>7}")
    for k in res["h3_ordem"]["por_sortino_cdi"]:
        m = res["b3"][k]
        ic = m["sortino_ic"]["ic95"]
        print(f"{k:34} {m['excesso_cdi_medio_aa']:8.3f} {m['sortino']:8.2f} [{ic[0]:6.2f};{ic[1]:7.2f}] "
              f"{m['sortino_ic']['p_menor_que_zero']:5.2f} {m['sharpe']:7.2f} "
              f"{(m['dsr_rf_zero_n77'] or float('nan')):5.2f} {(m['dsr_cdi_n77'] or float('nan')):6.2f} {m['excesso_ew_medio']:7.3f}")
    ew = res["b3_ew_contra_cdi"]
    print(f"{'(pesos iguais, bruto)':34} {ew['excesso_cdi_medio_aa']:8.3f} {ew['sortino']:8.2f}")
    print("\nH3 spearman ordem excesso-EW x sortino-CDI:", round(res["h3_ordem"]["spearman"], 3), "p", round(res["h3_ordem"]["p"], 3))
    w = res["h4_walk_forward"]
    print("H4 walk-forward: sortino OOS escolhendo por sortino", round(w["por_sortino"]["sortino_oos"], 2),
          "| por media", round(w["por_media"]["sortino_oos"], 2),
          "| rota_valor mesma janela", round(w["mesma_janela_rota_valor"], 2),
          "| melhor ex post", w["mesma_janela_melhor_ex_post"],
          "| mediana", round(w["mesma_janela_mediana_das_22"], 2))
    print("   escolhas:", [x["escolhida"] for x in w["por_sortino"]["escolhas"]])
    f = res["fii"]
    print(f"\nFII r71: exc_cdi {f['excesso_cdi_medio_aa']:.3f} sortino {f['sortino']:.2f} IC {f['sortino_ic']['ic95']} "
          f"sharpe {f['sharpe']:.2f} IC {f['sharpe_ic']['ic95']} dsr0 {f['dsr_rf_zero_n40']} dsrCDI {f['dsr_cdi_n40']}")
    i = res["ifix_contra_cdi"]
    print(f"IFIX:    exc_cdi {i['excesso_cdi_medio_aa']:.3f} sortino {i['sortino']:.2f} IC {i['sortino_ic']['ic95']}")
    print("FII metades:", res["fii_metades"])
    print("\nH2 cobertura IC95 (n=9):", res["h2_cobertura_bootstrap_n9"])
    print("H2 caudas gordas (n=9):", res["h2_cobertura_bootstrap_n9_caudas_gordas"])
    print("H2 controle mensal (n=117):", res["h2_cobertura_bootstrap_n117"])
    print("H5 poder |t|>=3 (n=9):", res["h5_poder_t3_n9"])


if __name__ == "__main__":
    raise SystemExit(main())
