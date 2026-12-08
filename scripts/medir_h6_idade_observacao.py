# -*- coding: utf-8 -*-
"""H6 do laboratório: limite de idade da observação no motor PIT de FII.

Mede, no armazém local e com o motor de produção, a regra A (observação mais
nova sempre vale) contra a regra B (observação com mais de 45 dias não
sobrepõe o valor calculado), como pré-registrado em
``docs/metodologia_fiis_v6_10.md`` ("H6 — limite de idade da observação").

Não grava nada no banco. Escreve só ``local_staging/laboratorio/`` (fora do
git). Rode da raiz do repositório:

    python scripts/medir_h6_idade_observacao.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from core.dividend_types import apenas_renda, renda_por_evento  # noqa: E402
from data_pipeline.market import fii_pit as pit  # noqa: E402
from scripts.publish_fii_selection_from_local import _warehouse_url  # noqa: E402

LIMITE_DIAS = 45
DECISOES = ["2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30"]
PRIMARIAS = ["2026-08-31", "2026-09-30"]
HORIZONTE = 60
FOLGA_DIAS = 10
MESES_MINIMOS = 10
REAMOSTRAGENS = 10_000
SEMENTE = 42
MARGEM_SPEARMAN = -0.05
MINIMO_FUNDOS = 30
TETO_CARREGADO_DEPOIS = 0.10
METRICAS = ("dy_12m", "liquidez_diaria", "total_return_trend", "max_drawdown",
            "income_growth_per_share_3y", "income_recurrence")
SAIDA = ROOT / "local_staging" / "laboratorio" / "h6_idade_observacao.json"


def _rodar(limite, quadros, fita, fita_diaria) -> tuple[dict, dict]:
    """Roda o motor e devolve (linhas por (data, ticker), score por (data, ticker))."""
    prices, dividends, observations, exposures, funds = quadros
    capturadas: dict[tuple[str, str], dict] = {}
    original = pit.score_fiis_by_type

    def captura(rows, *, as_of, **kwargs):
        resultado = original(rows, as_of=as_of, **kwargs)
        for row in rows:
            capturadas[(as_of.isoformat(), str(row["ticker"]))] = {
                k: copy.copy(row.get(k)) for k in (*METRICAS, "price", "tipo")}
        return resultado

    pit.score_fiis_by_type = captura
    try:
        snaps = pit.reconstruct_snapshots(
            prices, dividends, observations, exposures, funds,
            decision_dates=DECISOES, fita=fita, fita_diaria=fita_diaria,
            idade_maxima_observacao_dias=limite)
    finally:
        pit.score_fiis_by_type = original
    scores = {(s["reference_date"], s["ticker"]): float(s["score"]) for s in snaps
              if s.get("score") is not None}
    return capturadas, scores


def _diferem(a, b) -> bool:
    if a is None or b is None:
        return (a is None) != (b is None)
    return abs(float(a) - float(b)) > 1e-12


def _spearman(x, y) -> float:
    if len(x) < 3:
        return float("nan")
    return float(pd.Series(x).rank().corr(pd.Series(y).rank()))


def _bootstrap(tabela: pd.DataFrame) -> dict:
    """IC de 95% por conglomerado de fundo: o fundo leva todas as suas decisões."""
    grupos = {t: g for t, g in tabela.groupby("ticker")}
    tickers = np.array(list(grupos))
    rng = np.random.default_rng(SEMENTE)
    eam, drho = [], []
    for _ in range(REAMOSTRAGENS):
        sorteio = rng.choice(tickers, size=len(tickers), replace=True)
        amostra = pd.concat([grupos[t] for t in sorteio], ignore_index=True)
        eam.append(float((amostra["erro_a"] - amostra["erro_b"]).mean()))
        drho.append(_spearman(amostra["dy_b"], amostra["real"])
                    - _spearman(amostra["dy_a"], amostra["real"]))
    eam, drho = np.array(eam), np.array(drho)
    pegar = lambda v: [float(np.nanpercentile(v, 2.5)), float(np.nanpercentile(v, 97.5))]  # noqa: E731
    return {"eam_ic95": pegar(eam), "drho_ic95": pegar(drho)}


def medir() -> dict:
    engine = create_engine(_warehouse_url().replace("postgresql://", "postgresql+psycopg2://"))
    with engine.connect() as conn:
        quadros = pit._load_frames(conn)
        fita = pit._load_fita_mensal(conn)
        fita_diaria = pit._load_fita_diaria(conn)
        bruto = pd.read_sql(text(
            "SELECT ticker, type, ex_date, payment_date, amount, created_at FROM market.dividends "
            "WHERE amount > 0"), conn)
        cotas = pit.bases_de_cotas_do_armazem(conn)
    _, dividends, observations, _, _ = quadros
    hoje = pd.Timestamp("2026-12-07")
    renda_total = renda_por_evento(dividends).copy()
    renda_total["ex_date"] = pd.to_datetime(renda_total["ex_date"], errors="coerce")
    # Só o horizonte realizado exige data-ex; a proveniência (abaixo) usa o
    # quadro completo, que inclui evento só com data de pagamento.
    renda = renda_total.dropna(subset=["ex_date"]).copy()
    ultimo_provento = renda.loc[renda["ex_date"] <= hoje, "ex_date"].max()

    linhas_a, score_a = _rodar(None, quadros, fita, fita_diaria)
    linhas_b, score_b = _rodar(LIMITE_DIAS, quadros, fita, fita_diaria)

    bruto["ex_date"] = pd.to_datetime(bruto["ex_date"], errors="coerce")
    bruto["created_at"] = pd.to_datetime(bruto["created_at"], utc=True)
    # A trava de vazamento olha só os eventos que entram no DY: renda (sem
    # amortização) e os que sobrevivem à junção por evento de `renda_por_evento`,
    # um por (ticker, tipo, data-ex, pagamento, valor). `created_at` é o da linha
    # bruta idêntica ao evento; se o evento é soma de linhas, vale a mais nova do
    # (ticker, tipo, data-ex). Dois tipos no mesmo dia não se mascaram.
    bruto_renda = apenas_renda(bruto).copy()
    bruto_renda["payment_date"] = pd.to_datetime(bruto_renda.get("payment_date"), errors="coerce")
    bruto_renda["amount"] = pd.to_numeric(bruto_renda["amount"], errors="coerce").astype(float)
    renda_total["amount"] = pd.to_numeric(renda_total["amount"], errors="coerce").astype(float)
    renda["amount"] = pd.to_numeric(renda["amount"], errors="coerce").astype(float)
    chave = ["ticker", "type", "ex_date", "payment_date", "amount"]
    renda_total["payment_date"] = pd.to_datetime(renda_total["payment_date"], errors="coerce")
    exato = bruto_renda.groupby(chave, dropna=False)["created_at"].min().reset_index()
    do_dia = (bruto_renda.groupby(["ticker", "type", "ex_date"], dropna=False)["created_at"]
              .max().rename("created_dia").reset_index())
    primeiro_carregamento = (renda_total.merge(exato, on=chave, how="left")
                             .merge(do_dia, on=["ticker", "type", "ex_date"], how="left"))
    primeiro_carregamento["created_at"] = primeiro_carregamento["created_at"].fillna(
        primeiro_carregamento["created_dia"])
    primeiro_carregamento = primeiro_carregamento.dropna(subset=["created_at"])
    # Data efetiva do predictor: `event_date` (COALESCE(pagamento, data-ex) na
    # tabela), com os mesmos recuos de `_monthly_market_features`. A janela dos
    # 12 meses do DY corre sobre ela, não sobre a data-ex.
    efetiva = pd.to_datetime(primeiro_carregamento.get("event_date"), errors="coerce")
    primeiro_carregamento["data_efetiva"] = efetiva.fillna(
        primeiro_carregamento["ex_date"]).fillna(primeiro_carregamento["payment_date"])

    obs = observations.copy()
    obs["reference_date"] = pd.to_datetime(obs["reference_date"])
    obs["knowledge_at"] = pd.to_datetime(obs["knowledge_at"], utc=True)

    por_decisao: dict[str, dict] = {}
    tabelas = []
    for data in DECISOES:
        d = pd.Timestamp(data)
        corte = pd.Timestamp(d.date().isoformat() + "T23:59:59Z")
        fim = d + pd.Timedelta(days=HORIZONTE)
        horizonte_fecha = bool(fim <= ultimo_provento - pd.Timedelta(days=FOLGA_DIAS))
        tickers = sorted({t for (dd, t) in linhas_a if dd == data})
        mudam = {m: 0 for m in METRICAS}
        diferentes = []
        for t in tickers:
            ra, rb = linhas_a[(data, t)], linhas_b.get((data, t), {})
            for m in METRICAS:
                if _diferem(ra.get(m), rb.get(m)):
                    mudam[m] += 1
            if _diferem(ra.get("dy_12m"), rb.get("dy_12m")):
                diferentes.append(t)
        janela = renda[(renda["ex_date"] > d - pd.Timedelta(days=365)) & (renda["ex_date"] <= d)]
        meses = janela.assign(mes=janela["ex_date"].dt.to_period("M")).groupby("ticker")["mes"].nunique()
        mensais = [t for t in diferentes if int(meses.get(t, 0)) >= MESES_MINIMOS]
        futuro = renda[(renda["ex_date"] > d) & (renda["ex_date"] <= fim)]
        pago = futuro.groupby("ticker")["amount"].sum()
        # Desdobramento/grupamento no horizonte: o provento futuro estaria na cota
        # nova e o preço de d na cota velha. Esses fundos saem da comparação
        # (a mesma faixa e a mesma limpeza de pico do motor).
        com_evento_de_cotas = set()
        for t in diferentes:
            serie = cotas.get(t)
            if serie is None:
                continue
            # a série é indexada no fim do mês: inclui o mês do fim do horizonte inteiro
            # (evento no meio dele é ambíguo e sai por cautela)
            serie = pd.to_numeric(serie.loc[:fim + pd.offsets.MonthEnd(0)], errors="coerce")
            serie = serie[(serie > 0) & np.isfinite(serie)]
            if len(serie) < 2:
                continue
            serie = pit._base_de_cotas_sem_pico(serie)
            antes = serie.loc[:d]
            if len(antes) and pit._fora_da_faixa(float(serie.iloc[-1] / antes.iloc[-1])):
                com_evento_de_cotas.add(t)
        novos = primeiro_carregamento[
            (primeiro_carregamento["data_efetiva"] > d - pd.Timedelta(days=365))
            & (primeiro_carregamento["data_efetiva"] <= d)
            & (primeiro_carregamento["created_at"] > corte)]
        depois = sorted(set(novos["ticker"]) & set(mensais))
        elegiveis = obs[(obs["knowledge_at"] <= corte) & (obs["reference_date"] <= d)
                        & (obs["metric_name"] == "dy_12m") & obs["ticker"].isin(diferentes)]
        empates = elegiveis.groupby(["ticker", "reference_date", "knowledge_at"])["value_numeric"].nunique()
        deltas = [abs(float(linhas_a[(data, t)]["dy_12m"] or 0)
                      - float(linhas_b[(data, t)]["dy_12m"] or 0)) * 100 for t in diferentes
                  if linhas_a[(data, t)].get("dy_12m") is not None
                  and linhas_b[(data, t)].get("dy_12m") is not None]
        por_decisao[data] = {
            "fundos": len(tickers), "dy_12m_difere": len(diferentes),
            "mensais_que_diferem": len(mensais), "horizonte_fecha": horizonte_fecha,
            "variacao_mediana_pp": float(np.median(deltas)) if deltas else None,
            "outras_metricas_mudam": mudam,
            "mensais_com_dividendo_carregado_depois": len(depois),
            "empates_de_observacao_com_valor_diferente": int((empates > 1).sum()),
            "fundos_com_evento_de_cotas_no_horizonte": len(com_evento_de_cotas),
        }
        if data in PRIMARIAS:
            for t in diferentes:
                if t in com_evento_de_cotas:
                    continue
                ra, rb = linhas_a[(data, t)], linhas_b[(data, t)]
                preco = ra.get("price")
                if not preco or ra.get("dy_12m") is None or rb.get("dy_12m") is None:
                    continue
                real = float(pago.get(t, 0.0)) / float(preco) * 365 / HORIZONTE
                tabelas.append({"data": data, "ticker": t, "mensal": t in mensais,
                                "fecha": horizonte_fecha, "carregado_depois": t in depois, "dy_a": float(ra["dy_12m"]),
                                "dy_b": float(rb["dy_12m"]), "real": real,
                                "erro_a": abs(float(ra["dy_12m"]) - real),
                                "erro_b": abs(float(rb["dy_12m"]) - real)})
    tabela = pd.DataFrame(tabelas)

    primario = tabela[tabela["mensal"] & tabela["fecha"]] if not tabela.empty else tabela
    outros = tabela[~(tabela["mensal"] & tabela["fecha"])] if not tabela.empty else tabela
    resultado: dict = {"limite_dias": LIMITE_DIAS, "ultimo_provento": str(ultimo_provento.date()),
                       "por_decisao": por_decisao, "n_primario": int(len(primario))}
    fundos_primarios = int(primario["ticker"].nunique()) if len(primario) else 0
    # Fração sobre a amostra primária já filtrada (mesmas exclusões do desfecho).
    parcela_depois = float(primario["carregado_depois"].mean()) if len(primario) else None
    resultado["parcela_com_dividendo_carregado_depois"] = parcela_depois
    if len(primario):
        ic = _bootstrap(primario)
        eam = float((primario["erro_a"] - primario["erro_b"]).mean())
        rho_a = _spearman(primario["dy_a"], primario["real"])
        rho_b = _spearman(primario["dy_b"], primario["real"])
        resultado["primario"] = {
            "fundos": fundos_primarios, "eam_a": float(primario["erro_a"].mean()),
            "eam_b": float(primario["erro_b"].mean()), "eam_a_menos_b": eam,
            "rho_a": rho_a, "rho_b": rho_b, "rho_b_menos_a": rho_b - rho_a, **ic}
        if (fundos_primarios < MINIMO_FUNDOS
                or (parcela_depois or 0) > TETO_CARREGADO_DEPOIS):
            veredito = "NÃO TESTÁVEL COM ESTE DADO"
        elif ic["eam_ic95"][0] > 0 and ic["drho_ic95"][0] > MARGEM_SPEARMAN:
            veredito = "PASSA"
        elif eam <= 0 or ic["eam_ic95"][1] < 0:
            veredito = "NÃO PASSA"
        else:
            veredito = "NÃO TESTÁVEL COM ESTE DADO"
    else:
        veredito = "NÃO TESTÁVEL COM ESTE DADO"
    resultado["veredito"] = veredito
    if len(outros):
        resultado["descritivo_fora_do_primario"] = {
            "linhas": int(len(outros)),
            "eam_a": float(outros["erro_a"].mean()), "eam_b": float(outros["erro_b"].mean())}

    topo = {}
    final = DECISOES[-1]
    for nome, scores in (("a", score_a), ("b", score_b)):
        ordenado = sorted(((s, t) for (d, t), s in scores.items() if d == final), reverse=True)
        topo[nome] = [t for _, t in ordenado[:12]]
    resultado["top12_30_11"] = {"sobreposicao": len(set(topo["a"]) & set(topo["b"]))}
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    if len(tabela):
        tabela.to_csv(SAIDA.with_suffix(".csv"), index=False)
    return resultado


if __name__ == "__main__":
    print(json.dumps(medir(), ensure_ascii=False, indent=2))
