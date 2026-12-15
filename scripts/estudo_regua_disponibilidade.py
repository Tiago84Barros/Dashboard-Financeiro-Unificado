"""Estudo 2: a regra de disponibilidade da régua comum (PR #934) contra a data real de entrega da DFP.

Pergunta: o modo ``realista`` da régua supõe que o balanço anual fica público
em até 90 dias depois do fim do exercício (``DEFASAGEM_DIAS["fundamento_anual"]``
de ``core/regua_disponibilidade.py``). 31/12 + 90 dias cai em 31/03 (30/03 em
ano bissexto), a véspera da safra B3 de 1º de abril. A suposição vale?

Fontes (só leitura, nada é gravado em banco):
- ``market.cvm_filing_publications`` (armazém local): uma linha por companhia,
  exercício e categoria, com ``primeira_entrega_em`` (menor ``DT_RECEB`` da CVM)
  e ``disponivel_em`` (maior ``DT_RECEB``, a versão cujo número o banco guarda).
  Fonte pública: dados.cvm.gov.br, ZIPs ``dfp_cia_aberta_AAAA``.
- ``market.ticker_cvm``: ticker -> código CVM.
- ``market.regua_series``, rodada ``regua_b3_20261214``: as carteiras das 22
  estratégias B3 em cada safra (pesos) -- as escolhas que a régua mede.
- ``market.historical_prices``, fonte ``brapi_legacy_quote``: preço mensal
  ajustado, para medir quanto as escolhas afetadas renderam.

Hipóteses testadas (cada uma com a tentativa de refutação no relatório):
- D1: a defasagem de 90 dias não é conservadora: uma parte relevante das DFP
  chega depois do dia 90.
- D2: o atraso não se espalha por igual: as carteiras das estratégias da régua
  carregam nomes cuja DFP do exercício N-1 não estava entregue em 31/03/N.
- D3: tirar esses nomes muda o retorno medido das estratégias de forma
  relevante (a favor delas).

Uso:  python scripts/estudo_regua_disponibilidade.py [--saida docs/estudos/...json]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

RODADA_B3 = "regua_b3_20261214"
SEMENTE = 20261214
N_PLACEBO = 2000
DEFASAGEM_ANUAL = 90  # core/regua_disponibilidade.py::DEFASAGEM_DIAS["fundamento_anual"]
FONTE_PRECO = "brapi_legacy_quote"
FOLGA_PRECO_DIAS = 45  # a série é mensal: um mês de folga em cada ponta, como b3_safras

# Classes de uma escolha (ticker na carteira da safra N, olhando a DFP do exercício N-1)
PUBLICA = "publica"                  # 1ª entrega e versão guardada até a decisão
SO_REVISAO_DEPOIS = "revisao_depois"  # 1ª entrega até a decisão; versão guardada depois
NAO_PUBLICA = "nao_publica"          # nem a 1ª entrega existia na data da decisão
SEM_TICKER = "sem_ticker_cvm"        # ticker sem código CVM em market.ticker_cvm
SEM_EXERCICIO = "sem_exercicio"      # código CVM sem DFP do exercício N-1


# ── regras puras (testadas) ─────────────────────────────────────────────────

def defasagem_dias(entrega: pd.Series, exercicio: pd.Series) -> pd.Series:
    """Dias entre 31/12 do exercício e a entrega."""
    fim = pd.to_datetime(exercicio.astype(int).astype(str) + "-12-31")
    return (pd.to_datetime(entrega) - fim).dt.days


def data_da_decisao(inicio_safra: date) -> pd.Timestamp:
    """A carteira de 1º/04/N é decidida com o que se sabia em 31/03/N."""
    return pd.Timestamp(inicio_safra) - pd.Timedelta(days=1)


def classificar_escolha(primeira: pd.Timestamp | None, ultima: pd.Timestamp | None,
                        decisao: pd.Timestamp, *, tem_ticker: bool = True) -> str:
    if not tem_ticker:
        return SEM_TICKER
    if primeira is None or pd.isna(primeira):
        return SEM_EXERCICIO
    if pd.Timestamp(primeira) > decisao:
        return NAO_PUBLICA
    if ultima is not None and not pd.isna(ultima) and pd.Timestamp(ultima) > decisao:
        return SO_REVISAO_DEPOIS
    return PUBLICA


def retorno_ponderado(pesos: dict[str, float], retornos: dict[str, float],
                      excluir: set[str] = frozenset()) -> float | None:
    """Retorno da carteira com os pesos renormalizados entre os nomes com preço.

    É uma SENSIBILIDADE, não um backtest refeito: quem sai não é trocado pelo
    próximo da fila (a estratégia real escolheria outro nome).
    """
    itens = [(t, w) for t, w in pesos.items()
             if t not in excluir and w > 0 and retornos.get(t) is not None]
    soma = sum(w for _, w in itens)
    if soma <= 0:
        return None
    return sum(w * retornos[t] for t, w in itens) / soma


def retorno_da_janela(serie: pd.Series, inicio: pd.Timestamp, fim: pd.Timestamp,
                      folga_dias: int = FOLGA_PRECO_DIAS) -> float | None:
    """Retorno de preço ajustado entre as duas pontas, só se as duas existirem perto."""
    s = serie.dropna()
    s = s[s > 0]
    a = s[(s.index >= inicio - pd.Timedelta(days=folga_dias)) & (s.index <= inicio + pd.Timedelta(days=folga_dias))]
    b = s[(s.index >= fim - pd.Timedelta(days=folga_dias)) & (s.index <= fim + pd.Timedelta(days=folga_dias))]
    if a.empty or b.empty:
        return None
    pa = a.iloc[np.argmin(np.abs((a.index - inicio).days))]
    pb = b.iloc[np.argmin(np.abs((b.index - fim).days))]
    return float(pb / pa - 1.0)


# ── dados ───────────────────────────────────────────────────────────────────

def _engine():
    from sqlalchemy import create_engine

    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(_warehouse_url())


def carregar(engine) -> dict:
    dfp = pd.read_sql(
        "SELECT codigo_cvm, exercicio, primeira_entrega_em, disponivel_em, versoes "
        "FROM market.cvm_filing_publications WHERE categoria = 'DFP'", engine)
    mapa = pd.read_sql("SELECT ticker, codigo_cvm FROM market.ticker_cvm", engine)
    reg = pd.read_sql(
        "SELECT estrategia, data_inicio, data_fim, pesos FROM market.regua_series "
        "WHERE rodada = %(r)s ORDER BY estrategia, data_inicio", engine, params={"r": RODADA_B3})
    tickers = sorted({str(t).upper() for p in reg["pesos"] for t in (p or {})})
    precos = pd.read_sql(
        "SELECT ticker, date, adjusted_close, close FROM market.historical_prices "
        "WHERE source = %(s)s AND ticker = ANY(%(t)s)", engine,
        params={"s": FONTE_PRECO, "t": tickers})
    return {"dfp": dfp, "mapa": mapa, "regua": reg, "precos": precos}


# ── análises ────────────────────────────────────────────────────────────────

def d1_defasagens(dfp: pd.DataFrame) -> dict:
    d = dfp.copy()
    d["lag_primeira"] = defasagem_dias(d["primeira_entrega_em"], d["exercicio"])
    d["lag_versao"] = defasagem_dias(d["disponivel_em"], d["exercicio"])
    q = [0.5, 0.75, 0.9, 0.95, 0.99]

    def quantis(s):
        return {f"p{int(x * 100)}": float(s.quantile(x)) for x in q}

    por_ano = (d.groupby("exercicio")
               .agg(n=("lag_primeira", "size"),
                    tarde_primeira=("lag_primeira", lambda s: float((s > DEFASAGEM_ANUAL).mean())),
                    tarde_versao=("lag_versao", lambda s: float((s > DEFASAGEM_ANUAL).mean())),
                    mediana_primeira=("lag_primeira", "median")))
    return {
        "n_dfp": int(len(d)),
        "exercicios": [int(d["exercicio"].min()), int(d["exercicio"].max())],
        "primeira_entrega": quantis(d["lag_primeira"]),
        "versao_guardada": quantis(d["lag_versao"]),
        "parcela_primeira_depois_do_dia_90": float((d["lag_primeira"] > DEFASAGEM_ANUAL).mean()),
        "parcela_versao_depois_do_dia_90": float((d["lag_versao"] > DEFASAGEM_ANUAL).mean()),
        "parcela_reapresentada": float((d["versoes"] > 1).mean()),
        "entregas_antes_do_fim_do_exercicio": int((d["lag_primeira"] < 0).sum()),
        "por_exercicio": {int(a): {k: (round(float(v), 4) if isinstance(v, float) else int(v))
                                   for k, v in r.items()} for a, r in por_ano.iterrows()},
    }


def classificar_carteiras(regua: pd.DataFrame, dfp: pd.DataFrame, mapa: pd.DataFrame) -> pd.DataFrame:
    cod = {str(t).upper(): int(c) for t, c in zip(mapa["ticker"], mapa["codigo_cvm"])}
    idx = dfp.set_index(["codigo_cvm", "exercicio"])
    linhas = []
    for _, r in regua.iterrows():
        n = pd.Timestamp(r["data_inicio"]).year
        dec = data_da_decisao(r["data_inicio"])
        for t, w in (r["pesos"] or {}).items():
            t = str(t).upper()
            c = cod.get(t)
            primeira = ultima = None
            if c is not None and (c, n - 1) in idx.index:
                primeira = pd.Timestamp(idx.loc[(c, n - 1), "primeira_entrega_em"])
                ultima = pd.Timestamp(idx.loc[(c, n - 1), "disponivel_em"])
            linhas.append({
                "estrategia": r["estrategia"], "safra": n, "inicio": pd.Timestamp(r["data_inicio"]),
                "fim": pd.Timestamp(r["data_fim"]), "ticker": t, "peso": float(w),
                "primeira": primeira, "ultima": ultima,
                "classe": classificar_escolha(primeira, ultima, dec, tem_ticker=c is not None),
            })
    return pd.DataFrame(linhas)


def d2_exposicao(esc: pd.DataFrame) -> dict:
    n_safras = esc.groupby("estrategia")["safra"].nunique()
    peso = (esc.pivot_table(index="estrategia", columns="classe", values="peso",
                            aggfunc="sum", fill_value=0.0).div(n_safras, axis=0))
    for c in (PUBLICA, SO_REVISAO_DEPOIS, NAO_PUBLICA, SEM_TICKER, SEM_EXERCICIO):
        if c not in peso:
            peso[c] = 0.0
    nao = esc[esc["classe"] == NAO_PUBLICA]
    casos = (nao.groupby(["safra", "ticker"])
             .agg(estrategias=("estrategia", "nunique"), primeira=("primeira", "first"))
             .reset_index())
    return {
        "peso_medio_por_classe": {e: {c: round(float(v), 4) for c, v in r.items()}
                                  for e, r in peso.iterrows()},
        "casos_nao_publica": [
            {"safra": int(x.safra), "ticker": x.ticker, "estrategias": int(x.estrategias),
             "primeira_entrega": x.primeira.date().isoformat(),
             "dias_depois_da_decisao": int((x.primeira - pd.Timestamp(int(x.safra), 3, 31)).days)}
            for x in casos.itertuples()],
    }


def painel_mensal_saneado(precos: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Último preço de cada mês, com a regra de saltos da aba B3.

    ``core.b3_precos_saneamento.neutralizar_saltos_mensais`` é a mesma regra que
    a aba aplica: neutraliza salto com evidência de evento societário ou de
    retroajuste corrompido (MMAQ4, RSUL3) e mantém queda real (AMER3).
    """
    from core.b3_precos_saneamento import neutralizar_saltos_mensais

    p = precos.copy()
    p["date"] = pd.to_datetime(p["date"])
    p["mes"] = p["date"] + pd.offsets.MonthEnd(0)
    p = p.sort_values("date").groupby(["mes", "ticker"]).last().reset_index()
    ajust = p.pivot(index="mes", columns="ticker", values="adjusted_close").astype(float)
    bruto = p.pivot(index="mes", columns="ticker", values="close").astype(float)
    saneado, rel = neutralizar_saltos_mensais(ajust, bruto)
    return saneado, {"saltos_neutralizados": rel.n_saltos, "tickers_com_salto": rel.n_tickers}


def retornos_por_janela(esc: pd.DataFrame, painel: pd.DataFrame) -> dict:
    series = {t: painel[t] for t in painel.columns}
    out = {}
    for (t, ini, fim), _ in esc.groupby(["ticker", "inicio", "fim"]):
        s = series.get(t)
        out[(t, ini, fim)] = None if s is None else retorno_da_janela(s, ini, fim)
    return out


def d3_efeito(esc: pd.DataFrame, rets: dict) -> dict:
    linhas = []
    for (e, n), g in esc.groupby(["estrategia", "safra"]):
        ini, fim = g["inicio"].iloc[0], g["fim"].iloc[0]
        pesos = dict(zip(g["ticker"], g["peso"]))
        r = {t: rets.get((t, ini, fim)) for t in pesos}
        nao = set(g.loc[g["classe"] == NAO_PUBLICA, "ticker"])
        tarde = nao | set(g.loc[g["classe"] == SO_REVISAO_DEPOIS, "ticker"])
        base = retorno_ponderado(pesos, r)
        linhas.append({
            "estrategia": e, "safra": int(n), "base": base,
            "sem_nao_publica": retorno_ponderado(pesos, r, nao),
            "sem_qualquer_atraso": retorno_ponderado(pesos, r, tarde),
            "peso_sem_preco": float(sum(w for t, w in pesos.items() if r[t] is None)),
        })
    df = pd.DataFrame(linhas)
    df["delta_nao_publica"] = df["base"] - df["sem_nao_publica"]
    df["delta_qualquer_atraso"] = df["base"] - df["sem_qualquer_atraso"]
    por_e = df.groupby("estrategia").agg(
        delta_medio_nao_publica=("delta_nao_publica", "mean"),
        delta_max_abs_nao_publica=("delta_nao_publica", lambda s: float(s.abs().max())),
        delta_medio_qualquer_atraso=("delta_qualquer_atraso", "mean"),
        delta_max_abs_qualquer_atraso=("delta_qualquer_atraso", lambda s: float(s.abs().max())),
        peso_medio_sem_preco=("peso_sem_preco", "mean"),
    )
    return {
        "natureza": ("sensibilidade: o nome afetado sai e os pesos dos outros são "
                     "renormalizados; não é o backtest refeito, que trocaria o nome "
                     "pelo próximo da fila. Retorno de preço ajustado mensal (fonte brapi_legacy_quote, "
                     "saltos neutralizados pela regra da aba), bruto de custo; nome sem "
                     "preço nas duas pontas fica fora dos dois lados."),
        "delta_positivo_significa": "a estratégia rendeu MAIS com o nome que ainda não era público",
        "por_estrategia": {e: {k: round(float(v), 5) for k, v in r.items()} for e, r in por_e.iterrows()},
        "maior_delta_medio_nao_publica": round(float(por_e["delta_medio_nao_publica"].abs().max()), 5),
        "maior_delta_medio_qualquer_atraso": round(float(por_e["delta_medio_qualquer_atraso"].abs().max()), 5),
        "media_geral_delta_qualquer_atraso": round(float(df["delta_qualquer_atraso"].mean()), 5),
        "safras_com_delta_nao_nulo_qualquer_atraso": int((df["delta_qualquer_atraso"].abs() > 1e-12).sum()),
        "safras_total": int(len(df)),
    }


def placebo(esc: pd.DataFrame, rets: dict, classes: tuple[str, ...],
            n: int = N_PLACEBO, semente: int = SEMENTE) -> dict:
    """Os nomes atrasados rendem diferente de nomes quaisquer da mesma carteira?

    Em cada (estratégia, safra) com k nomes atrasados e preço, tira k nomes
    sorteados entre os que têm preço e mede o mesmo delta. Repete ``n`` vezes.
    p bilateral = parcela de médias sorteadas tão longe de zero quanto a
    observada. As estratégias repetem nomes entre si: as 196 linhas não são
    independentes, e o p é indicativo, não exato.
    """
    rng = np.random.default_rng(semente)
    casos = []
    for (_e, _n), g in esc.groupby(["estrategia", "safra"]):
        ini, fim = g["inicio"].iloc[0], g["fim"].iloc[0]
        pesos = dict(zip(g["ticker"], g["peso"]))
        r = {t: rets.get((t, ini, fim)) for t in pesos}
        com_preco = [t for t in pesos if r[t] is not None and pesos[t] > 0]
        alvo = [t for t in g.loc[g["classe"].isin(classes), "ticker"] if t in com_preco]
        if not alvo or len(alvo) >= len(com_preco):
            continue
        casos.append((pesos, r, com_preco, set(alvo)))
    if not casos:
        return {"linhas": 0}

    def delta(pesos, r, fora):
        return retorno_ponderado(pesos, r) - retorno_ponderado(pesos, r, fora)

    obs = float(np.mean([delta(p_, r_, a) for p_, r_, _c, a in casos]))
    sorteio = np.empty(n)
    for i in range(n):
        sorteio[i] = np.mean([delta(p_, r_, set(rng.choice(c, size=len(a), replace=False)))
                              for p_, r_, c, a in casos])
    return {
        "linhas": len(casos), "delta_medio_observado": round(obs, 5),
        "placebo_media": round(float(sorteio.mean()), 5),
        "placebo_p2_5_p97_5": [round(float(np.quantile(sorteio, 0.025)), 5),
                               round(float(np.quantile(sorteio, 0.975)), 5)],
        "p_bilateral": round(float(np.mean(np.abs(sorteio - sorteio.mean()) >= abs(obs - sorteio.mean()))), 4),
        "sorteios": n,
    }


def nome_mais_influente(esc: pd.DataFrame, rets: dict, classes: tuple[str, ...]) -> dict:
    """Refutação por concentração: o efeito some quando sai um único nome?

    Para cada nome atrasado, tira-o das carteiras por inteiro (das duas pontas
    da comparação e do sorteio do placebo; os pesos dos demais se
    renormalizam) e refaz o delta médio. Reclassificar o nome como público não
    serve: ele continuaria nas duas pontas e no sorteio (revisão do Codex no
    PR #950). Reporta o nome cuja saída mais move o delta, com o placebo
    refeito sem ele.
    """
    base = placebo(esc, rets, classes, n=1).get("delta_medio_observado")
    nomes = esc.loc[esc["classe"].isin(classes), "ticker"].unique()
    movimento = {}
    for t in nomes:
        # sem nenhum atrasado restante, o delta é zero por definição
        movimento[t] = placebo(esc[esc["ticker"] != t], rets, classes, n=1).get(
            "delta_medio_observado", 0.0)
    if not movimento or base is None:
        return {}
    alvo = max(movimento, key=lambda t: abs(movimento[t] - base))
    return {"nome": alvo, "delta_com_todos": base,
            "sem_ele": placebo(esc[esc["ticker"] != alvo], rets, classes)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--saida", type=Path, default=RAIZ / "docs/estudos/regua_disponibilidade_resultado.json")
    args = ap.parse_args()
    dados = carregar(_engine())
    esc = classificar_carteiras(dados["regua"], dados["dfp"], dados["mapa"])
    painel, saneamento = painel_mensal_saneado(dados["precos"])
    rets = retornos_por_janela(esc, painel)
    res = {
        "estudo": "regua_disponibilidade",
        "rodada_b3": RODADA_B3,
        "defasagem_testada_dias": DEFASAGEM_ANUAL,
        "D1_defasagens_dfp": d1_defasagens(dados["dfp"]),
        "D2_exposicao_das_carteiras": d2_exposicao(esc),
        "D3_efeito_no_retorno": {
            **d3_efeito(esc, rets), "saneamento_dos_precos": saneamento,
            "placebo_nao_publica": placebo(esc, rets, (NAO_PUBLICA,)),
            "placebo_qualquer_atraso": placebo(esc, rets, (NAO_PUBLICA, SO_REVISAO_DEPOIS)),
            "concentracao_qualquer_atraso": nome_mais_influente(esc, rets, (NAO_PUBLICA, SO_REVISAO_DEPOIS)),
        },
    }
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    d1, d3 = res["D1_defasagens_dfp"], res["D3_efeito_no_retorno"]
    print(f"D1: {d1['parcela_primeira_depois_do_dia_90']:.1%} das DFP com 1ª entrega depois do dia 90; "
          f"{d1['parcela_versao_depois_do_dia_90']:.1%} com a versão guardada depois")
    print(f"D2: {len(res['D2_exposicao_das_carteiras']['casos_nao_publica'])} casos (safra, ticker) não públicos")
    print(f"D3: maior |delta médio| sem os não públicos {d3['maior_delta_medio_nao_publica']:.4f}; "
          f"sem qualquer atraso {d3['maior_delta_medio_qualquer_atraso']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
