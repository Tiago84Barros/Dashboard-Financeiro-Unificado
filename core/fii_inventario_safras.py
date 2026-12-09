# -*- coding: utf-8 -*-
"""Inventário de dados para a comparação de estratégias de FII em safras.

Etapa 0 do estudo de carteiras de FII (método do guia B3, §19–§30): antes de
escrever regra ou medir estratégia, contar o que existe, safra a safra, com a
data de decisão em 31/03/N e a vigência de abril/N a março/N+1.

Tudo aqui é função pura sobre DataFrames: a borda (`scripts/inventario_safras_fii.py`)
lê o armazém local e só imprime. Nada é gravado.

Lições registradas que este inventário confere em vez de supor:

* **Janela ancorada na data de decisão**, nunca na última observação do
  próprio fundo. Um VP de 2019 não é "VP disponível" em 31/03/2023 só porque é
  o último que o fundo tem: conta só o que tem ``reference_date`` até
  ``FRESCOR_METRICA_DIAS`` antes da decisão e ``knowledge_at`` até a decisão.
* **VP que salta e volta** (erro de escala ou de unidade no informe): o mês
  isolado que sai mais de ``SALTO_VPA`` do anterior e volta no seguinte é
  contado por safra, porque uma rota de valor por P/VP compraria o salto.
* **Buraco em ``fii_universe_history``**: foto incompleta do universo é
  indistinguível de onda de encerramentos (``core.fii_saidas``). O inventário
  mostra por ano quantas fotos passam no piso de cobertura.
* **Versão de dois dígitos**: '6.10.0' > '6.9.0'. As versões de metodologia dos
  snapshots PIT saem ordenadas por número, não por texto.
* **Saída da bolsa**: o fundo cuja última negociação na fita diária da B3 cai
  dentro da vigência (e antes do fim observável) saiu durante a safra. Ele
  precisa entrar na medição com o retorno real até a saída.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

VERSAO = "fii-inventario-1.0.0"

# Métrica do informe é "fresca" na decisão se o mês de referência cabe nesta
# janela antes de 31/03. O informe mensal da CVM sai até ~30 dias depois do
# mês; 120 dias aceita um trimestre de atraso e barra o VP de anos atrás.
FRESCOR_METRICA_DIAS = 120

# Preço "na decisão": última negociação até este número de dias antes.
FRESCOR_PRECO_DIAS = 31

# Elegibilidade integrada exige 24 meses de histórico (IntegratedEligibilityPolicy).
MESES_HISTORICO_MIN = 24

# Variação mensal do VP por cota acima da qual o salto é suspeito.
SALTO_VPA = 0.5

# Saída só é contada se a última negociação estiver a mais disto do fim da fita:
# um fundo que não negociou na última semana não saiu da bolsa.
FOLGA_SAIDA_DIAS = 60

# Piso de fundos com dado completo para uma safra medir alguma coisa. É o
# mínimo de universo que a winsorização P1–P99 do fii-safras exige.
UNIVERSO_MINIMO = 30

METRICAS_SAUDE = ("nav_per_share", "vacancia_fisica", "leverage")


def _versao(texto) -> tuple[int, ...]:
    """'6.10.0' > '6.9.0': em texto a ordem sai invertida."""
    return tuple(int(p) for p in re.findall(r"\d+", str(texto or ""))) or (-1,)


def ordenar_versoes(versoes) -> list[str]:
    return sorted({str(v) for v in versoes if v is not None}, key=_versao)


@dataclass(frozen=True)
class Safra:
    ano: int
    decisao: date
    inicio: date      # 1º dia de abril/N
    fim: date         # último dia de março/N+1

    @classmethod
    def do_ano(cls, ano: int) -> "Safra":
        return cls(ano, date(ano, 3, 31), date(ano, 4, 1), date(ano + 1, 3, 31))

    def meses(self, ate: date | None = None) -> list[pd.Period]:
        """Meses da vigência, cortados no último mês fechado até ``ate``."""
        fim = self.fim if ate is None else min(self.fim, ate)
        if fim < self.inicio:
            return []
        return list(pd.period_range(self.inicio, fim, freq="M"))


def _datas(serie) -> pd.Series:
    return pd.to_datetime(serie, errors="coerce", utc=True).dt.tz_localize(None).dt.normalize()


def _ts(d: date) -> pd.Timestamp:
    return pd.Timestamp(d)


# ── cobertura mensal de referência (IFIX, Selic) ───────────────────────────

def cobertura_mensal(datas, safra: Safra, ate: date, *, par: bool = True) -> dict:
    """Meses da vigência cujo retorno é calculável. Mês sem dado é lacuna: o
    excesso desse mês fica indisponível, nunca zero.

    ``par=True`` (IFIX): o mês M conta só com ponto em M **e** em M−1, porque o
    retorno é o fecho de M sobre o de M−1. ``par=False`` (Selic): basta o ponto
    de M−1, porque a Selic de M é a de M−1 deslocada um mês (só se conhece
    depois de o mês fechar, como em ``scripts/medir_safras_fii._selic_mensal``).
    """
    meses = safra.meses(ate)
    com_ponto = set(_datas(pd.Series(list(datas), dtype=object)).dropna().dt.to_period("M"))
    if par:
        vistos = {m for m in com_ponto if (m - 1) in com_ponto}
    else:
        vistos = {m + 1 for m in com_ponto}
    faltando = [str(m) for m in meses if m not in vistos]
    return {"meses": len(meses), "cobertos": len(meses) - len(faltando),
            "faltando": faltando, "completa": bool(meses) and not faltando}


# ── preços ─────────────────────────────────────────────────────────────────

def tickers_com_preco(precos: pd.DataFrame, safra: Safra) -> dict:
    """``precos``: colunas ticker, date (uma linha por pregão ou por mês)."""
    if precos is None or precos.empty:
        return {"na_decisao": set(), "historico_24m": set()}
    df = precos[["ticker", "date"]].copy()
    df["date"] = _datas(df["date"])
    decisao = _ts(safra.decisao)
    ate = df[df["date"] <= decisao]
    recentes = ate[ate["date"] >= decisao - pd.Timedelta(days=FRESCOR_PRECO_DIAS)]
    na_decisao = set(recentes["ticker"])
    meses = (ate.assign(m=ate["date"].dt.to_period("M"))
             .groupby("ticker")["m"].nunique())
    historico = set(meses[meses >= MESES_HISTORICO_MIN].index) & na_decisao
    return {"na_decisao": na_decisao, "historico_24m": historico}


def saidas_na_vigencia(fita: pd.DataFrame, safra: Safra) -> set[str]:
    """Fundos negociados na decisão cuja última negociação cai dentro da
    vigência, longe do fim da fita (``FOLGA_SAIDA_DIAS``)."""
    if fita is None or fita.empty:
        return set()
    df = fita[["ticker", "date"]].copy()
    df["date"] = _datas(df["date"])
    fim_fita = df["date"].max()
    ultima = df.groupby("ticker")["date"].max()
    vivos = tickers_com_preco(df, safra)["na_decisao"]
    janela = ultima[(ultima >= _ts(safra.inicio)) & (ultima <= _ts(safra.fim))
                    & (ultima < fim_fita - pd.Timedelta(days=FOLGA_SAIDA_DIAS))]
    return set(janela.index) & vivos


# ── proventos ──────────────────────────────────────────────────────────────

def tickers_com_provento(proventos: pd.DataFrame, safra: Safra) -> dict:
    """``proventos``: ticker, ex_date. DY 12m pede data com nos 12 meses
    antes da decisão; renda da vigência pede data com dentro dela."""
    if proventos is None or proventos.empty:
        return {"dy12m_na_decisao": set(), "na_vigencia": set()}
    df = proventos[["ticker", "ex_date"]].copy()
    df["ex_date"] = _datas(df["ex_date"])
    decisao = _ts(safra.decisao)
    antes = df[(df["ex_date"] <= decisao)
               & (df["ex_date"] > decisao - pd.DateOffset(months=12))]
    vig = df[(df["ex_date"] >= _ts(safra.inicio)) & (df["ex_date"] <= _ts(safra.fim))]
    return {"dy12m_na_decisao": set(antes["ticker"]), "na_vigencia": set(vig["ticker"])}


# ── métricas do informe e segmento (point-in-time) ─────────────────────────

def _pit(df: pd.DataFrame, safra: Safra) -> pd.DataFrame:
    """Linhas públicas na decisão e com referência fresca."""
    d = df.copy()
    d["reference_date"] = _datas(d["reference_date"])
    d["knowledge_at"] = _datas(d["knowledge_at"])
    decisao = _ts(safra.decisao)
    return d[(d["knowledge_at"] <= decisao) & (d["reference_date"] <= decisao)
             & (d["reference_date"] >= decisao - pd.Timedelta(days=FRESCOR_METRICA_DIAS))]


def tickers_com_metrica(obs: pd.DataFrame, safra: Safra) -> dict[str, set[str]]:
    """``obs``: ticker, metric_name, reference_date, knowledge_at."""
    saida = {m: set() for m in METRICAS_SAUDE}
    if obs is None or obs.empty:
        return saida
    pit = _pit(obs, safra)
    for m in METRICAS_SAUDE:
        saida[m] = set(pit.loc[pit["metric_name"] == m, "ticker"])
    return saida


def tickers_com_segmento(exposicoes: pd.DataFrame, safra: Safra) -> set[str]:
    """``exposicoes``: ticker, reference_date, knowledge_at (só tipo segment)."""
    if exposicoes is None or exposicoes.empty:
        return set()
    return set(_pit(exposicoes, safra)["ticker"])


def vpa_salto_e_volta(obs: pd.DataFrame) -> pd.DataFrame:
    """Meses isolados de VP por cota que saltam mais de ``SALTO_VPA`` e voltam.

    ``obs``: ticker, metric_name, reference_date, value_numeric. Usa o último
    valor por (ticker, mês de referência). Devolve ticker, reference_date,
    anterior, valor, seguinte.
    """
    cols = ["ticker", "reference_date", "anterior", "valor", "seguinte"]
    if obs is None or obs.empty:
        return pd.DataFrame(columns=cols)
    d = obs[obs["metric_name"] == "nav_per_share"].copy()
    if "value_numeric" not in d:
        return pd.DataFrame(columns=cols)
    d["value_numeric"] = pd.to_numeric(d["value_numeric"], errors="coerce")
    d = d[d["value_numeric"] > 0]
    d["reference_date"] = _datas(d["reference_date"])
    d["m"] = d["reference_date"].dt.to_period("M")
    ordem = ["ticker", "m"] + (["knowledge_at"] if "knowledge_at" in d else [])
    d = d.sort_values(ordem).groupby(["ticker", "m"], as_index=False).last()
    d = d.sort_values(["ticker", "m"])
    g = d.groupby("ticker")["value_numeric"]
    d["anterior"] = g.shift(1)
    d["seguinte"] = g.shift(-1)
    gm = d.groupby("ticker")["m"]
    contiguo = ((d["m"] - gm.shift(1)).apply(lambda x: getattr(x, "n", None)) == 1) & \
               ((gm.shift(-1) - d["m"]).apply(lambda x: getattr(x, "n", None)) == 1)
    salto = (d["value_numeric"] / d["anterior"] - 1).abs() > SALTO_VPA
    volta = (d["seguinte"] / d["anterior"] - 1).abs() <= SALTO_VPA / 3
    marc = d[contiguo & salto & volta].rename(columns={"value_numeric": "valor"})
    return marc[cols].reset_index(drop=True)


# ── universo histórico ─────────────────────────────────────────────────────

def fotos_por_ano(fotos: dict[date, set[str]]) -> dict[int, dict]:
    """Fotos de ``fii_universe_history`` por ano: quantas, quantas passam no
    piso de cobertura e o menor/maior tamanho."""
    from core.fii_saidas import _fotos_comparaveis

    comparaveis, _ = _fotos_comparaveis(fotos) if fotos else ([], [])
    ok = set(comparaveis)
    saida: dict[int, dict] = {}
    for d, tickers in sorted(fotos.items()):
        a = saida.setdefault(d.year, {"fotos": 0, "completas": 0,
                                      "menor": None, "maior": None})
        n = len(tickers)
        a["fotos"] += 1
        a["completas"] += int(d in ok)
        a["menor"] = n if a["menor"] is None else min(a["menor"], n)
        a["maior"] = n if a["maior"] is None else max(a["maior"], n)
    return saida


# ── consolidação ───────────────────────────────────────────────────────────

@dataclass
class Frames:
    """Entradas mínimas, já filtradas para FII pela borda."""
    fita_diaria: pd.DataFrame        # ticker, date (COTAHIST)
    precos_mensais: pd.DataFrame     # ticker, date (historical_prices)
    proventos: pd.DataFrame          # ticker, ex_date
    metricas: pd.DataFrame           # ticker, metric_name, reference_date, knowledge_at, value_numeric
    segmentos: pd.DataFrame          # ticker, reference_date, knowledge_at
    ifix_oficial: pd.Series          # datas do IFIX com fonte b3_official_ifix
    selic: pd.Series                 # datas com Selic_Final preenchida
    cancelamentos: pd.DataFrame      # ticker, cancellation_date (cadastro CVM)
    fotos_universo: dict             # {date: set(tickers)}
    versoes_pit: pd.DataFrame        # reference_date, methodology_version


def inventariar(fr: Frames, primeiro: int, ultimo: int, ate: date) -> dict:
    """Linha por safra + diagnóstico geral. ``ate``: fim observável (as_of)."""
    saltos = vpa_salto_e_volta(fr.metricas)
    fotos = fotos_por_ano(fr.fotos_universo or {})
    canc = fr.cancelamentos.copy() if fr.cancelamentos is not None else pd.DataFrame()
    if not canc.empty:
        canc["cancellation_date"] = _datas(canc["cancellation_date"])
    linhas = []
    for ano in range(primeiro, ultimo + 1):
        s = Safra.do_ano(ano)
        # a safra cuja vigência ainda não tem mês fechado não entra: sem mês
        # observável, IFIX e Selic dariam "incompleta" e zerariam a primeira
        # safra suficiente (rodar em abril, com ``ate`` = 31/03)
        if not s.meses(ate):
            break
        diaria = tickers_com_preco(fr.fita_diaria, s)
        mensal = tickers_com_preco(fr.precos_mensais, s)
        prov = tickers_com_provento(fr.proventos, s)
        met = tickers_com_metrica(fr.metricas, s)
        seg = tickers_com_segmento(fr.segmentos, s)
        preco = diaria["historico_24m"] | mensal["historico_24m"]
        completos = (preco & prov["dy12m_na_decisao"] & met["nav_per_share"])
        saude = completos & met["vacancia_fisica"] & met["leverage"]
        n_saltos = 0
        if not saltos.empty:
            r = _datas(saltos["reference_date"])
            n_saltos = int(saltos.loc[(r > _ts(s.decisao) - pd.DateOffset(months=12))
                                      & (r <= _ts(s.decisao)), "ticker"].nunique())
        n_canc = 0
        if not canc.empty:
            c = canc["cancellation_date"]
            n_canc = int(canc.loc[(c >= _ts(s.inicio)) & (c <= _ts(s.fim)), "ticker"]
                         .dropna().nunique())
        ifix = cobertura_mensal(fr.ifix_oficial, s, ate)
        selic = cobertura_mensal(fr.selic, s, ate, par=False)
        linhas.append({
            "safra": ano,
            "vigencia_meses": len(s.meses(ate)),
            "preco_diario_na_decisao": len(diaria["na_decisao"]),
            "preco_mensal_na_decisao": len(mensal["na_decisao"]),
            "preco_24m": len(preco),
            "provento_12m": len(prov["dy12m_na_decisao"]),
            "vp_cota": len(met["nav_per_share"]),
            "vacancia": len(met["vacancia_fisica"]),
            "alavancagem": len(met["leverage"]),
            "segmento": len(seg),
            "preco_provento_vp": len(completos),
            "com_saude_completa": len(saude),
            "saidas_na_vigencia": len(saidas_na_vigencia(fr.fita_diaria, s)),
            "cancelados_cvm_na_vigencia": n_canc,
            "vpa_salto_e_volta_12m": n_saltos,
            "ifix_oficial": ifix,
            "selic": selic,
            "fotos_universo": fotos.get(ano),
        })
    return {
        "versao": VERSAO,
        "ate": str(ate),
        "safras": linhas,
        "primeira_safra_suficiente": primeira_safra_suficiente(linhas),
        "versoes_pit": versoes_pit_por_ano(fr.versoes_pit),
    }


def safra_suficiente(linha: dict) -> list[str]:
    """Motivos pelos quais a safra não serve para medir. Lista vazia = serve."""
    motivos = []
    if linha["preco_provento_vp"] < UNIVERSO_MINIMO:
        motivos.append(f"só {linha['preco_provento_vp']} fundos com preço 24m, "
                       f"provento 12m e VP na decisão (mínimo {UNIVERSO_MINIMO})")
    if not linha["ifix_oficial"]["completa"]:
        motivos.append(f"IFIX oficial falta em {len(linha['ifix_oficial']['faltando'])} "
                       f"de {linha['ifix_oficial']['meses']} meses")
    if not linha["selic"]["completa"]:
        motivos.append(f"Selic falta em {len(linha['selic']['faltando'])} "
                       f"de {linha['selic']['meses']} meses")
    return motivos


def primeira_safra_suficiente(linhas: list[dict]) -> int | None:
    """Primeira safra a partir da qual todas as seguintes servem."""
    primeira = None
    for linha in linhas:
        if safra_suficiente(linha):
            primeira = None
        elif primeira is None:
            primeira = linha["safra"]
    return primeira


def versoes_pit_por_ano(df: pd.DataFrame) -> dict[int, list[str]]:
    if df is None or df.empty:
        return {}
    d = df.copy()
    d["ano"] = _datas(d["reference_date"]).dt.year
    return {int(a): ordenar_versoes(g["methodology_version"])
            for a, g in d.dropna(subset=["ano"]).groupby("ano")}


def ultimo_mes_fechado(hoje: date) -> date:
    return hoje.replace(day=1) - timedelta(days=1)
