"""Remedição COTAHIST das estratégias B3 e da rodada 71 de FIIs (fila §10, item 2).

Protocolo registrado ANTES de rodar no vault
(``metodologia_estudo_portfolios.md``, §10 item 2a, 20/12/2026). Resumo:

* **Mesmas carteiras, dado melhor.** As 22 estratégias B3 usam os pesos por
  safra gravados em ``market.regua_series`` (rodada ``regua_b3_20261214``); a
  rodada 71 de FIIs usa ``holdings_json`` de ``market.fii_backtest_periods``.
  Nenhuma regra roda de novo: só o retorno de cada papel muda.
* **B3:** motor de pregão da Carteira 20 (``core.carteira20_retornos``) sobre o
  COTAHIST bruto, proventos de ``market.dividends`` e trocas de código de
  ``market.ticker_alias``. Sem as fotos da brapi (fora da base): os eventos de
  ações saem do próprio motor (``k`` ≠ 1) e das marcas B/G.
* **FII:** preço do COTAHIST (``fii_b3_security_history``) + rendimento oficial
  da CVM (``dy_patrimonial_mes`` × ``nav_per_share``).
* Tudo é lido pela versão congelada (``LeitorBase``), cujo carimbo vai junto do
  resultado. Exceção declarada: o CDI diário de ``data/public``.

Não soma no N: mesmas estratégias, dado melhor. O veredito novo substitui o
antigo.

Uso::

    python scripts/estudo_remedicao_cotahist_b3_fii.py --saida <arquivo.json>

O resultado traz números de estudo e vai para fora do repositório (vault).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from core.base_validada.versao import LeitorBase  # noqa: E402

RODADA_B3 = "regua_b3_20261214"
RODADA_FII = 71
SEMENTE = 20261214
REAMOSTRAS = 3000
N_B3, N_FII, N_TOTAL = 82, 58, 192
TAXA_DIVO11, TAXA_XFIX11 = 0.0050, 0.0030
CUSTO_FII = 0.0015 + 0.0010
SALTO_COTA = 1.8          # razão de preço mês a mês que pede conferência
FOLGA_NAV = 0.25          # o PL por cota tem de saltar na mesma proporção


# ── estatística (§3) ─────────────────────────────────────────────────────────

def _indices(n: int, bloco: int, rng) -> np.ndarray:
    """Bootstrap estacionário (Politis & Romano): blocos de tamanho geométrico."""
    if bloco <= 1:
        return rng.integers(0, n, size=(REAMOSTRAS, n))
    p = 1.0 / bloco
    idx = np.empty((REAMOSTRAS, n), dtype=int)
    for r in range(REAMOSTRAS):
        i = rng.integers(0, n)
        for t in range(n):
            if t > 0:
                i = rng.integers(0, n) if rng.random() < p else (i + 1) % n
            idx[r, t] = i
    return idx


def sortino(x, ppa):
    x = np.asarray(x, float)
    dd = math.sqrt(np.mean(np.minimum(x, 0.0) ** 2))
    if dd == 0:
        return math.inf if x.mean() > 0 else math.nan
    return float(x.mean() / dd * math.sqrt(ppa))


def sharpe(x, ppa):
    x = np.asarray(x, float)
    sd = x.std(ddof=1)
    return float(x.mean() / sd * math.sqrt(ppa)) if sd > 0 else math.nan


def dsr(x, n_variantes):
    from scipy import stats

    from core.laboratorio_limites import maximo_esperado_do_acaso
    x = np.asarray(x, float)
    t, sd = len(x), x.std(ddof=1)
    if t < 4 or sd == 0:
        return None
    sr = x.mean() / sd
    g3 = float(stats.skew(x, bias=False))
    g4 = float(stats.kurtosis(x, fisher=False, bias=False))
    vf = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr ** 2
    if vf <= 0:
        return None
    sr0 = maximo_esperado_do_acaso(int(n_variantes), math.sqrt(vf / (t - 1))) or 0.0
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(vf)))


def familia(excessos: pd.DataFrame, ppa: int, bloco: int) -> dict:
    """IC90 da média anualizada, Sortino/Sharpe e Romano-Wolf, reamostra pareada."""
    m = excessos.to_numpy(float)
    n, k = m.shape
    rng = np.random.default_rng(SEMENTE)
    idx = _indices(n, bloco, rng)
    medias = m.mean(axis=0)
    boot = np.stack([m[i].mean(axis=0) for i in idx])         # (R, k)
    se = boot.std(axis=0)
    se[se == 0] = np.nan
    t = medias / se
    cen = (boot - medias) / se
    ordem = np.argsort(-np.nan_to_num(t, nan=-np.inf))
    p = np.ones(k)
    ativos = list(range(k))
    pmax = 0.0
    for j in ordem:
        if not np.isfinite(t[j]):
            ativos.remove(j)
            continue
        mx = np.nanmax(cen[:, ativos], axis=1)
        pj = max(pmax, float(np.mean(mx >= t[j])))
        p[j] = pmax = pj
        ativos.remove(j)
    out = {}
    for c, col in enumerate(excessos.columns):
        x = m[:, c]
        lo, hi = np.percentile(boot[:, c] * ppa, [5, 95])
        out[col] = {
            "n": int(n), "excesso_medio_aa": float(medias[c] * ppa),
            "ic90_aa": [float(lo), float(hi)],
            "sortino": sortino(x, ppa), "sharpe": sharpe(x, ppa),
            "t": float(t[c]) if np.isfinite(t[c]) else None,
            "p_romano_wolf": float(p[c]),
            "dsr_n_classe": dsr(x, N_B3 if ppa == 1 else N_FII),
            "dsr_n_total": dsr(x, N_TOTAL),
        }
    return out


def passa(est: dict) -> bool:
    d1, d2 = est["dsr_n_classe"], est["dsr_n_total"]
    return bool(est["ic90_aa"][0] > 0 and est["p_romano_wolf"] < 0.10
                and d1 is not None and d2 is not None and min(d1, d2) > 0.95)


# ── referências ──────────────────────────────────────────────────────────────

def carregar_cdi() -> pd.Series:
    import gzip
    d = json.load(gzip.open(RAIZ / "data/public/cdi_diario.json.gz"))
    return pd.Series({pd.Timestamp(a): float(t) for a, t in d["serie"]}).sort_index()


FATORES_REDONDOS = sorted({float(n) for n in (2, 3, 4, 5, 8, 10, 20, 25, 50, 100, 1000)}
                          | {1.0 / n for n in (2, 3, 4, 5, 8, 10, 20, 25, 50, 100, 1000)})


def fator_redondo(razao: float) -> float | None:
    """Razão de desdobramento/grupamento redonda mais perto de ``razao``.

    None quando nenhuma fica a até ``FOLGA_NAV`` (log): aí não há evento
    confirmado e o salto não vira fator.
    """
    if not (razao and math.isfinite(razao) and razao > 0):
        return None
    c = min(FATORES_REDONDOS, key=lambda f: abs(math.log(razao / f)))
    return c if abs(math.log(razao / c)) < math.log(1 + FOLGA_NAV) else None


def fator_cdi(cdi: pd.Series, ini, fim) -> float | None:
    """CDI de ``ini`` (exclusivo) a ``fim`` (inclusivo); None se a série não cobre."""
    j = cdi[(cdi.index > pd.Timestamp(ini)) & (cdi.index <= pd.Timestamp(fim))]
    if j.empty or (j.index[0] - pd.Timestamp(ini)).days > 7 or (pd.Timestamp(fim) - j.index[-1]).days > 7:
        return None
    # A série guarda a taxa do dia em % ao dia.
    return float(np.prod(1.0 + j.to_numpy() / 100.0) - 1.0)


def conferir_cdi(cdi: pd.Series, selic: pd.DataFrame) -> dict:
    """CDI anualizado do mês contra a Selic média do mês na base congelada."""
    s = selic.copy()
    s["data"] = pd.to_datetime(s["data"]).dt.tz_localize(None).dt.to_period("M")
    difs = []
    for per, sel in zip(s["data"], s["Selic_Media"]):
        j = cdi[cdi.index.to_period("M") == per]
        if len(j) < 15 or not np.isfinite(sel):
            continue
        aa = float((1 + j.mean() / 100.0) ** 252 - 1) * 100
        difs.append(aa - float(sel))
    a = np.asarray(difs)
    return {"meses": int(len(a)), "dif_media_pp": float(a.mean()) if len(a) else None,
            "dif_max_abs_pp": float(np.abs(a).max()) if len(a) else None}


def indice_oficial(b: LeitorBase, ticker: str) -> pd.Series:
    df = b.ler("market.historical_prices", colunas=["date", "close"],
               onde="ticker = :t AND source LIKE 'b3_official_%'", params={"t": ticker})
    s = pd.Series(df["close"].astype(float).to_numpy(), index=pd.to_datetime(df["date"]))
    return s.sort_index()


def diario_b3(b: LeitorBase, ticker: str) -> pd.Series:
    df = b.ler("market.historical_prices", colunas=["date", "close"],
               onde="ticker = :t AND source = 'b3_cotahist'", params={"t": ticker})
    s = pd.Series(df["close"].astype(float).to_numpy(), index=pd.to_datetime(df["date"]))
    return s.sort_index()


def ret_serie(s: pd.Series, ini, fim, taxa_aa: float = 0.0) -> float | None:
    a = s[s.index <= pd.Timestamp(ini)]
    z = s[s.index <= pd.Timestamp(fim)]
    if a.empty or z.empty or (pd.Timestamp(ini) - a.index[-1]).days > 7 \
            or (pd.Timestamp(fim) - z.index[-1]).days > 7:
        return None
    anos = (pd.Timestamp(fim) - pd.Timestamp(ini)).days / 365.25
    return float(z.iloc[-1] / a.iloc[-1] * (1 - taxa_aa) ** anos - 1.0)


# ── B3 ───────────────────────────────────────────────────────────────────────

def painel_b3(b: LeitorBase, safras: list[int], info: dict,
              proventos: str = "desajustar") -> tuple[pd.DataFrame, dict]:
    """(diário, ids): preço, retorno total, renda e k por papel e pregão.

    ``b`` só precisa de ``ler`` e ``quebras``: serve a base congelada e também
    o leitor vivo do acompanhamento em papel (``acompanhar_ideias_papel``).
    """
    import core.b3_comparacao_estrategias as ce
    import core.carteira20_retornos as cr
    from core.b3_troca_codigo import mapa_de_trocas
    from core.b3_vigencia import janela_de_vigencia
    from core.dividend_types import renda_por_evento

    inicio0 = janela_de_vigencia(min(safras))[0]
    pg = b.ler("market.b3_security_history",
               colunas=["ticker", "trade_date", "bdi", "specification", "close", "fator_cotacao"],
               onde="bdi = ANY(:bdis) AND trade_date >= :i AND close > 0",
               params={"bdis": list(cr.BDIS_ACOES),
                       "i": (inicio0 - pd.Timedelta(days=180)).date()})
    pg["close"] = pg["close"].astype(float)
    pg["fator_cotacao"] = pg["fator_cotacao"].astype(float)
    pg["ticker"] = pg["ticker"].astype(str).str.strip().str.upper()
    al = b.ler("market.ticker_alias", colunas=["brapi_symbol", "b3_ticker", "motivo"])
    aliases = list(al.itertuples(index=False, name=None))
    dv = b.ler("market.dividends")
    dv = dv[dv["event_date"].notna() & (pd.to_numeric(dv["amount"], errors="coerce") > 0)]
    banco = renda_por_evento(dv)
    info["proventos_lidos"] = int(len(banco))

    mapa = mapa_de_trocas(None, aliases)
    ids = {t: mapa.get(t, t) for t in set(pg["ticker"]) | set(mapa)}
    pregoes = cr.pregoes_de_acoes(pg.to_dict("records"), set(ids))
    depois = (inicio0 - pd.Timedelta(days=90)).date()

    # 1ª passada: os dias de evento de ações que o próprio motor acha (k ≠ 1).
    d1 = cr.calcular(pregoes, banco, ids, depois, componentes=True)
    datas_ev: dict = {}
    for i, dia in zip(d1.loc[(d1["k"] - 1.0).abs() > 1e-9, "id"],
                      d1.loc[(d1["k"] - 1.0).abs() > 1e-9, "data"]):
        datas_ev.setdefault(i, []).append(pd.Timestamp(dia))
    pg = pg.sort_values(["ticker", "trade_date"])
    marca = pg["specification"].map(cr.letras_marca)
    ant = marca.groupby(pg["ticker"]).shift(1).fillna("")
    bg = [("B" in a and "B" not in z) or ("G" in a and "G" not in z) for a, z in zip(marca, ant)]
    for tk, dia in zip(pg.loc[bg, "ticker"], pg.loc[bg, "trade_date"]):
        datas_ev.setdefault(ids.get(tk, tk), []).append(pd.Timestamp(dia))
    info["papeis_com_evento_de_acoes"] = int(len(datas_ev))
    _, saiu = ce.proventos_de_base_conhecida(banco, datas_ev, lambda t: ids.get(t, t))
    info["proventos_com_evento_depois"] = int(saiu)

    # Emenda 2a.1 do protocolo (20/12/2026): retirar o provento com evento
    # depois zerava a renda de anos inteiros (ITUB4, WEGE3, BBAS3 com uma
    # bonificação mais tarde) e o motor rejeitava o ano. A base do valor do
    # banco é desconhecida (1º valor visto, coletas de datas diferentes), então
    # são três leituras que cercam a verdade: "retirar" (protocolo original,
    # puxa para baixo), "bruto" (valor como está) e "desajustar" (× os k do
    # próprio COTAHIST depois da data com, como se a coleta fosse de hoje;
    # puxa para cima).
    info["proventos_modo"] = proventos
    if proventos == "retirar":
        prov, _ = ce.proventos_de_base_conhecida(banco, datas_ev, lambda t: ids.get(t, t))
    elif proventos == "bruto":
        prov = banco
    eventos: dict = {}
    # O dia de salto sem evento (ret vazio) também tem k ≠ 1, mas é sintético:
    # só para a posição ficar parada. Não é evento de ações e não desajusta.
    sel = ((d1["k"] - 1.0).abs() > 1e-9) & d1["ret"].notna()
    for i, dia, k in zip(d1.loc[sel, "id"], d1.loc[sel, "data"], d1.loc[sel, "k"]):
        eventos.setdefault(i, []).append((pd.Timestamp(dia).date(), float(k)))
    ex = pd.to_datetime(banco["ex_date"], errors="coerce").fillna(
        pd.to_datetime(banco["event_date"], errors="coerce"))
    fat = [ce.fator_de_desajuste(eventos.get(ids.get(str(t).strip().upper(), str(t).strip().upper())), d)
           if pd.notna(d) else 1.0 for t, d in zip(banco["ticker"], ex)]
    if proventos == "desajustar":
        prov = banco.assign(amount=pd.to_numeric(banco["amount"], errors="coerce") * fat)
    info["proventos_com_fator_depois"] = int(sum(f != 1.0 for f in fat))

    # 2ª passada com os proventos de base conhecida.
    diario = cr.calcular(pregoes, prov, ids, depois, componentes=True)
    diario["data"] = pd.to_datetime(diario["data"])
    diario = diario.sort_values(["id", "data"]).reset_index(drop=True)
    # Gêmeo da quebra do FII: quebra de nível da base congelada que o motor
    # não explicou como evento (k = 1, ret cheio) tem retorno falso. O
    # primeiro pregão na data da quebra ou depois fica parado (ret vazio e k
    # que mantém a posição), como o motor faz no salto sem evento.
    qb = b.quebras("market.b3_security_history")
    neutras = []
    for t, dq in zip(qb["chave"], qb["data"]):
        idt = ids.get(str(t).strip().upper())
        if idt is None:
            continue
        g = diario[(diario["id"] == idt) & (diario["data"] >= dq)]
        if g.empty:
            continue
        i = g.index[0]
        if i == 0 or diario.at[i - 1, "id"] != idt:
            continue
        if abs(diario.at[i, "k"] - 1.0) <= 1e-9 and pd.notna(diario.at[i, "ret"]):
            diario.at[i, "k"] = diario.at[i - 1, "preco"] / diario.at[i, "preco"]
            diario.at[i, "ret"] = np.nan
            neutras.append({"ticker": str(t), "data": str(pd.Timestamp(dq).date())})
    info["quebras_neutralizadas"] = neutras
    return diario, ids


def retornos_b3(b: LeitorBase, safras: list[int], info: dict,
                proventos: str = "desajustar") -> dict:
    """({(id, safra): rendimentos_do_pregao}, ids) pelo motor, só com a base congelada.

    A chave é o id da cadeia de códigos (o código atual): as carteiras da régua
    guardam o código atual (ISAE4, AXIA3), e o pregão antigo está no código da
    época (TRPL4, ELET3). ``ids`` leva qualquer código ao id.
    """
    import core.b3_comparacao_estrategias as ce
    from core.b3_vigencia import janela_de_vigencia

    diario, ids = painel_b3(b, safras, info, proventos)
    por_id = {i: g for i, g in diario.groupby("id")}
    tol = pd.Timedelta(days=ce.TOLERANCIA_PONTA_DIAS)

    def ponta(g, data):
        h = g[(g["data"] <= data) & (g["data"] >= data - tol)]
        return None if h.empty else h["data"].iloc[-1]

    saida = {}
    for s in safras:
        ini, fim = janela_de_vigencia(s)
        vespera = ini - pd.Timedelta(days=1)
        for idt in sorted(set(ids.values())):
            g = por_id.get(idt)
            if g is None:
                continue
            a, z = ponta(g, vespera), ponta(g, fim)
            if a is None or z is None or z <= a:
                continue
            h = g[(g["data"] >= a) & (g["data"] <= z)]
            r = ce.rendimentos_do_pregao(
                zip(h["preco"], h["ret"], h["k"], h["renda"], h["renda_imputada"]))
            if r is not None:
                saida[(idt, s)] = r
    return saida, ids


def total(r: dict) -> float:
    return (1.0 + r["preco"]) * (1.0 + r["fator"]) - 1.0


def medir_b3(b: LeitorBase, cdi: pd.Series, proventos: str = "desajustar") -> dict:
    from core.b3_precos_saneamento import limites_winsor
    from core.b3_safras import WINSOR_MIN_PAPEIS, WINSOR_PCT_ALTO, WINSOR_PCT_BAIXO
    from core.backtest_liquido import liquido_safras_b3

    rs = b.ler("market.regua_series", onde="rodada = :r AND classe = 'b3'",
               params={"r": RODADA_B3})
    rs["safra"] = pd.to_datetime(rs["data_inicio"]).dt.year
    safras = sorted(rs["safra"].unique().tolist())
    info: dict = {}
    pap, ids = retornos_b3(b, safras, info, proventos)

    # Winsorização 1/99 por safra sobre todos os papéis com preço nas pontas.
    lim = {}
    for s in safras:
        vals = [total(v) for (t, ss), v in pap.items() if ss == s]
        lim[s] = limites_winsor(vals, pct_baixo=WINSOR_PCT_BAIXO, pct_alto=WINSOR_PCT_ALTO,
                                minimo=WINSOR_MIN_PAPEIS)
        info.setdefault("papeis_com_preco_por_safra", {})[str(s)] = len(vals)

    def ret_papel(t, s):
        t = str(t).strip().upper()
        v = pap.get((ids.get(t, t), s))
        if v is None:
            return None
        x = total(v)
        if lim[s] is not None:
            x = min(max(x, lim[s][0]), lim[s][1])
        return x

    idiv, ibov = indice_oficial(b, "IDIV"), indice_oficial(b, "IBOV")
    linhas, ref = [], {}
    for s in safras:
        ini = pd.Timestamp(s, 4, 1) - pd.Timedelta(days=1)
        fim = pd.Timestamp(s + 1, 3, 31)
        ref[s] = {"cdi": fator_cdi(cdi, ini, fim),
                  "idiv_menos_taxa": ret_serie(idiv, ini, fim, TAXA_DIVO11),
                  "ibov": ret_serie(ibov, ini, fim)}
    for est, g in rs.groupby("estrategia"):
        g = g.sort_values("safra")
        seq, brutos = [], []
        for _, row in g.iterrows():
            s, pesos = int(row["safra"]), dict(row["pesos"] or {})
            if not pesos:
                seq.append(({}, {}))
                brutos.append(None)
                continue
            rets = {t: ret_papel(t, s) for t in pesos}
            sem = sum(float(w) for t, w in pesos.items() if rets[t] is None)
            bru = sum(float(w) * (rets[t] or 0.0) for t, w in pesos.items())
            info.setdefault("sem_preco", {}).setdefault(str(s), set()).update(
                t for t in pesos if rets[t] is None)
            seq.append((pesos, {t: (r or 0.0) for t, r in rets.items()}))
            brutos.append((bru, sem))
        liq = liquido_safras_b3(seq)
        for (_, row), br, lq in zip(g.iterrows(), brutos, liq):
            s = int(row["safra"])
            if br is None:
                # Ano em caixa: rende o CDI da janela, menos o custo e o IR de
                # zerar a carteira da trajetória NOVA (não os da rodada antiga).
                cx = ref[s]["cdi"]
                cx = np.nan if cx is None else cx
                novo = cx - (lq["custo"] if lq else 0.0)
                novo_ir = novo - (lq["ir"] if lq else 0.0)
                cob, bruto = None, None
                renorm = novo
            else:
                bruto, sem = br
                novo = bruto - lq["custo"]
                novo_ir = novo - lq["ir"]
                cob = 1.0 - sem
                # Sensibilidade declarada: só os papéis com preço, pesos renormalizados.
                renorm = (bruto / cob if cob > 0 else 0.0) - lq["custo"]
            linhas.append({"estrategia": est, "safra": s, "caixa": br is None,
                           "antigo": float(row["retorno"]), "novo_bruto": bruto,
                           "novo": novo, "novo_com_ir": novo_ir, "cobertura_peso": cob,
                           "novo_renormalizado": renorm,
                           "ew_antigo": row["benchmark_retorno"], **ref[s]})
    df = pd.DataFrame(linhas)
    df["exc_cdi"] = df["novo"] - df["cdi"]
    df["exc_cdi_antigo"] = df["antigo"] - df["cdi"]
    df["exc_idiv"] = df["novo"] - df["idiv_menos_taxa"]
    df["exc_cdi_renorm"] = df["novo_renormalizado"] - df["cdi"]

    piv = lambda col, d=df: d.pivot(index="safra", columns="estrategia", values=col)  # noqa: E731
    fam_cdi = familia(piv("exc_cdi"), 1, 1)
    fam_idiv = familia(piv("exc_idiv"), 1, 1)
    fam_ant = familia(piv("exc_cdi_antigo"), 1, 1)
    fam_ren = familia(piv("exc_cdi_renorm"), 1, 1)
    sem20 = familia(piv("exc_cdi", df[df["safra"] != 2020]), 1, 1)
    sem20_idiv = familia(piv("exc_idiv", df[df["safra"] != 2020]), 1, 1)
    resumo = {}
    for est in sorted(df["estrategia"].unique()):
        d = df[df["estrategia"] == est]
        cagr = lambda x: float(np.prod(1 + np.asarray(x, float)) ** (1 / len(x)) - 1)  # noqa: E731
        resumo[est] = {
            "cagr_antigo": cagr(d["antigo"]), "cagr_novo": cagr(d["novo"]),
            "cagr_novo_com_ir": cagr(d["novo_com_ir"].fillna(d["novo"])),
            "cagr_novo_sem_2020": cagr(d.loc[d["safra"] != 2020, "novo"]),
            "cagr_novo_renormalizado": cagr(d["novo_renormalizado"]),
            "cobertura_min": float(d["cobertura_peso"].min()) if d["cobertura_peso"].notna().any() else None,
            "vs_cdi": fam_cdi[est], "vs_idiv": fam_idiv[est], "vs_cdi_antigo": fam_ant[est],
            "vs_cdi_sem_2020": sem20[est], "vs_cdi_renormalizado": fam_ren[est], "vs_idiv_sem_2020": sem20_idiv[est],
            "passa_s9": passa(fam_cdi[est]) and passa(fam_idiv[est])
            and sem20[est]["ic90_aa"][0] > 0,
        }
    info["sem_preco"] = {k: sorted(v) for k, v in info.get("sem_preco", {}).items()}
    refs = pd.DataFrame(ref).T
    cagr_ref = {c: float(np.prod(1 + refs[c].astype(float)) ** (1 / len(refs)) - 1)
                for c in refs.columns if refs[c].notna().all()}
    return {"info": info, "referencias_por_safra": {str(k): v for k, v in ref.items()},
            "cagr_referencias": cagr_ref, "estrategias": resumo,
            "linhas": df.to_dict("records")}


# ── FII ──────────────────────────────────────────────────────────────────────

FUNDOS_B3 = "market.fundos_b3_security_history"


def precos_fii(b: LeitorBase, tickers: list[str], desde) -> pd.DataFrame:
    """Pregões dos fundos da rodada: ticker, trade_date, close.

    * O código antigo de uma troca (``core.fii_troca_codigo``) empresta o
      passado ao atual; no dia que os dois têm, vale o atual.
    * Fundo sem pregão no BDI 12 (Fiagro: BDI 13 até 2024, 14 depois) vem de
      ``market.fundos_b3_security_history``, quando a versão a tem.
    * Mesmo ticker e dia em mais de uma linha: vale a de maior volume.
    """
    from core.fii_troca_codigo import antigos_de, unir_codigo_antigo

    pedidos = sorted(set(tickers) | set(antigos_de(tickers)))
    colunas = ["ticker", "trade_date", "close", "financial_volume"]
    onde = "ticker = ANY(:t) AND trade_date >= :i AND close > 0"
    px = b.ler("market.fii_b3_security_history", colunas=colunas, onde=onde,
               params={"t": pedidos, "i": desde})
    faltam = sorted(set(pedidos) - set(px["ticker"]))
    if faltam and b.tem(FUNDOS_B3):
        px = pd.concat([px, b.ler(FUNDOS_B3, colunas=colunas, onde=onde,
                                  params={"t": faltam, "i": desde})], ignore_index=True)
    px["trade_date"] = pd.to_datetime(px["trade_date"])
    px = (px.sort_values("financial_volume").drop_duplicates(["ticker", "trade_date"], keep="last")
          .sort_values(["ticker", "trade_date"]))
    unidos = unir_codigo_antigo(px.rename(columns={"trade_date": "date"}))
    out = (unidos.rename(columns={"date": "trade_date"})
                 .sort_values(["ticker", "trade_date"]).reset_index(drop=True))
    out.attrs["de_fundos"] = sorted(set(faltam) & set(px["ticker"])) if faltam else []
    return out


def quebras_fii(b: LeitorBase, de_fundos: list[str]) -> dict[str, list]:
    """Quebras de nível por fundo, na mesma fonte de onde veio o preço.

    As de ``fii_b3_security_history`` valem para todos; as da tabela de
    fundos, só para os tickers lidos dela (``precos_fii``). Quebra marcada no
    código antigo de uma troca passa ao código atual, que herdou a série.
    """
    from core.fii_troca_codigo import PARES_FII_CONHECIDOS

    partes = [b.quebras("market.fii_b3_security_history")]
    if de_fundos and b.tem(FUNDOS_B3):
        q = b.quebras(FUNDOS_B3)
        partes.append(q[q["chave"].isin(de_fundos)])
    qb = pd.concat(partes, ignore_index=True)
    qb["chave"] = qb["chave"].replace(PARES_FII_CONHECIDOS)
    return {t: sorted(set(g["data"])) for t, g in qb.groupby("chave")}


def medir_fii(b: LeitorBase, cdi: pd.Series) -> dict:
    from core.backtest_liquido import IR_FII_GANHO, RastreadorIR

    per = b.ler("market.fii_backtest_periods", onde="backtest_run_id = :r",
                params={"r": RODADA_FII}).sort_values("decision_date").reset_index(drop=True)
    per["decision_date"] = pd.to_datetime(per["decision_date"])
    per["execution_date"] = pd.to_datetime(per["execution_date"])
    # Período com fundo sumido (coverage < 1): o backtest gravou os pesos já
    # renormalizados entre os sobreviventes e não gravou o peso ausente, então
    # a carteira escolhida não se reconstrói. Fica fora das estatísticas
    # comparáveis (mesma regra de scripts/estudo_fii_contra_ifix.py).
    from scripts.estudo_fii_contra_ifix import periodos_com_fundo_sumido
    per["pesos_incompletos"] = periodos_com_fundo_sumido(per["coverage"].fillna(1.0))
    tickers = sorted({t for h in per["holdings_json"] for t in (h or {})})
    px = precos_fii(b, tickers, (per["decision_date"].min() - pd.Timedelta(days=40)).date())
    precos = {t: pd.Series(g["close"].astype(float).to_numpy(), index=g["trade_date"])
              for t, g in px.groupby("ticker")}
    ob = b.ler("market.fii_metric_observations",
               colunas=["ticker", "metric_name", "value_numeric", "reference_date", "available_at"],
               onde="ticker = ANY(:t) AND source = 'cvm_informe_mensal' "
                    "AND metric_name IN ('dy_patrimonial_mes', 'nav_per_share')",
               params={"t": tickers})
    ob["mes"] = pd.to_datetime(ob["reference_date"]).dt.to_period("M")
    ob = ob.sort_values("available_at").drop_duplicates(["ticker", "metric_name", "mes"], keep="last")
    cvm = ob.pivot_table(index=["ticker", "mes"], columns="metric_name", values="value_numeric",
                         aggfunc="last")
    quebras = quebras_fii(b, px.attrs.get("de_fundos", []))
    ifix = indice_oficial(b, "IFIX")
    xfix = diario_b3(b, "XFIX11")

    def preco(t, d):
        s = precos.get(t)
        if s is None:
            return None
        h = s[(s.index <= d) & (s.index >= d - pd.Timedelta(days=20))]
        return None if h.empty else float(h.iloc[-1])

    def nav(t, mes):
        try:
            return float(cvm.loc[(t, mes), "nav_per_share"])
        except KeyError:
            return None

    eventos, sem_rend, sem_preco, cruzou_quebra = [], 0, 0, []
    ir = RastreadorIR(IR_FII_GANHO)
    linhas = []
    for _, row in per.iterrows():
        ini, fim = row["decision_date"], row["execution_date"]
        h = dict(row["holdings_json"] or {})
        if not h:
            # Zerar a carteira realiza o ganho da trajetória NOVA: o IR é o do
            # rastreador daqui, não o da rodada (que não está gravado à parte).
            # Caixa ao CDI do período (a rodada usou a Selic do cenário).
            imposto = ir.rebalancear({})
            cx = fator_cdi(cdi, ini, fim)
            novo = (np.nan if cx is None else cx) - float(row["turnover"]) * CUSTO_FII - imposto
            linhas.append({"decisao": ini, "execucao": fim, "caixa": True,
                           "antigo": float(row["portfolio_return"]),
                           "novo": novo, "bruto": None, "ir": imposto,
                           "novo_renormalizado": novo,
                           "cobertura": None, "sem_preco_ou_rendimento": [],
                           "pesos_incompletos": bool(row["pesos_incompletos"])})
            continue
        tot, renda, pr = {}, {}, {}
        for t in h:
            p0, p1 = preco(t, ini), preco(t, fim)
            if p0 is None or p1 is None:
                sem_preco += 1
                continue
            k = 1.0
            razao = p1 / p0
            if razao > SALTO_COTA or razao < 1 / SALTO_COTA:
                n0, n1 = nav(t, ini.to_period("M")), nav(t, fim.to_period("M"))
                if n0 and n1 and abs(math.log((n1 / n0) / razao)) < math.log(1 + FOLGA_NAV):
                    # O PL do mês confirma que houve evento de cotas, mas n0/n1
                    # carrega também o desempenho do mês: o fator é a razão
                    # redonda mais perto dele (10:1, 1:10...), não n0/n1 cru.
                    k = fator_redondo(n0 / n1)
                    if k is not None:
                        eventos.append({"ticker": t, "mes": str(fim.to_period("M")), "fator": k,
                                        "razao_pl": n0 / n1})
                    else:
                        k = 1.0
            # Quebra de nível da base congelada no intervalo e o PL não explicou:
            # o retorno de preço que a atravessa é falso (docs/base_validada.md).
            # A posição fica parada no preço, como o motor B3 faz no salto sem
            # evento; o rendimento da CVM continua.
            if k == 1.0 and any(ini < q <= fim for q in quebras.get(t, [])):
                k = p0 / p1
                cruzou_quebra.append({"ticker": t, "mes": str(fim.to_period("M"))})
            mes = fim.to_period("M")
            try:
                rend = float(cvm.loc[(t, mes), "dy_patrimonial_mes"]) * float(cvm.loc[(t, mes), "nav_per_share"])
                if not np.isfinite(rend):
                    raise KeyError
            except KeyError:
                # Rendimento não observado não é rendimento zero: a posição
                # fica de fora, como a sem preço (cobertura e renormalizado).
                sem_rend += 1
                continue
            pr[t] = p1 * k / p0 - 1.0
            renda[t] = rend * k / p0
            tot[t] = pr[t] + renda[t]
        cob = sum(w for t, w in h.items() if t in tot)
        bruto = sum(w * tot.get(t, 0.0) for t, w in h.items())
        imposto = ir.rebalancear(h)
        ir.evoluir(tot, renda)
        liq = bruto - float(row["turnover"]) * CUSTO_FII - imposto
        # Sensibilidade declarada: só os fundos com preço, pesos renormalizados.
        renorm = (bruto / cob if cob > 0 else 0.0) - float(row["turnover"]) * CUSTO_FII - imposto
        linhas.append({"decisao": ini, "execucao": fim, "caixa": False,
                       "antigo": float(row["portfolio_return"]), "novo": liq, "bruto": bruto,
                       "novo_renormalizado": renorm, "ir": imposto, "cobertura": cob,
                       "sem_preco_ou_rendimento": sorted(t for t in h if t not in tot),
                       "pesos_incompletos": bool(row["pesos_incompletos"])})
    df = pd.DataFrame(linhas)
    df["cdi"] = [fator_cdi(cdi, a, z) for a, z in zip(df["decisao"], df["execucao"])]
    df["ifix_menos_taxa"] = [ret_serie(ifix, a, z, TAXA_XFIX11) for a, z in zip(df["decisao"], df["execucao"])]
    df["xfix11"] = [ret_serie(xfix, a, z) for a, z in zip(df["decisao"], df["execucao"])]
    ok = df[~df["pesos_incompletos"]].dropna(subset=["cdi", "ifix_menos_taxa"])
    exc = pd.DataFrame({"novo_vs_cdi": ok["novo"] - ok["cdi"],
                        "novo_vs_ifix": ok["novo"] - ok["ifix_menos_taxa"],
                        "antigo_vs_cdi": ok["antigo"] - ok["cdi"],
                        "renorm_vs_cdi": ok["novo_renormalizado"] - ok["cdi"],
                        "renorm_vs_ifix": ok["novo_renormalizado"] - ok["ifix_menos_taxa"]})
    fam = familia(exc, 12, 6)
    xf = df[~df["pesos_incompletos"]].dropna(subset=["xfix11", "cdi"])
    fam_x = familia(pd.DataFrame({"novo_vs_xfix11": xf["novo"] - xf["xfix11"]}), 12, 6)
    anual = lambda x: float(np.prod(1 + np.asarray(x, float)) ** (12 / len(x)) - 1)  # noqa: E731
    return {
        "periodos": int(len(df)), "periodos_comparaveis": int(len(ok)),
        "periodos_pesos_incompletos": int(df["pesos_incompletos"].sum()),
        "eventos_de_cota": eventos, "posicoes_sem_preco": sem_preco,
        "posicoes_em_quebra_de_nivel": cruzou_quebra,
        "posicoes_sem_rendimento_cvm": sem_rend,
        "cobertura_media": float(df["cobertura"].dropna().mean()),
        "aa": {"antigo": anual(ok["antigo"]), "novo": anual(ok["novo"]),
               "novo_bruto": anual(ok["bruto"].fillna(ok["novo"])),
               "novo_renormalizado": anual(ok["novo_renormalizado"]),
               "cdi": anual(ok["cdi"]), "ifix_menos_taxa": anual(ok["ifix_menos_taxa"]),
               "novo_desde_xfix": anual(xf["novo"]), "xfix11": anual(xf["xfix11"]),
               "n_xfix": int(len(xf))},
        "testes": {**fam, **fam_x},
        "passa_s9": passa(fam["novo_vs_cdi"]) and passa(fam["novo_vs_ifix"]),
        "linhas": df.to_dict("records"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saida", required=True, type=Path)
    ap.add_argument("--so", choices=["b3", "fii"])
    ap.add_argument("--proventos-b3", choices=["desajustar", "bruto", "retirar"],
                    default="desajustar")
    a = ap.parse_args()
    cdi = carregar_cdi()
    res: dict = {}
    with LeitorBase() as b:
        res["conferencia_cdi_vs_selic_da_base"] = conferir_cdi(
            cdi, b.ler("public.info_economica_mensal", colunas=["data", "Selic_Media"]))
        if a.so in (None, "b3"):
            res["b3"] = medir_b3(b, cdi, a.proventos_b3)
        if a.so in (None, "fii"):
            res["fii"] = medir_fii(b, cdi)
        res["carimbo"] = b.carimbo()
    a.saida.parent.mkdir(parents=True, exist_ok=True)
    a.saida.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"gravado em {a.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
