"""
core/market_read.py
Loaders de leitura backed pelo schema market.* (BRAPI Pro), com as MESMAS
assinaturas e formatos de saída de core.b3_db — para troca por feature flag
(ver core.b3_data e MARKET_READ_SOURCE).

Cobertura nesta fase (paridade de colunas garantida a partir de market.*):
  • load_setores            ← market.assets + market.companies
  • load_multiplos_todos    ← snapshot ttm de market.calculated_metrics
  • load_multiplos          ← idem (linha única, Series)
  • load_historico_anos     ← anos distintos em market.income_statements

Os demais loaders (demonstrações, múltiplos históricos por ano, macro, snapshot
de carteira) ainda dependem de dados não precomputados em market.* e por isso
NÃO são reimplementados aqui — o facade (core.b3_data) os mantém no legado.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import logging
import os
import queue
import threading
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from core.b3_precos_saneamento import neutralizar_saltos_mensais
from core.b3_troca_codigo import (
    TOLERANCIA_BASE,
    mapa_de_trocas,
    sql_dono,
    sql_ticker,
    trocas_json,
    unificar_classificacao,
)
from core.data_quality import clean_multiples_frame
from core.data_quality import (
    suprimir_razoes_sobre_patrimonio_negativo as _suprime_razoes_sobre_patrimonio_negativo,
)
from core.dividend_types import sql_safra_canonica as _sql_safra_canonica
from core.fii_lookthrough import apply_exposures
from core.fii_ticker import sql_ticker_fii as _sql_ticker_fii
from core.liquidez import procedencia_liquidez
from core.observacao_ausente import valor_observado
from core.proventos_b3 import FONTE_ARQUIVO as _FONTE_ARQUIVO
from core.proventos_b3 import FONTE_BANCO as _FONTE_BANCO
from core.proventos_b3 import renda_anual as _renda_anual

logger = logging.getLogger(__name__)

# Métricas do snapshot, na MESMA grafia das colunas do legado public.multiplos.
# Liquidez_Corrente ainda não é computável a partir de market.* (gap conhecido):
# entra como coluna vazia para preservar o shape de saída.
_MULT_COLS = ["P/L", "P/VP", "DY", "ROE", "ROA", "ROIC",
              "Margem_Liquida", "Margem_Operacional", "Endividamento_Total",
              "Liquidez_Corrente", "EV_EBIT", "P_FCO", "Payout", "Valor_Mercado",
              # SINAIS (0/1), não indicadores: registram balanço estruturalmente
              # rompido, que a faixa coerente descartava como se fosse ausência.
              # O piso de qualidade precisa vê-los para REPROVAR; ranking e
              # score os ignoram (não estão em CANONICAL_MULTIPLOS_FIELDS).
              "Patrimonio_Negativo", "Endividamento_Fora_De_Faixa", "FCO_Negativo"]


@st.cache_resource(show_spinner=False)
def _engine():
    """Engine do banco unificado (onde vive o schema market.*)."""
    try:
        from core.database import get_engine
        return get_engine()
    except Exception:
        return None


def _q(sql: str, params: dict | None = None, engine=None) -> pd.DataFrame:
    # `engine` existe para quem precisa MEDIR uma base especifica (o relatorio
    # de confianca compara tres modulos e nao pode ler dois bancos). Omitido,
    # continua sendo a base de producao -- o default nao muda.
    eng = engine if engine is not None else _engine()
    if eng is None:
        frame = pd.DataFrame()
        frame.attrs["load_error"] = "database_unavailable"
        return frame
    try:
        with eng.connect() as conn:
            return pd.read_sql_query(text(sql), conn, params=params or {})
    except Exception as exc:
        # Não exponha URL, SQL completo nem parâmetros financeiros no log/UI.
        logger.warning("market read failed (%s)", type(exc).__name__)
        frame = pd.DataFrame()
        frame.attrs["load_error"] = "query_failed"
        frame.attrs["error_type"] = type(exc).__name__
        return frame


def _q_b3(sql: str, params: dict | None = None) -> pd.DataFrame:
    """Leitura da B3: armazém local, com a cópia congelada do Supabase como
    reserva nomeada (``core.fonte_b3``). Os loaders de FII seguem em ``_q``
    até a fatia deles."""
    from core.fonte_b3 import consultar

    return consultar(sql, params, ler_direto=_q)


def _norm_ticker(s: pd.Series) -> pd.Series:
    return s.astype(str).str.replace(".SA", "", regex=False).str.strip().str.upper()


# ── Pivot puro (testável sem banco) ───────────────────────────────────────────

def _pivot_metrics(long_df: pd.DataFrame) -> pd.DataFrame:
    """
    long_df: colunas Ticker, year, metric_name, metric_value (formato longo).
    Retorna formato largo com uma coluna por métrica + Ticker + year, garantindo
    todas as colunas de _MULT_COLS (ausentes viram NaN).
    """
    if long_df.empty:
        return pd.DataFrame(columns=["Ticker", "year", *_MULT_COLS])
    wide = long_df.pivot_table(index=["Ticker", "year"], columns="metric_name",
                               values="metric_value", aggfunc="last").reset_index()
    wide.columns.name = None
    for c in _MULT_COLS:
        if c not in wide.columns:
            wide[c] = pd.NA
    for c in _MULT_COLS:
        wide[c] = pd.to_numeric(wide[c], errors="coerce")
    # A regra e o porquê moram em core.data_quality, com quem mais junta linhas.
    return _suprime_razoes_sobre_patrimonio_negativo(
        wide[["Ticker", "year", *_MULT_COLS]])


# ── Loaders ───────────────────────────────────────────────────────────────────

@st.cache_data(ttl=3600, show_spinner=False)
def load_setores() -> pd.DataFrame:
    """
    ticker, nome_empresa, SETOR, SUBSETOR, SEGMENTO, company_id, codigo_atual.
    Universo/nomes vêm do market.* (assets+companies); a TAXONOMIA B3
    (Setor/Subsetor/Segmento) vem de public.setores — a brapi não traz a
    classificação B3 de forma consistente. public.setores é dado de
    referência (como cvm_to_ticker), não os fundamentos legados.

    Troca de código (ELET3 → AXIA3): enquanto o código antigo continuar ativo
    na base, os dois aparecem aqui, com UMA classificação (regra em
    ``core.b3_troca_codigo``) e ``codigo_atual`` apontando o código vigente.
    Quem conta empresas (a aba de portfólio) tira o substituído com
    ``deduplicar_por_empresa``.
    """
    df = _q_b3("""
        SELECT a.ticker, a.company_id,
               COALESCE(c.name, s.nome_empresa, a.ticker) AS nome_empresa,
               COALESCE(NULLIF(s."SETOR", ''),    NULLIF(c.sector, ''))    AS "SETOR",
               COALESCE(NULLIF(s."SUBSETOR", ''), NULLIF(c.subsector, '')) AS "SUBSETOR",
               COALESCE(NULLIF(s."SEGMENTO", ''), NULLIF(c.segment, ''))   AS "SEGMENTO",
               s.listagem
        FROM market.assets a
        LEFT JOIN market.companies c ON c.id = a.company_id
        -- taxonomia B3: casa por ticker exato; senão pela RAIZ de 4 letras
        -- (PN/Unit herdam o setor do ON: BBDC4->BBDC3, ITUB4->ITUB3).
        LEFT JOIN LATERAL (
            SELECT s2."SETOR", s2."SUBSETOR", s2."SEGMENTO", s2.nome_empresa,
                   -- via jsonb: nem toda base tem a coluna LISTAGEM
                   to_jsonb(s2)->>'LISTAGEM' AS listagem
            FROM public.setores s2
            WHERE s2."SETOR" IS NOT NULL
              AND (UPPER(REPLACE(s2.ticker, '.SA', '')) = a.ticker
                   OR LEFT(UPPER(REPLACE(s2.ticker, '.SA', '')), 4) = LEFT(a.ticker, 4))
            ORDER BY (UPPER(REPLACE(s2.ticker, '.SA', '')) = a.ticker) DESC
            LIMIT 1
        ) s ON TRUE
        WHERE a.ticker IS NOT NULL
          AND a.asset_type IN ('stock', 'unit')
          AND a.is_active IS TRUE
          AND a.company_id IS NOT NULL
          AND s."SETOR" IS NOT NULL
        ORDER BY "SETOR" NULLS LAST, a.ticker
    """)
    if df.empty:
        return df
    df["ticker"] = _norm_ticker(df["ticker"])
    for col in ("nome_empresa", "SETOR", "SUBSETOR", "SEGMENTO"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str)
    return _com_codigo_atual(df)


def _com_codigo_atual(df: pd.DataFrame) -> pd.DataFrame:
    """Dá aos dois códigos de uma troca a mesma classificação e marca o atual.

    O alias é tabela pequena (dezenas de linhas). Sem ela (base sem a
    migration), vale só ``PARES_CONHECIDOS``.
    """
    aliases = _q_b3("SELECT brapi_symbol, b3_ticker, motivo FROM market.ticker_alias")
    mapa = mapa_de_trocas(df, aliases)
    df = unificar_classificacao(df, mapa)
    df["codigo_atual"] = df["ticker"].map(lambda t: mapa.get(t, t))
    return df.drop(columns=["listagem"], errors="ignore")


def _multiplos_long(ticker: str | None = None) -> pd.DataFrame:
    """Métricas correntes com a competência e a sessão efetivamente usadas."""
    from data_pipeline.market.metrics import METRICAS_COM_PRECO

    # A cópia antiga (year=0) não registra os insumos que realmente entraram no
    # cálculo. Uma competência conhecida mais nova invalida todo o TTM. Se só
    # o preço mudou, os indicadores contábeis ainda podem ser exibidos.
    where_tk = ""
    params: dict = {"com_preco": list(METRICAS_COM_PRECO)}
    if ticker is not None:
        where_tk = "AND cm.ticker = :tk"
        params["tk"] = ticker.strip().upper().replace(".SA", "")
    return _q_b3(f"""
        SELECT cm.ticker AS "Ticker", cm.year, cm.quarter,
               cm.metric_name, cm.metric_value, cm.source AS fonte_ttm,
               ref.balanco AS base_data,
               CASE WHEN cm.metric_name=ANY(:com_preco) THEN ref.pregao END AS data_preco
        FROM market.calculated_metrics cm
        JOIN market.assets a ON a.ticker=cm.ticker
          AND a.asset_type IN ('stock','unit')
          AND a.is_active IS TRUE
          AND a.company_id IS NOT NULL
        CROSS JOIN LATERAL (
            SELECT CAST(substring(cm.calculation_method from 'balanco=([0-9-]+)') AS date)
                      AS balanco,
                   CAST(substring(cm.calculation_method from 'preco=([0-9-]+)') AS date)
                      AS pregao,
                   CAST(substring(cm.calculation_method from 'valor_preco=([0-9.]+)')
                        AS numeric) AS valor_preco
        ) ref
        LEFT JOIN LATERAL (
            SELECT max(i.period_end_date) AS ultima_competencia,
                   max(i.updated_at) FILTER (
                       WHERE i.period='quarterly' AND i.year*4+i.quarter
                           BETWEEN cm.year*4+cm.quarter-3 AND cm.year*4+cm.quarter
                   ) AS ultima_revisao
            FROM market.income_statements i
            WHERE i.ticker=cm.ticker
        ) demo ON TRUE
        LEFT JOIN market.balance_sheets b ON b.ticker=cm.ticker
          AND b.period='quarterly' AND b.year=cm.year AND b.quarter=cm.quarter
        LEFT JOIN LATERAL (
            SELECT p.date, p.close FROM market.historical_prices p
            WHERE p.ticker=cm.ticker AND p.close>0
            ORDER BY p.date DESC LIMIT 1
        ) barra ON TRUE
        LEFT JOIN market.b3_cotacao_atual slot ON slot.ticker=cm.ticker
        WHERE cm.period = 'ttm' AND cm.year > 0 AND cm.quarter BETWEEN 1 AND 4
          AND ref.balanco IS NOT NULL
          AND ref.balanco >= (CURRENT_DATE - INTERVAL '7 months')
          AND ref.balanco >= COALESCE(demo.ultima_competencia, ref.balanco)
          AND (cm.source='market.compute.cvm'
               OR cm.updated_at >= GREATEST(demo.ultima_revisao, b.updated_at))
          AND (
              NOT (cm.metric_name=ANY(:com_preco))
              OR (ref.pregao=GREATEST(barra.date, slot.trade_date)
                  AND ref.pregao BETWEEN CURRENT_DATE - 4 AND CURRENT_DATE
                  AND abs(ref.valor_preco - CASE
                      WHEN slot.trade_date >= COALESCE(barra.date, slot.trade_date)
                      THEN slot.price ELSE barra.close END) < 0.000001)
          )
          AND (cm.confidence_score IS NULL OR cm.confidence_score >= 80)
          {where_tk}
    """, params)


def _finalizar_multiplos(long_df: pd.DataFrame) -> pd.DataFrame:
    wide = _pivot_metrics(long_df)
    wide["Ticker"] = _norm_ticker(wide["Ticker"])
    if "base_data" not in long_df:
        return _attach_data(wide)
    metadados = long_df[["Ticker", "year", "base_data", "fonte_ttm", "data_preco"]].copy()
    metadados["Ticker"] = _norm_ticker(metadados["Ticker"])
    metadados["base_data"] = pd.to_datetime(metadados["base_data"])
    metadados["data_preco"] = pd.to_datetime(metadados["data_preco"])
    metadados = (metadados.groupby(["Ticker", "year"], as_index=False)
                 .agg(data=("base_data", "max"), fonte_ttm=("fonte_ttm", "first"),
                      data_preco=("data_preco", "max")))
    out = wide.merge(metadados, on=["Ticker", "year"], how="left").drop(columns=["year"])
    out.attrs.update(long_df.attrs)
    return out


def _attach_data(wide: pd.DataFrame, col: str = "data") -> pd.DataFrame:
    """Adiciona coluna de data (31/12 do ano de referência) e remove `year`.
    `col`='data' (load_multiplos_todos) ou 'Data' (load_multiplos_historico)."""
    def _to_date(y):
        try:
            y = int(y)
            return pd.Timestamp(_dt.date(y, 12, 31)) if y > 0 else pd.NaT
        except Exception:
            return pd.NaT
    wide = wide.copy()
    wide[col] = wide["year"].map(_to_date)
    return wide.drop(columns=["year"])


def _annual_upto_long(ano_ref_max: int) -> pd.DataFrame:
    """Métricas do último exercício ANUAL fechado ≤ ano_ref_max, por ticker.

    Fix auditoria 2026-07 (ponto-no-tempo): antes, o snapshot TTM calculado
    HOJE era rotulado com o ano do último balanço anual e passava pelo filtro
    de ano-base — métricas de 2026 apareciam como dados de 2025, contrariando
    a promessa "dados parciais do ano corrente são ignorados". Com
    ano_ref_max, agora servimos as métricas ANUAIS do exercício-base real.
    O JOIN com income_statements exige DRE anual publicada: ticker sem
    demonstração não tem exercício-base e sai do ranking (em vez de entrar
    com dados de hoje disfarçados de ano anterior).
    """
    return _q_b3("""
        WITH stmt AS (
            SELECT ticker, MAX(year) AS ymax
            FROM market.income_statements
            WHERE period = 'annual'
            GROUP BY ticker
        ),
        ly AS (
            SELECT cm.ticker, MAX(cm.year) AS y
            FROM market.calculated_metrics cm
            JOIN market.assets a ON a.ticker=cm.ticker
              AND a.asset_type IN ('stock','unit')
              AND a.is_active IS TRUE
              AND a.company_id IS NOT NULL
            JOIN stmt s ON s.ticker = cm.ticker
            WHERE cm.period = 'annual' AND cm.year > 0
              AND (cm.confidence_score IS NULL OR cm.confidence_score >= 80)
              AND cm.year <= LEAST(CAST(:amax AS int), s.ymax)
            GROUP BY cm.ticker
        )
        SELECT cm.ticker AS "Ticker", cm.year AS year,
               cm.metric_name, cm.metric_value
        FROM market.calculated_metrics cm
        JOIN market.assets a ON a.ticker=cm.ticker
          AND a.asset_type IN ('stock','unit')
          AND a.is_active IS TRUE
          AND a.company_id IS NOT NULL
        JOIN ly ON ly.ticker = cm.ticker AND ly.y = cm.year
        WHERE cm.period = 'annual'
          AND (cm.confidence_score IS NULL OR cm.confidence_score >= 80)
    """, {"amax": int(ano_ref_max)})


@st.cache_data(ttl=3600, show_spinner=False)
def load_multiplos_todos(ano_ref_max: int | None = None) -> pd.DataFrame:
    """Múltiplos de TODOS os tickers — ranking/avançada.

    ano_ref_max=None  → snapshot TTM atual (visões "hoje", ex.: carteira).
    ano_ref_max=YYYY  → métricas do último exercício ANUAL ≤ YYYY
                        (ponto-no-tempo; fix auditoria 2026-07).
    """
    long_df = (_annual_upto_long(int(ano_ref_max))
               if ano_ref_max is not None else _multiplos_long())
    if long_df.empty:
        return long_df
    out = _finalizar_multiplos(long_df)
    meta = [c for c in ("data_preco", "fonte_ttm") if c in out]
    return out[["Ticker", "data", *_MULT_COLS, *meta]]


@st.cache_data(ttl=3600, show_spinner=False)
def load_multiplos(ticker: str) -> pd.Series:
    """Linha mais recente de múltiplos (snapshot ttm) como Series."""
    long_df = _multiplos_long(ticker)
    if long_df.empty:
        return pd.Series(dtype=object)
    out = _finalizar_multiplos(long_df)
    return out.iloc[0] if not out.empty else pd.Series(dtype=object)


# market.* (EN) -> colunas que as telas esperam (PT do legado)
_DEMO_SQL = """
    SELECT i.ticker AS "Ticker", i.year AS _year,
           i.period_end_date AS "Fim_Exercicio",
           i.revenue    AS "Receita_Liquida", i.ebit AS "EBIT",
           i.ebitda     AS "EBITDA", i.net_income AS "Lucro_Liquido", i.eps AS "LPA",
           b.equity     AS "Patrimonio_Liquido", b.net_debt AS "Divida_Liquida",
           b.gross_debt AS "Divida_Total", b.total_assets AS "Ativo_Total", b.cash AS "Caixa",
           c.operating_cash_flow AS "FCO", c.investing_cash_flow AS "FCI",
           c.free_cash_flow AS "FCF"
    FROM market.income_statements i
    LEFT JOIN market.balance_sheets b
        ON b.ticker=i.ticker AND b.period=i.period AND b.year=i.year AND b.quarter=i.quarter
    LEFT JOIN market.cash_flow_statements c
        ON c.ticker=i.ticker AND c.period=i.period AND c.year=i.year AND c.quarter=i.quarter
    WHERE i.period='annual' AND {where}
    ORDER BY i.ticker, i.year
"""


def _demo_finalize(df: pd.DataFrame) -> pd.DataFrame:
    """Adiciona Data (31/12), dividendos/ano e tipa numéricos.

    ``Data`` é só o ano do exercício, sempre em 31/12. O fechamento de verdade
    (março ou junho em algumas empresas) está em ``Fim_Exercicio``, que fica
    vazio quando a fonte não informa.
    """
    if df.empty:
        return df
    df = df.copy()
    df["Ticker"] = _norm_ticker(df["Ticker"])
    df["Data"] = df["_year"].map(
        lambda y: pd.Timestamp(_dt.date(int(y), 12, 31)) if pd.notna(y) else pd.NaT)
    if "Fim_Exercicio" in df:
        df["Fim_Exercicio"] = pd.to_datetime(df["Fim_Exercicio"], errors="coerce")
    num = ["Receita_Liquida", "EBIT", "EBITDA", "Lucro_Liquido", "LPA",
           "Patrimonio_Liquido", "Divida_Liquida", "Divida_Total", "Ativo_Total",
           "Caixa", "FCO", "FCI", "FCF"]
    for c in num:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.drop(columns=["_year"])


def _proventos_do_exercicio(datas: pd.Series, total_do_ano) -> pd.Series:
    """Soma de proventos do ano civil de cada exercício.

    O ano civil que ainda não fechou fica vazio: a soma dele é parcial e
    entraria no gráfico, no CAGR e no contexto das LLMs como o total do ano.
    Só chega aqui o exercício encerrado fora de dezembro (cinco tickers em
    29/10/2026, com exercício fechado entre fevereiro e junho).
    """
    aberto = _dt.date.today().year
    return pd.to_numeric(datas.dt.year.map(
        lambda y: total_do_ano(int(y)) if pd.notna(y) and int(y) < aberto else None),
        errors="coerce")


def _procedencia_dos_proventos(df: pd.DataFrame, divs: pd.DataFrame, tk: str) -> None:
    """Põe em ``df.attrs`` a procedência da coluna ``Dividendos`` de ``tk``.

    As mesmas chaves de :func:`load_dividendos_anuais`, para que o leitor
    (gráfico, LLM, snapshot) nomeie a fonte e marque a resposta velha da brapi
    com ``core.proventos_b3.procedencia``.
    """
    foto_em = divs.attrs.get("foto_em") or {}
    df.attrs["fonte"] = _FONTE_ARQUIVO if tk in foto_em else _FONTE_BANCO
    df.attrs["foto_em"] = {tk: foto_em[tk]} if tk in foto_em else {}


@st.cache_data(ttl=3600, show_spinner=False)
def load_demonstracoes(ticker: str) -> pd.DataFrame:
    """Demonstrações anuais (market.*) com colunas PT iguais ao legado."""
    tk = ticker.strip().upper().replace(".SA", "")
    df = _demo_finalize(_q_b3(_DEMO_SQL.format(where="i.ticker = :t"), {"t": tk}))
    if df.empty:
        return df
    # A soma crua de market.dividends batia com a fonte em 65,6% dos
    # ticker-anos: cada revisão da brapi deixa a linha antiga ao lado da nova
    # (ver core.proventos_b3).
    divs = _renda_anual([tk])
    dmap = {int(r.ano): float(r.total) for r in divs.itertuples()} if not divs.empty else {}
    df["Dividendos"] = _proventos_do_exercicio(df["Data"], dmap.get)
    df = df.sort_values("Data").reset_index(drop=True)
    _procedencia_dos_proventos(df, divs, tk)
    return df


@st.cache_data(ttl=3600, show_spinner=False)
def load_resultado_trimestral(ticker: str) -> pd.DataFrame:
    """Receita e lucro dos 12 últimos trimestres (``year``, ``quarter``,
    ``revenue``, ``net_income``), do mais novo para o mais velho.

    Doze, e não oito: o ano mais velho da janela de 24 meses precisa vir
    inteiro para ser conferido contra o exercício fechado."""
    tk = ticker.strip().upper().replace(".SA", "")
    return _q_b3(
        "SELECT year, quarter, revenue, net_income "
        "FROM market.income_statements "
        "WHERE ticker = :t AND period <> 'annual' "
        "AND quarter BETWEEN 1 AND 4 "
        "ORDER BY year DESC, quarter DESC LIMIT 12", {"t": tk})


@st.cache_data(ttl=3600, show_spinner=False)
def load_demonstracoes_batch(tickers: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    """Demonstrações anuais p/ vários tickers (dict ticker->DataFrame)."""
    if not tickers:
        return {}
    tks = [t.strip().upper().replace(".SA", "") for t in tickers]
    df = _demo_finalize(_q_b3(_DEMO_SQL.format(where="i.ticker = ANY(:tks)"), {"tks": tks}))
    if df.empty:
        return {}
    # Dividendos por ano (paridade com load_demonstracoes single) — os
    # relatórios LLM usam a série p/ ancorar a política de proventos em números.
    divs = _renda_anual(tks)
    dmap: dict[tuple[str, int], float] = (
        {(str(r.ticker).upper(), int(r.ano)): float(r.total) for r in divs.itertuples()}
        if not divs.empty else {}
    )
    out: dict[str, pd.DataFrame] = {}
    for tk in tks:
        sub = df[df["Ticker"] == tk].copy().reset_index(drop=True)
        if not sub.empty:
            sub["Dividendos"] = _proventos_do_exercicio(
                sub["Data"], lambda y, t=tk: dmap.get((t, y)))
            out[tk] = sub.sort_values("Data").reset_index(drop=True)
            _procedencia_dos_proventos(out[tk], divs, tk)
    return out


#: Qual safra de ``market.calculated_metric_vintages`` vale para cada
#: (ticker, ano, trimestre, métrica) no histórico anual.
#:
#: 1. Safra com data de disponibilidade real antes do ``migration_baseline``.
#: 2. A PRIMEIRA publicação (``available_at`` mais antigo): uma reapresentação
#:    posterior não reescreve o que o mercado sabia na data da primeira.
#: 3. Dentro da mesma publicação, o cálculo MAIS NOVO (``recorded_at`` mais
#:    recente).
#:
#: Até 24/11/2026 o passo 3 era ``recorded_at ASC``: ficava com o cálculo
#: gravado primeiro. Todo ``recorded_at`` é de 2026 -- é a data em que o NOSSO
#: pipeline rodou, não a data em que o mercado soube do número. "Primeiro
#: gravado" era, portanto, "calculado pelo código mais velho". O reprocess de
#: 12/11/2026 (#721) gravou safras corrigidas com o MESMO ``available_at`` das
#: antigas, e a leitura nunca as pegou: WEGE3 DY 2014 seguia 15,7% (corrigido:
#: 2,4%). No armazém, a regra antiga divergia de ``market.calculated_metrics``
#: em 16.924 de 65.829 chaves; esta, em 2 -- as duas são reapresentações, que o
#: passo 2 segura de propósito.
ORDEM_DA_SAFRA_VIGENTE = (
    "(availability_quality = 'migration_baseline') ASC, "
    "available_at ASC NULLS LAST, "
    "recorded_at DESC"
)


def sql_safra_vigente(fonte: str) -> str:
    """SELECT que escolhe a safra vigente de cada métrica anual em ``fonte``.

    ``fonte`` é a tabela de safras (ou um CTE com as mesmas colunas, nos
    testes). Para o ``migration_baseline`` o ``available_at`` sai nulo: é o
    carimbo da ingestão, não a disponibilidade histórica.
    """
    return f"""
        SELECT DISTINCT ON (ticker, year, quarter, metric_name)
               ticker, year, quarter, metric_name, metric_value,
               CASE WHEN availability_quality = 'migration_baseline'
                    THEN NULL ELSE available_at END AS available_at,
               availability_quality
        FROM {fonte}
        WHERE period = 'annual'
          AND (confidence_score IS NULL OR confidence_score >= 80)
        ORDER BY ticker, year, quarter, metric_name, {ORDEM_DA_SAFRA_VIGENTE}
    """


def _annual_long(where_sql: str, params: dict) -> pd.DataFrame:
    # Fix auditoria 2026-07 (ponto-no-tempo): linhas 'annual' criadas apenas
    # por dividendos do ano corrente (sem DRE anual publicada) continham DY
    # parcial calculado com o preço de HOJE e viravam a última linha do
    # histórico usado pelo backtest. Limita cada ticker ao último ano COM
    # demonstração anual publicada.
    has_vintages = _q_b3("""
        SELECT to_regclass('market.calculated_metric_vintages') IS NOT NULL AS ok
    """)
    if not has_vintages.empty and bool(has_vintages.iloc[0]["ok"]):
        # Ponto-no-tempo: PREFERE vintages reais (não-baseline) quando existirem;
        # cai no 'migration_baseline' (backfill limpo em decimal) só quando é a
        # ÚNICA fonte — hoje 100% das vintages são baseline. Excluí-las deixava o
        # histórico vazio e o app voltava ao public.multiplos legado (unidades
        # misturadas/corrompidas). Para o baseline, o available_at é o carimbo da
        # INGESTÃO (semana passada), não a disponibilidade histórica real; por
        # isso é anulado. CONTRATO com o consumidor (auditoria 2026-08, A-002):
        # available_at nulo significa "disponibilidade NÃO MEDIDA", e não
        # "disponível desde sempre" — views/empresas_b3.py substitui a medição
        # pelo prazo legal de publicação da CVM, barra a linha cuja publicação
        # ainda não venceu na data de decisão e declara na UI que a cobertura
        # point-in-time medida é zero.
        return _q_b3(f"""
            WITH first_vintage AS (
                {sql_safra_vigente("market.calculated_metric_vintages")}
            ),
            stmt AS (
                SELECT ticker, MAX(year) AS ymax
                FROM market.income_statements
                WHERE period = 'annual'
                GROUP BY ticker
            )
            SELECT cm.ticker AS "Ticker", cm.year AS year,
                   cm.metric_name, cm.metric_value,
                   cm.available_at, cm.availability_quality
            FROM first_vintage cm
            JOIN market.assets a ON a.ticker=cm.ticker
              AND a.asset_type IN ('stock','unit')
              AND a.company_id IS NOT NULL
            JOIN stmt s ON s.ticker = cm.ticker
            WHERE cm.year <= s.ymax AND {where_sql}
        """, params)
    return _q_b3(f"""
        WITH stmt AS (
            SELECT ticker, MAX(year) AS ymax
            FROM market.income_statements
            WHERE period = 'annual'
            GROUP BY ticker
        )
        SELECT cm.ticker AS "Ticker", cm.year AS year,
               cm.metric_name, cm.metric_value
        FROM market.calculated_metrics cm
        JOIN market.assets a ON a.ticker=cm.ticker
          AND a.asset_type IN ('stock','unit')
          AND a.company_id IS NOT NULL
        JOIN stmt s ON s.ticker = cm.ticker
        WHERE cm.period = 'annual'
          AND cm.year <= s.ymax
          AND (cm.confidence_score IS NULL OR cm.confidence_score >= 80)
          AND {where_sql}
    """, params)


# 12 h: o histórico anual muda no máximo uma vez por noite, e a consulta de
# safras (DISTINCT ON em calculated_metric_vintages) foi o 2º maior egress do
# Supabase com TTL de 1 h -- ver supabase-cota-excedida.
@st.cache_data(ttl=43200, show_spinner=False)
def load_multiplos_historico(ticker: str) -> pd.DataFrame:
    """Histórico anual de múltiplos (1 linha por ano), colunas iguais ao legado."""
    tk = ticker.strip().upper().replace(".SA", "")
    long_df = _annual_long("cm.ticker = :tk", {"tk": tk})
    if long_df.empty:
        return pd.DataFrame()
    wide = _pivot_metrics(long_df)
    if "available_at" in long_df:
        availability = (
            long_df.groupby(["Ticker", "year"], as_index=False)["available_at"].max()
        )
        wide = wide.merge(availability, on=["Ticker", "year"], how="left")
    wide["Ticker"] = _norm_ticker(wide["Ticker"])
    out = _attach_data(wide, "Data").sort_values("Data").reset_index(drop=True)
    out = clean_multiples_frame(out)  # belt: faixa-fora/outlier → NaN
    cols = ["Ticker", "Data", *_MULT_COLS]
    # Mantém AvailableAt só se houver disponibilidade real (não-baseline); com
    # baseline puro (available_at anulado) a coluna some. Ausência da coluna e
    # coluna toda-NaT são equivalentes para o consumidor: nenhuma linha tem
    # disponibilidade MEDIDA (ver contrato em _annual_long).
    if "available_at" in out and out["available_at"].notna().any():
        out = out.rename(columns={"available_at": "AvailableAt"})
        cols.append("AvailableAt")
    return out[cols]


@st.cache_data(ttl=43200, show_spinner=False)
def load_multiplos_historico_batch(tickers: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    """Histórico anual de múltiplos p/ vários tickers (dict ticker->DataFrame)."""
    if not tickers:
        return {}
    tks = [t.strip().upper().replace(".SA", "") for t in tickers]
    long_df = _annual_long("cm.ticker = ANY(:tks)", {"tks": tks})
    if long_df.empty:
        return {}
    wide = _pivot_metrics(long_df)
    if "available_at" in long_df:
        availability = (
            long_df.groupby(["Ticker", "year"], as_index=False)["available_at"].max()
        )
        wide = wide.merge(availability, on=["Ticker", "year"], how="left")
    wide["Ticker"] = _norm_ticker(wide["Ticker"])
    out = _attach_data(wide, "Data").sort_values(["Ticker", "Data"])
    out = clean_multiples_frame(out)  # belt: faixa-fora/outlier → NaN
    keep_av = "available_at" in out and out["available_at"].notna().any()
    if keep_av:
        out = out.rename(columns={"available_at": "AvailableAt"})
    result: dict[str, pd.DataFrame] = {}
    for tk in tks:
        sub = out[out["Ticker"] == tk].copy().reset_index(drop=True)
        if not sub.empty:
            cols = ["Ticker", "Data", *_MULT_COLS]
            if keep_av and "AvailableAt" in sub:
                cols.append("AvailableAt")
            result[tk] = sub[cols]
    return result


@st.cache_data(ttl=3600, show_spinner=False)
def _market_fiis_tem_price_at() -> bool:
    """`price_at` vem da migration 088 (nao aplicada por padrao): sem ela a
    consulta nao pode nomear a coluna."""
    df = _q("SELECT 1 FROM information_schema.columns WHERE table_schema='market' "
            "AND table_name='fiis' AND column_name='price_at'")
    return not df.empty


@st.cache_data(ttl=3600, show_spinner=False)
def load_fiis(segmento: str | None = None) -> pd.DataFrame:
    """Ranking de FIIs de market.fiis (score desc). Filtro opcional por segmento."""
    conditions = ["u.active_status IN ('listed','active')",
                  _sql_ticker_fii("f.ticker"), "f.price > 0"]
    params = {}
    if segmento:
        conditions.append("COALESCE(f.segmento_cvm, f.segmento) = :seg")
        params["seg"] = segmento
    where = "WHERE " + " AND ".join(conditions)
    price_at = ", f.price_at" if _market_fiis_tem_price_at() else ""
    df = _q(f"""
        SELECT f.ticker AS "Ticker", f.name AS "Nome",
               COALESCE(f.segmento_cvm, f.segmento) AS "Segmento", f.tipo AS "Tipo",
               f.price AS "Preço", f.pvp AS "P/VP", f.dy_12m AS "DY_12m",
               f.liquidez_diaria AS "Liquidez_Diaria",
               f.patrimonio_liquido AS "Patrimonio", f.vpa AS "VPA",
               f.num_cotistas AS "Cotistas", f.tipo_gestao AS "Gestao",
               f.pct_imoveis AS "Pct_Imoveis", f.pct_papel AS "Pct_Papel",
               f.pct_caixa AS "Pct_Caixa", f.pct_fundos AS "Pct_Fundos",
               f.score AS "Score", f.updated_at,
               f.cvm_ref_date, f.vacancia_ref_date{price_at}
        FROM market.fiis f
        JOIN LATERAL (
            SELECT history.active_status
            FROM market.fii_universe_history history
            WHERE history.ticker = f.ticker AND history.knowledge_at <= now()
            ORDER BY history.knowledge_at DESC, history.reference_date DESC
            LIMIT 1
        ) u ON TRUE
        {where}
        ORDER BY f.score DESC NULLS LAST, f.ticker
    """, params)
    if df.empty:
        return df
    df["Ticker"] = _norm_ticker(df["Ticker"])
    for c in ("Preço", "P/VP", "DY_12m", "Liquidez_Diaria", "Patrimonio", "VPA",
              "Cotistas", "Pct_Imoveis", "Pct_Papel", "Pct_Caixa", "Pct_Fundos", "Score"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


_FII_SELECTION_SNAPSHOT_PAGE_SQL = """
        SELECT ticker,
               CASE WHEN schema_version = 'fii_selection_inputs.v1'
                    THEN payload_json - 'metric_metadata'
                    ELSE payload_json END AS payload_json,
               as_of_date, available_at, knowledge_at,
               reference_date, vintage, source, quality_status,
               schema_version, generated_at, payload_sha256, coverage_json
        FROM market.fii_selection_inputs
        WHERE quality_status IN ('published', 'accepted')
          AND ticker > :after_ticker
        ORDER BY ticker
        LIMIT :page_size
"""

_FII_SNAPSHOT_SCHEMA = "fii_selection_inputs.v2"
# Frescor da vitrine em duas camadas. `MAX_AGE` e o alvo de publicacao: acima
# dele a tela avisa que o dado envelheceu. `HARD_MAX_AGE` e onde a vitrine
# deixa de valer. Ate 30/08/2026 havia so um limite, e estourar os 4 dias
# derrubava a leitura inteira -- os 394 fundos apareciam sem liquidez, sem DY
# e sem P/VP, e a tela creditava isso aos filtros do usuario. Idade nao e
# ausencia de dado: vira banda de incerteza, nao portao.
_FII_SNAPSHOT_MAX_AGE_DAYS = 4
_FII_SNAPSHOT_HARD_MAX_AGE_DAYS = 30
_FII_SNAPSHOT_MEMORY_TTL_SECONDS = 900
# INF-A2 (04/10/2026): com o artefato local válido, a leitura do Supabase em
# segundo plano só serve se puder trazer vitrine MAIS NOVA -- e isso só é
# possível quando o artefato passou do alvo de publicação. Mesmo então, uma
# tentativa a cada 6 h basta: a vitrine remota muda no máximo uma vez por noite.
_FII_SNAPSHOT_REMOTE_RETRY_SECONDS = 6 * 3600
_FII_SNAPSHOT_MAX_ATTEMPTS = 2
_FII_SNAPSHOT_DEADLINE_SECONDS = 12.0
_FII_SNAPSHOT_REQUIRED_COLUMNS = {
    "ticker", "payload_json", "as_of_date", "available_at", "knowledge_at",
    "reference_date", "vintage", "source", "quality_status", "schema_version",
    "generated_at", "payload_sha256", "coverage_json",
}
_FII_SNAPSHOT_LOCK = threading.RLock()
_FII_SNAPSHOT_LAST_GOOD: pd.DataFrame | None = None
_FII_SNAPSHOT_LAST_GOOD_AT: _dt.datetime | None = None
_FII_SNAPSHOT_JOB: tuple[threading.Thread, queue.Queue] | None = None
_FII_SNAPSHOT_LAST_REMOTE_TRY_AT: _dt.datetime | None = None
_FII_SNAPSHOT_ARTIFACT_PATH = (
    Path(__file__).resolve().parents[1]
    / "data" / "public" / "fii_selection_snapshot_v2.json.gz"
)


# Causa legível de cada `load_error` da vitrine de FIIs. Mora aqui, ao lado de
# quem produz os códigos, para a tela de FIIs e o valuation dizerem o mesmo.
CAUSA_FALHA_VITRINE_FII = {
    "snapshot_stale": "a vitrine publicada passou do prazo de validade",
    "snapshot_deadline_exceeded": "a leitura da vitrine estourou o prazo da tela",
    "snapshot_query_failed": "a consulta à vitrine falhou",
    "snapshot_worker_failed": "a leitura da vitrine não retornou",
    "database_unavailable": "o banco não respondeu",
    "snapshot_hash_invalid": "a vitrine publicada não confere com o próprio hash",
}


def causa_falha_vitrine_fii(load_error: str | None) -> str:
    """Frase da falha; código sem tradução sai cru, nunca some."""
    codigo = str(load_error or "").strip()
    if not codigo:
        return "o universo de FIIs não pôde ser carregado"
    return CAUSA_FALHA_VITRINE_FII.get(
        codigo, f"o universo de FIIs não pôde ser carregado ({codigo})")


def _utcnow() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def _fii_snapshot_engine():
    """Conexão efêmera dedicada ao snapshot; isola o restante do App4."""
    try:
        from core.database import get_fii_snapshot_read_engine
        return get_fii_snapshot_read_engine()
    except (ImportError, RuntimeError, TypeError, ValueError):
        return None


def _snapshot_payload_digest(payload: dict) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _expand_snapshot_payload(payload: dict) -> dict:
    """Restaura a proveniência nominal armazenada de forma compacta no v2."""
    record = dict(payload)
    metadata = record.get("metric_metadata")
    if not isinstance(metadata, dict):
        return record
    expanded: dict[str, dict] = {}
    keys = ("available_at", "source_quality", "reference_date", "source")
    for metric, details in metadata.items():
        if isinstance(details, dict):
            expanded[str(metric)] = dict(details)
        elif isinstance(details, (list, tuple)):
            expanded[str(metric)] = {
                key: value for key, value in zip(keys, details)
                if value is not None
            }
    record["metric_metadata"] = expanded
    return record


def _fii_snapshot_integrity_error(frame: pd.DataFrame) -> str | None:
    """Valida versão, unicidade, hashes e atualidade antes de servir/cachear."""
    if frame.empty:
        return "snapshot_empty"
    if not _FII_SNAPSHOT_REQUIRED_COLUMNS.issubset(frame.columns):
        return "snapshot_columns_invalid"

    tickers = (
        frame["ticker"].fillna("").astype(str)
        .str.replace(".SA", "", regex=False).str.strip().str.upper()
    )
    if (tickers == "").any() or tickers.duplicated().any():
        return "snapshot_tickers_invalid"
    if not frame["schema_version"].eq(_FII_SNAPSHOT_SCHEMA).all():
        return "snapshot_schema_unsupported"
    if not frame["quality_status"].isin({"published", "accepted"}).all():
        return "snapshot_quality_invalid"
    if not frame["coverage_json"].map(lambda value: isinstance(value, dict)).all():
        return "snapshot_coverage_invalid"

    as_of = pd.to_datetime(frame["as_of_date"], errors="coerce").dt.date
    if as_of.isna().any() or as_of.nunique() != 1:
        return "snapshot_as_of_invalid"
    age_days = (_utcnow().date() - as_of.iloc[0]).days
    if age_days < 0 or age_days > _FII_SNAPSHOT_HARD_MAX_AGE_DAYS:
        return "snapshot_stale"

    for payload, expected in zip(frame["payload_json"], frame["payload_sha256"]):
        if not isinstance(payload, dict):
            return "snapshot_payload_invalid"
        digest = str(expected or "").strip().lower()
        try:
            actual_digest = _snapshot_payload_digest(payload)
        except (TypeError, ValueError):
            return "snapshot_payload_invalid"
        if len(digest) != 64 or actual_digest != digest:
            return "snapshot_hash_invalid"
    return None


def _remember_fii_snapshot(frame: pd.DataFrame) -> None:
    global _FII_SNAPSHOT_LAST_GOOD, _FII_SNAPSHOT_LAST_GOOD_AT
    with _FII_SNAPSHOT_LOCK:
        _FII_SNAPSHOT_LAST_GOOD = frame.copy(deep=True)
        _FII_SNAPSHOT_LAST_GOOD_AT = _utcnow()


def _load_fii_snapshot_artifact(
    path: Path | None = None,
) -> pd.DataFrame:
    artifact_path = path
    if artifact_path is None:
        configured = os.getenv("FII_SNAPSHOT_ARTIFACT_PATH", "").strip()
        artifact_path = Path(configured) if configured else _FII_SNAPSHOT_ARTIFACT_PATH

    def parse_json_value(value):
        if not isinstance(value, str):
            return value
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return None

    try:
        with gzip.open(artifact_path, "rt", encoding="utf-8") as handle:
            artifact = json.load(handle)
    except (OSError, TypeError, ValueError):
        frame = pd.DataFrame()
        frame.attrs["load_error"] = "snapshot_artifact_unavailable"
        return frame
    if (
        not isinstance(artifact, dict)
        or artifact.get("schema_version") != _FII_SNAPSHOT_SCHEMA
        or not isinstance(artifact.get("rows"), list)
    ):
        frame = pd.DataFrame()
        frame.attrs["load_error"] = "snapshot_artifact_invalid"
        return frame
    frame = pd.DataFrame(artifact["rows"])
    if "payload_json" in frame:
        frame["payload_json"] = frame["payload_json"].map(parse_json_value)
    if "coverage_json" in frame:
        frame["coverage_json"] = frame["coverage_json"].map(parse_json_value)
    integrity_error = _fii_snapshot_integrity_error(frame)
    if integrity_error is not None:
        frame.attrs["load_error"] = integrity_error
        return frame
    frame.attrs.update({
        "snapshot_source": "local_verified_artifact",
        "snapshot_fallback": True,
        "fallback_reason": "local_artifact_preferred",
        "snapshot_read_attempts": 0,
    })
    return frame


def _fresh_fii_snapshot_fallback(reason: str, attempts: int) -> pd.DataFrame | None:
    with _FII_SNAPSHOT_LOCK:
        if _FII_SNAPSHOT_LAST_GOOD is None or _FII_SNAPSHOT_LAST_GOOD_AT is None:
            return None
        cache_age = (_utcnow() - _FII_SNAPSHOT_LAST_GOOD_AT).total_seconds()
        cached = _FII_SNAPSHOT_LAST_GOOD.copy(deep=True)
    if cache_age < 0 or cache_age > _FII_SNAPSHOT_MEMORY_TTL_SECONDS:
        return None
    if _fii_snapshot_integrity_error(cached) is not None:
        return None
    cached.attrs.update({
        "snapshot_source": "last_good_memory",
        "snapshot_fallback": True,
        "fallback_reason": reason,
        "snapshot_cache_age_seconds": float(cache_age),
        "snapshot_read_attempts": int(attempts),
    })
    return cached


def _reset_fii_snapshot_memory_cache() -> None:
    """Limpa o snapshot verificado E abandona a leitura em voo.

    Preservar o worker vivo fazia este reset não resetar. Quem chama quer a
    PRÓXIMA leitura, não a que já estava correndo: `_clear_fii_methodology_inputs_cache`
    e `scripts/verificar_frescor_vitrines.py` limpam justamente para reler a
    vitrine, e herdavam o resultado da leitura anterior.

    Na suíte o preço era outro e maior. A leitura real disparava o worker sem
    esperar (`timeout_seconds=0`) quando o artefato local respondia (desde o
    INF-A2, só quando o artefato passou do alvo de 4 dias), e ele segue
    lendo o Supabase por mais de 30 s. Qualquer teste que chamasse o carregador
    nesse intervalo recebia o resultado DELE -- 433 linhas reais ou um quadro
    vazio -- e seus `monkeypatch` de engine e `read_sql_query` viravam decoração.
    Como o que decidia era se o worker ainda estava vivo, e não o que o teste
    pediu, o conjunto de falhas mudava conforme a duração da suíte.

    Abandonar é seguro: a thread é daemon e a fila é privada dela.
    """
    global _FII_SNAPSHOT_LAST_GOOD, _FII_SNAPSHOT_LAST_GOOD_AT, _FII_SNAPSHOT_JOB
    global _FII_SNAPSHOT_LAST_REMOTE_TRY_AT
    with _FII_SNAPSHOT_LOCK:
        _FII_SNAPSHOT_LAST_GOOD = None
        _FII_SNAPSHOT_LAST_GOOD_AT = None
        _FII_SNAPSHOT_JOB = None
        _FII_SNAPSHOT_LAST_REMOTE_TRY_AT = None


def _read_fii_selection_snapshot(eng, page_size: int) -> pd.DataFrame:
    """Executa a leitura bloqueante no worker descartável."""
    last_error_type = "UnknownError"
    for attempt in range(1, _FII_SNAPSHOT_MAX_ATTEMPTS + 1):
        frames: list[pd.DataFrame] = []
        after_ticker = ""
        try:
            with eng.connect() as conn:
                for _ in range(4):  # limite defensivo: até 2.000 FIIs
                    page = pd.read_sql_query(
                        text(_FII_SELECTION_SNAPSHOT_PAGE_SQL), conn,
                        params={"after_ticker": after_ticker, "page_size": int(page_size)},
                    )
                    if page.empty:
                        break
                    frames.append(page)
                    after_ticker = str(page.iloc[-1]["ticker"])
                    if len(page) < page_size:
                        break
            result = (
                pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
            )
            integrity_error = _fii_snapshot_integrity_error(result)
            if integrity_error is not None:
                result.attrs["load_error"] = integrity_error
                result.attrs["snapshot_read_attempts"] = attempt
                return result
            result.attrs.update({
                "snapshot_source": "database",
                "snapshot_fallback": False,
                "snapshot_read_attempts": attempt,
            })
            _remember_fii_snapshot(result)
            return result
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            last_error_type = type(exc).__name__
            logger.warning(
                "FII snapshot read attempt %s/%s failed (%s)",
                attempt, _FII_SNAPSHOT_MAX_ATTEMPTS, last_error_type,
            )

    fallback = _fresh_fii_snapshot_fallback(
        "snapshot_query_failed", _FII_SNAPSHOT_MAX_ATTEMPTS
    )
    if fallback is not None:
        return fallback
    frame = pd.DataFrame()
    frame.attrs["load_error"] = "snapshot_query_failed"
    frame.attrs["error_type"] = last_error_type
    frame.attrs["snapshot_read_attempts"] = _FII_SNAPSHOT_MAX_ATTEMPTS
    return frame


def _wait_for_fii_snapshot_job(
    eng, page_size: int, timeout_seconds: float | None = None,
) -> pd.DataFrame | None:
    """Espera no máximo o orçamento da tela; o worker lento fica daemon."""
    global _FII_SNAPSHOT_JOB

    def run(result_queue: queue.Queue) -> None:
        try:
            result_queue.put(_read_fii_selection_snapshot(eng, page_size))
        except (
            SQLAlchemyError, OSError, TimeoutError, RuntimeError, TypeError, ValueError,
        ) as exc:
            failed = pd.DataFrame()
            failed.attrs.update({
                "load_error": "snapshot_query_failed",
                "error_type": type(exc).__name__,
            })
            result_queue.put(failed)

    with _FII_SNAPSHOT_LOCK:
        if _FII_SNAPSHOT_JOB is None:
            result_queue: queue.Queue = queue.Queue(maxsize=1)
            worker = threading.Thread(
                target=run,
                args=(result_queue,),
                name="fii-snapshot-reader",
                daemon=True,
            )
            _FII_SNAPSHOT_JOB = (worker, result_queue)
            worker.start()
        worker, result_queue = _FII_SNAPSHOT_JOB

    worker.join(timeout=(
        _FII_SNAPSHOT_DEADLINE_SECONDS
        if timeout_seconds is None else max(float(timeout_seconds), 0.0)
    ))
    if worker.is_alive():
        return None
    try:
        result = result_queue.get_nowait()
    except queue.Empty:
        result = pd.DataFrame()
        result.attrs["load_error"] = "snapshot_worker_failed"
    with _FII_SNAPSHOT_LOCK:
        if _FII_SNAPSHOT_JOB is not None and _FII_SNAPSHOT_JOB[0] is worker:
            _FII_SNAPSHOT_JOB = None
    return result


def _annotate_fii_snapshot_freshness(frame: pd.DataFrame) -> pd.DataFrame:
    """Carimba a idade da vitrine nos attrs para a tela poder dizer o motivo.

    Sem isto a tela so sabe que "deu erro" ou que "esta tudo bem"; nao consegue
    diferenciar dado velho de dado ausente, que foi exatamente a confusao que
    fez 394 fundos aparecerem como inelegiveis por falta de metrica.
    """
    if frame.empty or "as_of_date" not in frame.columns:
        return frame
    as_of = pd.to_datetime(frame["as_of_date"], errors="coerce").dt.date.dropna()
    if as_of.empty:
        return frame
    referencia = as_of.iloc[0]
    idade = (_utcnow().date() - referencia).days
    frame.attrs.update({
        "snapshot_as_of": referencia.isoformat(),
        "snapshot_age_days": int(idade),
        "snapshot_max_age_days": _FII_SNAPSHOT_MAX_AGE_DAYS,
        "snapshot_hard_max_age_days": _FII_SNAPSHOT_HARD_MAX_AGE_DAYS,
        "snapshot_stale_warning": bool(idade > _FII_SNAPSHOT_MAX_AGE_DAYS),
    })
    return frame


def _fii_snapshot_as_of(frame: pd.DataFrame) -> _dt.date | None:
    if frame is None or frame.empty or "as_of_date" not in frame.columns:
        return None
    as_of = pd.to_datetime(frame["as_of_date"], errors="coerce").dt.date.dropna()
    return None if as_of.empty else as_of.iloc[0]


def _newer_remembered_fii_snapshot(artifact_as_of: _dt.date) -> pd.DataFrame | None:
    """Vitrine remota já lida, verificada e mais nova que o artefato, se houver.

    Sem o teto de 15 min de `_fresh_fii_snapshot_fallback`: lá a memória
    substitui uma leitura que FALHOU; aqui ela compete com um artefato mais
    velho, e uma vitrine verificada (hash, schema, 30 dias) mais nova vence o
    artefato enquanto ele não for republicado.
    """
    with _FII_SNAPSHOT_LOCK:
        cached = (None if _FII_SNAPSHOT_LAST_GOOD is None
                  else _FII_SNAPSHOT_LAST_GOOD.copy(deep=True))
    if cached is None or _fii_snapshot_integrity_error(cached) is not None:
        return None
    cached_as_of = _fii_snapshot_as_of(cached)
    if cached_as_of is None or cached_as_of <= artifact_as_of:
        return None
    cached.attrs.update({
        "snapshot_source": "database",
        "snapshot_fallback": False,
        "fallback_reason": "remote_newer_than_local_artifact",
        "snapshot_read_attempts": 0,
    })
    return cached


def _artifact_or_newer_remote(artifact: pd.DataFrame, eng, page_size: int) -> pd.DataFrame:
    """Decide entre o artefato local verificado e a vitrine do Supabase.

    INF-A2 (auditoria de 04/10/2026). Até aqui, com o artefato válido, a
    leitura disparava SEMPRE um worker que trazia a vitrine inteira do Supabase
    -- 434 linhas, 2,9 MB de JSON (medido no artefato de 04/10) -- e guardava o
    resultado só na memória de última leitura boa, que o artefato vencia na
    chamada seguinte. Era tráfego descartado a cada expiração do cache de 15
    min: até 96 leituras/dia, ~280 MB/dia por processo, mais que o orçamento
    inteiro de ~160 MB/dia que cabe nos 5 GB do plano free (o ciclo de
    setembro fechou em 7,8 GB).

    Agora o Supabase só é lido quando pode acrescentar algo: artefato além do
    alvo de 4 dias (a rotina noturna parou de republicar) e sem tentativa
    remota nas últimas 6 h. Quando o worker termina, a vitrine dele é servida
    se for mais nova que o artefato -- antes ela nunca era.
    """
    artifact_as_of = _fii_snapshot_as_of(artifact)
    if artifact_as_of is None:
        return artifact
    idade = (_utcnow().date() - artifact_as_of).days
    if idade <= _FII_SNAPSHOT_MAX_AGE_DAYS:
        return artifact

    newer = _newer_remembered_fii_snapshot(artifact_as_of)
    if newer is not None:
        return newer

    global _FII_SNAPSHOT_LAST_REMOTE_TRY_AT, _FII_SNAPSHOT_JOB
    agora = _utcnow()
    with _FII_SNAPSHOT_LOCK:
        ultima = _FII_SNAPSHOT_LAST_REMOTE_TRY_AT
        devida = eng is not None and (
            ultima is None
            or (agora - ultima).total_seconds() >= _FII_SNAPSHOT_REMOTE_RETRY_SECONDS
        )
        if devida:
            _FII_SNAPSHOT_LAST_REMOTE_TRY_AT = agora
            # Ninguém espera o worker disparado sem prazo, então ele termina e
            # fica registrado. Reaproveitá-lo devolveria a leitura de 6 h atrás
            # no lugar de uma nova; o que ele leu de bom já está na memória.
            if _FII_SNAPSHOT_JOB is not None and not _FII_SNAPSHOT_JOB[0].is_alive():
                _FII_SNAPSHOT_JOB = None
    if devida:
        _wait_for_fii_snapshot_job(eng, int(page_size), timeout_seconds=0)
        artifact.attrs["fallback_reason"] = "remote_refresh_in_background"
    else:
        artifact.attrs["fallback_reason"] = "local_artifact_stale"
    return artifact


def _load_fii_selection_snapshot(page_size: int = 500) -> pd.DataFrame:
    """Lê a vitrine v2 sob prazo total e fallback verificado de 15 minutos."""
    eng = _fii_snapshot_engine()
    artifact = _load_fii_snapshot_artifact()
    # Artefato reprovado (hash, schema, > 30 dias) chega com linhas E
    # `load_error`; servi-lo seria falhar com o Supabase talvez íntegro.
    if not artifact.empty and not artifact.attrs.get("load_error"):
        return _annotate_fii_snapshot_freshness(
            _artifact_or_newer_remote(artifact, eng, int(page_size)))
    if eng is None:
        fallback = _fresh_fii_snapshot_fallback("database_unavailable", 0)
        if fallback is not None:
            return _annotate_fii_snapshot_freshness(fallback)
        frame = pd.DataFrame()
        frame.attrs["load_error"] = "database_unavailable"
        return frame

    result = _wait_for_fii_snapshot_job(eng, int(page_size))
    if result is not None:
        return _annotate_fii_snapshot_freshness(result)

    fallback = _fresh_fii_snapshot_fallback("snapshot_deadline_exceeded", 0)
    if fallback is not None:
        return _annotate_fii_snapshot_freshness(fallback)
    frame = pd.DataFrame()
    frame.attrs.update({
        "load_error": "snapshot_deadline_exceeded",
        "error_type": "DeadlineExceeded",
        "snapshot_deadline_seconds": _FII_SNAPSHOT_DEADLINE_SECONDS,
    })
    return frame


# D1/D2/D4 (auditoria FII de 10/11/2026). A observacao PIT sobrescrevia a
# linha-base de `market.fiis` sem comparar datas: a brapi parou em 16/07 e
# trocava preco/DY/P-VP de 07/11 pelos de julho. A regra e uma so: vence o dado
# de data mais nova; ausencia na base e preenchida, nunca sobrescrita ao reves.
_COTACAO_FII = ("price", "dy_12m", "pvp")
# metrica da observacao -> coluna da linha-base que ela pode substituir
_CADASTRO_CVM_FII = {"nav_per_share": "vpa", "equity": "patrimonio_liquido"}


def _ts_utc(valor) -> pd.Timestamp | None:
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return None
    try:
        ts = pd.Timestamp(valor)
    except (TypeError, ValueError):
        return None
    if pd.isna(ts):
        return None
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def _dia(valor) -> pd.Timestamp | None:
    ts = _ts_utc(valor)
    return None if ts is None else ts.tz_localize(None).normalize()


def _ausente(valor) -> bool:
    return valor is None or (not isinstance(valor, str) and pd.isna(valor))


def _observacao_vence_base(row: dict, raw_metric: str, obs: dict,
                           competencia: dict | None = None) -> bool:
    """Decide se a observacao PIT pode ocupar o lugar do valor da linha-base."""
    coluna = _CADASTRO_CVM_FII.get(raw_metric, raw_metric)
    if coluna in _CADASTRO_CVM_FII.values():
        atual = row.get(coluna)
        if _ausente(atual):
            return True
        # So o Informe Mensal da CVM e oficial; a brapi nao reescreve o PL/VPA.
        if "cvm" not in str(obs.get("source") or "").lower():
            return False
        # Competencia ORIGINAL de cada coluna: a ordem das observacoes nao
        # pode decidir a aceitacao (Codex #707).
        competencia_base = (competencia or {}).get(coluna) or _dia(row.get("cvm_ref_date"))
        competencia_obs = _dia(obs.get("reference_date"))
        if competencia_base is None or competencia_obs is None:
            return False
        # Mesma competencia: a observacao e a versao mais recente (reapresentacao).
        return competencia_obs >= competencia_base
    if coluna in _COTACAO_FII:
        from data_pipeline.market import fii as _fz
        atual = row.get(coluna)
        # Data da base: `price_at` se houver; senao `updated_at` como LIMITE
        # SUPERIOR (a base nao pode ser mais nova que ele). No caso ambiguo a
        # base fica. A regra e a mesma da escrita em `market.fiis` (fechamento
        # da fita da B3 contra a foto da brapi): `fii.mais_nova_vence`.
        data_base = _ts_utc(row.get("price_at")) or _ts_utc(row.get("updated_at"))
        data_obs = _ts_utc(obs.get("knowledge_at")) or _ts_utc(obs.get("reference_date"))
        return _fz.mais_nova_vence(None if _ausente(atual) else atual, data_base, data_obs)
    return True


def _aplicar_observacoes_fii(row: dict, observacoes: list[dict],
                             metric_aliases: dict[str, str]) -> None:
    base_comp = _dia(row.get("cvm_ref_date"))
    competencia = {"vpa": base_comp, "patrimonio_liquido": base_comp}
    base_updated = row.get("price_at")
    row["price_date"] = str(base_updated)[:10] if not _ausente(base_updated) else None
    row["dy_date"] = row["price_date"]
    for obs in observacoes:
        # Dono unico da resolucao: sem ele a linha de ausencia
        # chegaria aqui como a marca em `value_json`, isto e, uma
        # string onde a decisao espera numero.
        value = valor_observado(obs)
        raw_metric = str(obs["metric_name"])
        metric = metric_aliases.get(raw_metric, raw_metric)
        if raw_metric != metric and metric in row:
            continue
        meta = {
            "reference_date": str(obs.get("reference_date")),
            "available_at": str(obs.get("available_at")),
            "knowledge_at": str(obs.get("knowledge_at")),
            "availability_quality": obs.get("availability_quality"),
            "vintage": obs.get("vintage"),
            "source": obs.get("source"),
            "source_quality": {
                "verified_publication": .95,
                "first_observed_proxy": .80,
                "retrospective_backfill": .55,
                "migration_baseline": .20,
            }.get(str(obs.get("availability_quality") or ""), .50),
            "raw_metric_name": raw_metric,
        }
        coluna = _CADASTRO_CVM_FII.get(raw_metric)
        if metric in _COTACAO_FII or coluna:
            if _ausente(value) or not _observacao_vence_base(row, raw_metric, obs, competencia):
                continue
            if coluna:
                # `nav_per_share`/`equity` continuam publicados sob o proprio
                # nome; a coluna da linha-base recebe a versao oficial.
                row[raw_metric] = value
                row["metric_metadata"][raw_metric] = meta
                row[coluna] = value
                row["metric_metadata"][coluna] = meta
                competencia[coluna] = _dia(obs.get("reference_date"))
                continue
            if metric == "price":
                row["price_date"] = str(obs.get("knowledge_at"))[:10]
            elif metric == "dy_12m":
                row["dy_date"] = str(obs.get("knowledge_at"))[:10]
        row[metric] = value
        row["metric_metadata"][metric] = meta
    # Competencia da linha = a mais antiga entre VPA e PL (conservador); as cotas
    # so se derivam quando os dois sao da MESMA competencia.
    comps = [c for c in competencia.values() if c is not None]
    if comps:
        row["cvm_ref_date"] = min(comps)
    row["vpa_ref_date"] = (None if competencia["vpa"] is None
                           else str(competencia["vpa"].date()))
    row["shares_derived_ref"] = None
    row["pl_ref_date"] = (None if competencia["patrimonio_liquido"] is None
                          else str(competencia["patrimonio_liquido"].date()))
    _consolidar_cotacao_e_cotas_fii(row, alinhadas=(
        competencia["vpa"] is not None and competencia["vpa"] == competencia["patrimonio_liquido"]))


def _mais_novo(*candidatos) -> str:
    """O mais novo entre as datas de disponibilidade dos insumos escolhidos."""
    validos = [(t, c) for c in candidatos if (t := _ts_utc(c)) is not None]
    return str(max(validos, key=lambda x: x[0])[1]) if validos else "None"


def _disp_insumo(row: dict, chave: str, fallback) -> object:
    meta = (row.get("metric_metadata") or {}).get(chave)
    return meta.get("available_at") if isinstance(meta, dict) and meta.get("available_at") else fallback


def _derivou_pvp(row: dict) -> bool:
    try:
        return float(row.get("price")) > 0 and float(row.get("vpa")) > 0
    except (TypeError, ValueError):
        return False


def _consolidar_cotacao_e_cotas_fii(row: dict, alinhadas: bool = True) -> None:
    """P/VP e cotas coerentes com a linha FINAL (preco, VPA e PL).

    P/VP = preco / VPA da mesma linha; sem VPA, o P/VP que ja estava. Cotas =
    PL / VPA da competencia CVM da linha, quando a foto de cotas da brapi e mais
    velha que essa competencia: VPA e definido como PL / cotas.
    """
    from data_pipeline.market import fii as _fz
    antes = row.get("pvp")
    efetivo = _fz.pvp_efetivo(row.get("price"), row.get("vpa"), antes)
    if efetivo is not None:
        row["pvp"] = efetivo
        # Procedencia de derivacao so quando preco e VPA validos produziram o
        # P/VP; no fallback a procedencia original do P/VP fica como estava.
        if _derivou_pvp(row):
            row["metric_metadata"]["pvp"] = {
                "reference_date": str(row.get("vpa_ref_date") or row.get("cvm_ref_date"))[:10],
                "price_date": row.get("price_date"),
                # Cálculo: nasce quando o ÚLTIMO insumo escolhido ficou
                # disponível (preço vencedor, VPA vencedor), não no updated_at
                # da linha-base, que qualquer UPDATE renova.
                "available_at": _mais_novo(
                    _disp_insumo(row, "price", row.get("price_at") or row.get("updated_at")),
                    _disp_insumo(row, "vpa", row.get("updated_at"))),
                "source": "cvm_vpa+market_price",
            }
    pl, vpa = row.get("patrimonio_liquido"), row.get("vpa")
    try:
        pl, vpa = float(pl), float(vpa)
    except (TypeError, ValueError):
        return
    comp = _dia(row.get("cvm_ref_date"))
    if not (pl > 0 and vpa > 0) or comp is None or not alinhadas:
        return
    meta_atual = row["metric_metadata"].get("shares_outstanding") or {}
    ref_atual = _dia(meta_atual.get("reference_date"))
    if not _ausente(row.get("shares_outstanding")) and ref_atual is not None and ref_atual > comp:
        return
    row["shares_outstanding"] = pl / vpa
    row["shares_derived_ref"] = str(comp.date())
    row["metric_metadata"]["shares_outstanding"] = {
        "reference_date": str(comp.date()),
        "available_at": _mais_novo(
            _disp_insumo(row, "vpa", row.get("updated_at")),
            _disp_insumo(row, "patrimonio_liquido", row.get("updated_at"))),
        "source": "derivado: PL / VPA (Informe Mensal CVM)",
    }



@st.cache_data(ttl=900, show_spinner=False)
def _load_fii_methodology_inputs_cached(prefer_snapshot: bool = True) -> pd.DataFrame:
    """Inputs PIT; o publicador pode forçar reconstrução a partir das tabelas-base.

    ``prefer_snapshot=False`` evita que a rotina de publicação leia e republique
    indefinidamente a própria vitrine antiga em vez do warehouse atualizado.
    """
    snapshot = _load_fii_selection_snapshot() if prefer_snapshot else pd.DataFrame()
    if prefer_snapshot and snapshot.attrs.get("load_error"):
        # Falhe de forma explícita: reconstruir dezenas de tabelas após timeout
        # mascara a indisponibilidade e pode manter a tela pendurada por minutos.
        #
        # Devolver VAZIO, não as linhas cruas. O quadro cru tem uma linha por
        # fundo e nenhuma coluna de métrica; quem só checasse `.empty` — e havia
        # quem checasse — lia centenas de fundos sem liquidez, sem DY e sem P/VP
        # e concluía que eram inelegíveis. Falha de leitura tem que parecer
        # falha de leitura, não resultado de análise.
        vazio = pd.DataFrame()
        vazio.attrs.update(snapshot.attrs)
        return vazio
    if prefer_snapshot and not snapshot.empty:
        records: list[dict] = []
        seen: set[str] = set()
        for item in snapshot.to_dict("records"):
            ticker = str(item.get("ticker") or "").replace(".SA", "").strip().upper()
            if not ticker or ticker in seen:
                continue
            payload = item.get("payload_json")
            if isinstance(payload, str):
                try:
                    import json
                    payload = json.loads(payload)
                except (TypeError, ValueError):
                    payload = None
            if not isinstance(payload, dict):
                continue
            record = _expand_snapshot_payload(payload)
            record["ticker"] = ticker
            record["snapshot_metadata"] = {
                "as_of_date": item.get("as_of_date"),
                "available_at": item.get("available_at"),
                "knowledge_at": item.get("knowledge_at"),
                "reference_date": item.get("reference_date"),
                "vintage": item.get("vintage"),
                "source": item.get("source"),
                "quality_status": item.get("quality_status"),
                "schema_version": item.get("schema_version"),
                "generated_at": item.get("generated_at"),
                "payload_sha256": item.get("payload_sha256"),
                "coverage": item.get("coverage_json") or {},
            }
            records.append(record)
            seen.add(ticker)
        if records:
            result = pd.DataFrame(records)
            result.attrs.update(snapshot.attrs)
            return result

    base = load_fiis().copy()
    if base.empty:
        return base
    if "VPA" in base:
        from data_pipeline.market import fii as _fz
        base["P/VP"] = [_fz.pvp_efetivo(price, vpa, fallback)
                        for price, vpa, fallback in zip(base["Preço"], base["VPA"], base["P/VP"])]
    quality = load_fii_quality()
    if not quality.empty and "Hist_Meses" in quality:
        enrichment_columns = [
            column for column in (
                "Ticker", "Hist_Meses", "Num_Imoveis", "Vacancia", "N_Regioes",
                "N_UFs", "Property_Diversification", "CAGR", "Max_Drawdown",
                "Multi_Setorial", "Series_Source", "Series_AvailableAt",
                "Liquidity_Fallback", "Liquidity_Source", "Liquidity_AvailableAt",
                "Liquidity_Months", "Liquidity_12m", "Liquidity_12m_AvailableAt",
            ) if column in quality.columns
        ]
        base = base.merge(quality[enrichment_columns], on="Ticker", how="left")
        if "Liquidity_Fallback" in base:
            # A-133: isto era um `fillna` -- a fita oficial da B3 so entrava
            # quando o cadastro vinha vazio. Com numero preenchido, por mais
            # absurdo que fosse, ninguem conferia, e o piso de liquidez da
            # politica era derrotado pela entrada em vez de pela regra.
            from core.liquidez import PISO_DECISAO as _piso_liq
            from core.liquidez import liquidez_para_decisao as _liq
            escolhas = [
                _liq(declarada, observada, meses_observados=meses, piso=_piso_liq)
                for declarada, observada, meses in zip(
                    base["Liquidez_Diaria"], base["Liquidity_Fallback"],
                    base.get("Liquidity_Months", pd.Series([0] * len(base))))
            ]
            base["Liquidez_Diaria"] = [e.valor for e in escolhas]
            base["Liquidez_Origem"] = [e.origem for e in escolhas]
            base["Liquidez_Motivo"] = [e.motivo for e in escolhas]
    observations = _q("""
        SELECT DISTINCT ON (ticker, metric_name)
               ticker, metric_name, value_numeric, value_text, value_json,
               reference_date, available_at, knowledge_at, availability_quality,
               vintage, source, quality_status
        FROM market.fii_metric_observations
        WHERE knowledge_at <= now()
          AND quality_status IN ('observed','accepted')
        ORDER BY ticker, metric_name, knowledge_at DESC, reference_date DESC,
                 observed_at DESC, id DESC
    """)
    exposures = _q("""
        WITH latest_ref AS (
            SELECT ticker, exposure_type, max(reference_date) AS reference_date
            FROM market.fii_exposures WHERE knowledge_at <= now() GROUP BY 1,2
        ), latest_at AS (
            SELECT e.ticker, e.exposure_type, e.reference_date, max(e.available_at) AS available_at
            FROM market.fii_exposures e JOIN latest_ref r USING (ticker, exposure_type, reference_date)
            GROUP BY 1,2,3
        )
        SELECT DISTINCT ON (e.ticker, e.exposure_type, e.exposure_name)
               e.ticker, e.exposure_type, e.exposure_name, e.exposure_weight,
               e.reference_date, e.available_at, e.vintage, e.source
        FROM market.fii_exposures e JOIN latest_at l
          USING (ticker, exposure_type, reference_date, available_at)
        ORDER BY e.ticker, e.exposure_type, e.exposure_name,
                 e.knowledge_at DESC, e.id DESC
    """)
    calibrations = _q("""
        SELECT metric_name,
               sum(lower_bound * GREATEST(reviewed_count,1)) /
                   NULLIF(sum(GREATEST(reviewed_count,1)),0) AS lower_bound,
               sum(reviewed_count) AS reviewed_count
        FROM market.fii_parser_calibrations
        GROUP BY metric_name
    """)
    calibration_map = ({str(row.metric_name): float(row.lower_bound)
                        for row in calibrations.itertuples()}
                       if not calibrations.empty else {})
    rows: list[dict] = []
    metric_aliases = {
        # Nomes legados/documentais normalizados para o vocabulário da
        # metodologia. O nome canônico sempre prevalece quando ambos existem.
        "cap_rate_implicito": "implied_cap_rate",
        "wault_years": "wault_anos",
    }
    for _, item in base.iterrows():
        ticker = str(item["Ticker"])
        liquidity_source = item.get("Liquidity_Source")
        if pd.isna(liquidity_source):
            liquidity_source = None
        liquidity_available = item.get("Liquidity_AvailableAt")
        if pd.isna(liquidity_available):
            liquidity_available = None
        # A-133: `Liquidity_Source` diz que EXISTE fita, nao que a fita venceu.
        # Quem decide a procedencia e a arbitragem.
        liquidity_origin = item.get("Liquidez_Origem")
        if pd.isna(liquidity_origin):
            liquidity_origin = "declarada"
        liquidity_reason = item.get("Liquidez_Motivo")
        if pd.isna(liquidity_reason):
            liquidity_reason = None
        liquidity_12m = item.get("Liquidity_12m")
        liquidity_12m = (None if liquidity_12m is None or pd.isna(liquidity_12m)
                         else float(liquidity_12m))
        liquidity_12m_at = item.get("Liquidity_12m_AvailableAt")
        if liquidity_12m_at is None or pd.isna(liquidity_12m_at):
            liquidity_12m_at = None
        elif hasattr(liquidity_12m_at, "isoformat"):
            liquidity_12m_at = liquidity_12m_at.isoformat()[:10]
        else:
            liquidity_12m_at = str(liquidity_12m_at)[:10]
        liquidity_provenance = procedencia_liquidez(
            origem=str(liquidity_origin), fonte_fita=liquidity_source,
            fita_available_at=liquidity_available,
            cadastro_available_at=item.get("updated_at"))
        row = {
            "ticker": ticker, "name": item.get("Nome"), "tipo": item.get("Tipo"),
            "sector": item.get("Segmento"), "dy_12m": item.get("DY_12m"),
            "pvp": item.get("P/VP"), "liquidez_diaria": item.get("Liquidez_Diaria"),
            "liquidez_origem": str(liquidity_origin),
            "liquidez_motivo": liquidity_reason,
            # Só a fita oficial da B3, sem arbitragem com o cadastro: a
            # carteira por liquidez ordena por esta medida e, onde ela falta,
            # diz que falta em vez de trocar de medida (core.fii_metodo_liquidez).
            "liquidez_media_12m": liquidity_12m,
            "liquidez_media_12m_ate": liquidity_12m_at,
            "price": item.get("Preço"), "vpa": item.get("VPA"),
            "patrimonio_liquido": item.get("Patrimonio"),
            "num_cotistas": item.get("Cotistas"), "tipo_gestao": item.get("Gestao"),
            "pct_imoveis": item.get("Pct_Imoveis"), "pct_papel": item.get("Pct_Papel"),
            "pct_caixa": item.get("Pct_Caixa"), "pct_fundos": item.get("Pct_Fundos"),
            "history_months": item.get("Hist_Meses"), "updated_at": item.get("updated_at"),
            "cvm_ref_date": item.get("cvm_ref_date"),
            "vacancia_ref_date": item.get("vacancia_ref_date"),
            "total_return_trend": item.get("CAGR"),
            "max_drawdown": item.get("Max_Drawdown"),
            "multi_category": item.get("Multi_Setorial"),
            "vacancia_fisica": item.get("Vacancia"),
            "property_count": item.get("Num_Imoveis"),
            "property_diversification": item.get("Property_Diversification"),
            "region_count": item.get("N_Regioes"),
            # Data PROPRIA da cotacao-base: so `price_at` (migration 088, quando
            # aplicada e gravada). `updated_at` e renovado por qualquer UPDATE da
            # linha e a serie historica tem outra data: nenhum dos dois data o
            # preco, entao sem `price_at` a data e DESCONHECIDA e `updated_at`
            # so serve de limite superior.
            "price_at": item.get("price_at"),
            "metric_metadata": {
                "dy_12m": {"available_at": str(item.get("updated_at")), "source": "brapi",
                           "reference_date": str(item.get("updated_at"))[:10]},
                "liquidez_diaria": liquidity_provenance,
                "pvp": {"available_at": str(item.get("updated_at")), "source": "cvm_vpa+brapi_quote"},
                "total_return_trend": {
                    "available_at": str(item.get("Series_AvailableAt") or item.get("updated_at")),
                    "source": str(item.get("Series_Source") or "brapi_adjusted_close"),
                },
                "max_drawdown": {
                    "available_at": str(item.get("Series_AvailableAt") or item.get("updated_at")),
                    "source": str(item.get("Series_Source") or "brapi_adjusted_close"),
                },
            },
        }
        if not observations.empty:
            _aplicar_observacoes_fii(
                row, observations[observations["ticker"] == ticker].to_dict("records"),
                metric_aliases)
        if not exposures.empty:
            # Mesmo mapeamento do PIT; `segment` (cadastro do mensal) so
            # preenche `sector` quando nem inquilino nem brapi o deram.
            apply_exposures(row, exposures[exposures["ticker"] == ticker].to_dict("records"))
        observed_calibrations = [calibration_map[key] for key in row
                                 if key in calibration_map]
        row["parser_calibration"] = (sum(observed_calibrations) / len(observed_calibrations)
                                     if observed_calibrations else 1.0)
        rows.append(row)
    return pd.DataFrame(rows)


def load_fii_methodology_inputs(prefer_snapshot: bool = True) -> pd.DataFrame:
    """Wrapper que não perpetua uma indisponibilidade no cache do Streamlit."""
    frame = _load_fii_methodology_inputs_cached(prefer_snapshot=prefer_snapshot)
    if frame.attrs.get("load_error"):
        _load_fii_methodology_inputs_cached.clear()
    return frame


def _clear_fii_methodology_inputs_cache() -> None:
    _load_fii_methodology_inputs_cached.clear()
    _reset_fii_snapshot_memory_cache()


load_fii_methodology_inputs.clear = _clear_fii_methodology_inputs_cache


def load_fii_validation_status(methodology_version: str | None = None,
                               engine=None) -> dict:
    """Última validação PIT registrada para a metodologia.

    O default acompanha ``METHODOLOGY_VERSION``: fixá-lo como literal fazia
    o bump da metodologia deixar esta consulta apontando para uma versão
    antiga, devolvendo um certificado que não é o da fórmula em uso.

    ``engine`` serve a quem precisa MEDIR uma base específica. Ele NÃO passa
    pelo cache: `st.cache_data` chaveia pelos argumentos, e um engine é
    inhashável -- ou o Streamlit recusa a chamada, ou (com `_engine`) ignora o
    argumento e devolve a resposta da OUTRA base sob a mesma chave. Medir a
    fonte errada em silêncio é pior do que não cachear.
    """
    if engine is not None:
        return _fii_validation_status(methodology_version, engine)
    return _load_fii_validation_status_cached(methodology_version)


@st.cache_data(ttl=900, show_spinner=False)
def _load_fii_validation_status_cached(methodology_version: str | None) -> dict:
    return _fii_validation_status(methodology_version, None)


def _fii_validation_status(methodology_version: str | None, engine) -> dict:
    from core.fii_methodology import METHODOLOGY_VERSION
    from core.fii_validation import FILTRO_RUN_VALIDACAO_PIT
    if methodology_version is None:
        methodology_version = METHODOLOGY_VERSION
    df = _q(f"""
        SELECT status, metrics_json, blockers_json, as_of_date, finished_at
        FROM market.fii_validation_runs
        WHERE methodology_version = :version AND {FILTRO_RUN_VALIDACAO_PIT}
        ORDER BY COALESCE(finished_at, started_at) DESC LIMIT 1
    """, {"version": methodology_version}, engine=engine)
    if df.empty:
        return {"status": "unvalidated", "blockers": ["nenhuma validação PIT persistida"]}
    row = df.iloc[0].to_dict()
    return {"status": row.get("status"), "metrics": row.get("metrics_json") or {},
            "blockers": row.get("blockers_json") or [], "as_of_date": row.get("as_of_date")}


@st.cache_data(ttl=3600, show_spinner=False)
def load_fii_series(tickers: tuple[str, ...]) -> dict:
    """Séries históricas dos FIIs p/ backtest: {'precos': {tk:[(date,close)]},
    'dividendos': {tk:[(date,amount)]}}."""
    if not tickers:
        return {"precos": {}, "dividendos": {}}
    tks = [t.strip().upper().replace(".SA", "") for t in tickers]
    px = _q("SELECT ticker, date, COALESCE(adjusted_close, close) AS c "
            "FROM market.historical_prices WHERE ticker = ANY(:t) "
            "AND COALESCE(adjusted_close, close) IS NOT NULL ORDER BY ticker, date",
            {"t": tks})
    # A-131: sem este filtro o backtest recebe cada mensal duas vezes (safra de
    # calendario real + copia colapsada no dia 1). Ver core.dividend_types.
    dv = _q("SELECT ticker, event_date, amount FROM market.dividends d "
            "WHERE ticker = ANY(:t) AND event_date IS NOT NULL "
            f"AND {_sql_safra_canonica('d')} ORDER BY ticker, event_date",
            {"t": tks})
    ph = {tk: list(zip(g["date"], g["c"])) for tk, g in px.groupby("ticker")} if not px.empty else {}
    dh = {tk: list(zip(g["event_date"], g["amount"])) for tk, g in dv.groupby("ticker")} if not dv.empty else {}
    return {"precos": ph, "dividendos": dh}


@st.cache_data(ttl=3600, show_spinner=False)
def load_fii_one(ticker: str) -> pd.Series:
    """Linha única de market.fiis (detalhe do FII), incluindo vacância e nº de imóveis."""
    tk = ticker.strip().upper().replace(".SA", "")
    df = _q("""
        SELECT ticker AS "Ticker", name AS "Nome",
               COALESCE(segmento_cvm, segmento) AS "Segmento", tipo AS "Tipo",
               price AS "Preço", pvp AS "P/VP", dy_12m AS "DY_12m",
               liquidez_diaria AS "Liquidez_Diaria",
               patrimonio_liquido AS "Patrimonio", vpa AS "VPA",
               num_cotistas AS "Cotistas", tipo_gestao AS "Gestao",
               pct_imoveis AS "Pct_Imoveis", pct_papel AS "Pct_Papel",
               pct_caixa AS "Pct_Caixa", pct_fundos AS "Pct_Fundos",
               vacancia AS "Vacancia", vacancia_ref_date AS "Vacancia_Ref",
               num_imoveis AS "Num_Imoveis", score AS "Score", updated_at
        FROM market.fiis WHERE ticker = :tk
    """, {"tk": tk})
    if df.empty:
        # A marca de falha do `_q` vai junto: sem ela, banco fora vira
        # "fundo sem dados" e a tela afirma ausência onde houve falha.
        vazio = pd.Series(dtype=object)
        vazio.attrs.update(df.attrs)
        return vazio
    df["Ticker"] = _norm_ticker(df["Ticker"])
    for c in ("Preço", "P/VP", "DY_12m", "Liquidez_Diaria", "Patrimonio", "VPA",
              "Cotistas", "Pct_Imoveis", "Pct_Papel", "Pct_Caixa", "Pct_Fundos",
              "Vacancia", "Num_Imoveis", "Score"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.iloc[0]


ARQUIVO_FII_METRICS_MENSAL = (Path(__file__).resolve().parents[1] / "data" / "public"
                              / "fii_metrics_monthly.json.gz")


def _fii_metrics_do_artefato(tk: str) -> pd.DataFrame | None:
    """Série mensal do FII lida do artefato publicado; ``None`` se o arquivo
    não existe ou não traz o fundo (o chamador cai no Supabase).

    Mesmas colunas e a mesma conta de P/VP do caminho SQL -- fechamento do
    último pregão do mês na fita da B3 ÷ VPA --, só que o fechamento já vem
    dentro do arquivo (lido do armazém). Mês sem fechamento fica com P/VP
    nulo, como no caminho SQL.
    """
    from core.inteligencia_ativos import arquivo_publicado
    art = arquivo_publicado.ler(str(ARQUIVO_FII_METRICS_MENSAL), "fii_metrics_monthly")
    linhas = ((art or {}).get("por_ticker") or {}).get(tk)
    colunas = (art or {}).get("colunas")
    if not linhas or not colunas:
        return None
    df = pd.DataFrame(linhas, columns=colunas).rename(columns={
        "ref_month": "Data", "vpa": "VPA", "patrimonio_liquido": "Patrimonio",
        "num_cotistas": "Cotistas", "dy_patrimonial_mes": "DY_Patrimonial",
        "pct_imoveis": "Pct_Imoveis", "pct_papel": "Pct_Papel",
        "pct_caixa": "Pct_Caixa", "pct_fundos": "Pct_Fundos"})
    df["Data"] = pd.to_datetime(df["Data"], errors="coerce")
    for c in ("VPA", "Patrimonio", "Cotistas", "DY_Patrimonial", "Pct_Imoveis",
              "Pct_Papel", "Pct_Caixa", "Pct_Fundos", "fechamento"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["P/VP"] = (df["fechamento"] / df["VPA"]).where(df["VPA"] > 0)
    df = df.drop(columns=["fechamento"])
    return df.dropna(subset=["Data"]).sort_values("Data").reset_index(drop=True)


@st.cache_data(ttl=3600, show_spinner=False)
def load_fii_metrics_mensal(ticker: str) -> pd.DataFrame:
    """
    Série MENSAL de fundamentos do FII (market.fii_metrics_monthly) + P/VP histórico
    = fechamento do último pregão do mês na fita oficial da B3
    (market.fii_b3_security_history.close) ÷ VPA.
    Colunas: Data, VPA, P/VP, Patrimonio, Cotistas, DY_Patrimonial, Pct_*.

    A-134: até 02/09/2026 o preço vinha de ``market.historical_prices.close``,
    e tanto esta docstring quanto o comentário abaixo o chamavam de "bruto".
    Não é: aquela coluna é retroajustada por split. Onde o fundo grupou ou
    desdobrou cotas, o P/VP histórico saía com a escala do ajuste -- FLRP11
    exibia 0,0090 no mesmo mês em que o preço da B3 dava 0,9038, e SJAU11
    chegava a 206 no lugar de 20,6. Medido em 02/09/2026: 351 pares
    (fundo, mês) em 47 dos 284 fundos. Não era só o gráfico de views/fiis.py:
    core/portfolio/adapters/fii.py entrega esta série a
    core/global_portfolio/signals.py, que compara o P/VP de hoje contra o
    próprio histórico -- histórico cem vezes menor crava percentil 1,0 e vira
    o sinal máximo de "reduzir".

    A fita da B3 cobre 7.446 dos 8.483 meses com VPA (87,8%). Os 1.037
    restantes ficam com P/VP nulo em vez de herdar ``historical_prices``:
    são exatamente os meses em que não há como saber de que lado de um
    grupamento o preço ajustado está.
    """
    tk = ticker.strip().upper().replace(".SA", "")
    # Local-first: o artefato do armazém (scripts/publish_fii_metrics_monthly.py)
    # está em dia; a tabela do Supabase parou em 05/2026 (sem espaço e sem
    # egress). Só o fundo que o arquivo não traz, ou sem arquivo, vai ao banco.
    do_arquivo = _fii_metrics_do_artefato(tk)
    if do_arquivo is not None:
        return do_arquivo
    met = _q("""
        SELECT ref_month AS "Data", vpa AS "VPA",
               patrimonio_liquido AS "Patrimonio", num_cotistas AS "Cotistas",
               dy_patrimonial_mes AS "DY_Patrimonial",
               pct_imoveis AS "Pct_Imoveis", pct_papel AS "Pct_Papel",
               pct_caixa AS "Pct_Caixa", pct_fundos AS "Pct_Fundos"
        FROM market.fii_metrics_monthly WHERE ticker = :tk ORDER BY ref_month
    """, {"tk": tk})
    if met.empty:
        return pd.DataFrame()
    met["Data"] = pd.to_datetime(met["Data"], errors="coerce")
    for c in ("VPA", "Patrimonio", "Cotistas", "DY_Patrimonial",
              "Pct_Imoveis", "Pct_Papel", "Pct_Caixa", "Pct_Fundos"):
        met[c] = pd.to_numeric(met[c], errors="coerce")
    # Fechamento do último pregão de cada mês na fita oficial da B3 -- preço
    # efetivamente negociado, não retroajustado. DISTINCT ON pega a coleta mais
    # recente do mesmo pregão, como em load_fiis_completo.
    px = _q("""
        SELECT DISTINCT ON (trade_date) trade_date AS date, close
        FROM market.fii_b3_security_history
        WHERE ticker = :tk AND close > 0
        ORDER BY trade_date, collected_at DESC, id DESC
    """, {"tk": tk})
    met["P/VP"] = pd.NA
    if px.attrs.get("load_error"):
        # Leitura falhou: P/VP ausente aqui não é "fundo sem preço". Sem esta
        # marca a tela mostraria série vazia com a mesma cara de dado faltante.
        met.attrs["pvp_load_error"] = px.attrs["load_error"]
    if not px.empty:
        px["date"] = pd.to_datetime(px["date"], errors="coerce")
        px = px.dropna(subset=["date"])
        px_m = (pd.to_numeric(px.set_index("date")["close"], errors="coerce")
                .resample("ME").last())
        # casa cada ref_month (1º dia) ao fechamento do mesmo mês
        close_by_month = {ts.to_period("M"): v for ts, v in px_m.items()}
        met["_close"] = met["Data"].dt.to_period("M").map(close_by_month)
        met["P/VP"] = (met["_close"] / met["VPA"]).where(met["VPA"] > 0)
        met = met.drop(columns=["_close"])
    return met.dropna(subset=["Data"]).reset_index(drop=True)


@st.cache_data(ttl=3600, show_spinner=False)
def load_fii_imoveis(ticker: str) -> pd.DataFrame:
    """Imóveis do FII (market.fii_imoveis): nome, área, cidade/UF, região, vacância."""
    tk = ticker.strip().upper().replace(".SA", "")
    df = _q("""
        SELECT nome_imovel AS "Imóvel", area_m2 AS "Área_m2", vacancia AS "Vacância",
               cidade AS "Cidade", uf AS "UF", regiao AS "Região",
               segmento_imovel AS "Segmento", pct_receita AS "Pct_Receita", fonte AS "Fonte"
        FROM market.fii_imoveis WHERE ticker = :tk
        ORDER BY regiao NULLS LAST, area_m2 DESC NULLS LAST
    """, {"tk": tk})
    if df.empty:
        return df
    for c in ("Área_m2", "Vacância", "Pct_Receita"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


@st.cache_data(ttl=3600, show_spinner=False)
def load_fii_quality() -> pd.DataFrame:
    """
    Sinais de qualidade por FII para a carteira-modelo por critérios:
      DY_12m, P/VP, Liquidez_Diaria, Tipo, Segmento, Num_Imoveis,
      N_Regioes (imóveis em regiões distintas), N_UFs, Multi_Setorial,
      CAGR e Max_Drawdown (da série de retorno total).
    """
    from data_pipeline.market import fii as _fz
    base = _q("""
        SELECT f.ticker AS "Ticker", f.name AS "Nome", f.tipo AS "Tipo",
               COALESCE(f.segmento_cvm, f.segmento) AS "Segmento",
               f.dy_12m AS "DY_12m", f.pvp AS "P/VP",
               f.liquidez_diaria AS "Liquidez_Diaria",
               f.num_imoveis AS "Num_Imoveis", f.vacancia AS "Vacancia",
               f.score AS "Score"
        FROM market.fiis f
        JOIN LATERAL (
            SELECT history.active_status
            FROM market.fii_universe_history history
            WHERE history.ticker=f.ticker AND history.knowledge_at <= now()
            ORDER BY history.knowledge_at DESC,history.reference_date DESC
            LIMIT 1
        ) universe ON TRUE
        WHERE universe.active_status IN ('listed','active')
          AND """ + _sql_ticker_fii("f.ticker") + """ AND f.price > 0
    """)
    if base.empty:
        return pd.DataFrame()
    base["Ticker"] = _norm_ticker(base["Ticker"])
    for c in ("DY_12m", "P/VP", "Liquidez_Diaria", "Num_Imoveis", "Vacancia", "Score"):
        base[c] = pd.to_numeric(base[c], errors="coerce")
    # multi-setorial: fundo diversificado por classificação (Multicategoria/híbrido)
    seg = base["Segmento"].fillna("").str.lower()
    base["Multi_Setorial"] = seg.str.contains("multi") | (base["Tipo"] == "hibrido")

    # Regiões/UFs distintas e diversificação econômica dos imóveis. O índice
    # 1-HHI só é calculado com ao menos 60% da receita identificada.
    active_tickers = base["Ticker"].dropna().astype(str).tolist()
    properties = _q(
        "SELECT ticker,regiao,uf,pct_receita FROM market.fii_imoveis "
        "WHERE ticker=ANY(:tickers)",
        {"tickers": active_tickers},
    )
    if not properties.empty:
        properties["ticker"] = _norm_ticker(properties["ticker"])
        properties["pct_receita"] = pd.to_numeric(properties["pct_receita"], errors="coerce")
        region_map: dict[str, tuple[int, int]] = {}
        property_diversification: dict[str, float] = {}
        for ticker, group in properties.groupby("ticker"):
            region_map[str(ticker)] = (
                int(group["regiao"].dropna().nunique()),
                int(group["uf"].dropna().nunique()),
            )
            weights = group.loc[group["pct_receita"].gt(0), "pct_receita"].astype(float)
            coverage = float(weights.sum())
            if coverage >= .60:
                normalized = weights / coverage
                property_diversification[str(ticker)] = float(1 - (normalized ** 2).sum())
        base["N_Regioes"] = base["Ticker"].map(lambda t: region_map.get(t, (0, 0))[0])
        base["N_UFs"] = base["Ticker"].map(lambda t: region_map.get(t, (0, 0))[1])
        base["Property_Diversification"] = base["Ticker"].map(property_diversification)
    else:
        base["N_Regioes"] = 0
        base["N_UFs"] = 0
        base["Property_Diversification"] = None

    # CAGR + drawdown da série de retorno total (adjusted_close mensal)
    px = _q("SELECT ticker,date,adjusted_close AS c "
            "FROM market.historical_prices "
            "WHERE ticker=ANY(:tickers) AND adjusted_close IS NOT NULL "
            "ORDER BY ticker,date", {"tickers": active_tickers})
    cagr_map, dd_map, mes_map = {}, {}, {}
    series_source: dict[str, str] = {}
    series_available: dict[str, object] = {}
    if not px.empty:
        px["ticker"] = _norm_ticker(px["ticker"])
        for tk, g in px.groupby("ticker"):
            met = _fz.price_metrics(list(zip(g["date"], g["c"])))
            cagr_map[tk] = met["cagr"]
            dd_map[tk] = met["max_drawdown"]
            mes_map[tk] = met.get("meses")
            series_source[tk] = "brapi_adjusted_close"
            series_available[tk] = g["date"].max()

    # O plano Pro nem sempre devolve série ajustada para todo o universo. Para
    # os tickers ausentes, reconstrói retorno total com fechamento oficial B3 +
    # proventos públicos, sem transformar preço bruto em retorno total.
    series_candidates = {
        str(ticker) for ticker in base["Ticker"].dropna().astype(str)
        if cagr_map.get(str(ticker)) is None
        or dd_map.get(str(ticker)) is None
        or int(mes_map.get(str(ticker)) or 0) < 6
    }
    # A-133: ate 26/08/2026 so entravam aqui os tickers SEM liquidez declarada
    # -- a fita da B3 preenchia lacuna e nunca contradizia. SHPP11 declarava
    # 2,79 mi/dia contra 721/dia na fita oficial e passava por qualquer piso.
    # Agora todo ticker e medido; quem decide entre os dois numeros e
    # core.liquidez.liquidez_para_decisao.
    liquidity_candidates = set(base["Ticker"].dropna().astype(str))
    b3_candidates = sorted(series_candidates | liquidity_candidates)
    liquidity_map: dict[str, float] = {}
    liquidity_available: dict[str, object] = {}
    liquidity_months: dict[str, int] = {}
    # Liquidez média de 12 meses encerrados (carteira diversificada por
    # liquidez). Mesma fita, mesma âncora e mesma regra de mês sem negócio da
    # mediana de 6 meses acima; só exige 12 meses de lastro e resume pela média.
    liquidity_12m: dict[str, float] = {}
    liquidity_12m_at: dict[str, object] = {}
    if b3_candidates:
        b3 = _q("""
            SELECT DISTINCT ON (ticker,trade_date)
                   ticker,trade_date AS date,close,financial_volume,collected_at
            FROM market.fii_b3_security_history
            WHERE ticker=ANY(:tickers) AND close>0
            ORDER BY ticker,trade_date,collected_at DESC,id DESC
        """, {"tickers": b3_candidates})
        dividends = _q("""
            SELECT ticker,event_date,amount FROM market.dividends d
            WHERE ticker=ANY(:tickers) AND event_date IS NOT NULL AND amount IS NOT NULL
              AND """ + _sql_safra_canonica('d') + """
            ORDER BY ticker,event_date
        """, {"tickers": sorted(series_candidates)}) if series_candidates else pd.DataFrame()
        if not dividends.empty:
            dividends["ticker"] = _norm_ticker(dividends["ticker"])
        dividend_map = ({str(tk): list(zip(group["event_date"], group["amount"]))
                         for tk, group in dividends.groupby("ticker")}
                        if not dividends.empty else {})
        if not b3.empty:
            b3["ticker"] = _norm_ticker(b3["ticker"])
            # A-135: a janela de liquidez se ancora no ultimo pregao da FITA,
            # nao no do proprio fundo. Sem isso o numero publicado era a
            # liquidez que o fundo teve enquanto negociava, com a janela parada
            # no ano em que ele saiu -- e tres fundos entravam em carteira pelo
            # piso de R$ 1 milhao/dia sem ter negociado ha ate tres anos.
            referencia_fita = b3["date"].max()
            for tk, group in b3.groupby("ticker"):
                ticker = str(tk)
                if ticker in liquidity_candidates:
                    liquidity = _fz.liquidez_diaria_b3(list(zip(
                        group["date"], group["financial_volume"],
                    )), referencia=referencia_fita)
                    if liquidity.get("value") is not None:
                        liquidity_map[ticker] = float(liquidity["value"])
                        liquidity_available[ticker] = liquidity.get("available_at")
                        # Lastro, nao meses com negocio: zero medido tem lastro
                        # de sobra e seria descartado pela contagem de negocios.
                        liquidity_months[ticker] = int(
                            liquidity.get("lastro_months")
                            or liquidity.get("observed_months") or 0)
                    media_12m = _fz.liquidez_diaria_b3(list(zip(
                        group["date"], group["financial_volume"],
                    )), n_months=12, min_observed_months=12,
                        referencia=referencia_fita, estatistica="media")
                    if media_12m.get("value") is not None:
                        liquidity_12m[ticker] = float(media_12m["value"])
                        liquidity_12m_at[ticker] = media_12m.get("available_at")
                if ticker not in series_candidates:
                    continue
                price_history = _fz.latest_contiguous_history(
                    list(zip(group["date"], group["close"])),
                )
                if not price_history:
                    continue
                first_date = pd.to_datetime(price_history[0][0], errors="coerce")
                ticker_dividends = dividend_map.get(ticker, [])
                if pd.notna(first_date):
                    ticker_dividends = [
                        item for item in ticker_dividends
                        if pd.to_datetime(item[0], errors="coerce") >= first_date
                    ]
                series, _ = _fz.backtest(
                    {ticker: 1.0}, {ticker: price_history},
                    {ticker: ticker_dividends},
                )
                if series.empty or "Carteira" not in series:
                    continue
                met = _fz.price_metrics(list(zip(series["Data"], series["Carteira"])))
                if met.get("cagr") is None or met.get("max_drawdown") is None:
                    continue
                cagr_map[ticker] = met["cagr"]
                dd_map[ticker] = met["max_drawdown"]
                mes_map[ticker] = met.get("meses")
                series_source[ticker] = "b3_close+cvm_brapi_dividends_total_return_v2"
                series_available[ticker] = price_history[-1][0]
    base["CAGR"] = base["Ticker"].map(cagr_map)
    base["Max_Drawdown"] = base["Ticker"].map(dd_map)
    base["Hist_Meses"] = base["Ticker"].map(mes_map)
    base["Series_Source"] = base["Ticker"].map(series_source)
    base["Series_AvailableAt"] = base["Ticker"].map(series_available)
    base["Liquidity_Fallback"] = base["Ticker"].map(liquidity_map)
    base["Liquidity_Source"] = base["Ticker"].map(
        lambda ticker: "b3_cotahist_monthly_median_div_21_v1"
        if ticker in liquidity_map else None
    )
    base["Liquidity_AvailableAt"] = base["Ticker"].map(liquidity_available)
    base["Liquidity_Months"] = base["Ticker"].map(liquidity_months)
    base["Liquidity_12m"] = base["Ticker"].map(liquidity_12m)
    base["Liquidity_12m_AvailableAt"] = base["Ticker"].map(liquidity_12m_at)
    return base


# INF-A2: lê o histórico INTEIRO de preços dos FIIs + XFIX11 (42.628 linhas,
# 1,24 MB em texto no armazém em 04/10/2026) para devolver duas séries
# mensais. A fonte muda uma vez por noite e a saída é mensal: com TTL de 1 h
# eram até 24 leituras/dia (~30 MB/dia de egress por processo) sem dado novo.
@st.cache_data(ttl=43200, show_spinner=False)
def load_mercado_retorno_mensal() -> pd.DataFrame:
    """
    Retornos MENSAIS (retorno total, adjusted_close) de referência de mercado:
      IFIX     — proxy pelo ETF XFIX11;
      Universo — mediana mensal dos retornos de TODOS os FIIs (mercado equal-weight).
    DataFrame indexado por data (fim de mês) com colunas 'IFIX' e 'Universo'.
    """
    px = _q("SELECT ticker, date, COALESCE(adjusted_close, close) AS c "
            "FROM market.historical_prices "
            "WHERE (ticker IN (SELECT ticker FROM market.fiis) OR ticker = 'XFIX11') "
            "AND COALESCE(adjusted_close, close) IS NOT NULL ORDER BY ticker, date")
    if px.empty:
        return pd.DataFrame()
    px["date"] = pd.to_datetime(px["date"], errors="coerce")
    px = px.dropna(subset=["date"])
    wide = px.pivot_table(index="date", columns="ticker", values="c",
                          aggfunc="last").resample("ME").last()
    rets = wide.pct_change(fill_method=None)
    ifix = rets["XFIX11"] if "XFIX11" in rets.columns else pd.Series(index=rets.index, dtype=float)
    uni = rets.drop(columns=["XFIX11"], errors="ignore").median(axis=1)
    return pd.DataFrame({"IFIX": ifix, "Universo": uni}).dropna(how="all")


@st.cache_data(ttl=3600, show_spinner=False)
def load_precos_mensais(tickers: tuple[str, ...],
                        trocas: tuple[tuple[str, str], ...] = ()) -> pd.DataFrame:
    """
    Preços MENSAIS (último pregão do mês) AJUSTADOS por proventos+splits
    (adjusted_close = retorno total), a partir de market.historical_prices.

    Espelha a saída de core.b3_precos_mensais._batch_yf_precos_mensais: DataFrame com
    DatetimeIndex mensal × colunas = tickers (sem .SA). Substitui o download
    do yfinance no backtest do portfólio B3.

    ``trocas`` ((antigo, atual), ...) une as duas fitas no DIÁRIO, sob o
    código atual, com o critério da migração
    (``data_pipeline.market.troca_codigo``): o adjusted_close do antigo vai
    multiplicado pela mediana da razão atual/antigo nos pregões comuns (sem
    pregão comum, nada se reescala) e, na mesma data, fica a linha do atual.
    A série sai igual antes e depois do ``--apply``. Unir só com o mês já
    fechado mediria a base em dias diferentes (o último pregão de cada código
    no mês da troca) e tomaria movimento de preço por diferença de base.
    """
    if not tickers:
        return pd.DataFrame()
    tks = [t.strip().upper().replace(".SA", "") for t in tickers]
    # A-122: preço <= 0 não é preço. O ajuste por proventos leva o
    # adjusted_close a zero e a negativo em 5 tickers (463 observações no
    # painel de 24/08/2026: NEMO3, PPAR3, RSUL3, FIGE4, MMAQ4), e daí saíam
    # números impossíveis exibidos como medição -- queda máxima de -2.638%
    # em MMAQ4, -104% em RSUL3, volatilidade de 361% em NEMO3. Descartar a
    # observação devolve o mês como ausente, que todo consumidor já trata.
    if trocas:
        # Pedir um dos dois códigos traz a fita dos dois. O filtro de preço
        # vem depois da escolha da linha, como no banco já migrado: a linha
        # do atual descarta a do antigo na mesma data mesmo sem preço.
        pedidos = set(tks)
        tks += sorted({c for par in trocas for c in par if pedidos & set(par)} - pedidos)
        df = _q_b3(f"""
            WITH fita AS (
                SELECT {sql_dono('p.ticker')} AS dono, {sql_ticker('p.ticker')} AS tk,
                       p.date, p.adjusted_close, p.close
                FROM market.historical_prices p
                WHERE p.ticker = ANY(:t)
            ),
            base AS (
                SELECT o.tk, percentile_cont(0.5) WITHIN GROUP (
                           ORDER BY (n.adjusted_close / o.adjusted_close)::float8) AS fator
                FROM fita o
                JOIN fita n ON n.tk = o.dono AND n.date = o.date
                WHERE o.tk <> o.dono AND o.adjusted_close > 0 AND n.adjusted_close > 0
                GROUP BY o.tk
            ),
            unida AS (
                SELECT DISTINCT ON (f.dono, f.date) f.dono AS ticker, f.date,
                       COALESCE(f.adjusted_close * CASE WHEN ABS(b.fator - 1) > :tol
                                                        THEN b.fator ELSE 1 END,
                                f.close) AS c,
                       f.close AS b
                FROM fita f
                LEFT JOIN base b ON b.tk = f.tk
                ORDER BY f.dono, f.date, (f.tk = f.dono) DESC
            )
            SELECT ticker, date, c, b FROM unida WHERE c > 0 ORDER BY ticker, date
        """, {"t": tks, "trocas": trocas_json(trocas), "tol": TOLERANCIA_BASE})
    else:
        df = _q_b3("SELECT ticker, date, COALESCE(adjusted_close, close) AS c, "
                "close AS b FROM market.historical_prices WHERE ticker = ANY(:t) "
                "AND COALESCE(adjusted_close, close) > 0 ORDER BY ticker, date",
                {"t": tks})
    if df.empty:
        return pd.DataFrame()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])
    wide = df.pivot_table(index="date", columns="ticker", values="c", aggfunc="last")
    mensal = wide.resample("ME").last()          # último preço válido de cada mês
    mensal.columns = [str(c).strip().upper() for c in mensal.columns]
    brutos = (df.pivot_table(index="date", columns="ticker", values="b",
                             aggfunc="last").resample("ME").last())
    brutos.columns = [str(c).strip().upper() for c in brutos.columns]
    # B3-01: desdobramento/grupamento que o ajuste da fonte nao retroagiu (e
    # ajustado corrompido com close plano, MMAQ4/RSUL3) aparece como retorno
    # mensal acima de +100% ou abaixo de -60%: a safra 2024 do EW saia
    # +135,6% contra -8,1% saneada. So se neutraliza COM evidencia (fator
    # redondo, close estavel ou alta > +300%): queda sem evidencia e perda
    # real (AMER3 -82% em 01/2023). A regra e o porque moram em
    # core.b3_precos_saneamento.
    mensal, _ = neutralizar_saltos_mensais(mensal.dropna(how="all"), brutos)
    return mensal


@st.cache_data(ttl=3600, show_spinner=False)
def _load_fii_rendimentos_cached(tickers: tuple[str, ...], inicio: _dt.date,
                                 fim: _dt.date) -> pd.DataFrame:
    from core.dividend_types import renda_por_evento, sql_proventos_de_renda

    bruto = _q(sql_proventos_de_renda(
        "d.ticker = ANY(:tickers) AND d.event_date BETWEEN :inicio AND :fim"),
        {"tickers": list(tickers), "inicio": inicio, "fim": fim})
    if bruto.attrs.get("load_error") or bruto.empty:
        return bruto
    return renda_por_evento(bruto)


def load_fii_rendimentos(tickers: tuple[str, ...], inicio: _dt.date,
                         fim: _dt.date) -> pd.DataFrame:
    """Rendimentos pagos pelos FIIs na janela, um por linha, sem amortização.

    Uma falha de leitura volta em ``attrs["load_error"]`` e não fica no cache.
    """
    frame = _load_fii_rendimentos_cached(tuple(tickers), inicio, fim)
    if frame.attrs.get("load_error"):
        _load_fii_rendimentos_cached.clear()
    return frame


@st.cache_data(ttl=3600, show_spinner=False)
def load_dividendos_anuais(ticker: str) -> pd.DataFrame:
    """Dividendos anuais totais (R$/ação) por ano de pagamento — colunas
    [Data, Dividendos], Data = 31/12 do ano de referência. Fonte:
    ``core.proventos_b3.renda_anual`` (a resposta mais nova da brapi,
    publicada; ``market.dividends`` só para o ticker que ela não cobre).

    Fonte governada usada como PRIMÁRIA pela aba "Análise de Empresa" (Empresas
    B3) quando ``market.*`` está ativo — yfinance ao vivo só entra como
    fallback quando o warehouse está indisponível ou não cobre o ticker
    (achado A-011, 2026-08-19: antes a tela chamava yfinance incondicionalmente,
    mesmo com o dado governado disponível).
    """
    tk = ticker.strip().upper().replace(".SA", "")
    # A mesma fonte de load_demonstracoes: só renda, sem eco de classe, sem a
    # safra colapsada e sem as revisões que o upsert não apaga.
    df = _renda_anual([tk])
    if df.empty:
        return pd.DataFrame()
    df = df.dropna(subset=["ano", "total"])
    total = pd.to_numeric(df["total"], errors="coerce")
    df = df[total > 0]
    if df.empty:
        return pd.DataFrame()
    out = pd.DataFrame({
        "Data": df["ano"].map(lambda y: pd.Timestamp(_dt.date(int(y), 12, 31))),
        "Dividendos": pd.to_numeric(df["total"], errors="coerce"),
    })
    out = out.dropna().reset_index(drop=True)
    out.attrs["fonte"] = df.attrs.get("fonte", "")
    out.attrs["foto_em"] = df.attrs.get("foto_em", {})
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def load_fii_segmentos() -> list[str]:
    """Segmentos distintos disponíveis em market.fiis (para filtros na tela)."""
    df = _q("SELECT DISTINCT COALESCE(segmento_cvm, segmento) AS seg FROM market.fiis "
            "WHERE COALESCE(segmento_cvm, segmento) IS NOT NULL ORDER BY 1")
    return [str(s) for s in df["seg"].tolist()] if not df.empty else []


@st.cache_data(ttl=3600, show_spinner=False)
def load_historico_anos(trocas: tuple[tuple[str, str], ...] = ()) -> dict[str, int]:
    """{ticker: nº de anos de demonstração anual} a partir de market.income_statements.

    ``trocas`` ((antigo, atual), ...) conta sob o código atual os exercícios
    das duas fitas: 8 anos do antigo e 3 do atual são 11 (core.b3_troca_codigo).
    """
    df = _q_b3(f"""
        SELECT {sql_dono()} AS ticker, COUNT(DISTINCT year)::int AS anos
        FROM market.income_statements
        WHERE period = 'annual' AND ticker IS NOT NULL AND year IS NOT NULL
        GROUP BY 1
    """, {"trocas": trocas_json(trocas)})
    if df.empty:
        return {}
    out: dict[str, int] = {}
    for _, row in df.iterrows():
        tk = str(row["ticker"]).replace(".SA", "").strip().upper()
        try:
            out[tk] = int(row["anos"])
        except Exception:
            pass
    return out


# Pregões por mês, para converter o giro MENSAL da série em estimativa diária.
# market.historical_prices guarda um candle por mês (a brapi devolve mensal no
# range longo), então close*volume de uma linha é o giro do MÊS inteiro.
_PREGOES_POR_MES = 21


@st.cache_data(ttl=3600, show_spinner=False)
def load_giro_diario(dias: int = 400,
                     trocas: tuple[tuple[str, str], ...] = ()) -> dict[str, float]:
    """{ticker: giro financeiro diário estimado em R$}.

    Usa a MEDIANA das barras mensais, não a média: um único mês de leilão ou de
    entrada em índice multiplica o volume e faria um papel ilíquido parecer
    negociável. Validação cruzada em 30/07/2026 — EUCA4 deu ~R$ 570 mil/dia
    aqui contra R$ 766 mil de ADTV publicado, mesma ordem de grandeza.

    ``trocas`` ((antigo, atual), ...) tira a mediana da fita unida sob o código
    atual; na mesma data fica a barra do atual (core.b3_troca_codigo).
    """
    df = _q_b3(f"""
        WITH barras AS (
            SELECT DISTINCT ON (dono, date) dono, giro
            FROM (SELECT {sql_dono('p.ticker')} AS dono,
                         {sql_ticker('p.ticker')} AS tk,
                         p.date, p.close * p.volume AS giro
                  FROM market.historical_prices p
                  WHERE p.date >= CURRENT_DATE - make_interval(days => :dias)
                    AND p.volume > 0 AND p.close > 0) b
            ORDER BY dono, date, (tk = dono) DESC
        )
        SELECT dono AS ticker,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY giro) AS giro_mensal
        FROM barras
        GROUP BY dono
    """, {"dias": int(dias), "trocas": trocas_json(trocas)})
    if df.empty:
        return {}
    out: dict[str, float] = {}
    for _, row in df.iterrows():
        tk = str(row["ticker"]).replace(".SA", "").strip().upper()
        try:
            out[tk] = float(row["giro_mensal"]) / _PREGOES_POR_MES
        except (TypeError, ValueError):
            pass
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def load_classes_irmas() -> dict[str, tuple[str, ...]]:
    """{ticker: classes ATIVAS da mesma empresa}, incluindo o próprio.

    Agrupa por ``company_id`` e não pela raiz de 4 letras: a raiz é heurística e
    junta tickers de empresas distintas que começam igual, o que aqui produziria
    troca entre companhias diferentes — exatamente o que este módulo não pode
    fazer.
    """
    df = _q_b3("""
        SELECT a.company_id, a.ticker
        FROM market.assets a
        WHERE a.is_active AND a.company_id IS NOT NULL
          AND a.asset_type IN ('stock', 'unit')
    """)
    if df.empty:
        return {}
    por_empresa: dict[object, list[str]] = {}
    for _, row in df.iterrows():
        tk = str(row["ticker"]).replace(".SA", "").strip().upper()
        por_empresa.setdefault(row["company_id"], []).append(tk)
    out: dict[str, tuple[str, ...]] = {}
    for tickers in por_empresa.values():
        grupo = tuple(sorted(set(tickers)))
        for tk in grupo:
            out[tk] = grupo
    return out


@st.cache_data(ttl=3600, show_spinner=False)
def load_resiliencia_ciclo() -> dict[str, dict]:
    """{ticker: {razao, margem_normal, margem_crise, anos}} nas recessões.

    Compara a margem operacional MEDIANA dos anos de recessão com a dos anos
    normais, no histórico da própria empresa. Mediana e não média: um único ano
    de item extraordinário deslocaria a média e inverteria a leitura.

    Só descreve o passado do próprio ticker — não é inferência cruzada e não
    depende de amplitude de segmento. Ver core.b3_cycle_evidence para por que o
    resultado informa mas não reclassifica.
    """
    from core.b3_cycle_evidence import ANOS_DE_CRISE

    df = _q_b3("""
        WITH m AS (
            SELECT ticker, year, ebit::numeric / NULLIF(revenue, 0) AS margem
            FROM market.income_statements
            WHERE period = 'annual' AND ebit IS NOT NULL AND revenue > 0
        )
        SELECT ticker,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY margem)
                 FILTER (WHERE year = ANY(:crise))        AS margem_crise,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY margem)
                 FILTER (WHERE NOT (year = ANY(:crise)))  AS margem_normal,
               count(*) FILTER (WHERE year = ANY(:crise)) AS anos_crise
        FROM m
        GROUP BY ticker
    """, {"crise": list(ANOS_DE_CRISE)})
    if df.empty:
        return {}

    out: dict[str, dict] = {}
    for _, row in df.iterrows():
        tk = str(row["ticker"]).replace(".SA", "").strip().upper()
        try:
            normal = float(row["margem_normal"])
            crise = float(row["margem_crise"])
            anos = int(row["anos_crise"])
        except (TypeError, ValueError):
            continue
        # Margem normal <= 0 torna a razão sem sentido (dois negativos dão
        # positivo — o mesmo defeito do ROE sobre patrimônio negativo).
        if normal != normal or crise != crise or normal <= 0:
            continue
        out[tk] = {"razao": crise / normal, "margem_normal": normal,
                   "margem_crise": crise, "anos": anos}
    return out
