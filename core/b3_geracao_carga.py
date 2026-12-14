"""Cargas e guarda de entrada da geração de carteira B3.

Saíram de ``views/portfolio_b3.py`` para o núcleo, sem mudar a conta: a
Criação de Portfólio B3 da web roda a mesma geração da tela antiga e não pode
importar a camada de tela. A tela reexporta os nomes e põe um
cache de 1 h por cima das três cargas do banco.

- ``_load_market_caps``, ``_load_adtv`` e ``_load_volume_mensal_historico``:
  valor de mercado, liquidez diária típica e volume mensal por época. Falha de
  consulta levanta ``MarketCapDataError`` ou ``LiquidezDataError``; nunca vira
  mapa vazio.
- ``_market_cap_coverage``: quanto do universo tem valor de mercado.
- ``_overlay_current_reconciled_row``, ``_build_entry_guard`` e
  ``_prepare_entry_guard``: o Score de Entrada de hoje, por segmento, que
  barra recomendação fraca.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import core.b3_troca_codigo as _troca
import core.data_reconciliacao as _recon
import core.market_read as _mr
from core.b3_geracao_segmento import _ticker_key
from core.b3_renda_sustentavel import (
    enrich_decision_universe as _enrich_decision_universe,
)
from core.b3_score_entrada import _compute_score_entrada
from core.b3_score_universo import _degradacoes, _get_pesos_setor, _score_universo

_MIN_MARKET_CAP_COVERAGE = 0.80
_MIN_ADTV_COVERAGE = 0.70
_PREGOES_MES = 21.0


class MarketCapDataError(RuntimeError):
    """A fonte de valor de mercado não pôde ser consultada com segurança."""


class LiquidezDataError(RuntimeError):
    """A série de volume negociado não pôde ser consultada com segurança."""


def _load_market_caps() -> dict[str, float]:
    """Carrega marketCap PIT e complementa lacunas com o snapshot corrente.

    Falhas são levantadas ao chamador para nunca serem confundidas com
    capitalização zero nem ficarem cacheadas como um mapa vazio.
    """
    # Armazém local, com a cópia congelada do Supabase como reserva nomeada
    # (core.fonte_b3). Cada fonte numa consulta própria mantém o fallback
    # utilizável se a tabela PIT estiver ausente ou com schema incompatível.
    queries = (
        """
            SELECT DISTINCT ON (ticker) ticker, (metric_value)::numeric AS v
            FROM market.calculated_metric_vintages
            WHERE metric_name = 'marketCap' AND metric_value IS NOT NULL
            ORDER BY ticker, year DESC, available_at DESC, recorded_at DESC
        """,
        """
            SELECT DISTINCT ON (ticker) ticker, (metric_value)::numeric AS v
            FROM market.calculated_metrics
            WHERE metric_name = 'marketCap' AND metric_value IS NOT NULL
            ORDER BY ticker, year DESC, updated_at DESC
        """,
    )
    values: dict[str, float] = {}
    errors: list[str] = []
    successful_queries = 0
    for query in queries:
        df = _mr._q_b3(query)
        if df.attrs.get("load_error"):
            errors.append(df.attrs.get("error_type") or df.attrs["load_error"])
            continue
        successful_queries += 1
        for row in df.itertuples(index=False):
            if row.v is None or pd.isna(row.v):
                continue
            value = float(row.v)
            if np.isfinite(value) and value > 0:
                # PIT tem precedência; o snapshot só completa ausências.
                values.setdefault(_ticker_key(row.ticker), value)

    if successful_queries == 0:
        detail = ", ".join(errors) if errors else "fonte indisponível"
        raise MarketCapDataError(f"consultas de marketCap falharam ({detail})")
    return values


def _market_cap_coverage(
    tickers: pd.Series | list[str] | tuple[str, ...],
    market_caps: dict[str, float],
) -> tuple[int, int, float]:
    """Retorna (cobertos, total, proporção) para o universo normalizado."""
    universe = {_ticker_key(ticker) for ticker in tickers if _ticker_key(ticker)}
    covered = sum(
        1 for ticker in universe
        if ticker in market_caps
        and np.isfinite(float(market_caps[ticker]))
        and float(market_caps[ticker]) > 0
    )
    total = len(universe)
    return covered, total, (covered / total if total else 0.0)


def _load_adtv(meses: int = 6,
               trocas: tuple[tuple[str, str], ...] = ()) -> dict[str, float]:
    """Volume financeiro DIÁRIO típico (R$/dia) por ticker.

    Mediana do volume financeiro MENSAL dos últimos ``meses`` ÷ 21 pregões.
    **Mediana e não média**: um único pregão atípico (leilão, notícia, negócio
    de bloco) infla a média e faz um papel ilíquido parecer líquido.

    Por que existe: o piso de "liquidez" da tela era o **valor de mercado**, que
    mede TAMANHO e não NEGOCIABILIDADE. São coisas distintas — BRAP3 e CEBR5
    passam folgadamente por um piso de R$ 1 bi de capitalização e mesmo assim
    não têm contraparte no book para uma ordem relevante. Espelha a regra que
    ``data_pipeline.market.fii.liquidez_diaria`` já aplica aos FIIs.

    A agregação por mês é agnóstica à granularidade da série: se as barras de
    ``market.historical_prices`` forem diárias, a soma do mês é o volume
    financeiro mensal; se já forem mensais, a soma é a própria barra.

    ``trocas`` ((antigo, atual), ...) une a fita dos dois códigos ANTES da
    mediana: 5 meses de R$ 210 mi sob o antigo e 1 de R$ 21 mi sob o atual são
    R$ 10 mi/dia, não o R$ 1 mi/dia do mês do atual sozinho. Na mesma data
    fica a barra do atual, como na migração (core.b3_troca_codigo).
    """
    # Armazém local, com a cópia congelada do Supabase como reserva nomeada
    # (core.fonte_b3).
    query = f"""
        WITH barras AS (
            SELECT DISTINCT ON (dono, date) dono, date, financeiro
            FROM (SELECT {_troca.sql_dono()} AS dono,
                         {_troca.sql_ticker()} AS tk, date,
                         COALESCE(close, adjusted_close) * volume AS financeiro
                  FROM market.historical_prices
                  WHERE volume IS NOT NULL AND volume > 0
                    AND COALESCE(close, adjusted_close) IS NOT NULL
                    AND date >= (CURRENT_DATE - make_interval(months => :m))) b
            ORDER BY dono, date, (tk = dono) DESC
        ),
        mensal AS (
            SELECT dono AS ticker,
                   date_trunc('month', date) AS mes,
                   SUM(financeiro) AS financeiro
            FROM barras
            GROUP BY 1, 2
        )
        SELECT ticker,
               PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY financeiro) AS mediana
        FROM mensal
        GROUP BY ticker
    """
    df = _mr._q_b3(query, {"m": int(meses), "trocas": _troca.trocas_json(trocas)})
    if df.attrs.get("load_error"):
        raise LiquidezDataError(
            "consulta de volume negociado falhou "
            f"({df.attrs.get('error_type') or df.attrs['load_error']})")

    values: dict[str, float] = {}
    for row in df.itertuples(index=False):
        if row.mediana is None or pd.isna(row.mediana):
            continue
        diario = float(row.mediana) / _PREGOES_MES
        if np.isfinite(diario) and diario > 0:
            values[_ticker_key(row.ticker)] = diario
    return values


def _load_volume_mensal_historico(desde_ano: int,
                                  trocas: tuple[tuple[str, str], ...] = ()) -> pd.DataFrame:
    """Volume financeiro mensal (R$) e último fechamento do mês por ticker.

    Desde ``desde_ano`` - 1. Alimenta a elegibilidade por ÉPOCA
    (core.b3_universo_pit): o piso de liquidez e o de tamanho de hoje não dizem
    se o papel era negociável, nem se era grande, no ano da decisão.

    ``trocas`` ((antigo, atual), ...) une a fita dos dois códigos ANTES de somar
    o mês, como em ``_load_adtv``: no mês da troca, R$ 42 mi sob o antigo e
    R$ 21 mi sob o atual são R$ 63 mi, não os R$ 21 mi que sobrariam dobrando
    os totais prontos. Na mesma data fica a barra do atual.
    """
    # Armazém local, com a cópia congelada do Supabase como reserva nomeada
    # (core.fonte_b3).
    query = f"""
        WITH barras AS (
            SELECT DISTINCT ON (dono, date) dono, date, preco, volume
            FROM (SELECT {_troca.sql_dono()} AS dono,
                         {_troca.sql_ticker()} AS tk, date,
                         COALESCE(close, adjusted_close) AS preco, volume
                  FROM market.historical_prices
                  WHERE volume IS NOT NULL AND volume > 0
                    AND COALESCE(close, adjusted_close) IS NOT NULL
                    AND date >= make_date(:ano, 1, 1)) b
            ORDER BY dono, date, (tk = dono) DESC
        )
        SELECT dono AS ticker,
               date_trunc('month', date)::date AS mes,
               SUM(preco * volume) AS financeiro,
               (ARRAY_AGG(preco ORDER BY date DESC))[1] AS fechamento
        FROM barras
        GROUP BY 1, 2
    """
    bruto = _mr._q_b3(query, {"ano": int(desde_ano) - 1,
                              "trocas": _troca.trocas_json(trocas)})
    if bruto.attrs.get("load_error"):
        raise LiquidezDataError(
            "consulta do volume histórico falhou "
            f"({bruto.attrs.get('error_type') or bruto.attrs['load_error']})")
    df = pd.DataFrame(
        [(_ticker_key(r.ticker), r.mes, r.financeiro, r.fechamento)
         for r in bruto.itertuples(index=False)],
        columns=["ticker", "mes", "financeiro", "fechamento"],
    )
    # numeric do Postgres chega como Decimal; a estimativa de tamanho multiplica.
    df["fechamento"] = pd.to_numeric(df["fechamento"], errors="coerce")
    return df


def _overlay_current_reconciled_row(
    hist_batch: dict[str, pd.DataFrame],
    df_mult_recon: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Atualiza a ultima linha historica com o snapshot reconciliado atual."""
    if not hist_batch or df_mult_recon.empty or "Ticker" not in df_mult_recon.columns:
        return hist_batch
    fields = [c for c in _recon.CANONICAL_MULTIPLOS_FIELDS if c in df_mult_recon.columns]
    by_ticker = df_mult_recon.drop_duplicates("Ticker").set_index("Ticker")
    out: dict[str, pd.DataFrame] = {}
    for tk, df_h in hist_batch.items():
        tk_clean = str(tk).upper().replace(".SA", "")
        if df_h is None or df_h.empty or tk_clean not in by_ticker.index:
            out[tk_clean] = df_h
            continue
        df = df_h.copy()
        if "Data" not in df.columns:
            out[tk_clean] = df
            continue
        datas = pd.to_datetime(df["Data"], errors="coerce")
        idx = datas.idxmax() if datas.notna().any() else df.index[-1]
        rec = by_ticker.loc[tk_clean]
        for field in fields:
            val = rec.get(field)
            if pd.notna(val):
                df.at[idx, field] = float(val)
        out[tk_clean] = df
    return out


def _build_entry_guard(
    df_mult_recon: pd.DataFrame,
    df_set: pd.DataFrame,
    hist_batch: dict[str, pd.DataFrame],
    anos_hist: dict[str, int] | None,
) -> tuple[dict[str, dict], pd.DataFrame]:
    """Calcula score_entrada atual por segmento para bloquear recomendacoes fracas."""
    if df_mult_recon.empty or df_set.empty or "Ticker" not in df_mult_recon.columns:
        return {}, pd.DataFrame()

    grupos_cols = ["ticker", "SETOR", "SUBSETOR", "SEGMENTO"]
    base = df_mult_recon.merge(
        df_set[grupos_cols].rename(columns={"ticker": "Ticker"}),
        on="Ticker",
        how="left",
    )
    frames: list[pd.DataFrame] = []
    # O pd.concat abaixo descarta ``attrs`` quando os segmentos divergem, e
    # com eles a marca de que o score/risco saiu degradado (INF-M4). Junta
    # aqui, por código, com os segmentos afetados, para a tela nomear.
    degradacoes: dict[str, dict] = {}
    for (setor, _subsetor, _segmento), grupo in base.groupby(["SETOR", "SUBSETOR", "SEGMENTO"], dropna=False):
        tks = [str(t).upper().replace(".SA", "") for t in grupo["Ticker"].dropna().tolist()]
        if not tks:
            continue
        scored = _score_universo(
            grupo.copy(),
            tks,
            _get_pesos_setor(str(setor)),
            df_hist_batch=hist_batch,
            group_col_prefer="SEGMENTO",
        )
        if scored.empty:
            continue
        entrada = _compute_score_entrada(scored, anos_hist)
        rotulo = str(_segmento) if pd.notna(_segmento) else str(setor)
        for d in _degradacoes(scored) + _degradacoes(entrada):
            item = degradacoes.setdefault(
                d["codigo"], {"mensagem": d["mensagem"], "segmentos": []}
            )
            if rotulo not in item["segmentos"]:
                item["segmentos"].append(rotulo)
        if not entrada.empty:
            frames.append(entrada)

    marcas = [
        {"codigo": codigo,
         "mensagem": (f"Guarda de entrada da carteira: {item['mensagem']} "
                      f"Segmento(s) afetado(s): {', '.join(item['segmentos'][:8])}"
                      + (" …" if len(item["segmentos"]) > 8 else "") + ".")}
        for codigo, item in degradacoes.items()
    ]
    if not frames:
        vazio = pd.DataFrame()
        vazio.attrs["degradacoes"] = marcas
        return {}, vazio

    df_entry = pd.concat(frames, ignore_index=True)
    df_entry.attrs["degradacoes"] = marcas
    guard: dict[str, dict] = {}
    for _, row in df_entry.iterrows():
        tk = str(row.get("Ticker", "")).upper().replace(".SA", "")
        if not tk:
            continue
        guard[tk] = {
            "score_entrada": float(row.get("score_entrada", 0.0) or 0.0),
            "status_entrada": str(row.get("status_entrada", "")),
            "risk_penalty": float(row.get("r_penalty", 0.0) or 0.0),
        }
    return guard, df_entry


def _prepare_entry_guard(
    df_mult_recon: pd.DataFrame,
    df_set: pd.DataFrame,
    hist_batch_guard: dict[str, pd.DataFrame],
    anos_hist: dict[str, int] | None,
    all_tickers: tuple[str, ...],
) -> tuple[dict[str, dict], pd.DataFrame]:
    """Enriquece e calcula o guard da decisão corrente.

    ``hist_batch_guard`` pode conter o overlay reconciliado da fotografia
    corrente. Ele é deliberadamente exclusivo deste guard: o backtest continua
    recebendo ``hist_clean`` sem dados posteriores ao seu cutoff.
    """
    df_guard = _enrich_decision_universe(
        df_mult_recon, hist_batch_guard, all_tickers
    )
    return _build_entry_guard(df_guard, df_set, hist_batch_guard, anos_hist)
