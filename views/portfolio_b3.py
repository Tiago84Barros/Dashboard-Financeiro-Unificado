"""
views/portfolio_b3.py — Criação de Portfólio B3
Roda o engine de scoring v2 em todos os segmentos, identifica líderes
históricos por ano (publication lag = 1), reconstrói o desempenho histórico
por segmento e monta uma carteira sugerida com empresas reais da B3.
"""
from __future__ import annotations

import html
import logging
from collections.abc import Callable

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

import core.b3_data as _db  # facade c/ feature flag MARKET_READ_SOURCE (default: legacy)
import core.b3_saidas as _saidas
import core.b3_selecao as _selecao
import core.b3_troca_codigo as _troca
import core.b3_universo_pit as _upit
import core.data_reconciliacao as _recon
import core.market_read as _mr
import core.pesos_por_score as _pps
import views.portfolio_b3_nota_fatores as _nota_fatores
import views.portfolio_b3_rota_valor as _rota_valor
from core.b3_evidence import sinal_significante, teste_t_unilateral
from core.b3_methodology import (
    MODEL_SCHEMA_VERSION,
    SCORE_VERSION,
    media_scores_comparaveis,
)
from core.b3_portfolio_model import (
    list_b3_portfolio_model_versions,
    restore_b3_portfolio_model,
    save_b3_portfolio_model,
)
from core.b3_renda_sustentavel import (
    enrich_decision_universe as _enrich_decision_universe,
)
from core.b3_safras import selic_sem_futuro as _selic_sem_futuro
from core.b3_vigencia import (
    REBAL_MONTH as _REBAL_MONTH,
)
from core.b3_vigencia import (
    ano_base_do_score,
    janela_de_vigencia,
    safra_vigente_em,
)
from core.dossie_b3 import NAO_AVALIADO, avaliar_para_selecao, quali_gate_disponivel
from core.inteligencia_ativos import veredito
from core.macro_data.database import descrever_fonte_macro, get_macro_source
from core.macro_data.portfolio_context import load_portfolio_macro_snapshot
from core.proventos_b3 import fotos_velhas
from data_pipeline.utils.date_utils import fmt_datetime_br
from design import gravacao_carteira as _gravacao
from design.componentes import card_metrica, cor_token, explicar_rank_ic
from design.lacunas import aviso_lacuna, detalhe_tecnico, falha_de_acao
from design.market_companies import company_logo_html

# ── Importa engine compartilhado de empresas_b3 ───────────────────────────────
from views.empresas_b3 import (
    _CAP_DEF,
    _COR_ALT,
    _COR_INF,
    _COR_NEU,
    _COR_POS,
    _DIV_POR_ACAO_MAX,
    _GAMMA_DEF,
    _SOFT_DEF,
    PITCoverage,
    _aplicar_cheapness,
    _apply_cap_soft,
    _apply_decay_penalty,
    _avisar_degradacoes,
    _avisar_fonte_precos,
    _batch_yf_precos_mensais,
    _compute_score_entrada,
    _degradacoes,
    _div_mes_sanitizado,
    _fv,
    _get_pesos_setor,
    _logo_url,
    _mapa_sem_resiliencia,
    _pit_card_html,
    _pit_rotulo_resultado,
    _plot_layout,
    _score_historico_ano_com_cobertura,
    _score_universo,
    _sec_hdr,
    _select_n_heuristica,
    _so_acoes,
    _weights_from_scores,
    _yf_dividendos_anuais,
    _yf_multiplos_dividendos,
    _yf_trailing12m_divs,
)
from views.portfolio_b3_safras import render_safras

logger = logging.getLogger(__name__)

_MIN_MARKET_CAP_COVERAGE = 0.80
_MIN_ADTV_COVERAGE = 0.70
_MIN_CORR_PAIR_COVERAGE = 0.60
_PREGOES_MES = 21.0


class MarketCapDataError(RuntimeError):
    """A fonte de valor de mercado não pôde ser consultada com segurança."""


class LiquidezDataError(RuntimeError):
    """A série de volume negociado não pôde ser consultada com segurança."""


def _ticker_key(value: object) -> str:
    return str(value or "").upper().replace(".SA", "").strip()


@st.cache_data(ttl=3600, show_spinner=False)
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


@st.cache_data(ttl=3600, show_spinner=False)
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


@st.cache_data(ttl=3600, show_spinner=False)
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


# ── CSS incremental ───────────────────────────────────────────────────────────
_CSS = """
<style>
.pb3-seg-hdr {
    font-size:1.05rem;font-weight:800;color:var(--app-text);margin:24px 0 2px;
}
.pb3-seg-sub {
    font-size:0.72rem;color:var(--app-subtle);margin-bottom:10px;
}
.pb3-seg-val {
    font-size:0.80rem;color:var(--app-muted);margin-bottom:12px;
}
.pb3-emp-card {
    background:var(--app-surface);border:1px solid var(--app-border);border-radius:12px;
    padding:16px 16px 12px;text-align:center;
}
.pb3-emp-ticker { font-size:1.0rem;font-weight:800;color:var(--app-text);margin:8px 0 2px; }
.pb3-emp-nome   { font-size:0.68rem;color:var(--app-muted);margin-bottom:8px; }
.pb3-emp-hist   { font-size:0.65rem;color:var(--app-subtle);line-height:1.6; }
.pb3-emp-part   { font-size:1.10rem;font-weight:700;margin-top:8px; }
.pb3-lider-card {
    background:var(--app-surface);
    border:1.5px solid color-mix(in srgb, var(--app-primary) 25%, transparent);
    border-radius:12px;padding:20px 16px;text-align:center;
}
.pb3-lider-ticker { font-size:1.1rem;font-weight:800;color:var(--app-text);margin:8px 0 2px; }
.pb3-lider-motivo { font-size:0.65rem;color:var(--app-primary);font-weight:700;
                    text-transform:uppercase;letter-spacing:.08em; }
.pb3-lider-ano    { font-size:0.68rem;color:var(--app-subtle);margin-top:4px; }
.pb3-logo {
    width:44px;height:44px;border-radius:10px;margin:0 auto;
    background:var(--app-surface-raised);display:flex;align-items:center;
    justify-content:center;color:var(--app-muted);font-size:0.80rem;
    font-weight:800;overflow:hidden;
    /* Logo via background-image, nao via <img>: ver company_logo_html (A-012). */
    background-repeat:no-repeat;background-position:center;background-size:76% 76%;
}
</style>
"""

_ANO_INICIO_DEFAULT = 2013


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


def _avisar_segmentos_sem_resiliencia(resultados: list[dict]) -> None:
    """Nomeia na tela os segmentos cujo score saiu sem resiliência (INF-M4).

    ``_processar_segmento`` consumia o mapa de scores e descartava a marca:
    a liderança histórica e a carteira do próximo ano eram lidas como da
    metodologia completa. A decisão corrente vem separada da reconstrução
    porque pesa mais — é ela que vira carteira.
    """
    decisao = sorted(
        str(r.get("segmento") or r.get("setor") or "?")
        for r in resultados if r.get("decisao_sem_resiliencia")
    )
    historico = sorted(
        f"{r.get('segmento') or r.get('setor') or '?'} "
        f"({', '.join(str(a) for a in r['anos_sem_resiliencia'])})"
        for r in resultados if r.get("anos_sem_resiliencia")
    )
    if decisao:
        aviso_lacuna(
            f"Score B3 {SCORE_VERSION} calculado **sem** os ajustes de resiliência "
            "(histórico, valuation histórico e saúde) na carteira do próximo ano "
            f"de {len(decisao)} segmento(s): " + ", ".join(decisao[:12])
            + (" …" if len(decisao) > 12 else "")
            + " — a escolha desses líderes não segue a metodologia declarada.",
            codigo="tela.b3.carteira_score_sem_resiliencia", nivel="warning")
    if historico:
        aviso_lacuna(
            "Reconstrução histórica com score **sem** os ajustes de resiliência "
            f"em {len(historico)} segmento(s) (anos entre parênteses): "
            + "; ".join(historico[:12]) + (" …" if len(historico) > 12 else "")
            + " — backtest e Rank-IC desses anos medem outro ranking.",
            codigo="tela.b3.carteira_historico_sem_resiliencia", nivel="warning")


def _registrar_qualidade_dos_fundamentos(summary: dict, hist_audit: pd.DataFrame) -> None:
    """O quadro "Qualidade dos fundamentos usados pela carteira" saiu da tela
    (pedido do dono do projeto, 30/10/2026); as duas ressalvas que ele
    registrava continuam indo para Configurações → Restrições."""
    if not summary:
        return
    zeros = summary.get("campos_zero_suspeito") or []
    if zeros:
        aviso_lacuna("Campos tratados como ausentes por excesso de zeros: " + ", ".join(zeros),
                     codigo="tela.b3.campos_zero_suspeito", nivel="warning")
    if not hist_audit.empty:
        detalhe_tecnico(
            f"Outliers removidos do histórico usado no backtest: "
            f"{int(hist_audit['Ocorrencias'].sum())} ocorrência(s).",
            codigo="portfolio_b3.qualidade_outliers_historico")


# ══════════════════════════════════════════════════════════════════════════════
# Engine por segmento
# ══════════════════════════════════════════════════════════════════════════════

def _simular_seg_backtest(
    df_prec_seg: pd.DataFrame,
    lids_por_ano: dict[int, list[str]],
    pesos_por_ano: dict[int, dict[str, float]],
    aporte: float,
    taxa_selic_aa: float,
    selic_macro: dict[int, float],
    dividendos: dict[str, pd.Series] | None = None,
    cost_cfg=None,
    details_out: dict | None = None,
) -> tuple[float, float, float, dict[str, float]]:
    """
    Reconstrói a carteira por segmento usando líderes identificados por ano.
    Reinveste dividendos mensais por ação quando dividendos != None.
    Retorna (valor_estrategia, valor_selic, valor_ew).
    """
    if df_prec_seg.empty:
        return 0.0, 0.0, 0.0, {}
    from core.transaction_costs import CostConfig, custo_compra
    # B3-08 (auditoria app4, item 19): custo LIGADO por padrao. As duas
    # chamadas da tela ja passavam `brasil_pf_default()`; o default
    # desligado so servia a quem esquecesse o argumento -- e quem esquece
    # publica retorno bruto como se fosse o do investidor. Quem quer o
    # bruto (teste de contabilidade, comparacao) pede
    # `CostConfig.desligado()` explicitamente.
    if cost_cfg is None:
        cost_cfg = CostConfig.brasil_pf_default()

    all_tks = list(df_prec_seg.columns)
    cotas_est: dict[str, float] = {tk: 0.0 for tk in all_tks}
    cotas_ew:  dict[str, float] = {tk: 0.0 for tk in all_tks}
    selic_acum = 0.0
    ultimo_ano = -1
    pesos_est: dict[str, float] = {}
    last_prices: dict[str, float] = {}
    caixa_est = 0.0
    caixa_ew = 0.0
    prev_est = prev_ew = prev_selic = None
    monthly_returns: list[dict] = []
    # Último mês com preço de cada papel. Depois dele o papel não existe mais
    # (saiu da bolsa): a posição vira caixa pelo último preço e volta a ser
    # investida. Sem isso o valor ficava congelado no último preço para
    # sempre, rendendo zero — nem a perda seguia, nem o dinheiro trabalhava.
    ultimo_preco_em = {tk: df_prec_seg[tk].last_valid_index() for tk in all_tks}

    for dt, row in df_prec_seg.iterrows():
        ano = dt.year
        mes = dt.month
        selic_aa_ano = selic_macro.get(ano, taxa_selic_aa)
        taxa_m = (1 + selic_aa_ano) ** (1 / 12) - 1
        selic_acum = selic_acum * (1 + taxa_m) + aporte

        # Rebalance realista (auditoria 2026-07): líderes do ano N assumem a
        # partir de ABRIL (FY N−1 publicado até 31/03). Jan–mar mantêm a
        # carteira do ano anterior.
        if ano != ultimo_ano and mes >= _REBAL_MONTH:
            ultimo_ano = ano
            lids = lids_por_ano.get(ano, [])
            if lids:
                pesos_est = pesos_por_ano.get(
                    ano, {tk: 1.0 / len(lids) for tk in lids})
            # sem líderes p/ o ano (ex.: ano corrente, fora do loop de
            # scoring): mantém a carteira vigente — antes a estratégia
            # parava de aportar enquanto Selic/EW seguiam (viés contra a
            # estratégia no ano corrente).

        for tk in all_tks:
            fim_tk = ultimo_preco_em.get(tk)
            if fim_tk is None or dt <= fim_tk or tk not in last_prices:
                continue
            if cotas_est[tk] > 0:
                caixa_est += cotas_est[tk] * last_prices[tk]
                cotas_est[tk] = 0.0
            if cotas_ew[tk] > 0:
                caixa_ew += cotas_ew[tk] * last_prices[tk]
                cotas_ew[tk] = 0.0

        # Reinvestimento de dividendos
        if dividendos:
            for tk in all_tks:
                px_tk = float(row.get(tk, 0) or 0)
                if px_tk <= 0:
                    continue
                div = _div_mes_sanitizado(dividendos.get(tk), ano, mes, tk, px_tk)
                if div > 0:
                    if cotas_est[tk] > 0:
                        cotas_est[tk] += div * cotas_est[tk] / px_tk
                    if cotas_ew[tk] > 0:
                        cotas_ew[tk] += div * cotas_ew[tk] / px_tk

        # Estratégia
        est_disp = [tk for tk in pesos_est if pd.notna(row.get(tk)) and float(row.get(tk, 0) or 0) > 0]
        caixa_est += aporte
        if est_disp:
            tw = sum(pesos_est.get(tk, 0.0) for tk in est_disp) or 1.0
            for tk in est_disp:
                gross = caixa_est * pesos_est.get(tk, 0.0) / tw
                net = max(gross - custo_compra(tk, gross, cost_cfg), 0.0)
                cotas_est[tk] += net / float(row[tk])
            caixa_est = 0.0

        # EW benchmark
        ew_disp = [tk for tk in all_tks if pd.notna(row.get(tk)) and float(row.get(tk, 0) or 0) > 0]
        caixa_ew += aporte
        for tk in ew_disp:
            last_prices[tk] = float(row[tk])
        if ew_disp:
            for tk in ew_disp:
                gross = caixa_ew / len(ew_disp)
                net = max(gross - custo_compra(tk, gross, cost_cfg), 0.0)
                cotas_ew[tk] += net / float(row[tk])
            caixa_ew = 0.0

        current_est = caixa_est + sum(
            cotas_est[tk] * last_prices[tk]
            for tk in all_tks if tk in last_prices
        )
        current_ew = caixa_ew + sum(
            cotas_ew[tk] * last_prices[tk]
            for tk in all_tks if tk in last_prices
        )
        if prev_est and prev_ew and prev_selic:
            monthly_returns.append({
                "Data": dt,
                "strategy": (current_est - aporte) / prev_est - 1.0,
                "selic": (selic_acum - aporte) / prev_selic - 1.0,
                "equal_weight": (current_ew - aporte) / prev_ew - 1.0,
            })
        prev_est, prev_ew, prev_selic = current_est, current_ew, selic_acum

    def _val(cotas: dict[str, float]) -> float:
        cash = caixa_est if cotas is cotas_est else caixa_ew
        return cash + sum(
            cotas[tk] * last_prices[tk]
            for tk in all_tks
            if tk in cotas and tk in last_prices
        )

    contrib_est = {
        tk: cotas_est[tk] * last_prices[tk]
        for tk in all_tks
        if tk in cotas_est and tk in last_prices
    }
    if details_out is not None:
        details_out["monthly_returns"] = monthly_returns
        details_out["pending_cash_strategy"] = float(caixa_est)
        details_out["pending_cash_equal_weight"] = float(caixa_ew)
    return _val(cotas_est), selic_acum, _val(cotas_ew), contrib_est


def _quali_avaliar_cached(tk: str) -> dict:
    """Parecer de seleção com cache de sessão (o LLM já tem cache diário)."""
    from core.fonte_b3 import cache_de_sessao
    cache = cache_de_sessao("pb3_quali_cache")
    if tk not in cache:
        try:
            cache[tk] = avaliar_para_selecao(tk)
        except Exception as exc:  # falha de avaliação nunca veta -- nem aprova
            # Antes saía "aprovar_com_ressalvas" e a tela listava o ativo como
            # aprovado pelo portão sem parecer nenhum (auditoria B3-09).
            # O motivo vai à lista de "não avaliados" na tela: categoria,
            # nunca o texto da exceção (LLM-A11).
            from core.llm_falha import motivo_falha_llm
            _motivo = motivo_falha_llm(exc, f"portão qualitativo ({tk})")
            cache[tk] = {"classificacao": NAO_AVALIADO,
                         "motivo": f"avaliação indisponível ({_motivo})",
                         "parecer": {}, "dossie": {}}
    return cache[tk]


def _registrar_aviso_ancoragem(log: dict, tk: str, aval: dict) -> None:
    """Guarda no log do portão o aviso de número sem lastro do parecer de ``tk``.

    O parecer já saía com ``aviso_ancoragem`` desde o PR #506 (LLM-A9), mas a
    Criação de Portfólio -- a única tela que mostra o parecer, pelo motivo do
    veto/ressalva -- não o exibia: o aviso morria no cache de sessão.
    """
    aviso = str((aval or {}).get("aviso_ancoragem") or "").strip()
    if aviso:
        log.setdefault("avisos_ancoragem", {})[tk] = aviso


def _intel_avaliar_cached(tk: str, setor: str | None = None):
    """Avaliação por regras da Inteligência dos Ativos, com cache de sessão.
    Falha não é guardada: o portão é fail-open e tenta de novo no rerun."""
    from core.fonte_b3 import cache_de_sessao
    cache = cache_de_sessao("pb3_intel_cache")
    chave = str(tk).upper().replace(".SA", "")
    if chave not in cache:
        cache[chave] = veredito.avaliar_acao_b3(chave, None, setor)
    return cache[chave]


def _aplicar_portao_inteligencia(
    selecionados: list[str],
    ranked_prox: list[tuple[str, float]],
    entry_guard: dict,
    pesos_p: dict[str, float],
    seg_label: str,
    log: dict,
    setor: str | None = None,
    exclui_extra: Callable[[str], bool] | None = None,
) -> list[str]:
    """A carteira criada é compra: nome que a Inteligência dos Ativos barra
    ("avaliar troca" ou "não aportar") não entra, e o próximo do ranking do
    segmento herda a vaga e o peso (``veredito.filtrar_selecao``). Sem ele, a
    tela recomendaria comprar o que a Inteligência manda trocar."""
    return veredito.filtrar_selecao(
        selecionados, ranked_prox,
        avaliador=lambda tk: _intel_avaliar_cached(tk, setor),
        pesos=pesos_p, seg_label=seg_label, log=log,
        exclui=lambda tk: _barrado(entry_guard, tk, exclui_extra))


def _barrado(entry_guard: dict, tk: str,
             exclui_extra: Callable[[str], bool] | None = None) -> bool:
    """Guarda de entrada mais a barreira opcional de quem chama.

    ``exclui_extra`` é o filtro nota + fatores da rota líder
    (`core.b3_nota_fatores.trocar_piores`): os piores ficam fora também das
    trocas que vêm depois dele (Inteligência, gate de LLM e correlação)."""
    return _entry_guard_exclui(entry_guard, tk) or bool(exclui_extra and exclui_extra(tk))


def _entry_guard_exclui(entry_guard: dict, tk: str) -> bool:
    """Mesma regra de exclusão do Score de Entrada usada na montagem da carteira."""
    entry = (entry_guard.get(str(tk).upper().replace(".SA", ""), {})
             if isinstance(entry_guard, dict) else {})
    if not entry:
        return False
    status = str(entry.get("status_entrada", "")).lower()
    score_e = float(entry.get("score_entrada", 0.0) or 0.0)
    return status.startswith("exclu") or score_e < 30.0


def _aplicar_gate_qualitativo(
    selecionados: list[str],
    ranked_prox: list[tuple[str, float]],
    entry_guard: dict,
    pesos_p: dict[str, float],
    seg_label: str,
    log: dict,
    max_substitutos_avaliados: int = 2,
    exclui_extra: Callable[[str], bool] | None = None,
) -> list[str]:
    """
    Veto qualitativo com substituição pelo próximo do ranking do segmento.

    Roda DEPOIS do ranking estatístico e não altera score algum: um nome
    vetado sai com motivo registrado e o próximo elegível do MESMO segmento
    (na ordem do score) herda a vaga e o orçamento de peso. Veto é exceção
    grave e documentada no parecer; falha de LLM nunca veta, mas o ativo fica
    em ``log["nao_avaliados"]`` -- mantido, não aprovado.
    """
    finais: list[str] = []
    nao_avaliados = log.setdefault("nao_avaliados", {})
    for tk in selecionados:
        aval = _quali_avaliar_cached(tk)
        _registrar_aviso_ancoragem(log, tk, aval)
        if aval["classificacao"] != "vetar":
            if aval["classificacao"] == NAO_AVALIADO:
                nao_avaliados[tk] = str(aval.get("motivo") or "parecer indisponível")
            elif aval["classificacao"] == "aprovar_com_ressalvas" and aval.get("motivo"):
                log["ressalvas"][tk] = str(aval["motivo"])
            finais.append(tk)
            continue
        log["vetados"].append({"tk": tk, "segmento": seg_label,
                               "motivo": str(aval.get("motivo", ""))})
        substituto = None
        avaliacoes = 0
        for cand, _sc in ranked_prox:
            cand = str(cand)
            if cand in finais or cand in selecionados:
                continue
            if _barrado(entry_guard, cand, exclui_extra):
                continue
            aval_c = _quali_avaliar_cached(cand)
            _registrar_aviso_ancoragem(log, cand, aval_c)
            avaliacoes += 1
            if aval_c["classificacao"] != "vetar":
                substituto = cand
                if aval_c["classificacao"] == NAO_AVALIADO:
                    nao_avaliados[cand] = str(aval_c.get("motivo") or "parecer indisponível")
                elif (aval_c["classificacao"] == "aprovar_com_ressalvas"
                        and aval_c.get("motivo")):
                    log["ressalvas"][cand] = str(aval_c["motivo"])
                break
            log["vetados"].append({"tk": cand, "segmento": seg_label,
                                   "motivo": str(aval_c.get("motivo", ""))})
            if avaliacoes >= max_substitutos_avaliados:
                break
        if substituto:
            finais.append(substituto)
            pesos_p[substituto] = pesos_p.get(substituto) or pesos_p.get(tk, 0.0)
            log["substituicoes"].append({"entra": substituto, "sai": tk,
                                         "segmento": seg_label})
    return finais


def _aplicar_piso_qualidade(
    selecionados: list[str],
    ranked_prox: list[tuple[str, float]],
    df_mult: pd.DataFrame,
    pesos_p: dict[str, float],
    seg_label: str,
    log: dict,
    selic: float,
) -> list[str]:
    """Adaptador fino sobre core.b3_quality_floor (a regra mora lá, pura)."""
    from core.b3_quality_floor import apply_with_substitution

    if df_mult is None or getattr(df_mult, "empty", True):
        return selecionados
    return apply_with_substitution(
        selecionados, ranked_prox, df_mult, seg_label=seg_label,
        selic=selic, pesos=pesos_p, log=log,
    )


def _motivo_afrouxamento_lider(tk: str, piso_log: dict) -> str | None:
    """Etiqueta de ressalva quando o líder entrou pela guarda de viabilidade
    da Task 5 (``core/b3_quality_floor.py``) — nenhum candidato do segmento
    sobreviveu à confirmação histórica de payout, e o líder foi readmitido
    marcado em vez de deixar a vaga vazia."""
    _afrouxado = next(
        (a for a in piso_log.get("afrouxado_por_viabilidade", []) if a["tk"] == tk),
        None,
    )
    if not _afrouxado:
        return None
    return ("⚠️ Entrou com ressalva: distribuição historicamente "
            "acima do lucro; nenhum candidato do segmento passou")


def _motivos_dy_sustentavel(tk: str, df_mult_todos: pd.DataFrame) -> list[str]:
    """Linha de DY sustentável (Task 6, ``core/b3_renda_sustentavel.py``) para
    o card do líder. A coluna que decide é a coluna que aparece: nunca mostra
    o DY divulgado sozinho quando a sustentabilidade está disponível, e nunca
    omite a linha quando falta histórico — ausência de evidência não vira
    0.0, vira uma frase que diz que faltou evidência."""
    if df_mult_todos is None:
        return []
    _lin_rs = df_mult_todos[df_mult_todos["Ticker"] == tk]
    if _lin_rs.empty or "payout_sustentabilidade" not in _lin_rs.columns:
        return []
    _sust = _lin_rs["payout_sustentabilidade"].iloc[0]
    _dy_s = _lin_rs.get("dy_sustentavel", pd.Series([float("nan")])).iloc[0]
    _n_anos = _lin_rs.get("n_anos_payout", pd.Series([0])).iloc[0]
    # A coluna "DY" é buscada, não pressuposta: esta função é chamada de forma
    # INCONDICIONAL no caminho de criação de carteira, e um KeyError aqui
    # zeraria o portfólio — a restrição inviolável do projeto. Hoje
    # load_multiplos_todos() sempre entrega a coluna; o guard existe para que
    # uma mudança de contrato do carregador vire "faltou evidência", não uma
    # criação vazia.
    _dy_div = _lin_rs.get("DY", pd.Series([float("nan")])).iloc[0]
    # `int(nan)` levanta ValueError, e esta função roda INCONDICIONALMENTE no
    # caminho de criação de carteira: a exceção zeraria o portfólio — a
    # restrição inviolável do projeto. É a mesma classe do KeyError: 'DY'
    # guardado acima, no mesmo caminho. Hoje `n_anos_payout` vem preenchida
    # sempre que `payout_sustentabilidade` vem; a guarda existe para que uma
    # mudança de contrato do carregador vire texto, não carteira vazia.
    try:
        _anos_txt = f"{int(_n_anos)} anos"
    except (TypeError, ValueError):  # NaN, None, texto
        _anos_txt = "número de anos não informado"
    if _sust == _sust:  # NaN != NaN
        # Sustentabilidade presente com DY ausente ocorre em 81 das 426 linhas
        # do universo real (27 delas aprovadas pelo piso). Imprimir "nan%" ali
        # é ausência virando ruído; a docstring promete o contrário.
        if _dy_s == _dy_s and _dy_div == _dy_div:
            return [
                f"DY sustentável {float(_dy_s):.1%} "
                f"(divulgado {float(_dy_div):.1%} × "
                f"sustentabilidade {float(_sust):.0%} em "
                f"{_anos_txt})"
            ]
        return [
            "DY sustentável indisponível — sem DY divulgado para aplicar a "
            f"sustentabilidade de {float(_sust):.0%} medida em "
            f"{_anos_txt}"
        ]
    return ["DY sustentável indisponível — menos de 3 anos de payout observados"]


def _avisos_afrouxamento_piso(piso_log: dict) -> list[str]:
    """Mensagens da seção de transparência do piso para cada líder readmitido
    pela guarda de viabilidade (Task 5) — a carteira não perde o segmento,
    mas a distribuição da empresa deve ser tratada como não confirmada."""
    return [
        f"Segmento **{_afr['segmento']}**: **{_afr['tk']}** entrou "
        f"MARCADO — {_afr['motivo']}. A carteira não perde o segmento, "
        "mas trate a distribuição desta empresa como não confirmada."
        for _afr in piso_log.get("afrouxado_por_viabilidade", [])
    ]


def _aplicar_diversificacao_correlacao(
    items: list[dict],
    aprovados: list[dict],
    returns: pd.DataFrame,
    entry_guard: dict,
    threshold: float,
    max_substituicoes: int = 3,
    exclui_extra: Callable[[str], bool] | None = None,
) -> tuple[list[dict], list[dict]]:
    """
    Troca o mais fraco de um par muito correlacionado (rho >= threshold) pelo
    próximo do ranking do MESMO segmento — nunca troca entre segmentos
    distintos, isso quebraria a ideia de "líder do segmento".

    Roda DEPOIS da seleção estatística e do gate qualitativo, sobre a lista
    final já deduplicada entre segmentos. A cada iteração:
      1. mede a correlação da seleção atual;
      2. pega o par mais correlacionado acima do limiar;
      3. tenta substituir o mais fraco (menor score) por candidatos do
         PRÓPRIO segmento, na ordem do ranking, aceitando o primeiro que
         reduz a correlação média da carteira e passa no entry guard;
      4. se nenhum candidato do primeiro par ajuda, tenta o próximo par mais
         correlacionado na mesma rodada, para não travar num par sem saída.
    Para quando não há mais par acima do limiar, quando nenhum par tem
    substituto que ajude, ou após max_substituicoes trocas.
    """
    from core.b3_correlation_diversification import (
        average_pairwise_correlation,
        common_returns_for_comparison,
        correlation_matrix,
        high_correlation_pairs,
    )

    items = [dict(it) for it in items]
    log: list[dict] = []
    res_by_segmento = {
        (r["setor"], r["subsetor"], r["segmento"]): r for r in aprovados
    }

    for _ in range(max_substituicoes):
        # Ordem canônica das colunas: a matriz de correlação é simétrica, então
        # ordenar não muda valor nenhum — mas fixa a enumeração dos pares, que
        # de outro modo herda a ordem de montagem da carteira.
        # A base é a carteira inteira, inclusive quando algum ticker não tem
        # série. O helper é estrito e interrompe a decisão nesse caso; filtrar
        # antes daqui permitiria trocar B por X sem evidência para B.
        cols = sorted({str(it["tk"]) for it in items})
        if len(cols) < 2:
            break
        # A matriz que elege o par também é complete-case: os pares da
        # carteira são comparados na mesma janela, sem misturar históricos.
        current_returns = common_returns_for_comparison(returns, cols)
        if current_returns.empty:
            break
        corr = correlation_matrix(current_returns)
        pairs = high_correlation_pairs(corr, threshold)
        if not pairs:
            break
        existing = {it["tk"] for it in items}

        troca = None  # (idx_do_fraco, cand_tk, cand_score, rho, seg_label)
        for tk_a, tk_b, rho in pairs:
            idx_a = next(i for i, it in enumerate(items) if it["tk"] == tk_a)
            idx_b = next(i for i, it in enumerate(items) if it["tk"] == tk_b)
            fraco_idx, forte_idx = (
                (idx_a, idx_b)
                if float(items[idx_a].get("score", 0.0)) <= float(items[idx_b].get("score", 0.0))
                else (idx_b, idx_a)
            )
            fraco = items[fraco_idx]
            seg_key = (fraco["setor"], fraco["subsetor"], fraco["segmento"])
            res = res_by_segmento.get(seg_key)
            if res is None:
                continue
            # Desempate pelo TICKER: sem chave secundária, empates de score
            # seguem a ordem do dict de origem, que varia com PYTHONHASHSEED
            # entre processos (medido em 29/07/2026: GOAU4 vs SHUL4).
            ranked = sorted(res["score_proximo"].items(),
                            key=lambda kv: (-float(kv[1]), str(kv[0])))
            for cand_tk, cand_score in ranked:
                cand_tk = str(cand_tk)
                if cand_tk in existing or cand_tk == fraco["tk"]:
                    continue
                if cand_tk not in returns.columns:
                    continue
                if _barrado(entry_guard, cand_tk, exclui_extra):
                    continue
                trial_cols = [cand_tk if c == fraco["tk"] else c for c in cols]
                # A-135: base e tentativa precisam usar a MESMA interseção.
                # Sem o candidato no quadro comum, uma aparente melhora pode
                # ser apenas o efeito de trocar 60 meses por 18 de histórico.
                comparison_returns = common_returns_for_comparison(
                    returns, cols + [cand_tk]
                )
                if comparison_returns.empty:
                    continue
                baseline_corr = correlation_matrix(comparison_returns[cols])
                baseline_pairs = high_correlation_pairs(baseline_corr, threshold)
                if not any({a, b} == {tk_a, tk_b} for a, b, _ in baseline_pairs):
                    continue
                baseline_avg = average_pairwise_correlation(baseline_corr)
                trial_corr = correlation_matrix(comparison_returns[trial_cols])
                trial_avg = average_pairwise_correlation(trial_corr)
                if trial_avg < baseline_avg - 1e-6:
                    rho_comparavel = float(baseline_corr.loc[tk_a, tk_b])
                    troca = (fraco_idx, cand_tk, float(cand_score), rho_comparavel,
                             f"{fraco['setor']} › {fraco['segmento']}")
                    break
            if troca:
                break

        if troca is None:
            break
        idx, cand_tk, cand_score, rho, seg_label = troca
        antigo = items[idx]
        novo = dict(antigo)
        novo["tk"] = cand_tk
        novo["score"] = cand_score
        novo["rank_score"] = _rank_ticker(res_by_segmento[
            (antigo["setor"], antigo["subsetor"], antigo["segmento"])
        ]["score_proximo"], cand_tk)
        novo["quali"] = None
        novo["motivos"] = list(dict.fromkeys(
            (antigo.get("motivos") or [])
            + [f"Entrou por diversificação no lugar de {antigo['tk']} (correlação {rho:.2f})"]
        ))
        items[idx] = novo
        log.append({
            "sai": antigo["tk"], "entra": cand_tk, "rho": rho, "segmento": seg_label,
        })

    return items, log


# Ponto único em core.pesos_por_score (a carteira de safras FII usa as mesmas).
_rank_ticker = _pps.rank_ticker
_pode_incluir_maior_participacao = _pps.pode_incluir_maior_participacao


def _processar_segmento(
    tickers: list[str],
    hist_batch: dict[str, pd.DataFrame],
    df_precos_all: pd.DataFrame,
    setor: str,
    subsetor: str,
    segmento: str,
    taxa_selic_aa: float,
    selic_macro: dict[int, float],
    macro_history: dict[int, dict[str, float]],
    aporte: float,
    ano_inicio: int,
    gamma: float,
    cap: float,
    soft: float,
    dividendos: dict[str, pd.Series] | None = None,
    janela_val_anos: int = 2,
    cheapness_weight: float = 0.0,
    walk_forward: bool = False,
    cap_adaptativo: bool = False,
    elegibilidade_pit: dict[int, dict] | None = None,
    saidas_elegiveis: dict[str, set[int]] | None = None,
    saidas_ultimo_pregao: dict[str, pd.Timestamp] | None = None,
    parados_hoje: set[str] | None = None,
    fora_hoje: set[str] | None = None,
) -> dict | None:
    """
    Roda o engine de scoring ano-a-ano para um segmento.

    ``saidas_elegiveis`` (core.b3_saidas): empresas que SAÍRAM da bolsa e os
    anos de decisão em que podiam concorrer (listadas no rebalanceamento e,
    com piso de tamanho, grandes o bastante na época). Entram só na
    reconstrução histórica — nunca na carteira do próximo ano (AUD-2).

    ``elegibilidade_pit`` (core.b3_universo_pit): por ano de decisão, quem
    estava abaixo do piso de liquidez COM O VOLUME DA ÉPOCA. Esses nomes não
    concorrem à liderança naquele ano. Também traz os PARADOS da época
    (sem negócio há mais de ``core.b3_universo_pit.DIAS_PARADO`` dias).

    ``parados_hoje``: tickers parados na data de HOJE. Não concorrem à carteira
    do próximo ano — não dá para comprá-los —, mas seguem na reconstrução nos
    anos em que negociavam (tirá-los do segmento inteiro seria sobrevivência).

    ``fora_hoje``: tickers abaixo dos pisos de tamanho/liquidez com a foto de
    HOJE. Mesma regra dos parados: fora da carteira do próximo ano, dentro da
    reconstrução nos anos em que a época os aceitava (look-ahead, auditoria
    app4 — antes o filtro de hoje apagava o passado de quem encolheu).
    Retorna dict com líderes, backtest e score para o próximo ano, ou None.
    """
    if len(tickers) < 1:
        return None
    saidas_elegiveis = saidas_elegiveis or {}
    tickers_vivos = [tk for tk in tickers if tk not in saidas_elegiveis]
    tickers_saidos = [tk for tk in tickers if tk in saidas_elegiveis]
    tickers_saidos_por_ano: dict[int, list[str]] = {}
    # Score para o próximo ano (dados até ano_atual - 1). Só empresas listadas
    # hoje: quem saiu da bolsa não é comprável (AUD-2). Pelo mesmo motivo sai
    # quem está listado mas parado hoje (B3-06/07) e quem está abaixo dos
    # pisos de hoje. Segmento sem nenhum comprável sai antes da reconstrução.
    _nao_compraveis = (parados_hoje or set()) | (fora_hoje or set())
    tickers_compraveis = [tk for tk in tickers_vivos
                          if _ticker_key(tk) not in _nao_compraveis]
    if not tickers_compraveis:
        return None

    pesos = _aplicar_cheapness(_get_pesos_setor(setor), cheapness_weight)
    tk_grupos = {tk: {"SETOR": setor, "SUBSETOR": subsetor, "SEGMENTO": segmento}
                 for tk in tickers}

    ano_atual = pd.Timestamp.now().year
    anos_lideranca: dict[str, int] = {}
    liderancas_hist: dict[str, list[int]] = {tk: [] for tk in tickers}
    lids_por_ano: dict[int, list[str]]    = {}
    pesos_por_ano: dict[int, dict[str, float]] = {}
    anos_com_score: list[int]              = []
    score_rows: list[dict]                 = []
    lideres_rows: list[dict]               = []
    constraint_warnings: list[str]         = []
    pit_por_ano: dict[int, PITCoverage]    = {}
    pit_historico = PITCoverage()
    universo_excluidos: dict[int, list[str]] = {}
    # Anos cujo score saiu sem os ajustes de resiliência (INF-M4). Lido
    # ANTES do _apply_decay_penalty, que devolve dict puro sem a marca.
    anos_sem_resiliencia: list[int] = []

    for ano in range(ano_inicio, ano_atual):
        # Quem saiu da bolsa só concorre nos anos em que estava listado; fora
        # deles não é "excluído por liquidez", simplesmente não existia.
        tickers_existentes = tickers_vivos + [
            tk for tk in tickers_saidos if ano in saidas_elegiveis[tk]]
        tickers_ano = _upit.filtrar(tickers_existentes, elegibilidade_pit, ano,
                                    chave=_ticker_key)
        _saidos_ano = [tk for tk in tickers_saidos if tk in tickers_ano]
        if _saidos_ano:
            tickers_saidos_por_ano[ano] = _saidos_ano
        if len(tickers_ano) < len(tickers_existentes):
            universo_excluidos[ano] = sorted(set(tickers_existentes) - set(tickers_ano))
        if not tickers_ano:
            continue
        score_map, pit_ano = _score_historico_ano_com_cobertura(
            hist_batch, tickers_ano, ano, pesos, tk_grupos, lag=1,
            macro_by_year=macro_history or None,
        )
        if not score_map:
            continue
        if _mapa_sem_resiliencia(score_map):
            anos_sem_resiliencia.append(ano)
        pit_por_ano[ano] = pit_ano
        pit_historico = pit_historico + pit_ano
        score_map = _apply_decay_penalty(score_map, anos_lideranca)
        anos_com_score.append(ano)
        for tk, score in score_map.items():
            score_rows.append({
                "Ano": ano, "ticker": tk, "Score_Ajustado": float(score),
                "SETOR": setor, "SUBSETOR": subsetor, "SEGMENTO": segmento,
            })

        ranked = sorted(score_map.items(),
                     key=lambda x: (-float(x[1]), str(x[0])))
        scores_desc = [s for _, s in ranked[:3]]
        from core.portfolio_constraints import minimum_assets_for_cap
        n = _select_n_heuristica(scores_desc) if len(ranked) >= 2 else 1
        # Cap adaptativo (mercado B3, raso): não força um mínimo de ativos que o
        # segmento não tem — relaxa o teto por ativo até ficar viável.
        _min_n = 1 if cap_adaptativo else minimum_assets_for_cap(cap)
        n = min(len(ranked), max(n, _min_n))
        lids = [tk for tk, _ in ranked[:n] if tk in tickers_ano]

        lids_por_ano[ano] = lids
        for tk in lids:
            lideres_rows.append({
                "Ano": ano, "ticker": tk,
                "SETOR": setor, "SUBSETOR": subsetor, "SEGMENTO": segmento,
            })
        if lids and len(lids) >= 2:
            _cap_ef = max(cap, 1.0 / len(lids)) if cap_adaptativo else cap
            try:
                w = _apply_cap_soft(_weights_from_scores(lids, score_map, gamma), _cap_ef, soft)
            except ValueError as exc:
                w = {tk: 1.0 / len(lids) for tk in lids}
                constraint_warnings.append(f"{ano}: {exc}")
        elif lids:
            w = {lids[0]: 1.0}
        else:
            w = {}
        pesos_por_ano[ano] = w

        novos = set(lids)
        for tk in list(anos_lideranca):
            if tk not in novos:
                del anos_lideranca[tk]
        # Itera a LISTA (ordenada por score), não o set: iteração de conjunto
        # varia entre processos. Aqui os valores não dependem da ordem, mas a
        # ordem de inserção do dict sim — e dicts alimentam outras estruturas.
        for tk in dict.fromkeys(lids):
            anos_lideranca[tk] = anos_lideranca.get(tk, 0) + 1
            liderancas_hist[tk].append(ano)

    if not anos_com_score:
        return None

    score_proximo, pit_proximo = _score_historico_ano_com_cobertura(
        hist_batch, tickers_compraveis, ano_atual, pesos, tk_grupos, lag=1,
        macro_by_year=macro_history or None,
    )
    if not score_proximo:
        return None
    # A nota é percentil DENTRO do grupo; com uma só comprável não há par e
    # ela não mede nada (caso WEGE3, 16/11/2026; até a 2.32.0 saía 0,0, desde
    # a 2.33.0 sai no neutro -- achado D2). A régua continua
    # sendo a das compráveis de hoje, análoga às elegíveis da época que o laço
    # acima usa: alargá-la faria a carteira de hoje seguir uma regra que o
    # backtest e a medição OOS não mediram. Na seleção nada muda (sozinha, ela
    # lidera com peso 1); muda a leitura: a tela diz "sem par comparável" e a
    # nota sai da média do score.
    score_sem_par = len(score_proximo) < 2
    ano_ref_score = ano_atual - 1
    # A carteira do próximo ano sai deste score: degradado aqui, a decisão
    # corrente não segue a metodologia declarada.
    decisao_sem_resiliencia = _mapa_sem_resiliencia(score_proximo)
    # Mesma regra de decaimento da reconstrução (2.32.0): a sequência de
    # liderança que chega aqui é a de ano_atual-1, a mesma que o laço usaria
    # para decidir ano_atual. Antes a carteira de hoje saía sem a penalidade
    # e a evidência (Rank-IC, safras, OOS) media uma regra que a tela não
    # aplicava. Lido DEPOIS da marca de resiliência: o decaimento devolve
    # dict puro.
    score_proximo = _apply_decay_penalty(score_proximo, anos_lideranca)

    # Líderes para próximo ano
    # Ordenação TOTAL (score desc, ticker asc): empate não pode ser resolvido
    # pela ordem de inserção do dict — ela varia entre processos.
    ranked_prox = sorted(score_proximo.items(),
                         key=lambda x: (-float(x[1]), str(x[0])))
    scores_prox = [s for _, s in ranked_prox[:3]]
    from core.portfolio_constraints import minimum_assets_for_cap
    n_prox      = _select_n_heuristica(scores_prox) if len(ranked_prox) >= 2 else 1
    _min_n_prox = 1 if cap_adaptativo else minimum_assets_for_cap(cap)
    n_prox      = min(len(ranked_prox), max(n_prox, _min_n_prox))
    lids_prox   = [tk for tk, _ in ranked_prox[:n_prox] if tk in tickers_compraveis]

    if lids_prox and len(lids_prox) >= 2:
        _cap_ef_prox = max(cap, 1.0 / len(lids_prox)) if cap_adaptativo else cap
        try:
            pesos_prox = _apply_cap_soft(
                _weights_from_scores(lids_prox, score_proximo, gamma), _cap_ef_prox, soft
            )
        except ValueError as exc:
            pesos_prox = {tk: 1.0 / len(lids_prox) for tk in lids_prox}
            constraint_warnings.append(f"{ano_atual}: {exc}")
    elif lids_prox:
        pesos_prox = {lids_prox[0]: 1.0}
    else:
        pesos_prox = {}

    # Reconstrução histórica
    tks_disp = [tk for tk in tickers if tk in df_precos_all.columns]
    val_est = val_selic = val_ew = 0.0
    val_est_oos = val_selic_oos = val_ew_oos = 0.0
    p_value_oos = 1.0
    n_months_oos = 0
    selecao_excesso = _selecao.intervalo_excesso([])
    rank_ic_mean = float("nan")
    rank_ic_years = 0
    rank_ic_tstat = float("nan")
    # `None` = o teste do sinal NAO foi feito, que e diferente de "foi feito
    # e nao deu significancia" (p = 1,0). Quem le trata a ausencia por
    # `core.b3_evidence.sinal_significante` -- sem inventar aprovacao nem
    # reprovacao por evidencia contra.
    p_value_ic: float | None = None
    wf_hit_rate = float("nan")
    contrib_est: dict[str, float] = {}
    pit_validacao = PITCoverage()
    if tks_disp and not df_precos_all.empty:
        df_prec_seg = df_precos_all[tks_disp].dropna(how="all")
        # Fix auditoria 2026-07: corta a série pelo ano_inicio. Sem o corte,
        # Selic e equal-weight recebiam aportes desde o início da janela de
        # preços (10 anos) enquanto a estratégia só começa em ano_inicio —
        # margens distorcidas e segmentos reprovados indevidamente.
        # Início em ABRIL do ano_inicio: mesma regra de publicação dos
        # balanços aplicada a TODAS as séries (janela justa).
        df_prec_seg = df_prec_seg[
            (df_prec_seg.index.year > int(ano_inicio)) |
            ((df_prec_seg.index.year == int(ano_inicio)) &
             (df_prec_seg.index.month >= _REBAL_MONTH))
        ]
        from core.transaction_costs import CostConfig
        _segment_costs = CostConfig.brasil_pf_default()
        val_est, val_selic, val_ew, contrib_est = _simular_seg_backtest(
            df_prec_seg, lids_por_ano, pesos_por_ano,
            aporte, taxa_selic_aa, selic_macro,
            dividendos=dividendos,
            cost_cfg=_segment_costs,
        )
        # Aprovação usa somente a janela final, não o mesmo histórico inteiro
        # usado para observar/desenvolver a estratégia. Início em abril e pelo
        # menos 18 meses úteis para evitar um holdout episódico.
        # Segmentos cujos tickers não têm preços na janela ficam com df_prec_seg
        # vazio (index.max() = NaT) — sem holdout OOS, mantém os defaults (não
        # aprova). Sem este guard, int(NaT.year) quebra com "float NaN to integer".
        _ultimo_dt = df_prec_seg.index.max()
        if df_prec_seg.empty or pd.isna(_ultimo_dt):
            df_validation = df_prec_seg.iloc[0:0]
        elif walk_forward:
            # Walk-forward: a validação é o HISTÓRICO INTEIRO point-in-time. Como
            # os líderes de cada ano usam só dados anteriores, os retornos ao longo
            # de todo o período já são out-of-sample — e cobrem VÁRIOS regimes, não
            # só os últimos 24m. Mais amplitude e robustez (menos dependente de uma
            # janela recente atípica).
            df_validation = df_prec_seg
        else:
            validation_start_year = int(_ultimo_dt.year) - int(janela_val_anos)
            df_validation = df_prec_seg[
                (df_prec_seg.index.year > validation_start_year)
                | (
                    (df_prec_seg.index.year == validation_start_year)
                    & (df_prec_seg.index.month >= _REBAL_MONTH)
                )
            ]
        if len(df_validation) >= 18:
            # A validação só é chamada PIT se cada decisão que alimentou os
            # retornos exibidos tiver vintage real. A cobertura é reconstituída
            # por ano de decisão, não inferida da cobertura do segmento inteiro.
            anos_validacao = set(pd.DatetimeIndex(df_validation.index).year)
            if walk_forward:
                pit_validacao = pit_historico
            else:
                for ano, cobertura in pit_por_ano.items():
                    if ano in anos_validacao:
                        pit_validacao = pit_validacao + cobertura
            validation_details: dict = {}
            val_est_oos, val_selic_oos, val_ew_oos, _ = _simular_seg_backtest(
                df_validation, lids_por_ano, pesos_por_ano,
                aporte, taxa_selic_aa, selic_macro,
                dividendos=dividendos,
                cost_cfg=_segment_costs,
                details_out=validation_details,
            )
            monthly = pd.DataFrame(validation_details.get("monthly_returns") or [])
            if len(monthly) >= 12:
                # Habilidade de SELEÇÃO: excesso da estratégia sobre o Equal-Weight
                # do próprio segmento — NÃO sobre a Selic. Isso neutraliza o regime
                # macro: se o cenário derrubou o segmento inteiro, o EW caiu junto,
                # então só sobra o que a escolha dos líderes acrescentou. Bater a
                # Selic é decisão de timing do investidor, não de habilidade.
                excess = (
                    pd.to_numeric(monthly["strategy"], errors="coerce")
                    - pd.to_numeric(monthly["equal_weight"], errors="coerce")
                ).replace([np.inf, -np.inf], np.nan).dropna()
                n_months_oos = int(len(excess))
                # Mesma série, lida como intervalo: o valor-p unilateral só diz
                # "há vantagem?"; o intervalo diz também "há evidência CONTRA?"
                # e de que tamanho — é ele que o portão de seleção usa.
                selecao_excesso = _selecao.intervalo_excesso(excess.tolist())
                if len(excess) >= 12 and float(excess.std(ddof=1) or 0.0) > 0:
                    from scipy.stats import ttest_1samp
                    test = ttest_1samp(excess, popmean=0.0, alternative="greater")
                    p_value_oos = (
                        float(test.pvalue) if np.isfinite(test.pvalue) else 1.0
                    )
                # Robustez multi-regime (walk-forward): em quantos ANOS a estratégia
                # bateu os pares (retorno composto do ano vs Equal-Weight)? Mostra se
                # a vantagem se repete em vários ciclos, nao so no agregado.
                if walk_forward and "Data" in monthly.columns:
                    _m = monthly.copy()
                    _m["_ano"] = pd.to_datetime(_m["Data"], errors="coerce").dt.year
                    _s = pd.to_numeric(_m["strategy"], errors="coerce")
                    _e = pd.to_numeric(_m["equal_weight"], errors="coerce")
                    _wins = _tot = 0
                    for _yr, _idx in _m.groupby("_ano").groups.items():
                        _rs = float((1.0 + _s.loc[_idx]).prod())
                        _re = float((1.0 + _e.loc[_idx]).prod())
                        if np.isfinite(_rs) and np.isfinite(_re):
                            _tot += 1
                            _wins += 1 if _rs > _re else 0
                    if _tot > 0:
                        wf_hit_rate = _wins / _tot

        # Evidência preditiva independente do patrimônio acumulado: score de
        # abril/N versus retorno abril/N→março/N+1. Segmentos pequenos demais
        # não recebem aprovação por ausência de poder estatístico.
        score_frame = pd.DataFrame(score_rows)
        ic_values: list[float] = []
        # Pares (ano, score, retorno) preservados para o teste no nível do
        # UNIVERSO — onde há amplitude real (N>300) em vez de 78 testes com
        # mediana de 3 empresas. Ver core/b3_pooled_evidence.py e auditoria §16.
        ic_pairs: list[tuple[int, float, float]] = []
        # Os mesmos pares com o ticker, numa chave A PARTE: os consumidores de
        # `ic_pairs` desempacotam tres campos (core.b3_oos_carteira._ic_medio).
        # A previsao de lucros (core.b3_previsao_lucros.efeito_rank_ic) precisa
        # saber DE QUEM e cada par para combinar o score com a previsao.
        ic_pairs_tk: list[tuple[int, str, float, float]] = []
        if not score_frame.empty:
            for year in sorted(score_frame["Ano"].unique()):
                scores_year = score_frame[score_frame["Ano"] == year].set_index(
                    "ticker"
                )["Score_Ajustado"]
                start_rows = df_prec_seg[
                    (df_prec_seg.index.year == int(year))
                    & (df_prec_seg.index.month >= _REBAL_MONTH)
                ]
                end_rows = df_prec_seg[
                    (df_prec_seg.index.year == int(year) + 1)
                    & (df_prec_seg.index.month < _REBAL_MONTH)
                ]
                if start_rows.empty or end_rows.empty:
                    continue
                # A-119: primeira/ultima cotacao NEGOCIADA de cada empresa,
                # nao o preco de uma data fixa -- ver core.b3_pooled_evidence.
                from core.b3_pooled_evidence import retornos_da_janela
                returns_year = retornos_da_janela(start_rows, end_rows)
                aligned = pd.concat(
                    [scores_year.rename("score"), returns_year.rename("return")],
                    axis=1,
                ).dropna()
                # O universo aproveita TODAS as empresas alinhadas, inclusive as
                # dos anos que o segmento sozinho descarta por amplitude.
                ic_pairs.extend(
                    (int(year), float(s), float(r))
                    for s, r in zip(aligned["score"], aligned["return"]))
                ic_pairs_tk.extend(
                    (int(year), str(tk), float(s), float(r))
                    for tk, s, r in zip(aligned.index, aligned["score"],
                                        aligned["return"]))
                if len(aligned) < 5:
                    continue
                ic = aligned["score"].corr(aligned["return"], method="spearman")
                if pd.notna(ic) and np.isfinite(ic):
                    ic_values.append(float(ic))
        rank_ic_years = len(ic_values)
        if ic_values:
            rank_ic_mean = float(np.mean(ic_values))
            # Significância do SINAL (Rank-IC), não do retorno: t-test unilateral
            # sobre os ICs anuais (H0: IC médio = 0). É macro-neutro e de alta
            # amplitude (Grinold-Kahn) — muito mais robusto que o p-value do
            # retorno de 24m. p_value_ic é a chance de o poder preditivo ser sorte.
            # A conta mora em `core.b3_evidence.teste_t_unilateral` -- a MESMA
            # que o Bloco 3 das safras e o bloco "Evidencia no universo"
            # chamam. Esta era a QUARTA copia dela, e a unica que DECIDE: ela
            # ficou com a guarda ABSOLUTA (`sd > 0`) que as outras tres
            # abandonaram e gravava `p_value_ic = 0.0` com `t = inf` quando
            # dois anos davam Rank-IC identico e positivo -- certeza absoluta
            # onde nao ha grau de liberdade para afirmar nada. Sem dispersao
            # real nao ha p-valor, e o caminho passa a dizer isso (`None`).
            _t_ic, _p_ic = teste_t_unilateral(ic_values)
            if _t_ic is not None and _p_ic is not None:
                rank_ic_tstat, p_value_ic = float(_t_ic), float(_p_ic)

    total_lids = sum(len(v) for v in liderancas_hist.values())
    participacao = {
        tk: len(v) / total_lids
        for tk, v in liderancas_hist.items() if v
    } if total_lids > 0 else {}

    # Último ano que cada ticker liderou
    ultimo_lid: dict[str, int] = {
        tk: max(anos) for tk, anos in liderancas_hist.items() if anos
    }

    # Resiliência estrutural (Damodaran): a empresa gera ROIC acima do risco-livre
    # (Selic = piso do custo de capital) de forma CONSISTENTE através dos ciclos?
    # Mede o spread ROIC − Selic ano a ano nas empresas que lideraram o segmento.
    # roic_spread_mean = média do spread; roic_hit_rate = fração de anos com ROIC>Selic.
    roic_spread_mean = float("nan")
    roic_hit_rate = float("nan")
    _lideres_res = [tk for tk, anos in liderancas_hist.items() if anos] or list(tickers)
    _spreads: list[float] = []
    for tk in _lideres_res:
        df_h = hist_batch.get(tk)
        if df_h is None or df_h.empty or "ROIC" not in df_h.columns or "Data" not in df_h.columns:
            continue
        _yr = pd.to_datetime(df_h["Data"], errors="coerce").dt.year
        _rc = pd.to_numeric(df_h["ROIC"], errors="coerce")
        for _y, _r in zip(_yr, _rc):
            if pd.notna(_y) and pd.notna(_r):
                _sel = selic_macro.get(int(_y))
                if _sel is not None and np.isfinite(_r):
                    _spreads.append(float(_r) - float(_sel))
    if _spreads:
        _sp = np.asarray(_spreads, dtype=float)
        roic_spread_mean = float(_sp.mean())
        roic_hit_rate = float((_sp > 0).mean())

    return {
        "setor": setor, "subsetor": subsetor, "segmento": segmento,
        # `tickers` é o universo de HOJE (consumido como "considerados na
        # decisão"); quem saiu da bolsa vem à parte, por safra.
        "tickers": tickers_vivos,
        "tickers_saidos_por_ano": tickers_saidos_por_ano,
        "saidas": {
            tk: (saidas_ultimo_pregao or {}).get(tk)
            for tk in tickers_saidos
            if (saidas_ultimo_pregao or {}).get(tk) is not None
        },
        "liderancas_hist": liderancas_hist,
        "participacao": participacao,
        "ultimo_lid": ultimo_lid,
        "score_proximo": score_proximo,
        # Menos de duas compráveis com score: a nota não compara ninguém e a
        # tela mostra "sem par comparável".
        "score_sem_par": score_sem_par,
        "ano_ref_score": ano_ref_score,
        "lids_prox": lids_prox,
        "pesos_prox": pesos_prox,
        # Carteira historica por safra. Ja eram PIT (score com lag=1, dados
        # ate N-1) mas morriam dentro desta funcao -- por isso nunca houve
        # tela mostrando quem entrou na carteira de cada ano.
        "lids_por_ano": lids_por_ano,
        "pesos_por_ano": pesos_por_ano,
        "contrib_est": contrib_est,
        "ticker_maior_part": max(contrib_est, key=contrib_est.get) if contrib_est else None,
        "score_rows": score_rows,
        "lideres_rows": lideres_rows,
        "val_est": val_est,
        "val_selic": val_selic,
        "val_ew": val_ew,
        "val_est_oos": val_est_oos,
        "val_selic_oos": val_selic_oos,
        "val_ew_oos": val_ew_oos,
        "p_value_oos": p_value_oos,
        "n_months_oos": n_months_oos,
        "selecao_excesso": selecao_excesso,
        "universo_excluidos": universo_excluidos,
        "rank_ic_mean": rank_ic_mean,
        "rank_ic_years": rank_ic_years,
        "rank_ic_tstat": rank_ic_tstat,
        "p_value_ic": p_value_ic,
        # ICs anuais preservados para classificar o ESTADO DA EVIDÊNCIA
        # (a favor / contra / inconclusivo) e calcular o efeito mínimo
        # detectável — ver core/b3_evidence.py e auditoria §16.
        "rank_ic_values": list(ic_values),
        "ic_pairs": ic_pairs,
        "ic_pairs_tk": ic_pairs_tk,
        "n_empresas_medio": (
            float(score_frame.groupby("Ano")["ticker"].nunique().mean())
            if not score_frame.empty and "Ano" in score_frame.columns else 0.0
        ),
        "roic_spread_mean": roic_spread_mean,
        "roic_hit_rate": roic_hit_rate,
        "wf_hit_rate": wf_hit_rate,
        "n_anos": len(anos_com_score),
        "ano_inicio": min(anos_com_score),
        "ano_fim": max(anos_com_score),
        # Proveniência da decisão corrente, da reconstrução e da janela que
        # alimenta a aprovação. Nenhuma dessas três é deduzida de outra.
        "pit_coverage": pit_historico + pit_proximo,
        "pit_coverage_historico": pit_historico,
        "pit_coverage_validacao": pit_validacao,
        "pit_coverage_decisao": pit_proximo,
        "pit_coverage_por_ano": dict(pit_por_ano),
        "constraint_warnings": sorted(set(constraint_warnings)),
        "anos_sem_resiliencia": sorted(set(anos_sem_resiliencia)),
        "decisao_sem_resiliencia": decisao_sem_resiliencia,
    }


# ══════════════════════════════════════════════════════════════════════════════
# Componentes UI
# ══════════════════════════════════════════════════════════════════════════════

def _margem_pct(val: float, ref: float) -> float:
    # NaN/inf em val/ref (NaN não satisfaz ref<=0) propagaria p/ alpha_selic_medio
    if not (np.isfinite(val) and np.isfinite(ref)) or ref <= 0:
        return 0.0
    return (val / ref - 1) * 100


def _rotulo_validacao_pit(res: dict) -> str:
    """Rótulo de aprovação: nunca valida PIT com cobertura medida parcial."""
    cobertura = res.get("pit_coverage_validacao") or PITCoverage()
    return _pit_rotulo_resultado(cobertura, "Validação")["titulo"]


def _benjamini_hochberg(p_values: list[float]) -> list[float]:
    """Q-values BH para controlar falsos positivos entre segmentos."""
    if not p_values:
        return []
    clean = np.asarray([
        min(max(float(value), 0.0), 1.0) if np.isfinite(value) else 1.0
        for value in p_values
    ])
    order = np.argsort(clean)
    ranked = clean[order]
    m = len(clean)
    adjusted = ranked * m / np.arange(1, m + 1)
    adjusted = np.minimum.accumulate(adjusted[::-1])[::-1].clip(0.0, 1.0)
    out = np.empty(m, dtype=float)
    out[order] = adjusted
    return out.tolist()


def _status_seg(val_est: float, val_selic: float, val_ew: float,
                thr_selic: float, thr_ew: float) -> str:
    m_selic = _margem_pct(val_est, val_selic)
    m_ew    = _margem_pct(val_est, val_ew)
    if m_selic >= thr_selic and (val_ew <= 0 or m_ew >= thr_ew):
        return "✅ Aprovado"
    if m_selic >= 0:
        return "⚠️ Abaixo da margem"
    return "❌ Falhou vs Selic"


def _bloco_segmento(res: dict, df_set: pd.DataFrame,
                    thr_selic: float, thr_ew: float,
                    max_anos_lid: int) -> None:
    """Renderiza um bloco de resultado por segmento."""
    setor, sub, seg = res["setor"], res["subsetor"], res["segmento"]
    setor_html, sub_html, seg_html = (
        html.escape(str(setor)), html.escape(str(sub)), html.escape(str(seg))
    )
    val_est, val_selic, val_ew = res["val_est"], res["val_selic"], res["val_ew"]
    m_selic = _margem_pct(val_est, val_selic)
    m_ew    = _margem_pct(val_est, val_ew)

    st.markdown(
        f'<div class="pb3-seg-hdr">{setor_html} › {sub_html} › {seg_html}</div>'
        f'<div class="pb3-seg-sub">'
        f'{res["n_anos"]} anos analisados · {res["ano_inicio"]}–{res["ano_fim"]}'
        f'</div>',
        unsafe_allow_html=True,
    )
    cobertura_validacao = res.get("pit_coverage_validacao")
    if isinstance(cobertura_validacao, PITCoverage):
        # Este é o mesmo conjunto de decisões que alimenta o gate exibido no
        # segmento; portanto o card evita chamar de validação PIT aquilo que foi
        # só uma simulação do prazo legal.
        st.markdown(_pit_card_html(cobertura_validacao, "Validação"),
                    unsafe_allow_html=True)

    if val_est > 0:
        # HTML cru, não markdown: dentro do <div> o "**" saía literal na tela.
        sub_val = f"Valor final da estratégia: <strong>{html.escape(_fv(val_est))}</strong>"
        if val_selic > 0:
            sub_val += f" ({m_selic:+.1f}% vs Tesouro Selic)".replace(".", ",")
        if val_ew > 0:
            sub_val += f" · ({m_ew:+.1f}% vs Pesos Iguais)".replace(".", ",")
        st.markdown(f'<div class="pb3-seg-val">{sub_val}</div>', unsafe_allow_html=True)

    # Cards das empresas que já lideraram
    participantes = sorted(
        res["participacao"].items(), key=lambda x: x[1], reverse=True
    )
    if not participantes:
        st.caption("Sem histórico disponível para este segmento.")
        aviso_lacuna("Sem dados suficientes para reconstrução histórica.",
                     codigo="tela.portfolio_b3.segmento_sem_reconstrucao",
                     entidade=str(res.get("segmento") or ""))
        return

    ano_atual = pd.Timestamp.now().year
    cols = st.columns(min(len(participantes), 4), gap="small")
    for j, (tk, part) in enumerate(participantes[:4]):
        anos_lid = res["liderancas_hist"].get(tk, [])
        nome_row = df_set[df_set["ticker"] == tk]
        nome = nome_row["nome_empresa"].iloc[0][:24] if not nome_row.empty else tk
        n_lids  = len(anos_lid)
        anos_str = ", ".join(str(a) for a in sorted(anos_lid))
        ultimo  = res["ultimo_lid"].get(tk, 0)
        anos_desde = ano_atual - ultimo if ultimo else 99
        cor_part = _COR_POS if anos_desde <= max_anos_lid else _COR_NEU
        with cols[j % 4]:
            st.markdown(
                f'<div class="pb3-emp-card">'
                f'{company_logo_html(tk, _logo_url(tk), css_class="pb3-logo")}'
                f'<div class="pb3-emp-ticker">{tk}</div>'
                f'<div class="pb3-emp-nome">{nome}</div>'
                f'<div class="pb3-emp-hist">'
                f'{"{}x Líder: {}".format(n_lids, anos_str) if anos_lid else "Sem lideranças"}'
                f'</div>'
                f'<div class="pb3-emp-part" style="color:{cor_token(cor_part)};">'
                f'{part*100:.1f}% participação'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<hr style='margin:16px 0;border-color:var(--app-border);'>", unsafe_allow_html=True)


def _render_paineis_analiticos(
    resultados: list[dict],
    proximos_uniq: list[dict],
    df_precos_all: pd.DataFrame,
    *,
    rota_valor: bool = False,
) -> None:
    """Paineis analiticos leves, sem dependencias extras.

    Com ``rota_valor=True`` (carteira rota de valor, 28/11/2026), a régua do
    Patch 1 usa a nota da própria rota (``nota_rota`` de cada item) em vez
    do score do segmento, e os Patches 2 e 4 dizem que medem a estratégia de
    líder, não a rota.
    """
    if not proximos_uniq:
        return

    score_global = pd.DataFrame([row for r in resultados for row in r.get("score_rows", [])])
    lideres_global = pd.DataFrame([row for r in resultados for row in r.get("lideres_rows", [])])
    selecionados = {p["tk"] for p in proximos_uniq}

    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>", unsafe_allow_html=True)
    detalhe_tecnico("Painéis analíticos complementares do backtest.",
                    codigo="portfolio_b3.paineis_app1_nota")

    with st.expander("🧩 Patch 1 — Régua de Convicção", expanded=False):
        _notas_rv = pd.DataFrame([
            {"ticker": p["tk"], "Nota da rota": p.get("nota_rota"),
             "SETOR": p.get("setor"), "SEGMENTO": p.get("segmento")}
            for p in proximos_uniq if _finite(p.get("nota_rota"))
        ]) if rota_valor else pd.DataFrame()
        if rota_valor and _notas_rv.empty:
            aviso_lacuna("Régua de convicção indisponível: nenhuma empresa da "
                         "carteira tem nota da rota.",
                         codigo="tela.b3.regua_conviccao_rota_sem_nota")
        elif rota_valor:
            st.caption("Nota da rota de valor, de 0 a 100: 60% pela margem de "
                       "segurança e 40% pela folga de solvência.")
            _notas_rv = _notas_rv.sort_values(["Nota da rota", "ticker"],
                                              ascending=[False, True])
            fig = px.bar(
                _notas_rv, x="ticker", y="Nota da rota", color="Nota da rota",
                color_continuous_scale=["#FC5C7D", "#F6C90E", "#00C896"],
                hover_data=["SETOR", "SEGMENTO"],
            )
            fig.update_layout(**_plot_layout(320))
            fig.update_layout(coloraxis_showscale=False)
            st.plotly_chart(fig, width="stretch",
                            config={"displayModeBar": False}, key="pb3_patch1")
        elif score_global.empty:
            aviso_lacuna("Régua de convicção indisponível para esta execução.",
                         codigo="tela.b3.regua_conviccao_indisponivel")
        else:
            ultimo_ano = int(pd.to_numeric(score_global["Ano"], errors="coerce").max())
            df_ano = score_global[
                (score_global["Ano"] == ultimo_ano)
                & (score_global["ticker"].isin(selecionados))
            ].copy()
            if df_ano.empty:
                st.caption("Esta análise não está disponível no momento.")
                aviso_lacuna("Nenhum ticker selecionado encontrado no score mais recente.",
                             codigo="tela.portfolio_b3.regua_sem_ticker_no_score")
            else:
                smin = float(df_ano["Score_Ajustado"].min())
                smax = float(df_ano["Score_Ajustado"].max())
                df_ano["Convicção"] = (
                    (df_ano["Score_Ajustado"] - smin) / ((smax - smin) + 1e-9) * 100
                )
                df_ano = df_ano.sort_values(
                    ["Score_Ajustado", "ticker"], ascending=[False, True])
                # Escala literal de propósito: o Plotly desenha em canvas e
                # não resolve `var(--…)`. No tema claro quem converte é
                # `design/tema_canvas.py`, que precisa do valor resolvido.
                fig = px.bar(
                    df_ano, x="ticker", y="Convicção", color="Convicção",
                    color_continuous_scale=["#FC5C7D", "#F6C90E", "#00C896"],
                    hover_data=["SETOR", "SEGMENTO", "Score_Ajustado"],
                )
                fig.update_layout(**_plot_layout(320))
                fig.update_layout(coloraxis_showscale=False)
                st.plotly_chart(fig, width="stretch",
                                config={"displayModeBar": False}, key="pb3_patch1")

    with st.expander("🧩 Patch 2 — Dominância", expanded=False):
        if rota_valor:
            st.caption("Quantas vezes a empresa foi líder do segmento pela nota "
                       "do app. A rota de valor não exige isso; quem nunca foi "
                       "líder não aparece.")
        if lideres_global.empty:
            aviso_lacuna("Mapa de dominância indisponível para esta execução.",
                         codigo="tela.b3.mapa_dominancia_indisponivel")
        else:
            dom = (
                lideres_global[lideres_global["ticker"].isin(selecionados)]
                .groupby(["ticker", "SETOR", "SEGMENTO"], dropna=False)["Ano"]
                .agg(["count", lambda s: ", ".join(map(str, sorted(set(s.astype(int)))))]).reset_index()
            )
            dom.columns = ["Ticker", "Setor", "Segmento", "Anos como líder", "Anos"]
            dom = dom.sort_values("Anos como líder", ascending=False)
            st.dataframe(dom, width="stretch", hide_index=True)

    with st.expander("🧩 Patch 3 — Diversificação e Concentração", expanded=False):
        df_sel = pd.DataFrame(proximos_uniq)
        if df_sel.empty:
            aviso_lacuna("Diversificação indisponível.",
                         codigo="tela.b3.diversificacao_indisponivel")
        else:
            c1, c2 = st.columns(2)
            by_setor = df_sel["setor"].value_counts().reset_index()
            by_setor.columns = ["Setor", "Empresas"]
            fig_setor = px.bar(by_setor, x="Setor", y="Empresas", color="Setor")
            fig_setor.update_layout(**_plot_layout(320))
            fig_setor.update_layout(showlegend=False)
            c1.plotly_chart(fig_setor, width="stretch",
                            config={"displayModeBar": False}, key="pb3_patch3_setor")

            by_seg = df_sel["segmento"].value_counts().head(12).reset_index()
            by_seg.columns = ["Segmento", "Empresas"]
            fig_seg = px.bar(by_seg, x="Empresas", y="Segmento", orientation="h",
                             color="Empresas", color_continuous_scale="Teal")
            fig_seg.update_layout(**_plot_layout(320))
            fig_seg.update_layout(coloraxis_showscale=False)
            c2.plotly_chart(fig_seg, width="stretch",
                            config={"displayModeBar": False}, key="pb3_patch3_seg")

    with st.expander("🧩 Patch 4 — Benchmark do Segmento", expanded=False):
        if rota_valor:
            st.caption("Resultado medido da estratégia de líder no segmento de "
                       "cada empresa; não mede a rota de valor, que tem a "
                       "medição acima.")
        rows = []
        for p in proximos_uniq:
            rows.append({
                "Ticker": p["tk"],
                "Setor": p.get("setor"),
                "Segmento": p.get("segmento"),
                "Rank score": p.get("rank_score"),
                "Alfa vs Selic (%)": round(float(p.get("alpha_selic", 0.0)), 1),
                "Alfa vs Pesos Iguais (%)": round(float(p.get("alpha_ew", 0.0)), 1),
            })
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    with st.expander("🧩 Patch 5 — Qualidade das Empresas", expanded=False):
        _render_patch5_qualidade(proximos_uniq, df_precos_all)


def _finite(v: object) -> bool:
    try:
        return v is not None and np.isfinite(float(v))
    except Exception:
        return False


def _fmt_pct(v: object, signed: bool = False) -> str:
    if not _finite(v):
        return "-"
    val = float(v) * 100.0
    return f"{val:+.2f}%" if signed else f"{val:.2f}%"


def _fmt_growth(v: object) -> str:
    if not _finite(v):
        return "-"
    return f"{float(v) * 100.0:+.2f}%"


def _fmt_ratio(v: object) -> str:
    if not _finite(v):
        return "-"
    return f"{float(v):.2f}x"


def _ratio_to_fraction(s: pd.Series, col: str) -> pd.Series:
    vals = pd.to_numeric(s, errors="coerce").dropna()
    if vals.empty:
        return vals
    if col.upper() in {"ROIC", "ROE", "ROA", "DY", "PAYOUT"}:
        med = float(vals.abs().median())
        if np.isfinite(med) and med > 1.0:
            vals = vals / 100.0
    return vals


def _valid_dy(v: object) -> bool:
    try:
        x = float(v)
        return np.isfinite(x) and 0 < x <= 0.50
    except Exception:
        return False


def _mean_last_years(df: pd.DataFrame, col: str, years: int = 5) -> float:
    if df is None or df.empty or col not in df.columns:
        return np.nan
    d = df.copy()
    if "Data" in d.columns:
        d["Data"] = pd.to_datetime(d["Data"], errors="coerce")
        d = d.dropna(subset=["Data"]).sort_values("Data")
        d["Ano"] = d["Data"].dt.year
        vals = _ratio_to_fraction(d[col], col)
        d = d.loc[vals.index].copy()
        d[col] = vals
        by_year = d.groupby("Ano")[col].mean().dropna().tail(years)
        return float(by_year.mean()) if not by_year.empty else np.nan
    vals = _ratio_to_fraction(d[col], col).tail(years)
    return float(vals.mean()) if not vals.empty else np.nan


def _annual_series(df: pd.DataFrame, col: str) -> pd.Series:
    if df is None or df.empty or "Data" not in df.columns or col not in df.columns:
        return pd.Series(dtype=float)
    d = df[["Data", col]].copy()
    d["Data"] = pd.to_datetime(d["Data"], errors="coerce")
    d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d.dropna(subset=["Data", col])
    if d.empty:
        return pd.Series(dtype=float)
    d["Ano"] = d["Data"].dt.year
    return d.groupby("Ano")[col].sum().dropna().sort_index()


def _first_annual_series(df: pd.DataFrame, cols: tuple[str, ...]) -> pd.Series:
    for col in cols:
        s = _annual_series(df, col)
        if not s.empty:
            return s
    return pd.Series(dtype=float)


def _avisar_proventos_velhos(dre_batch: dict) -> None:
    """A resposta da brapi que parou de renovar entra na fila de Restrições.

    O crescimento dos dividendos do Patch 5 sai da coluna ``Dividendos`` de
    ``load_demonstracoes_batch``; o ticker que a brapi deixou de renovar segue
    nela com o valor antigo. O mesmo aviso da Análise de Empresa.
    """
    for tk, msg in fotos_velhas(dre_batch):
        aviso_lacuna(msg, codigo="tela.portfolio_b3.proventos_foto_velha", entidade=tk)


def _growth_from_annual(s: pd.Series) -> float:
    vals = pd.to_numeric(s, errors="coerce").dropna()
    vals = vals[vals > 0].tail(6)
    if len(vals) < 3:
        return np.nan
    x = np.arange(len(vals), dtype=float)
    y = np.log(vals.astype(float).to_numpy())
    slope = float(np.polyfit(x, y, 1)[0])
    return float(np.exp(slope) - 1.0)


def _latest_debt_ratio(df: pd.DataFrame) -> tuple[float, str]:
    if df is None or df.empty or "Data" not in df.columns or "Divida_Liquida" not in df.columns:
        return np.nan, "Dívida Líq./EBITDA"
    denom = "EBITDA" if "EBITDA" in df.columns else ("EBIT" if "EBIT" in df.columns else "")
    if not denom:
        return np.nan, "Dívida Líq./EBITDA"
    d = df[["Data", "Divida_Liquida", denom]].copy()
    d["Data"] = pd.to_datetime(d["Data"], errors="coerce")
    d["Divida_Liquida"] = pd.to_numeric(d["Divida_Liquida"], errors="coerce")
    d[denom] = pd.to_numeric(d[denom], errors="coerce")
    d = d.dropna().sort_values("Data")
    if d.empty or float(d[denom].iloc[-1]) == 0:
        return np.nan, "Dívida Líq./EBITDA"
    label = "Dívida Líq./EBITDA" if denom == "EBITDA" else "Dívida Líq./EBIT"
    return float(d["Divida_Liquida"].iloc[-1] / d[denom].iloc[-1]), label


def _price_metrics(precos: pd.DataFrame, ticker: str) -> dict[str, float]:
    if precos is None or precos.empty or ticker not in precos.columns:
        return {"ret_12m": np.nan, "price_growth_5y": np.nan, "vol_12m": np.nan, "max_drop_5y": np.nan}
    # A-122: preço <= 0 não é preço. O loader já filtra na origem; aqui a
    # guarda cobre o caminho de fallback (yfinance ao vivo) e impede queda
    # máxima de -2.638% ou volatilidade de 361% chegarem à tela.
    s = pd.to_numeric(precos[ticker], errors="coerce")
    s = s[s > 0].dropna()
    if s.empty:
        return {"ret_12m": np.nan, "price_growth_5y": np.nan, "vol_12m": np.nan, "max_drop_5y": np.nan}
    s.index = pd.to_datetime(s.index, errors="coerce")
    s = s[~s.index.isna()].sort_index()
    if len(s) < 2:
        return {"ret_12m": np.nan, "price_growth_5y": np.nan, "vol_12m": np.nan, "max_drop_5y": np.nan}

    ret_12m = np.nan
    # A-120: `tail(12)` pega as 12 ultimas OBSERVACOES, nao os 12 ultimos MESES.
    # Com buraco na serie a janela estica e o numero continua rotulado "12m".
    # Medido em 24/08/2026 no painel real da B3: 7 de 1.087 tickers (0,6%),
    # mas FSTU11 exibia 76 MESES como "retorno 12m" (-56%) e PSVM11, 33 meses.
    # Recortar por DATA resolve; a exigencia de 2 pontos continua valendo.
    # O corte por data resolve a janela esticada; falta o lado oposto: uma
    # serie que so tem 2 pontos cobrindo 1 mes daria um retorno MENSAL rotulado
    # "12m" (PSVM11, +10%). Exigimos que a janela cubra ao menos 10 meses --
    # abaixo disso o numero nao existe, e "nao ha 12 meses de historico" e uma
    # resposta melhor do que um retorno curto com rotulo errado.
    janela_12 = s[s.index >= s.index[-1] - pd.DateOffset(months=12)]
    if len(janela_12) >= 2 and float(janela_12.iloc[0]) > 0:
        _span = (janela_12.index[-1].to_period("M")
                 - janela_12.index[0].to_period("M")).n
        if _span >= 10:
            ret_12m = float(janela_12.iloc[-1] / janela_12.iloc[0] - 1.0)

    rets = s.pct_change().dropna().tail(12)
    vol_12m = float(rets.std() * np.sqrt(12)) if len(rets) >= 3 else np.nan

    janela_5 = s.tail(60)
    price_growth_5y = np.nan
    if len(janela_5) >= 24:
        vals = janela_5[janela_5 > 0]
        x = np.arange(len(vals), dtype=float)
        if len(vals) >= 24:
            slope = float(np.polyfit(x, np.log(vals.astype(float).to_numpy()), 1)[0])
            price_growth_5y = float(np.exp(slope * 12.0) - 1.0)

    max_drop_5y = np.nan
    if len(janela_5) >= 2:
        peak = janela_5.cummax()
        dd = janela_5 / peak - 1.0
        max_drop_5y = float(dd.min())

    return {
        "ret_12m": ret_12m,
        "price_growth_5y": price_growth_5y,
        "vol_12m": vol_12m,
        "max_drop_5y": max_drop_5y,
    }


def _quality_card(label: str, value: str, note: str, cls: str) -> str:
    return (
        f'<div class="cf-card {cls}">'
        f'<div class="cf-card-label">{label}</div>'
        f'<div class="cf-card-value">{value}</div>'
        f'<div class="cf-card-extra">{note}</div>'
        f'</div>'
    )


def _pos_class(v: object) -> str:
    if not _finite(v):
        return "cf-card-ratio"
    return "cf-card-good" if float(v) >= 0 else "cf-card-bad"


def _render_patch5_qualidade(proximos_uniq: list[dict], df_precos_all: pd.DataFrame) -> None:
    if not proximos_uniq:
        st.caption("Esta análise não está disponível no momento.")
        aviso_lacuna("Sem líderes finais para exibir no Patch 5.",
                     codigo="tela.portfolio_b3.patch5_sem_lideres")
        return

    st.markdown(
        """
        <style>
        .cf-header{display:flex;justify-content:space-between;gap:16px;align-items:flex-start;margin:4px 0 22px;}
        .cf-title{font-size:2rem;font-weight:900;line-height:1.1;margin:0;color:var(--app-text);}
        .cf-subtitle{font-size:.88rem;color:var(--app-muted);margin:10px 0 0;}
        .cf-pill{border:1px solid var(--app-border);background:var(--app-surface-raised);border-radius:999px;padding:8px 14px;color:var(--app-muted);font-size:.78rem;font-weight:700;white-space:nowrap;}
        .cf-rank{font-size:.86rem;color:var(--app-muted);margin:20px 0 2px;}
        .cf-name{font-size:1.35rem;font-weight:900;color:var(--app-text);margin-bottom:10px;}
        .cf-card{border-radius:18px;padding:18px 20px;min-height:122px;margin-bottom:12px;border:1px solid var(--app-border);background:var(--app-surface-raised);}
        .cf-card-label{font-size:.70rem;letter-spacing:.12em;text-transform:uppercase;color:var(--app-muted);font-weight:800;margin-bottom:12px;}
        .cf-card-value{font-size:1.75rem;line-height:1;font-weight:900;color:var(--app-text);margin-bottom:10px;}
        .cf-card-extra{font-size:.78rem;color:var(--app-muted);line-height:1.35;}
        .cf-card-income{background:color-mix(in srgb, var(--app-info) 12%, transparent);border-color:color-mix(in srgb, var(--app-info) 35%, transparent);}
        .cf-card-yield{background:color-mix(in srgb, var(--app-warning) 14%, transparent);border-color:color-mix(in srgb, var(--app-warning) 35%, transparent);}
        .cf-card-good{background:color-mix(in srgb, var(--app-primary) 12%, transparent);border-color:color-mix(in srgb, var(--app-primary) 35%, transparent);}
        .cf-card-bad{background:color-mix(in srgb, var(--app-danger) 12%, transparent);border-color:color-mix(in srgb, var(--app-danger) 32%, transparent);}
        .cf-card-ratio{background:var(--app-surface-raised);border-color:var(--app-border);}
        @media(max-width:700px){.cf-header{display:block}.cf-pill{display:inline-block;margin-top:12px}.cf-title{font-size:1.55rem}.cf-card-value{font-size:1.45rem}}
        </style>
        """,
        unsafe_allow_html=True,
    )

    tickers = list(dict.fromkeys([str(p.get("tk", "")).strip().upper() for p in proximos_uniq if p.get("tk")]))
    nomes = {str(p.get("tk", "")).strip().upper(): p.get("nome") or p.get("tk") for p in proximos_uniq}
    if not tickers:
        st.caption("Esta análise não está disponível no momento.")
        aviso_lacuna("Patch 5 indisponível: tickers inválidos.",
                     codigo="tela.portfolio_b3.patch5_tickers_invalidos")
        return

    with st.spinner("Carregando indicadores do Patch 5..."):
        mult_batch = _db.load_multiplos_historico_batch(tuple(tickers))
        dre_batch = _db.load_demonstracoes_batch(tuple(tickers))
    _avisar_proventos_velhos(dre_batch)

    # A-125: o indice de confianca de dados nao tinha consumidor nenhum desde
    # que a pagina "Saude dos Dados" saiu (a7bbe35). Aqui ele fala sobre os
    # tickers que o usuario esta prestes a comprar -- o unico lugar onde
    # muda decisao. Falha de banco nunca derruba a secao.
    try:
        from core.data_confidence import alerta_confianca, compute_confidence
        _alerta = alerta_confianca(compute_confidence(tickers=tickers))
    except Exception:  # noqa: BLE001 - diagnostico nao pode quebrar a tela
        _alerta = None
    if _alerta:
        aviso_lacuna(str(_alerta), codigo="tela.portfolio_b3.patch5_confianca_dados")

    st.markdown(
        """
        <div class="cf-header">
          <div>
            <div class="cf-title">🏢 Patch 5 • Qualidade das Empresas</div>
            <div class="cf-subtitle">Indicadores a partir do <strong>Supabase</strong> (financeiros e múltiplos) com fallback para <strong>yfinance</strong> (preços).</div>
          </div>
          <div><span class="cf-pill">Janela: 5 anos (quando houver)</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    rows: list[dict] = []
    for tk in tickers:
        df_mult = mult_batch.get(tk, pd.DataFrame())
        df_fin = dre_batch.get(tk, pd.DataFrame())
        pm = _price_metrics(df_precos_all, tk)

        roic = _mean_last_years(df_mult, "ROIC")
        rec_growth = _growth_from_annual(_annual_series(df_fin, "Receita_Liquida"))
        lucro_growth = _growth_from_annual(_annual_series(df_fin, "Lucro_Liquido"))
        div_growth = _growth_from_annual(_first_annual_series(
            df_fin,
            (
                "Dividendos", "Dividendos_Pagos", "Dividendos_e_JCP",
                "JCP", "Proventos", "Dividendos_Distribuidos",
            ),
        ))
        debt_ratio, debt_label = _latest_debt_ratio(df_fin)

        # ── DY: prioridade 5 anos; fallback 12 meses ─────────────────────
        dy = np.nan
        dy_label = "DY médio (5a)"
        fonte_dividendos = "—"
        tk_up = tk.strip().upper().replace(".SA", "")

        # 1. Média 5 anos — banco de dados
        dy_db = _mean_last_years(df_mult, "DY")
        if _valid_dy(dy_db):
            dy, fonte_dividendos, dy_label = float(dy_db), "DB (média 5a)", "DY médio (5a)"

        # 2. Média até 5 anos calculada via yfinance
        #    dividendos anuais (yf) / preço de final de ano (matriz de preços)
        if not _valid_dy(dy):
            df_divs_yf = _yf_dividendos_anuais(tk)
            if not df_divs_yf.empty and not df_precos_all.empty and tk_up in df_precos_all.columns:
                dy_anos: list[float] = []
                for _, dr in df_divs_yf.tail(5).iterrows():
                    try:
                        ano_div  = int(pd.Timestamp(dr["Data"]).year)
                        div_anual = float(dr["Dividendos"])
                    except Exception:
                        continue
                    if div_anual <= 0 or div_anual > _DIV_POR_ACAO_MAX * 12:
                        continue
                    mask = df_precos_all.index.year == ano_div
                    px_s = df_precos_all.loc[mask, tk_up].dropna()
                    if px_s.empty:
                        continue
                    px = float(px_s.iloc[-1])
                    if px > 0:
                        dy_a = div_anual / px
                        if 0 < dy_a <= 1.0:
                            dy_anos.append(dy_a)
                if dy_anos:
                    n = len(dy_anos)
                    dy = float(np.mean(dy_anos))
                    fonte_dividendos = f"YF (média {n}a)"
                    dy_label = f"DY médio ({n}a)"

        # 3. yfinance .info (trailing 12m — menos preciso)
        if not _valid_dy(dy):
            dy_yf = _yf_multiplos_dividendos(tk).get("DY")
            if _valid_dy(dy_yf):
                dy, fonte_dividendos, dy_label = float(dy_yf), "YF .info", "DY trailing (12m)"

        # 4. Trailing 12m calculado: soma dividendos / último preço
        if not _valid_dy(dy):
            trail12 = _yf_trailing12m_divs(tk)
            if trail12 > 0:
                px_last = np.nan
                s_px = df_precos_all[tk_up].dropna() if (not df_precos_all.empty and tk_up in df_precos_all.columns) else pd.Series(dtype=float)
                if not s_px.empty:
                    px_last = float(s_px.iloc[-1])
                if np.isfinite(px_last) and px_last > 0:
                    dy_calc = trail12 / px_last
                    if _valid_dy(dy_calc):
                        dy, fonte_dividendos, dy_label = dy_calc, "YF (calculado)", "DY trailing (12m)"

        # 5. Último valor pontual do banco (sem média)
        if not _valid_dy(dy) and df_mult is not None and not df_mult.empty and "DY" in df_mult.columns:
            vals_dy = _ratio_to_fraction(pd.to_numeric(df_mult["DY"], errors="coerce").dropna(), "DY")
            if not vals_dy.empty:
                last_dy = float(vals_dy.iloc[-1])
                if _valid_dy(last_dy):
                    dy, fonte_dividendos, dy_label = last_dy, "DB (último)", "DY (último disp.)"

        if not _finite(div_growth):
            df_div_yf = _yf_dividendos_anuais(tk)
            if not df_div_yf.empty:
                div_growth_yf = _growth_from_annual(_annual_series(df_div_yf, "Dividendos"))
                if _finite(div_growth_yf):
                    div_growth = div_growth_yf
                    if fonte_dividendos == "—":
                        fonte_dividendos = "YF"

        rows.append({
            "ticker": tk,
            "nome": nomes.get(tk, tk),
            "roic": roic,
            "dy": dy,
            "dy_label": dy_label,
            "div_growth": div_growth,
            "fonte_dividendos": fonte_dividendos,
            "debt_ratio": debt_ratio,
            "debt_label": debt_label,
            "rec_growth": rec_growth,
            "lucro_growth": lucro_growth,
            **pm,
        })

    dfm = pd.DataFrame(rows)
    if dfm.empty:
        aviso_lacuna("Sem dados suficientes para exibir o Patch 5.",
                     codigo="tela.b3.patch5_sem_dados")
        return

    def _pct_rank(col: str, invert: bool = False) -> pd.Series:
        pct = pd.to_numeric(dfm[col], errors="coerce").rank(pct=True)
        return 1.0 - pct if invert else pct

    dfm["_ord"] = (
        _pct_rank("roic") * .18
        + _pct_rank("dy") * .14
        + _pct_rank("div_growth") * .10
        + _pct_rank("rec_growth") * .12
        + _pct_rank("lucro_growth") * .12
        + _pct_rank("ret_12m") * .10
        + _pct_rank("price_growth_5y") * .08
        + _pct_rank("debt_ratio", invert=True) * .10
        + _pct_rank("vol_12m", invert=True) * .08
        + _pct_rank("max_drop_5y") * .08
    ).fillna(-1.0)
    dfm = dfm.sort_values(["_ord", "ticker"], ascending=[False, True]).reset_index(drop=True)

    for idx, row in dfm.iterrows():
        rank = idx + 1
        medal = "🥇" if rank == 1 else ("🥈" if rank == 2 else ("🥉" if rank == 3 else "🏅"))
        st.markdown(
            f'<div class="cf-rank">{medal} <strong>#{rank}</strong></div>'
            f'<div class="cf-name">{row["ticker"]} — {row["nome"]}</div>',
            unsafe_allow_html=True,
        )

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(_quality_card("ROIC médio (5a)", _fmt_pct(row["roic"]), "Eficiência do capital (média 5 anos).", "cf-card-income"), unsafe_allow_html=True)
        fonte_div = str(row.get("fonte_dividendos") or "—")
        dy_lbl    = str(row.get("dy_label") or "DY médio (5a)")
        c2.markdown(_quality_card(dy_lbl, _fmt_pct(row["dy"]), "Dividend Yield.", "cf-card-yield"), unsafe_allow_html=True)
        c3.markdown(_quality_card("Cresc. anual dividendos (5a)", _fmt_growth(row["div_growth"]), "Tendência robusta dos dividendos.", _pos_class(row["div_growth"])), unsafe_allow_html=True)
        c4.markdown(_quality_card(str(row["debt_label"]), _fmt_ratio(row["debt_ratio"]), "Último disponível.", "cf-card-ratio"), unsafe_allow_html=True)

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(_quality_card("Cresc. anual receita (5a)", _fmt_growth(row["rec_growth"]), "Taxa anualizada implícita da tendência robusta da receita.", _pos_class(row["rec_growth"])), unsafe_allow_html=True)
        c2.markdown(_quality_card("Cresc. anual lucro (5a)", _fmt_growth(row["lucro_growth"]), "Taxa anualizada implícita da tendência robusta do lucro.", _pos_class(row["lucro_growth"])), unsafe_allow_html=True)
        c3.markdown(_quality_card("Valorização do preço (12m)", _fmt_pct(row["ret_12m"], signed=True), "Retorno do preço em ~12 meses.", _pos_class(row["ret_12m"])), unsafe_allow_html=True)
        c4.markdown(_quality_card("Cresc. anual preço (5a)", _fmt_growth(row["price_growth_5y"]), "Taxa anualizada implícita da tendência robusta do preço.", _pos_class(row["price_growth_5y"])), unsafe_allow_html=True)

        c1, c2, c3 = st.columns(3)
        c1.markdown(_quality_card("Volatilidade (12m, a.a.)", _fmt_pct(row["vol_12m"]), "Desvio padrão anualizado do preço.", "cf-card-ratio"), unsafe_allow_html=True)
        c2.markdown(_quality_card("Máxima queda (5a)", _fmt_pct(row["max_drop_5y"], signed=True), "Pior queda do preço no período.", "cf-card-ratio"), unsafe_allow_html=True)
        detalhe_tecnico(
            f"Fonte: DB + YF — Supabase (primário) + yfinance (fallback); "
            f"dividendos: {fonte_div}.",
            codigo="portfolio_b3.patch5_fonte", entidade=str(row["ticker"]))

        st.markdown("<hr style='border:0;border-top:1px solid var(--app-border);margin: 8px 0 18px;'>", unsafe_allow_html=True)

    detalhe_tecnico(
        "Notas: crescimento usa inclinação log-linear anualizada quando há dados suficientes. "
        "Preço, volatilidade e máxima queda usam a matriz de preços baixada para a criação do portfólio.",
        codigo="portfolio_b3.patch5_notas")


# ══════════════════════════════════════════════════════════════════════════════
# PERFIS PRÉ-CONFIGURADOS — protegem contra calibragem que degrada a carteira
# ══════════════════════════════════════════════════════════════════════════════

def _render_perfil_configuracao() -> None:
    """Perfis medidos + alerta quando a configuração tem custo conhecido.

    A aba tem ~20 parâmetros; alguns degradam a carteira sem sinal visível. Os
    perfis vêm da varredura automatizada sobre o universo real, não de gosto —
    cada um declara a evidência que o sustenta (core/b3_portfolio_presets.py).
    """
    from core.b3_portfolio_presets import (
        PERSONALIZADO,
        PRESETS,
        RECOMENDADO,
        avaliar_configuracao,
        identificar_perfil,
    )

    def _aplicar(nome: str):
        def _cb():
            for chave, valor in PRESETS[nome].valores.items():
                st.session_state[chave] = valor
        return _cb

    # Estado ATUAL dos controles (não o do perfil escolhido no seletor).
    atual = {chave: st.session_state.get(chave)
             for preset_item in PRESETS.values() for chave in preset_item.valores}
    ativo = identificar_perfil(atual)
    alertas = avaliar_configuracao(atual)

    _ok = ativo != PERSONALIZADO and not alertas
    _cor = "#00C896" if _ok else ("#F6C90E" if alertas else "#4A9EFF")
    _tok = cor_token(_cor)
    _selo = ativo if ativo != PERSONALIZADO else "Personalizada"
    st.markdown(
        f'<div style="display:flex;align-items:center;gap:10px;'
        f'margin:4px 0 10px;">'
        f'<span style="font-size:0.78rem;font-weight:700;color:var(--app-text);">'
        f'Perfil de configuração</span>'
        f'<span style="font-size:0.66rem;font-weight:700;letter-spacing:.04em;'
        f'color:{_tok};border:1px solid color-mix(in srgb, {_tok} 33%, transparent);'
        f'background:color-mix(in srgb, {_tok} 8%, transparent);'
        f'border-radius:999px;padding:2px 9px;">Em uso · {html.escape(_selo)}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    col_sel, col_btn = st.columns([3, 1], vertical_alignment="bottom")
    escolhido = col_sel.selectbox(
        # Rótulo COLAPSADO, não removido: o título visível é o markdown acima,
        # mas leitor de tela precisa do nome do controle.
        "Perfil de configuração", list(PRESETS), key="pb3_perfil_escolha",
        label_visibility="collapsed",
        help="Combinações cujo efeito foi MEDIDO no universo real. Aplicar um "
             "perfil sobrescreve os parâmetros avançados; depois disso você "
             "pode ajustar o que quiser — o app avisa se a alteração tiver "
             "custo conhecido.",
    )
    col_btn.button("Aplicar perfil", key="pb3_aplicar_perfil",
                   on_click=_aplicar(escolhido), width="stretch")

    preset = PRESETS[escolhido]
    # O resumo do perfil saiu da tela: o selo acima já nomeia a configuração
    # ativa, e a justificativa mora no expander de evidência logo abaixo, onde
    # vem acompanhada dos números que a sustentam.
    for evidencia in preset.evidencias:
        detalhe_tecnico(str(evidencia), codigo="portfolio_b3.perfil_evidencia",
                        entidade=str(escolhido))
    if preset.ressalva:
        detalhe_tecnico(str(preset.ressalva), codigo="portfolio_b3.perfil_ressalva",
                        entidade=str(escolhido))

    if ativo == PERSONALIZADO:
        st.caption(
            "Os controles não correspondem a nenhum perfil medido. Para voltar "
            f"ao padrão, escolha “{RECOMENDADO}” e clique em Aplicar perfil.")
    for alerta in alertas:
        st.warning(alerta, icon="⚠️")


def _semear_perfil_padrao() -> None:
    """Primeira carga já vem no perfil recomendado, não nos defaults dos widgets.

    Antes, cada controle nascia com o próprio default e a combinação inicial não
    correspondia a nenhum perfil medido — o usuário via "Personalizada" sem ter
    mexido em nada, e rodava a carteira com valores que ninguém verificou. O
    caso mais caro era o piso de liquidez, cujo default (R$ 1 mi) elimina uma
    empresa de saúde limpa.

    ``setdefault`` e não atribuição: semear é para a PRIMEIRA carga. Sobrescrever
    a cada rerun desfaria qualquer ajuste que o usuário fizesse.
    """
    from core.b3_portfolio_presets import PRESETS, RECOMENDADO

    for chave, valor in PRESETS[RECOMENDADO].valores.items():
        if chave not in st.session_state:
            st.session_state[chave] = valor


# ══════════════════════════════════════════════════════════════════════════════
# SAÚDE DAS SELECIONADAS — cruzamento entre a rota de segmentos e a de valor
# ══════════════════════════════════════════════════════════════════════════════

def _render_resiliencia_medida(tickers: list[str], df_set: pd.DataFrame) -> None:
    """Como cada selecionada se comportou nas recessões de 2015-16 e 2020.

    Exibe, não decide. O teto de cíclicos continua na taxonomia setorial porque
    são só duas recessões e a de 2020 teve formato atípico — favoreceu
    exportador. Medido por setor em 30/07/2026, Materiais Básicos (0,89) sairia
    MAIS resiliente que Utilidade Pública (0,87), e deixar isso reclassificar
    afrouxaria justamente a proteção contra concentração em commodity.
    """
    from core.b3_cycle_evidence import (
        FRAGIL,
        RESILIENTE,
        Resiliencia,
        classificar_resiliencia,
        divergencias_de_ciclo,
    )
    from core.b3_holdings_health import classify_cycle

    try:
        bruto = _db.load_resiliencia_ciclo()
    except Exception:
        return
    if not bruto:
        return

    medidas = {
        t: Resiliencia(t, d["razao"], d["margem_normal"], d["margem_crise"],
                       d["anos"], classificar_resiliencia(d["razao"], d["anos"]))
        for t, d in bruto.items()
    }
    presentes = [t for t in tickers if t in medidas and medidas[t].confiavel]
    if not presentes:
        return

    mapa_setor: dict[str, str] = {}
    if df_set is not None and not df_set.empty and "SETOR" in df_set.columns:
        _ctk = "ticker" if "ticker" in df_set.columns else "Ticker"
        if _ctk in df_set.columns:
            mapa_setor = {str(r[_ctk]).upper(): str(r["SETOR"] or "")
                          for _, r in df_set.iterrows()}

    with st.expander("📉 Como se comportaram nas recessões (2015-16 e 2020)",
                     expanded=False):
        st.caption(
            "Margem operacional mediana nos anos de recessão, dividida pela dos "
            "anos normais, no histórico da própria empresa. Acima de 1,00, a "
            "margem SUBIU na crise."
        )
        detalhe_tecnico(
            "Isto informa e não altera o teto de cíclicos: são duas recessões, e "
            "a de 2020 favoreceu exportador — por ela, commodity mediria como mais "
            "defensiva que saneamento.",
            codigo="portfolio_b3.resiliencia_limitacao")
        linhas = []
        for t in sorted(presentes, key=lambda x: -medidas[x].razao):
            m = medidas[t]
            rotulo = {RESILIENTE: "🟢 segurou", FRAGIL: "🔴 desabou"}.get(
                m.classe, "🟡 intermediária")
            linhas.append({
                "Ticker": t,
                "Setor (taxonomia)": classify_cycle(mapa_setor.get(t)),
                "Margem normal": f"{m.margem_normal:.1%}",
                "Margem na crise": f"{m.margem_crise:.1%}",
                "Resiliência": f"{m.razao:.2f}",
                "Leitura": rotulo,
            })
        st.dataframe(pd.DataFrame(linhas), hide_index=True,
                     width="stretch")

        tax = {t: classify_cycle(mapa_setor.get(t)) for t in presentes}
        for tk, classe, m in divergencias_de_ciclo(tax, medidas):
            st.info(
                f"**{tk}** é {classe} pela taxonomia da B3, mas segurou a margem "
                f"na crise ({m.razao:.2f}).",
                icon="🔎")
            detalhe_tecnico(
                "O teto de cíclicos continua tratando como cíclica — evidência de "
                "duas recessões não derruba estrutura, mas vale saber ao julgar a "
                "concentração.",
                codigo="portfolio_b3.resiliencia_divergencia_ciclo", entidade=str(tk))


def _render_saude_da_carteira(tickers: list[str], df_mult_todos: pd.DataFrame,
                              df_set: pd.DataFrame, taxa_selic_aa: float,
                              pesos: dict[str, float] | None = None) -> None:
    """Alerta sobre as empresas que a carteira REALMENTE escolheu.

    Lacuna encontrada em 27/07/2026: a rota de segmentos aprovava um nome que a
    rota de valor — na mesma tela — classificava como armadilha potencial
    (payout de 318%, endividamento 3,2×), e nada avisava. Os gates existentes
    são de SEGMENTO (margem vs Selic, resiliência dos líderes históricos) ou de
    score; nenhum olhava solvência e dividendo da empresa escolhida.
    """
    from core.b3_holdings_health import ATENCAO, CRITICO, check_portfolio

    if not tickers or df_mult_todos is None or df_mult_todos.empty:
        return

    mapa_setor: dict[str, str] = {}
    if df_set is not None and not df_set.empty:
        _col_tk = ("ticker" if "ticker" in df_set.columns
                   else ("Ticker" if "Ticker" in df_set.columns else None))
        if _col_tk and "SETOR" in df_set.columns:
            mapa_setor = {str(r[_col_tk]).upper(): r["SETOR"]
                          for _, r in df_set.iterrows()}

    saude = check_portfolio(df_mult_todos, list(tickers), mapa_setor,
                            selic=float(taxa_selic_aa), pesos=pesos)
    if not saude.holdings:
        return

    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr("🩺 Saúde das empresas selecionadas")
    st.caption(
        "Verificação da EMPRESA escolhida: dívida que cabe no caixa, dividendo "
        "que se sustenta e retorno acima da renda fixa. O resultado é "
        "comparado com o veredito da rota de valor. Os outros filtros da "
        "carteira julgam o segmento, não a empresa."
    )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        card_metrica("Críticos", str(len(saude.criticos)))
    with k2:
        card_metrica("Atenção", str(len(saude.atencao)))
    with k3:
        # O rótulo diz a BASE porque o teto de ciclo limita peso: sem isso, um
        # card em contagem e um teto em peso são grandezas diferentes exibidas
        # como se fossem a mesma.
        card_metrica(f"Cíclicos ({saude.base_medida})", f"{saude.pct_ciclico:.0%}")
    with k4:
        card_metrica(
            f"Decisão de governo ({saude.base_medida})",
            f"{saude.pct_regulado:.0%}",
            positivo=(False if saude.pct_regulado >= 0.30 else None),
            ajuda="Peso cuja receita ou preço depende de agência reguladora ou "
                  "de controlador estatal. Nenhum indicador contábil desta tela "
                  "mede esse risco.",
        )

    for alerta in saude.alertas:
        st.warning(alerta, icon="⚠️")

    _render_resiliencia_medida([h.ticker for h in saude.holdings], df_set)

    for holding in saude.holdings:
        if holding.nivel == CRITICO:
            st.error(f"**{holding.ticker}** — {holding.resumo}", icon="🚨")
        elif holding.nivel == ATENCAO:
            st.warning(f"**{holding.ticker}** — {holding.resumo}", icon="⚠️")

    if not saude.criticos and not saude.atencao and not saude.alertas:
        st.success("Nenhum alerta de solvência, dividendo ou concentração.",
                   icon="✅")
    else:
        st.caption(
            "Estes alertas NÃO tiram ativos sozinhos: a decisão é sua. Eles "
            "mostram a diferença entre as duas rotas no lugar onde você decide, "
            "e não numa seção separada."
        )


# ══════════════════════════════════════════════════════════════════════════════
# EVIDÊNCIA NO UNIVERSO — o teste que tem amplitude
# ══════════════════════════════════════════════════════════════════════════════

def _render_evidencia_universo(resultados: list[dict]) -> None:
    """Um teste com N>300 no lugar de 78 testes com mediana de 3 empresas.

    O Rank-IC por segmento responde "este segmento tem sinal?" — pergunta que a
    amostra brasileira não sustenta. Aqui a pergunta é "o meu score ordena
    vencedores acima de perdedores no mercado?", que a mesma base responde com
    amplitude real. As estimativas por segmento aparecem encolhidas em direção
    ao universo, na medida da incerteza de cada uma.
    """
    from core.b3_evidence import A_FAVOR, CONTRA
    from core.b3_pooled_evidence import (
        SegmentSample,
        pooled_yearly_ics,
        shrink_segment_estimates,
        universe_evidence,
    )
    from core.glossario import (
        EFEITO_MINIMO_DETECTAVEL_AJUDA,
        ajuda_rank_ic,
        faixa_rank_ic,
        leitura_rank_ic,
    )

    todos_pares: list[tuple] = []
    for res in resultados:
        todos_pares.extend(res.get("ic_pairs") or [])
    if not todos_pares:
        return

    ics_universo = pooled_yearly_ics(todos_pares)
    n_medio = (len(todos_pares) / len(ics_universo)) if ics_universo else 0.0
    evidencia = universe_evidence(ics_universo, n_medio_ativos=n_medio)

    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr("🔬 Evidência no universo — o teste com amplitude")
    detalhe_tecnico(
        "Testar cada segmento isoladamente é inviável na B3: a mediana é de 3 "
        "empresas por segmento. Este teste agrupa TODAS as empresas de cada ano "
        "num único Rank-IC — mesma base, amplitude real, sem multiplicidade a "
        "corrigir.",
        codigo="portfolio_b3.evidencia_universo_metodo")

    icone = {A_FAVOR: "✅", CONTRA: "❌"}.get(evidencia.estado, "🟡")
    _ic_ok = np.isfinite(evidencia.ic_medio)
    _faixa = faixa_rank_ic(evidencia.ic_medio) if _ic_ok else None
    st.caption(
        "Pergunta deste bloco: **a ordem que o score dá às empresas prevê a "
        "ordem dos retornos do ano seguinte?** Em cada ano, as empresas são "
        "ordenadas pelo score e, depois, pelo retorno que tiveram. O Rank-IC é "
        "a correlação entre as duas ordens (−1 a +1, 0 = ordem aleatória)."
    )
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        card_metrica("Rank-IC do universo",
                     f"{evidencia.ic_medio:+.3f}" if _ic_ok else "—",
                     delta=(f"ordenação {_faixa[0]}" if _faixa else None),
                     ajuda=ajuda_rank_ic(evidencia.ic_medio if _ic_ok else None,
                                         periodo="no ano seguinte"))
    with c2:
        card_metrica("valor-p",
                     f"{evidencia.p_value:.3f}" if evidencia.p_value is not None else "—",
                     delta="chance de ser acaso",
                     ajuda="Probabilidade de um Rank-IC médio deste tamanho "
                           "aparecer só por acaso, se o score não tivesse poder "
                           "nenhum. Abaixo de 0,10 = aprovado neste app.")
    with c3:
        card_metrica("Anos × empresas/ano",
                     f"{evidencia.anos} × ~{evidencia.n_medio_ativos:.0f}",
                     delta="tamanho da amostra",
                     ajuda="Quantos anos entraram na média e quantas empresas, "
                           "em média, foram ordenadas em cada ano.")
    with c4:
        card_metrica("Efeito mín. detectável",
                     f"{evidencia.efeito_minimo_detectavel:.3f}"
                     if evidencia.efeito_minimo_detectavel is not None else "—",
                     delta="detectado em 80% das vezes",
                     ajuda=EFEITO_MINIMO_DETECTAVEL_AJUDA)
    st.markdown(f"{icone} {evidencia.explicacao}")
    _leitura = leitura_rank_ic(evidencia.ic_medio if _ic_ok else None,
                               periodo="no ano seguinte")
    if _leitura:
        st.markdown(f"🧭 **Em português claro:** {_leitura}")
    explicar_rank_ic(evidencia.ic_medio if _ic_ok else None, periodo="no ano seguinte")

    amostras = [
        SegmentSample(
            key=f'{res["setor"]} · {res["segmento"]}',
            ic_values=tuple(res.get("rank_ic_values") or []),
            n_assets=float(res.get("n_empresas_medio") or 0.0),
        )
        for res in resultados
    ]
    encolhidas = shrink_segment_estimates(
        amostras,
        universe_mean=evidencia.ic_medio if np.isfinite(evidencia.ic_medio) else None,
    )
    if not encolhidas:
        return

    with st.expander(
        "📐 Estimativas por segmento após empréstimo de força (empirical Bayes)",
        expanded=False,
    ):
        st.caption(
            "Cada segmento é puxado para a média do universo, na medida da "
            "própria incerteza. Segmento com 3 empresas e IC alto quase some no "
            "ajuste, porque isso é ruído. Com muitas empresas, o valor se "
            "mantém. Sem observação, o segmento recebe a estimativa do universo, "
            "que é a melhor leitura disponível e não uma reprovação. *IC bruto* = "
            "Rank-IC medido só com as empresas do segmento. *IC encolhido* = o "
            "mesmo valor depois de puxado para a média do universo."
        )
        tabela = pd.DataFrame([{
            "Segmento": e.key,
            "IC bruto": round(e.ic_bruto, 3) if e.ic_bruto is not None else None,
            "IC encolhido": round(e.ic_encolhido, 3),
            "Peso próprio (%)": round(e.peso_proprio * 100, 0),
            "Anos medidos": e.anos,
        } for e in encolhidas])
        st.dataframe(
            tabela.sort_values("IC encolhido", ascending=False),
            hide_index=True, width="stretch",
            height=min(420, 60 + 35 * len(tabela)),
        )
        _sem_dado = sum(1 for e in encolhidas if e.ic_bruto is None)
        if _sem_dado:
            detalhe_tecnico(
                f"{_sem_dado} segmento(s) sem observação própria receberam a "
                "estimativa do universo.",
                codigo="portfolio_b3.evidencia_segmentos_sem_observacao")


# ══════════════════════════════════════════════════════════════════════════════
# ROTA DE VALOR — distorção de preço com disciplina de solvência
# ══════════════════════════════════════════════════════════════════════════════

def _render_rota_de_valor(df_mult_todos: pd.DataFrame, df_set: pd.DataFrame,
                          taxa_selic_aa: float) -> None:
    """Caminho paralelo ao dos segmentos, que não depende de amplitude.

    A rota por segmento pergunta "meu processo de escolha tem skill comprovado?"
    — pergunta que exige amplitude cross-seccional, e a B3 tem mediana de 3
    empresas por segmento. Esta seção responde outra: "está barata frente ao
    valor intrínseco E sobrevive para realizar esse valor?". Por isso continua
    útil justamente quando a rota de segmentos fica muda.
    """
    from core.b3_value_route import (
        ARMADILHA,
        OPORTUNIDADE,
        SEM_EVIDENCIA,
        SEM_MARGEM,
        ValuePolicy,
        blocked_by_missing_data,
        rank_value_opportunities,
        route_summary,
    )

    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr("💎 Rota de valor — distorção com solvência")
    st.caption(
        "Não depende de significância estatística nem de ter muitas empresas: "
        "avalia empresa a empresa. O filtro de solvência (a empresa aguenta "
        "pagar as dívidas) separa o preço baixo por engano da armadilha de "
        "valor. Cerca de 20% das ações brasileiras perderam mais de 90% em 15 "
        "anos."
    )

    if df_mult_todos is None or df_mult_todos.empty:
        st.info("Esta análise não está disponível no momento.")
        aviso_lacuna("Sem fundamentos carregados para avaliar a rota de valor.",
                     codigo="tela.portfolio_b3.rota_valor_sem_fundamentos")
        return

    col1, col2, col3 = st.columns(3)
    margem_min = col1.slider(
        "Margem de segurança mínima (%)", 0, 100, 20, 5, key="pb3_vr_margem",
        help="Quanto o valor justo (média de Graham e Bazin disponíveis) precisa "
             "estar acima do preço. Não é a margem vs Selic da rota de segmentos.",
    ) / 100.0
    max_div = col2.slider(
        "Endividamento máximo (dívida/PL)", 0.5, 5.0, 2.5, 0.5, key="pb3_vr_div")
    min_liq = col3.slider(
        "Liquidez corrente mínima", 0.5, 3.0, 1.0, 0.1, key="pb3_vr_liq")

    policy = ValuePolicy(margem_minima=margem_min, max_endividamento=max_div,
                         min_liquidez_corrente=min_liq)
    ranked = rank_value_opportunities(df_mult_todos, policy=policy,
                                      selic=float(taxa_selic_aa))
    resumo = route_summary(ranked)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        card_metrica("Oportunidades", str(resumo[OPORTUNIDADE]))
    with k2:
        card_metrica("Armadilhas barradas", str(resumo[ARMADILHA]))
    with k3:
        card_metrica("Sem desconto", str(resumo[SEM_MARGEM]))
    with k4:
        card_metrica("Sem evidência", str(resumo[SEM_EVIDENCIA]))

    # load_setores devolve a coluna em MINÚSCULO ('ticker'); procurar 'Ticker'
    # fazia o merge falhar em silêncio e Setor/Segmento saíam como None.
    setores = pd.DataFrame(columns=["Ticker", "SETOR", "SEGMENTO"])
    if df_set is not None and not df_set.empty:
        _col_tk = ("ticker" if "ticker" in df_set.columns
                   else ("Ticker" if "Ticker" in df_set.columns else None))
        if _col_tk and {"SETOR", "SEGMENTO"}.issubset(df_set.columns):
            setores = (df_set[[_col_tk, "SETOR", "SEGMENTO"]]
                       .drop_duplicates(_col_tk)
                       .rename(columns={_col_tk: "Ticker"}))

    oportunidades = ranked[ranked["classificacao"] == OPORTUNIDADE]
    if oportunidades.empty:
        st.info(
            "Nenhuma empresa tem o desconto exigido e, ao mesmo tempo, aguenta "
            "suas dívidas nos parâmetros atuais. Na rota de segmentos a falta é "
            "de prova estatística. Aqui a falta é de PREÇO baixo."
        )
    else:
        show = oportunidades.merge(setores, on="Ticker", how="left")
        # A margem é FRAÇÃO (1,97 = 197%). Formatar direto como "%.0f%%" exibia
        # "2%" ao lado de uma explicação dizendo 197% — converter antes.
        show["margem_valor"] = show["margem_valor"] * 100.0
        cols = [c for c in ("Ticker", "SETOR", "SEGMENTO", "margem_valor",
                            "valor_score", "forca_solvencia", "explicacao")
                if c in show.columns]
        st.dataframe(
            show[cols].head(40).rename(columns={
                "SETOR": "Setor", "SEGMENTO": "Segmento",
                "margem_valor": "Margem de segurança",
                "valor_score": "Score de valor",
                "forca_solvencia": "Folga de solvência",
                "explicacao": "Por quê"}),
            hide_index=True, width="stretch",
            column_config={
                "Margem de segurança": st.column_config.NumberColumn(format="%.0f%%"),
            },
        )
        st.caption(
            "Score de valor = 60% desconto + 40% folga de solvência. A hora de "
            "comprar continua sendo sua decisão: a rota mostra o que está barato "
            "e aguenta, não quando comprar."
        )

    armadilhas = ranked[ranked["classificacao"] == ARMADILHA]
    if not armadilhas.empty:
        with st.expander(
            f"🪤 Armadilhas de valor barradas ({len(armadilhas)}) — desconto sem solvência",
            expanded=False,
        ):
            st.caption(
                "Estas apareceriam como 'baratas' em qualquer filtro de múltiplos. "
                "O gate de solvência é justamente o que as separa das oportunidades."
            )
            trap = armadilhas.copy()
            trap["motivo"] = trap["falhas_solvencia"].apply(lambda v: "; ".join(v))
            trap["margem_valor"] = trap["margem_valor"] * 100.0   # fração → %
            st.dataframe(
                trap[["Ticker", "margem_valor", "motivo"]].head(40).rename(columns={
                    "margem_valor": "Valor justo acima do preço", "motivo": "Reprovação"}),
                hide_index=True, width="stretch",
                column_config={
                    "Valor justo acima do preço": st.column_config.NumberColumn(format="%.0f%%"),
                },
            )

    bloqueadas = blocked_by_missing_data(ranked, policy=policy)
    if not bloqueadas.empty:
        faltantes = bloqueadas.copy()
        faltantes["falta"] = faltantes["criticos_ausentes"].apply(
            lambda v: ", ".join(v))
        aviso_lacuna(
            f"Teses não julgadas por falta de dado ({len(bloqueadas)}): desconto "
            "relevante, mas falta insumo crítico de solvência — "
            + "; ".join(f"{r['Ticker']} ({r['falta']})"
                        for _, r in faltantes.head(40).iterrows()),
            codigo="tela.portfolio_b3.rota_valor_teses_sem_dado")


def _render_b3_portfolio_version_history(key: str) -> None:
    """Histórico e restauração da carteira-modelo B3 (achado A-006).

    Espelha ``views/fiis.py::_render_portfolio_version_history`` — mesmo
    padrão de UI (expander com versão arquivada + confirmação explícita)
    sobre o núcleo já existente em ``core.b3_portfolio_model``.
    """
    try:
        versions = list_b3_portfolio_model_versions()
    except (RuntimeError, ValueError, SQLAlchemyError):
        return
    archived = [item for item in versions if item.get("status") == "archived"]
    if not archived:
        return
    with st.expander("🕘 Histórico e restauração do Portfólio B3"):
        by_id = {str(item["id"]): item for item in archived}
        selected = st.selectbox(
            "Versão arquivada",
            options=list(by_id),
            format_func=lambda model_id: (
                f"{fmt_datetime_br(by_id[model_id].get('created_at'))} · "
                f"{by_id[model_id].get('item_count', 0)} empresas"
            ),
            key=f"{key}_restore_version",
        )
        confirmed = st.checkbox(
            "Confirmo que desejo substituir a versão ativa por esta versão arquivada.",
            key=f"{key}_restore_confirm",
        )
        if st.button(
            "Restaurar versão selecionada",
            key=f"{key}_restore_action",
            disabled=not confirmed,
        ):
            try:
                restore_b3_portfolio_model(selected)
                st.success("Versão restaurada e verificada transacionalmente.")
                st.rerun()
            except (RuntimeError, ValueError) as exc:
                falha_de_acao("Restauração bloqueada.", exc)
            except SQLAlchemyError:
                st.error(
                    "Restauração bloqueada por uma falha transacional no banco; "
                    "a versão ativa anterior foi preservada."
                )


# ══════════════════════════════════════════════════════════════════════════════
# RENDER PRINCIPAL
# ══════════════════════════════════════════════════════════════════════════════

def render(show_header: bool = True) -> None:
    st.markdown(_CSS, unsafe_allow_html=True)

    if show_header:
        st.markdown(
            '<div style="display:flex;align-items:center;gap:12px;margin-bottom:4px;">'
            '<span style="font-size:2rem">🚀</span>'
            '<h1 style="font-size:2rem;font-weight:800;color:var(--app-text);margin:0;">'
            'Criação de Portfólio B3</h1>'
            '</div>',
            unsafe_allow_html=True,
        )

    st.caption(
        "Escolha um perfil e clique em **Gerar portfólio B3**. A carteira padrão é a "
        "rota de valor; as outras estratégias ficam no seletor que aparece depois."
    )

    # ── PERFIL ────────────────────────────────────────────────────────────────
    # FORA do expander de parâmetros, e antes dele: perfil é estrutura medida,
    # não ajuste fino. Deixá-lo lá dentro obrigava a abrir a área de ~20
    # controles para ver ou trocar o que é a decisão padrão do app.
    _semear_perfil_padrao()
    with st.container(border=True):
        _render_perfil_configuracao()

    # ── PARÂMETROS ────────────────────────────────────────────────────────────
    # Fechado por padrão: com o perfil semeado, a tela abre pronta para rodar e
    # os controles só aparecem para quem quiser mesmo mexer.
    with st.expander("⚙️ Parâmetros avançados", expanded=False):
        st.caption("O perfil preenche os parâmetros abaixo. Ajuste apenas o que quiser personalizar.")

        with st.container(border=True):
            st.markdown("#### Simulação histórica")
            left, right = st.columns(2)
            aporte = left.number_input(
                "Aporte mensal (R$)", 100.0, 50000.0, 1000.0, 100.0,
                key="pb3_aporte",
            )
            ano_inicio = right.number_input(
                "Ano início da reconstrução", 2010, 2022, _ANO_INICIO_DEFAULT, 1,
                key="pb3_ano_ini",
            )
            incluir_saidas = st.checkbox(
                "Incluir empresas que saíram da bolsa na reconstrução histórica",
                value=True,
                key="pb3_incluir_saidas",
                help="O cadastro de setores só lista quem está na bolsa HOJE. Sem "
                     "esta opção, a carteira de 2017 seria escolhida só entre as "
                     "empresas que sobreviveram até 2026 (viés de sobrevivência: só "
                     "aparece quem deu certo). Ligada, as empresas que saíram "
                     "(falência, OPA, incorporação) concorrem nos anos em que "
                     "estavam listadas, com preço, volume e múltiplos da época "
                     "(COTAHIST, a base de preços da B3, e DFP, as demonstrações "
                     "anuais da CVM). Elas nunca entram na carteira atual nem na do "
                     "próximo ano. Quando a empresa sai, a posição vira caixa pelo "
                     "último fechamento e é reinvestida no mês.",
            )

        with st.container(border=True):
            st.markdown("#### Aprovação dos segmentos")
            left, right = st.columns(2)
            _criterio = left.selectbox(
                "Critério de aprovação",
                ["Econômico (Brasil)", "Sinal fundamental (Rank-IC)", "Retorno de 24m (FDR)"],
                key="pb3_criterio_aprov2",
                help="Econômico (Brasil) — padrão dos perfis: o segmento passa se "
                     "render mais que a Selic no histórico. Atenção: isso mede se o "
                     "SEGMENTO rendeu mais que a renda fixa, não se a escolha das "
                     "empresas dentro dele foi boa. A estatística só barra o sinal "
                     "claramente anti-preditivo (o score ordenando ao contrário) e "
                     "não exige prova de significância. Sinal fundamental "
                     "(Rank-IC): o score precisa acertar a ORDEM dos retornos "
                     "seguintes (correlação de ranking positiva), com "
                     "significância. Isso pede muitas empresas, e a B3 tem poucas. "
                     "Retorno de 24m (FDR): exige significância do retorno "
                     "recente. É o critério mais frágil aqui.",
            )
            _janela_label = right.selectbox(
                "Janela de validação",
                ["~24 meses", "~36 meses", "Walk-forward (todos os ciclos)"],
                key="pb3_janela_val",
                help="Teste em período que o modelo não viu (fora da amostra). "
                     "24 ou 36 meses = uma única janela, a mais recente. "
                     "Walk-forward = repete o teste ao longo de TODO o histórico, "
                     "usando só o que se sabia em cada data (vários cenários de "
                     "mercado). É mais robusto e depende menos de um período recente "
                     "fora do normal.",
            )
            criterio_modo = (
                "economico" if _criterio.startswith("Econômico") else
                "sinal" if _criterio.startswith("Sinal") else "retorno"
            )
            usar_gate_sinal = criterio_modo == "sinal"
            walk_forward = "Walk-forward" in _janela_label
            janela_val_anos = 3 if "36" in _janela_label else 2
            left, right = st.columns(2)
            thr_selic = left.number_input(
                "Margem mín. vs Selic · histórico (%)", 0.0, 500.0, 0.0, 5.0,
                key="pb3_thr_selic_hist",
                help="No modo 'Econômico (Brasil)' esta é a RÉGUA de aprovação: a "
                     "estratégia precisa bater a Selic por esta margem no histórico "
                     "(0 = empatar; 20 = ganhar 20% a mais que a renda fixa). Nos "
                     "modos estatísticos serve só de diagnóstico.",
            )
            min_empresas_grupo = right.number_input(
                "Mín. empresas por grupo", 1, 15, 5, 1,
                key="pb3_min_empresas",
                help="Segmentos com menos empresas elegíveis que este mínimo são "
                     "juntados no subsetor. Assim há empresas suficientes para medir "
                     "o poder preditivo (Rank-IC: se a ordem do score acerta a ordem "
                     "dos retornos seguintes). Use 1 para desligar o agrupamento.",
            )
            left, right = st.columns(2)
            uso_ew = left.selectbox(
                "Piso de magnitude vs Pesos Iguais",
                ["Apenas significância estatística", "Exigir margem mínima"],
                key="pb3_ew_floor_mode2",
                help="Decide se a estratégia precisa superar a carteira de Pesos "
                     "Iguais pela margem ao lado. 'Apenas significância estatística' "
                     "NÃO cobra piso nenhum sobre Pesos Iguais. No modo 'Econômico "
                     "(Brasil)', o único teste estatístico é Rank-IC ≥ −0,05. Nos "
                     "modos estatísticos, vale a significância do critério escolhido "
                     "(Rank-IC ou retorno de 24m com FDR). Rank-IC = correlação, de "
                     "−1 a +1, entre a ordem do score e a ordem dos retornos que as "
                     "empresas tiveram depois. −0,05 é ordenar levemente ao "
                     "contrário.",
            )
            thr_ew = right.number_input(
                "Margem mín. vs Pesos Iguais (%)", 0.0, 300.0, 0.0, 5.0,
                key="pb3_thr_ew_oos24",
                help="Quanto a estratégia precisa render a mais que a carteira de "
                     "Pesos Iguais. Vale só quando o campo ao lado for 'Exigir "
                     "margem mínima'. No modo 'Econômico (Brasil)' usa o histórico "
                     "inteiro; nos modos estatísticos, a janela de validação. "
                     "Com ou sem este campo, TODOS os modos passam pelo teste de "
                     "seleção: o excesso mensal sobre Pesos Iguais na validação vira "
                     "um intervalo de 90%, e o intervalo inteiro abaixo de zero "
                     "reprova.",
            )
            usar_ew_como_criterio = uso_ew == "Exigir margem mínima"
            exigir_vantagem_selecao = st.checkbox(
                "Exigir vantagem de seleção comprovada (IC 90% do excesso sobre "
                "Pesos Iguais acima de zero)",
                value=False,
                key="pb3_exigir_vantagem_sel",
                help="Por padrão, o teste de seleção só REPROVA quando a validação "
                     "mostra a seleção pior que comprar o segmento inteiro "
                     "(intervalo todo abaixo de zero). Ligado, só passa quem mostra "
                     "vantagem: o intervalo inteiro acima de zero. Com ~24 meses de "
                     "validação, isso reprova a maioria dos segmentos. É a prova "
                     "mais honesta de que 'a escolha acrescenta algo', mas não é a "
                     "regra comum.",
            )
            with st.expander("Como os segmentos são aprovados"):
                if criterio_modo == "economico":
                    if usar_ew_como_criterio:
                        st.caption(
                            "✅ O piso **vs Pesos Iguais** está ligado. Neste modo ele "
                            "vale sobre o histórico inteiro: o segmento precisa passar "
                            "nos **dois** exames (Selic **e** 1/N)."
                        )
                    else:
                        st.caption(
                            "⚠️ O piso **vs Pesos Iguais** está desligado: o segmento "
                            "passa só por bater a Selic. Sem esse segundo exame, nada "
                            "garante que a seleção supere a divisão igual entre as "
                            "empresas do próprio segmento."
                        )
                    st.caption(
                        "**Como a aprovação funciona — modo Econômico (Brasil):** um "
                        "segmento passa quando **rende mais que o Tesouro Selic no "
                        "histórico**, pela margem definida acima. Este critério "
                        "**econômico** aguenta amostra pequena e mercado instável. "
                        "Estudos acadêmicos mostram que o critério econômico vence nos "
                        "ciclos ruins, que dominam a B3. A **estatística** serve só de "
                        "**freio**: ela **reprova** o segmento cujo sinal seja "
                        "**claramente anti-preditivo** (Rank-IC < −0,05, ou seja, o "
                        "score ordena as empresas ao contrário do retorno que elas "
                        "tiveram depois). Ela **NÃO exige** prova de significância, "
                        "pois na B3 (poucas empresas, história curta) isso reprovaria "
                        "quase tudo. As colunas de valor-p e Rank-IC são só "
                        "**diagnóstico**. Não decidem a aprovação."
                    )
                else:
                    st.caption(
                        "**Como a aprovação funciona — modo estatístico:** um segmento "
                        "passa quando prova **habilidade de seleção**. Isso quer dizer "
                        "duas coisas. Primeira: supera a carteira de **Pesos Iguais** "
                        "do próprio segmento, com **significância estatística** "
                        "(Benjamini-Hochberg, q ≤ 10%, + valor-p unilateral), na "
                        "**janela de validação fora da amostra**. Segunda: tem **poder "
                        "preditivo** consistente (≥ 2 anos de Rank-IC positivo). O "
                        "teste é **neutro ao cenário da economia**: se o segmento todo "
                        "caiu, os Pesos Iguais caíram junto. A **margem vs Selic** é só "
                        "**diagnóstico** e **não reprova**."
                    )
                    detalhe_tecnico(
                        "Modo estatístico exige amplitude estatística que a B3 raramente "
                        "tem — se aprovar pouco, use o modo Econômico (Brasil).",
                        codigo="portfolio_b3.modo_estatistico_amplitude")
                st.caption(
                    "📖 **Glossário:** *Pesos Iguais* = carteira que põe o mesmo valor "
                    "em cada empresa do segmento (referência, sem escolha). *Fora da "
                    "amostra / janela de validação* = os ~24 meses finais, que o modelo "
                    "não usou para se montar. *Significância / valor-p* = chance de o "
                    "resultado ser sorte (quanto menor, melhor). *Falsos positivos "
                    "(Benjamini-Hochberg)* = ajuste por testar dezenas de segmentos de "
                    "uma vez. *Poder preditivo (Rank-IC)* = correlação, de −1 a +1, "
                    "entre a ordem do score e a ordem dos retornos que as empresas "
                    "tiveram depois. 0 é ordem aleatória, +0,05 a +0,10 já é um fator "
                    "útil e acima de +0,10 é raro. Não é retorno: +0,09 não quer dizer "
                    "9% a mais."
                )

        with st.container(border=True):
            st.markdown("#### Elegibilidade das empresas")
            left, right = st.columns(2)
            _liq_label = left.selectbox(
                "Tamanho mínimo (valor de mercado)",
                ["Sem filtro", "≥ R$ 1 bi", "≥ R$ 2 bi", "≥ R$ 5 bi"],
                index=1,
                key="pb3_min_mcap",
                help="Tira as empresas muito pequenas e as sem valor de mercado "
                     "(sem negócios ou fora da bolsa, ex.: EKTR3). Mede TAMANHO, "
                     "não facilidade de negociar: uma empresa de R$ 3 bi com quase "
                     "nenhuma ação em circulação passa aqui e mesmo assim é "
                     "difícil de comprar e vender. Para isso existe o filtro de "
                     "volume ao lado.",
            )
            _adtv_label = right.selectbox(
                "Liquidez mínima (volume negociado · R$/dia)",
                ["Sem filtro", "≥ R$ 500 mil", "≥ R$ 1 mi", "≥ R$ 5 mi", "≥ R$ 20 mi"],
                index=2,
                key="pb3_min_adtv",
                help="Facilidade REAL de negociar: mediana do volume financeiro "
                     "diário dos últimos 6 meses. Usamos a mediana, não a média, "
                     "porque um leilão ou um negócio de bloco isolado não prova "
                     "liquidez. Este filtro separa 'empresa grande' de 'ação que dá "
                     "para comprar e vender sem mover o preço'. Sem ele, o modelo "
                     "escolhe classes com pouco negócio (ex.: a ON de uma holding "
                     "cuja PN concentra todo o giro).",
            )
            _MCAP_MAP = {"Sem filtro": 0.0, "≥ R$ 1 bi": 1e9, "≥ R$ 2 bi": 2e9, "≥ R$ 5 bi": 5e9}
            min_mcap = _MCAP_MAP[_liq_label]
            _ADTV_MAP = {
                "Sem filtro": 0.0, "≥ R$ 500 mil": 5e5, "≥ R$ 1 mi": 1e6,
                "≥ R$ 5 mi": 5e6, "≥ R$ 20 mi": 2e7,
            }
            min_adtv = _ADTV_MAP[_adtv_label]
            left, right = st.columns(2)
            max_anos_lid = left.number_input(
                "Máx. anos desde última liderança", 1, 20, 5, 1,
                key="pb3_max_anos",
            )
            min_anos_dre = right.number_input("Histórico mínimo de DRE (anos)", 4, 20, 10, 1,
                                            key="pb3_min_anos_dre")
            exigir_resiliencia = st.checkbox(
                "Exigir resiliência (ROIC > risco-livre)",
                value=False,
                key="pb3_resiliencia",
                help="Teste de resistência (método de Damodaran): além do sinal, "
                     "as líderes do segmento precisam ter ROIC (retorno sobre o "
                     "capital investido) acima da Selic, de forma constante ao "
                     "longo dos ciclos. A Selic é o piso do custo do capital. É um "
                     "filtro EXTRA: aprova menos segmentos e dá mais confiança. "
                     "EFEITO COLATERAL medido em 29/07/2026: o corte por ROIC "
                     "favorece setores que precisam de pouco capital e prejudica "
                     "os REGULADOS. Só 20% das empresas de utilidade pública "
                     "superam a Selic em 5 p.p., contra 27% das cíclicas. Com "
                     "spread alto, este filtro tende a deixar a carteira mais "
                     "dependente do ciclo da economia.",
            )
            thr_roic_spread_pct = st.number_input(
                "Spread mín. ROIC − Selic (média, p.p.)", -20.0, 30.0, 0.0, 1.0,
                key="pb3_roic_spread", disabled=not exigir_resiliencia,
                help="Quanto o ROIC médio das líderes precisa superar a Selic, em "
                     "pontos percentuais. 0 = apenas empatar; positivo = criar valor "
                     "acima da renda fixa. Exige também ROIC > Selic na maioria dos anos.",
            )
            thr_roic_spread = float(thr_roic_spread_pct) / 100.0
            st.checkbox(
                "Piso absoluto de qualidade — reprova e substitui no mesmo segmento",
                value=True,
                key="pb3_piso_qualidade",
                help="A carteira escolhe o LÍDER de cada segmento aprovado. Por "
                     "isso a qualidade é medida DENTRO do segmento, nunca contra o "
                     "mercado: uma empresa entre as 10% mais endividadas da bolsa "
                     "pode entrar só por ser a melhor das suas pares. Ligado, quem "
                     "a seção de Saúde marca como CRÍTICO é reprovado, e o PRÓXIMO "
                     "do mesmo segmento fica com a vaga. Assim a mistura de setores "
                     "não se perde. Se nenhum candidato do segmento passar, a vaga "
                     "fica vazia e o app avisa, em vez de baixar a exigência sem "
                     "dizer. A régua é a mesma da seção de Saúde. Dado que falta "
                     "NUNCA reprova (uma holding não tem margem operacional "
                     "própria).",
            )
            _quali_ok = quali_gate_disponivel()
            st.checkbox(
                "Parecer qualitativo (LLM) na seleção — veto com substituição",
                value=_quali_ok,
                disabled=not _quali_ok,
                key="pb3_gate_quali",
                help="Para cada líder escolhida pela estatística, o app monta um "
                     "DOSSIÊ fixo (fundamentos de vários anos, dividendo recorrente "
                     "e extraordinário, valuation calculado dos dados brutos, "
                     "eventos societários da CVM e alertas de qualidade dos dados) e "
                     "pede um parecer à IA. O veto é só para caso grave e "
                     "documentado: a empresa sai, e o PRÓXIMO do ranking DO MESMO "
                     "segmento fica com a vaga, com o motivo registrado. Vem DEPOIS "
                     "da estatística e nunca altera score, FDR ou Rank-IC. Se a IA "
                     "falhar, ninguém é vetado. Sem IA configurada, a opção fica "
                     "desligada.",
            )

        with st.container(border=True):
            st.markdown("#### Pesos e diversificação")
            left, right = st.columns(2)
            left.number_input(
                "Teto por setor (%)", 20, 100, 100, 5,
                key="pb3_teto_setor",
                help="Peso máximo somado dos ativos de um MESMO setor da B3. "
                     "Segmento não é setor: quatro segmentos podem estar em dois "
                     "setores e correr o mesmo risco (indústria e commodities). "
                     "FIIs e Empresas Americanas já tinham este teto; a carteira B3 "
                     "não. 100% = desligado. Se o teto for impossível de cumprir "
                     "(poucos setores), o app avisa em vez de furá-lo sem dizer.",
            )
            right.number_input(
                "Teto para setores cíclicos (%)", 30, 100, 100, 5,
                key="pb3_teto_ciclico",
                help="Peso máximo somado dos ativos de setores CÍCLICOS (materiais "
                     "básicos, bens industriais, consumo cíclico, petróleo e gás). "
                     "Cíclico é o setor que sobe e cai com a economia. Limitar cada "
                     "setor a 30% pode deixar a carteira 82% cíclica, se quase todos "
                     "os setores forem cíclicos. 100% = desligado. Se faltarem "
                     "empresas não cíclicas, o app avisa que o problema está na "
                     "escolha das empresas, não nos pesos.",
            )
            left, right = st.columns(2)
            cheapness_pct = left.number_input(
                "Peso de barganha no score (%)", 0, 50, 0, 5,
                key="pb3_cheapness",
                help="Soma ao score de qualidade os múltiplos de preço (P/L, P/VP, "
                     "EV/EBIT: menor = melhor). 0% = só qualidade (padrão). Ex.: 30% "
                     "dá 30% de peso a 'estar barato' e 70% à qualidade. Serve para "
                     "comprar boas empresas quando estão baratas.",
            )
            macro_mode = right.selectbox(
                "Influência da economia nos pesos da carteira",
                ["fundamental", "moderate", "scenario"],
                index=1,
                format_func={
                    "fundamental": "Sem ajuste pela economia",
                    "moderate": "Ajuste moderado (padrão)",
                    "scenario": "Ajuste ampliado",
                }.get,
                key="pb3_macro_mode",
                help=(
                    "O peso é a fatia da carteira dedicada a cada empresa. O app "
                    "pode ajustar essas fatias conforme o efeito estimado de juros, "
                    "inflação e câmbio em cada setor.\n\n"
                    "- **Sem ajuste pela economia** usa os pesos originais.\n"
                    "- **Ajuste moderado (padrão)** limita a influência da economia.\n"
                    "- **Ajuste ampliado** dá mais influência à economia do que o modo moderado.\n\n"
                    "As empresas selecionadas e os limites de concentração são mantidos. "
                    "Se o ajuste estiver indisponível, o app usa os pesos originais."
                ),
            )
            cheapness_weight = float(cheapness_pct) / 100.0
            cap_adaptativo = st.checkbox(
                "Cap adaptativo (relaxa o teto por ativo quando faltam nomes)",
                value=True,
                key="pb3_cap_adaptativo",
                help="O mercado da B3 é pequeno: muitos segmentos têm 2 ou 3 "
                     "empresas, e um teto de 25% exige 4. Ligado, o teto por ativo "
                     "sobe até ficar possível de cumprir (ex.: 2 empresas → até 50% "
                     "cada). Assim some o erro de 'restrição impossível'. Desligado, "
                     "vale o teto fixo (o padrão de um mercado grande).",
            )
            diversificar_corr = st.checkbox(
                "Diversificar por correlação (reduz peso / substitui ativos correlacionados)",
                value=True,
                key="pb3_diversificar_corr",
                help="Cada segmento escolhe seu líder olhando só para os PRÓPRIOS "
                     "fundamentos, nunca para o que os outros segmentos já "
                     "escolheram. Isso dá uma diversificação só de nome: 5 "
                     "segmentos diferentes podem correr o mesmo risco (ex.: "
                     "mineração + petroquímica + autopeças = mesmo ciclo de "
                     "commodities). Ligado, a carteira final passa por dois "
                     "ajustes. (1) No par mais correlacionado acima do limiar, a "
                     "empresa mais fraca sai e entra a PRÓXIMA do ranking DO MESMO "
                     "segmento, se isso baixar a correlação média. (2) Os pesos são "
                     "refeitos pelo método de mínima variância (Ledoit-Wolf): "
                     "ativos que ajudam pouco a diversificar perdem peso, mesmo "
                     "sem serem trocados. Nunca troca entre segmentos diferentes: "
                     "só desempata dentro do ranking do próprio segmento, como o "
                     "filtro qualitativo já faz.",
            )
            left, right = st.columns(2)
            corr_threshold = left.slider(
                "Limiar de correlação p/ substituição (ρ)", 0.40, 0.90, 0.65, 0.05,
                key="pb3_corr_threshold", disabled=not diversificar_corr,
                help="Pares com correlação (valor absoluto) acima deste limiar "
                     "disparam a tentativa de substituição do mais fraco dos dois.",
            )
            corr_alpha_pct = right.slider(
                "Peso da nota fundamentalista no reajuste (%)", 0, 100, 60, 5,
                key="pb3_corr_alpha", disabled=not diversificar_corr,
                help="100% = pesos só pela nota e pelo orçamento do segmento "
                     "(ignora a correlação). 0% = pesos só pela mínima variância "
                     "(ignora a nota e busca o menor risco). 60% é o meio-termo: dá "
                     "mais peso a quem pontuou melhor, mas reduz quem repete o "
                     "risco de outro ativo.",
            )
            corr_alpha = float(corr_alpha_pct) / 100.0

        mostrar_audit = st.checkbox(
            "Mostrar segmentos aprovados", value=True, key="pb3_audit",
        )

    rodar = st.button("Gerar portfólio B3", type="primary", key="pb3_rodar")

    # ── DADOS BASE ────────────────────────────────────────────────────────────
    with st.spinner("Carregando dados do banco…"):
        df_set        = _so_acoes(_db.load_setores())
        selic_macro   = _db.load_selic_macro()
        macro_history = _db.load_macro_history()
        df_mult_todos = _db.load_multiplos_todos()
        # Troca de código (ELET3 -> AXIA3): a mesma companhia e classe sob dois
        # códigos ativos disputava a liderança do segmento consigo mesma e
        # contava duas vezes no benchmark. A unidade aqui é companhia + classe:
        # fica o código atual, e o dado que ainda mora no antigo (o preço de
        # antes da troca) é dobrado nele. ON/PN/Unit da mesma empresa seguem
        # separadas — não são troca (core.b3_troca_codigo). O que é estatística
        # da fita (anos de balanço, mediana de giro, volume do mês) recebe as trocas e une as
        # duas fitas no SQL: dobrar o número pronto contaria max(8, 3) anos.
        df_set, _mapa_troca = _troca.deduplicar_por_empresa(df_set)
        _trocas       = tuple(sorted(_mapa_troca.items()))
        anos_hist     = _db.load_historico_anos(trocas=_trocas)
        df_mult_todos = _troca.dobrar_linhas(df_mult_todos, _mapa_troca,
                                             col_ticker="Ticker", chaves=())

    if df_set.empty:
        st.warning("Esta análise não está disponível no momento.")
        aviso_lacuna(
            "O cadastro de setores voltou vazio — sem ele não há universo para "
            "montar carteira. Confira `SUPABASE_UNIFICADO_URL` (ou "
            "`DATABASE_URL` / `SUPABASE_DB_URL`) no `.env` ou nos secrets do "
            "Streamlit Cloud.",
            codigo="tela.portfolio_b3.cadastro_setores_vazio")
        return

    # Filtro de LIQUIDEZ (negociabilidade): remove micro-caps e nomes sem valor de
    # mercado (deslistados/dado velho) da carteira ATUAL — senão o modelo coroa
    # empresas boas no papel mas intocáveis na prática (BALM3, CAMB3, EKTR3).
    # Look-ahead (auditoria app4): os dois pisos abaixo usam a foto de HOJE e
    # valiam para todos os anos da reconstrução — quem encolheu sumia do
    # passado, e o Pesos Iguais perdia justamente as quedas. Agora eles só
    # tiram nomes da carteira atual; cada ano da reconstrução usa o volume e o
    # valor de mercado da época (bloco "Universo por época", mais abaixo).
    _fora_tamanho_hoje: set[str] = set()
    _fora_liquidez_hoje: set[str] = set()
    _mcaps: dict[str, float] = {}
    if min_mcap > 0:
        try:
            _mcaps = _troca.dobrar_escalares(_load_market_caps(), _mapa_troca)
        except MarketCapDataError as exc:
            falha_de_acao(
                "Não foi possível validar o piso de liquidez. A seleção foi "
                "interrompida.", exc)
            return

        _n_antes = df_set["ticker"].nunique()
        _n_cobertos, _n_universo, _cobertura_mcap = _market_cap_coverage(
            df_set["ticker"], _mcaps
        )
        if _n_universo and _cobertura_mcap < _MIN_MARKET_CAP_COVERAGE:
            st.error("Não foi possível validar o piso de liquidez. A seleção "
                     "foi interrompida.")
            aviso_lacuna(
                "Cobertura de valor de mercado insuficiente para aplicar o piso "
                f"de {_liq_label}: {_n_cobertos}/{_n_universo} empresas "
                f"({_cobertura_mcap:.1%}). A seleção foi interrompida; atualize "
                "a ingestão de `marketCap` antes de continuar.",
                codigo="tela.portfolio_b3.cobertura_marketcap_insuficiente")
            return

        _fora_tamanho_hoje = {
            str(t) for t in df_set["ticker"].unique()
            if _mcaps.get(_ticker_key(t), 0.0) < min_mcap
        }
        if _fora_tamanho_hoje:
            detalhe_tecnico(
                f"Filtro de tamanho ({_liq_label}): {len(_fora_tamanho_hoje)} "
                f"de {_n_antes} empresa(s) fora da carteira atual por valor de "
                "mercado de hoje abaixo do piso ou ausente. Na reconstrução "
                "histórica vale o valor de mercado de cada época.",
                codigo="portfolio_b3.filtro_tamanho")

    # Filtro de NEGOCIABILIDADE (volume financeiro mediano diário). Distinto do
    # filtro de tamanho acima: valor de mercado alto com free-float mínimo
    # continua intocável na prática. Falha de consulta NUNCA é tratada como
    # iliquidez — o filtro é pulado com aviso explícito, porque classificar dado
    # ausente como "ilíquido" derrubaria o universo inteiro em silêncio.
    if min_adtv > 0:
        try:
            _adtvs = _load_adtv(trocas=_trocas)
        except LiquidezDataError as exc:
            _adtvs = {}
            aviso_lacuna(
                f"Filtro de liquidez ({_adtv_label}) não aplicado: não foi "
                f"possível consultar o volume negociado ({exc}). A seleção seguiu "
                "sem esse piso — trate os nomes finais como não verificados quanto "
                "à negociabilidade.",
                codigo="tela.portfolio_b3.filtro_liquidez_sem_volume")
        if _adtvs:
            # Cobertura medida em quem passou no tamanho, como antes: o volume
            # das micro-caps falta mais, e contá-las desligaria o piso.
            _tks_adtv = df_set["ticker"][
                ~df_set["ticker"].astype(str).isin(_fora_tamanho_hoje)
            ]
            _n_antes_adtv = _tks_adtv.nunique()
            _cob_adtv, _tot_adtv, _ratio_adtv = _market_cap_coverage(
                _tks_adtv, _adtvs
            )
            if _tot_adtv and _ratio_adtv < _MIN_ADTV_COVERAGE:
                aviso_lacuna(
                    f"Filtro de liquidez ({_adtv_label}) não aplicado: "
                    f"cobertura de volume insuficiente ({_cob_adtv}/{_tot_adtv} = "
                    f"{_ratio_adtv:.1%}). Atualize a ingestão de `volume` em "
                    "`market.historical_prices`.",
                    codigo="tela.portfolio_b3.filtro_liquidez_cobertura")
            else:
                _fora_liquidez_hoje = {
                    str(t) for t in df_set["ticker"].unique()
                    if _adtvs.get(_ticker_key(t), 0.0) < min_adtv
                }
                _novos_adtv = sorted(_fora_liquidez_hoje - _fora_tamanho_hoje)
                if _novos_adtv:
                    _amostra = ", ".join(_novos_adtv[:12])
                    _reticencias = "…" if len(_novos_adtv) > 12 else ""
                    detalhe_tecnico(
                        f"Filtro de liquidez ({_adtv_label}): {len(_novos_adtv)} "
                        f"de {_n_antes_adtv} empresa(s) fora da carteira atual por "
                        "volume negociado de hoje abaixo do piso ou sem série de "
                        f"volume — {_amostra}{_reticencias}. Na reconstrução vale "
                        "o volume de cada época.",
                        codigo="portfolio_b3.filtro_liquidez")

    # df_set_hist: universo da reconstrução (todas as listadas; a época filtra
    # ano a ano). df_set: o que pode entrar na carteira de hoje.
    _fora_hoje = _fora_tamanho_hoje | _fora_liquidez_hoje
    df_set_hist = df_set
    df_set = df_set[~df_set["ticker"].astype(str).isin(_fora_hoje)].copy()
    if df_set.empty:
        st.error(
            "Nenhuma empresa sobreviveu aos filtros de tamanho e liquidez. "
            "Afrouxe os pisos acima."
        )
        return

    # Liquidez por ÉPOCA: o filtro acima usa o volume de hoje. Na reconstrução,
    # cada ano de decisão só aceita quem negociava acima do piso nos 6 meses
    # anteriores ao rebalanceamento DAQUELE ano. Falha de consulta não filtra
    # (mesma regra do piso corrente) e fica declarada.
    # Empresas que saíram da bolsa (decisão AUD-2): entram só na reconstrução,
    # e só nos anos de decisão em que estavam listadas. O piso de tamanho delas
    # é o valor de mercado DA ÉPOCA (não existe "hoje" para quem saiu).
    _doc_saidas = _saidas.carregar() if incluir_saidas else {}
    _anos_recon = list(range(int(ano_inicio), pd.Timestamp.now().year))
    _saidas_eleg: dict[str, set[int]] = {}
    _saidas_ult: dict[str, pd.Timestamp] = {}
    if _doc_saidas:
        _saidas_eleg = _saidas.elegibilidade(_doc_saidas, _anos_recon, float(min_mcap))
        _saidas_ult = {tk: fim for tk, (_ini, fim) in _saidas.periodo_listado(_doc_saidas).items()}
    elif incluir_saidas:
        aviso_lacuna(
            "Arquivo das empresas que saíram da bolsa indisponível: a "
            "reconstrução histórica usa só as listadas hoje (viés de sobrevivência).",
            codigo="tela.portfolio_b3.saidas_bolsa_indisponivel")

    # Papel PARADO (auditoria app4, B3-06/07): roda mesmo sem piso de volume.
    # Com "Sem filtro" a elegibilidade por época não era calculada, e um papel
    # sem negócio havia anos concorria à liderança de qualquer safra. Com piso
    # 0 a mesma chamada só retira os parados (core.b3_universo_pit.parados_em).
    _elegib_pit: dict[int, dict] | None = None
    _parados_hoje: set[str] = set()
    try:
        _vol_hist = _load_volume_mensal_historico(int(ano_inicio), trocas=_trocas)
        # Só o universo desta tela: a referência do "parado" é o último mês com
        # negócio no quadro, e market.historical_prices também traz FII. Se a
        # ingestão de ações atrasar enquanto a de FII segue em dia, a régua
        # viria dos FIIs e toda ação viraria "parada" (no armazém local, em
        # 04/10, a última ação negociada é de agosto e 334 FIIs vão até outubro).
        _vol_hist = _vol_hist[_vol_hist["ticker"].isin(
            {_ticker_key(t) for t in df_set_hist["ticker"].unique()}
        )]
        _parados_hoje = _upit.parados_em(_vol_hist, pd.Timestamp.now().date())
        # Tamanho por época dos vivos; o de quem saiu já veio em _saidas_eleg.
        _abaixo_tam = _upit.abaixo_do_tamanho_por_ano(
            _vol_hist, _mcaps, _anos_recon, float(min_mcap)
        )
        if _doc_saidas:
            _vol_hist = pd.concat(
                [_vol_hist, _saidas.volume_mensal(_doc_saidas)], ignore_index=True
            )
        _elegib_pit = _upit.incorporar_tamanho(
            _upit.elegiveis_por_ano(
                _vol_hist, _anos_recon,
                float(min_adtv), rebal_month=int(_REBAL_MONTH),
            ),
            _abaixo_tam,
        )
    except LiquidezDataError as exc:
        if _fora_hoje:
            # Sem a série da época, o conservador é o filtro de hoje em todos
            # os anos (o look-ahead antigo, declarado), não universo sem piso.
            df_set_hist = df_set
            aviso_lacuna(
                f"Tamanho e liquidez por época não aplicados ({exc}): a "
                "reconstrução histórica usa o universo filtrado pela foto de "
                "HOJE em todos os anos — quem encolheu sumiu do passado e o "
                "resultado histórico fica otimista.",
                codigo="tela.portfolio_b3.universo_epoca_nao_aplicado")
        else:
            aviso_lacuna(
                f"Filtro de papel parado não aplicado ({exc}): papéis sem "
                "negócio podem concorrer na reconstrução e na carteira atual.",
                codigo="tela.portfolio_b3.filtro_papel_parado")
    if _elegib_pit:
        _anos_med = [a for a, v in _elegib_pit.items() if v["medido"]]
        _tks_set = {_ticker_key(t) for t in df_set_hist["ticker"].unique()}
        _pares = sum(len(v["abaixo"] & _tks_set) for v in _elegib_pit.values())
        _pares_parados = sum(
            len((v.get("parados") or set()) & _tks_set) for v in _elegib_pit.values()
        )
        _pares_tam = sum(
            len((v.get("abaixo_tamanho") or set()) & _tks_set)
            for v in _elegib_pit.values()
        )
        _parados_hoje_set = sorted(
            _parados_hoje & {_ticker_key(t) for t in df_set["ticker"].unique()}
        )
        _txt_piso = (
            f"{_pares} combinação(ões) papel-ano ficaram fora da disputa por "
            "estarem abaixo do piso naquela época (piso nominal, não "
            "deflacionado — mais brando nos anos antigos); "
            if min_adtv > 0 else ""
        )
        _txt_tam = (
            f"{_pares_tam} combinação(ões) papel-ano ficaram fora por valor de "
            f"mercado da época abaixo de {_liq_label} (estimado em 31/12 do "
            "exercício lido: valor de hoje × razão de preços sem dividendos — "
            "emissões e recompras posteriores não entram); "
            if min_mcap > 0 else ""
        )
        _amostra_par = ", ".join(_parados_hoje_set[:12])
        _txt_hoje = (
            f" Fora da carteira atual por estarem parados hoje: "
            f"{len(_parados_hoje_set)} ({_amostra_par}"
            f"{'…' if len(_parados_hoje_set) > 12 else ''})."
            if _parados_hoje_set else ""
        )
        detalhe_tecnico(
            f"Universo por época: em {len(_anos_med)} de {len(_elegib_pit)} "
            f"anos da reconstrução havia volume para medir; {_txt_piso}{_txt_tam}"
            f"{_pares_parados} combinação(ões) papel-ano ficaram fora por papel "
            f"parado (sem negócio há mais de {_upit.DIAS_PARADO} dias na data da "
            "decisão; quem já estava na carteira segue contando o retorno)."
            f"{_txt_hoje}",
            codigo="portfolio_b3.universo_por_epoca")
    if _saidas_eleg:
        _n_conc = sum(1 for v in _saidas_eleg.values() if v)
        _pares_s = sum(len(v) for v in _saidas_eleg.values())
        detalhe_tecnico(
            f"Sobrevivência: {_n_conc} de {len(_saidas_eleg)} empresas que saíram "
            f"da bolsa concorrem na reconstrução ({_pares_s} combinações empresa-ano, "
            "só nos anos em que estavam listadas). Nenhuma concorre à carteira "
            "atual. Saídas antes de 2016 e instituições financeiras ficam fora.",
            codigo="portfolio_b3.sobrevivencia_saidas")

    taxa_selic_aa = (
        float(np.mean(list(selic_macro.values()))) if selic_macro else 0.1075
    )

    if not rodar and "pb3_resultados" not in st.session_state:
        # Sem mensagem: o botão de rodar está logo acima e diz o que fazer.
        # Repetir a instrução embaixo dele era ruído.
        return

    # Gamma/cap/soft são os padrões do motor. Até 30/10/2026 a calibração
    # walk-forward da Análise Avançada os gravava na sessão e esta tela os
    # herdava: a mesma carteira saía diferente conforme o usuário tivesse ou não
    # calibrado um segmento antes. A aba saiu e a herança com ela. Definidos FORA
    # do `if rodar:` porque as seções de exibição (líderes do próximo ano) usam
    # `cap`/`gamma`/`soft` a cada rerun, mesmo sem reprocessar.
    gamma = _GAMMA_DEF
    cap   = _CAP_DEF
    soft  = _SOFT_DEF
    # Teto por setor: 100% = desligado. Lido aqui (fora do `if rodar:`) pelo
    # mesmo motivo dos demais — as seções de exibição usam a cada rerun.
    teto_setor = float(st.session_state.get("pb3_teto_setor", 100)) / 100.0
    teto_ciclico = float(st.session_state.get("pb3_teto_ciclico", 100)) / 100.0

    # Selic do backtest sem futuro: a média da série inteira entrava como
    # caixa de anos sem observação (look-ahead, auditoria app4). taxa_selic_aa
    # segue para o valuation de HOJE, onde a média é premissa declarada.
    selic_hist = _selic_sem_futuro(selic_macro, pd.Timestamp.now().year)

    if rodar:
        # Reconstrução sobre TODAS as listadas: os pisos de hoje só decidem a
        # carteira atual (fora_hoje, abaixo); a época filtra ano a ano.
        all_tickers = tuple(sorted(df_set_hist["ticker"].unique()))

        with st.spinner("Carregando histórico de múltiplos de todos os tickers…"):
            # + os códigos substituídos, dobrados no atual: os anos de antes
            # da troca moram no código antigo.
            hist_batch_raw = _troca.dobrar_historico(
                _db.load_multiplos_historico_batch(all_tickers + tuple(sorted(_mapa_troca))),
                _mapa_troca)
            if _saidas_eleg:
                # Só quem não está no market.*: um ticker vivo homônimo manda.
                hist_batch_raw = dict(hist_batch_raw)
                for _tk, _h in _saidas.historico_multiplos(_doc_saidas).items():
                    if _tk not in hist_batch_raw and _saidas_eleg.get(_tk):
                        hist_batch_raw[_tk] = _h

        with st.spinner("Saneando fundamentos com ranges, outliers e fallback web..."):
            # Política única de fontes (fix auditoria 2026-07): com market.*
            # ativo a fonte é limpa — web (Fundamentus/Status Invest) NÃO
            # sobrescreve o banco; passar fund_data={} faz a reconciliação
            # virar apenas saneamento por ranges (nulo fica nulo): vazio fica
            # vazio.
            # Scraping descontinuado (2026-07): fonte única = market.* (brapi).
            # include_status=False e fund_data={} fazem a reconciliação virar só
            # saneamento por faixas canônicas (nulo fica nulo).
            df_mult_recon, audit_recon, quality_summary = _recon.batch_multiplos_reconciliados(
                all_tickers,
                df_base=df_mult_todos,
                include_status=False,
                fund_data={},
            )
            zero_invalid = set(quality_summary.get("campos_zero_suspeito", []))
            hist_clean, hist_audit = _recon.clean_multiplos_history_batch(
                hist_batch_raw,
                zero_invalid_fields=zero_invalid,
            )
            # Fix auditoria 2026-07: o overlay do snapshot ATUAL sobre a
            # última linha histórica vale só para o ENTRY GUARD (decisão de
            # hoje). O backtest usa o histórico limpo SEM overlay — antes,
            # tickers com histórico desatualizado recebiam dados de hoje em
            # anos alcançáveis pelos cutoffs (look-ahead).
            hist_batch_guard = _overlay_current_reconciled_row(hist_clean, df_mult_recon)
            hist_batch = hist_clean
            entry_guard, df_entry_guard = _prepare_entry_guard(
                df_mult_recon, df_set, hist_batch_guard, anos_hist, all_tickers
            )

        # Sobre df_mult_todos, não df_mult_recon — ver o porquê no docstring
        # de core.b3_renda_sustentavel.enrich_decision_universe.
        with st.spinner("Calculando sustentabilidade histórica da seleção…"):
            df_mult_todos = _enrich_decision_universe(
                df_mult_todos, hist_batch, all_tickers
            )

        with st.spinner("Carregando preços mensais ajustados…"):
            # O código novo só tem preço desde a troca; o antigo completa a
            # série. Do banco a fita vem unida no diário, com a base da
            # migração (market_read.load_precos_mensais); do yfinance, mensal,
            # a coluna antiga preenche a atual (core.b3_troca_codigo.dobrar_colunas).
            df_precos_all = _troca.dobrar_colunas(
                _batch_yf_precos_mensais(all_tickers + tuple(sorted(_mapa_troca)),
                                         period="10y", trocas=_trocas),
                _mapa_troca)
            _avisar_fonte_precos(df_precos_all, "a seleção histórica")
            if _saidas_eleg and not df_precos_all.empty:
                _p_s = _saidas.precos_mensais(_doc_saidas)
                _p_s = _p_s[[c for c in _p_s.columns
                             if c not in df_precos_all.columns and _saidas_eleg.get(c)]]
                _p_s = _p_s[_p_s.index >= df_precos_all.index.min()]
                if not _p_s.empty:
                    df_precos_all = df_precos_all.join(_p_s, how="outer").sort_index()

        resultados: list[dict] = []
        # O df_set persistido segue só com as listadas: as telas seguintes
        # (próximo ano, carteira atual) falam da decisão de hoje.
        df_set_vivas = df_set
        df_set = df_set_hist
        anos_hist_rec = dict(anos_hist or {})
        if _saidas_eleg:
            _set_s = _saidas.setores(_doc_saidas)
            _set_s = _set_s[_set_s["ticker"].map(
                lambda t: bool(_saidas_eleg.get(t)) and t in hist_batch
                and t not in set(df_set["ticker"])
            )]
            df_set = pd.concat([df_set, _set_s], ignore_index=True)
            if anos_hist:
                for _tk, _n in _saidas.anos_de_historico(
                    _doc_saidas, pd.Timestamp.now().year
                ).items():
                    anos_hist_rec.setdefault(_tk, _n)
        # Fallback de granularidade: segmentos com poucas empresas ELEGÍVEIS
        # (< min_empresas_grupo) são agrupados no subsetor, para haver massa para
        # medir o poder preditivo (Rank-IC). min_empresas_grupo=1 desativa.
        df_set = df_set.copy()
        df_set["_elig"] = df_set["ticker"].map(
            lambda tk: 1 if (tk in hist_batch and (not anos_hist or anos_hist_rec.get(tk, 0) >= int(min_anos_dre))) else 0
        )
        if int(min_empresas_grupo) > 1:
            _elig_por_seg = df_set.groupby(["SETOR", "SUBSETOR", "SEGMENTO"])["_elig"].transform("sum")
            df_set["_SEG_EFF"] = df_set["SEGMENTO"].where(
                _elig_por_seg >= int(min_empresas_grupo),
                df_set["SUBSETOR"].astype(str) + " (agrupado)",
            )
        else:
            df_set["_SEG_EFF"] = df_set["SEGMENTO"]
        grupos = list(df_set.groupby(["SETOR", "SUBSETOR", "_SEG_EFF"]))
        prog = st.progress(0, text="Processando segmentos…")

        for i, ((setor, subsetor, segmento), grupo) in enumerate(grupos):
            tickers_seg = [
                tk for tk in grupo["ticker"].tolist()
                if tk in hist_batch and (not anos_hist or anos_hist_rec.get(tk, 0) >= int(min_anos_dre))
            ]
            if tickers_seg:
                # adjusted_close já é retorno total → dividendos=None (sem dupla contagem)
                res = _processar_segmento(
                    tickers_seg, hist_batch, df_precos_all,
                    str(setor), str(subsetor), str(segmento),
                    taxa_selic_aa, selic_hist, macro_history, float(aporte),
                    int(ano_inicio), gamma, cap, soft,
                    dividendos=None,
                    janela_val_anos=int(janela_val_anos),
                    cheapness_weight=float(cheapness_weight),
                    walk_forward=bool(walk_forward),
                    cap_adaptativo=bool(cap_adaptativo),
                    elegibilidade_pit=_elegib_pit,
                    saidas_elegiveis=_saidas_eleg,
                    saidas_ultimo_pregao=_saidas_ult,
                    parados_hoje=_parados_hoje,
                    fora_hoje={_ticker_key(t) for t in _fora_hoje},
                )
                if res:
                    resultados.append(res)
            prog.progress((i + 1) / max(len(grupos), 1),
                          text=f"Segmento {i+1}/{len(grupos)}: {segmento}")

        prog.empty()
        st.session_state["pb3_resultados"] = resultados
        from design.componentes import guardar_fonte_do_resultado_b3

        guardar_fonte_do_resultado_b3("pb3_fonte_reserva")
        st.session_state["pb3_df_set"]     = df_set[
            df_set["ticker"].isin(set(df_set_vivas["ticker"]))
        ].copy()
        st.session_state["pb3_precos_all"] = df_precos_all
        # Carteira ampla "nota + fatores" (opção do seletor; padrão de 20/11 a
        # 26/11/2026): o histórico de fundamentos não fica na sessão, então ela se forma
        # aqui, no Rodar. Falha nela não derruba a rodada: a seção diz que falta.
        try:
            from core.b3_portfolio_presets import PRESETS as _PRESETS_NF
            from core.b3_portfolio_presets import identificar_perfil as _perfil_nf
            _perfil_rodada = _perfil_nf({
                _ch: st.session_state.get(_ch)
                for _pr in _PRESETS_NF.values() for _ch in _pr.valores})
            st.session_state[_nota_fatores.CHAVE_ESTADO] = _nota_fatores.formar_hoje(
                resultados, df_precos_all, hist_batch, perfil=_perfil_rodada)
        except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
            logger.warning("carteira nota + fatores indisponivel (%s)", exc)
            st.session_state.pop(_nota_fatores.CHAVE_ESTADO, None)
            _perfil_rodada = None
        # Carteira "rota de valor" (estratégia padrão desde 26/11/2026): lê o
        # quadro de decisão enriquecido, gêmeo do `quadro_decisao_pit` que a
        # medição da §29 usou, com a Selic do ano anterior à safra.
        try:
            _ano_rv = int(pd.Timestamp.now().year)
            st.session_state[_rota_valor.CHAVE_ESTADO] = _rota_valor.formar_hoje(
                resultados, df_mult_todos,
                selic=_rota_valor.selic_da_safra(selic_macro, _ano_rv, taxa_selic_aa),
                perfil=_perfil_rodada or "")
        except Exception as exc:  # noqa: BLE001 -- seção opcional, nomeada na tela
            logger.warning("carteira rota de valor indisponivel (%s)", exc)
            st.session_state.pop(_rota_valor.CHAVE_ESTADO, None)
        st.session_state["pb3_quality_summary"] = quality_summary
        st.session_state["pb3_quality_audit"]   = audit_recon
        st.session_state["pb3_hist_audit"]      = hist_audit
        st.session_state["pb3_entry_guard"]     = entry_guard
        st.session_state["pb3_entry_guard_df"]  = df_entry_guard
        # Classificação e contagem de exercícios de TODA a reconstrução
        # (vivas e saídas). A tela só usa as de hoje; a medição fora da
        # amostra (scripts/medir_oos_carteira_b3.py) refaz com elas o Score
        # de Entrada de cada safra passada, agrupado pelo segmento real.
        st.session_state["pb3_classificacao_hist"] = df_set[
            ["ticker", "SETOR", "SUBSETOR", "SEGMENTO"]].copy()
        st.session_state["pb3_anos_hist_rec"] = dict(anos_hist_rec)
        # Evidencia persistida: a tela continua funcional se o banco estiver
        # indisponivel, mas cada execucao que puder ser gravada recebe manifesto,
        # parametros, versoes e qualidade PIT explicitamente declarada.
        try:
            from core.b3_validation import persist_validation_run
            from core.database import engine_do_app

            # Registro de validação é do app: grava no principal mesmo numa
            # sessão de conta nova (ver ``engine_do_app``).
            _eng_validation = engine_do_app()
            if _eng_validation is not None:
                _summary_validation = {
                    "segments_processed": len(resultados),
                    "segments_with_history": sum(
                        1 for r in resultados if int(r.get("meses", 0) or 0) > 0
                    ),
                    "quality_summary": quality_summary,
                    "price_rows": int(len(df_precos_all)),
                }
                _params_validation = {
                    "score_version": SCORE_VERSION,
                    "model_schema_version": MODEL_SCHEMA_VERSION,
                    "approval_mode": criterio_modo,
                    "validation_window": _janela_label,
                    "walk_forward": bool(walk_forward),
                    "start_year": int(ano_inicio),
                    "minimum_income_history_years": int(min_anos_dre),
                    "minimum_companies_group": int(min_empresas_grupo),
                    "cheapness_weight": float(cheapness_weight),
                    "minimum_market_cap": float(min_mcap),
                    "rebalance_month": int(_REBAL_MONTH),
                    "delisted_included": bool(_saidas_eleg),
                    "delisted_file_version": str(_doc_saidas.get("versao") or ""),
                }
                _run_id = persist_validation_run(
                    engine=_eng_validation,
                    methodology_version=str(MODEL_SCHEMA_VERSION),
                    score_version=SCORE_VERSION,
                    validation_mode=("walk_forward" if walk_forward else _janela_label),
                    input_params=_params_validation,
                    result_summary=_summary_validation,
                    status="completed" if resultados else "blocked",
                    notes="Execucao interativa da Criacao de Portfolio B3.",
                )
                if _run_id:
                    st.session_state["pb3_validation_run_id"] = _run_id
                    detalhe_tecnico(
                        f"Registro auditavel: `{_run_id[:8]}`. A execucao fica como "
                        "diligencia ate existirem PIT publicado e universo historico "
                        "completo de deslistadas.",
                        codigo="portfolio_b3.registro_validacao")
        except Exception:
            # Persistencia e auditoria nunca podem impedir uma analise solicitada.
            pass

    resultados = st.session_state.get("pb3_resultados", [])
    df_set     = st.session_state.get("pb3_df_set", df_set)
    df_precos_all = st.session_state.get("pb3_precos_all", pd.DataFrame())
    quality_summary = st.session_state.get("pb3_quality_summary", {})
    hist_audit = st.session_state.get("pb3_hist_audit", pd.DataFrame())
    entry_guard = st.session_state.get("pb3_entry_guard", {})

    # Resultados ficam em session_state e sobrevivem a deploys. Execuções feitas
    # antes do overhaul (holdout OOS + FDR) não têm as chaves _oos e quebrariam o
    # render. Detecta o schema antigo, descarta e pede novo "Rodar".
    if resultados and any(
        "val_est_oos" not in r or "lids_por_ano" not in r for r in resultados
    ):
        for _k in (
            "pb3_resultados", "pb3_df_set", "pb3_precos_all",
            "pb3_quality_summary", "pb3_quality_audit", "pb3_hist_audit",
            "pb3_entry_guard", "pb3_entry_guard_df", "pb3_nota_fatores",
            "pb3_rota_valor", "pb3_fonte_reserva",
        ):
            st.session_state.pop(_k, None)
        st.info(
            "O método mudou: agora há uma janela de teste com dados que o modelo "
            "não viu, um controle de falsos positivos e o poder de previsão "
            "(Rank-IC). Clique em **Gerar portfólio B3** para "
            "recalcular com o novo modelo."
        )
        return

    if not resultados:
        st.warning("Esta análise não está disponível no momento.")
        aviso_lacuna("Nenhum segmento retornou dados suficientes.",
                     codigo="tela.portfolio_b3.nenhum_segmento_com_dados")
        return

    from design.componentes import aviso_resultado_da_reserva_b3

    aviso_resultado_da_reserva_b3("pb3_fonte_reserva", "gere o portfólio")
    _registrar_qualidade_dos_fundamentos(quality_summary, hist_audit)
    # A guarda de entrada filtra as recomendações abaixo; se o score ou o
    # risco dela saiu degradado, a tela precisa dizer — antes ficava só no log.
    _avisar_degradacoes(st.session_state.get("pb3_entry_guard_df", pd.DataFrame()))
    _avisar_segmentos_sem_resiliencia(resultados)

    # Saneamento por scraping (Fundamentus/Status Invest) DESCONTINUADO (2026-07):
    # fundamentos vêm exclusivamente do market.* (brapi) — não há o que sanear
    # por fonte externa; ausência = N/D (rank neutro). O expander foi removido.

    # ── FILTROS DE APROVAÇÃO ──────────────────────────────────────────────────
    ano_atual = pd.Timestamp.now().year

    _q_values = _benjamini_hochberg([
        float(result.get("p_value_oos", 1.0)) for result in resultados
    ])
    for result, q_value in zip(resultados, _q_values):
        result["q_value_oos"] = q_value
        result["fdr_pass"] = q_value <= 0.10

    def _aprovado(res: dict) -> bool:
        ultimo_lid_seg = max(res["ultimo_lid"].values()) if res["ultimo_lid"] else 0
        recente = (ano_atual - 1 - ultimo_lid_seg) <= max_anos_lid

        if criterio_modo == "economico":
            # ── MODO BRASIL: critério ECONÔMICO primário, estatística como
            # guarda-corpo. Calibrado para mercado instável e pobre em dados,
            # onde exigir significância estatística reprova quase tudo (amplitude
            # escassa) e o quant perde a vantagem de "tempos normais" (Abis).
            if res.get("val_est", 0.0) <= 0:
                return False
            # Primário: bater a Selic no HISTÓRICO cheio pela margem (thr_selic).
            m_selic_full = _margem_pct(res.get("val_est", 0.0), res.get("val_selic", 0.0))
            if m_selic_full < thr_selic:
                return False
            # Segundo portão: bater também o ingênuo 1/N (Pesos Iguais). O
            # Livro do Sistema Quant (cap. 9) define a aprovação como DOIS
            # exames — "se a estratégia não bate a renda fixa por uma margem,
            # não vale o risco; se toda a inteligência não supera dividir
            # igualmente, a inteligência é decorativa" — e só aprova quem passa
            # nos dois. O modo econômico lia apenas o primeiro: o controle
            # "Margem mín. vs Pesos Iguais" ficava INERTE na tela, dando ao
            # usuário a impressão de um piso que nunca era testado. Usa a janela
            # cheia para casar com o teste vs Selic acima (mesma janela).
            if usar_ew_como_criterio and res.get("val_ew", 0.0) > 0:
                if _margem_pct(res.get("val_est", 0.0), res.get("val_ew", 0.0)) < thr_ew:
                    return False
            # Guarda-corpo estatístico: reprova só EVIDÊNCIA CONTRA — sinal
            # claramente anti-preditivo. NÃO exige prova positiva de significância.
            _ic = float(res.get("rank_ic_mean", float("nan")))
            if np.isfinite(_ic) and _ic < -0.05:
                return False
        else:
            # ── MODOS ESTATÍSTICOS: exigem poder preditivo POSITIVO + significância.
            if res.get("val_est_oos", 0.0) <= 0:
                return False
            if int(res.get("rank_ic_years", 0)) < 2:
                return False
            if not np.isfinite(float(res.get("rank_ic_mean", float("nan")))):
                return False
            if float(res.get("rank_ic_mean")) <= 0:
                return False
            if usar_gate_sinal:
                # Significância do SINAL (Rank-IC) — Grinold-Kahn, macro-neutra.
                # Regra compartilhada: ausência de p-valor (sem dispersão entre
                # os Rank-ICs anuais) NÃO aprova — num modo que exige prova
                # positiva, "não deu para testar" não é prova — e também não é
                # evidência contra: o segmento fica "🟡 Inconclusivo",
                # nunca "❌ Reprovado (evidência contra)".
                if not sinal_significante(res.get("p_value_ic")):
                    return False
            else:
                # Significância do RETORNO de 24m + correção FDR.
                if not res.get("fdr_pass", False):
                    return False
            # Consistência vs pares (Equal-Weight), piso opcional thr_ew.
            m_ew = _margem_pct(res["val_est_oos"], res["val_ew_oos"])
            if usar_ew_como_criterio and res["val_ew_oos"] > 0 and m_ew < thr_ew:
                return False

        # Teste de seleção (todos os modos): o excesso mensal sobre Pesos
        # Iguais na validação, com intervalo. Antes o modo econômico podia
        # aprovar segmento cuja escolha de líderes perdia do 1/N fora da
        # amostra, porque só olhava a margem acumulada no histórico cheio.
        if _selecao.reprova(res.get("selecao_excesso"), exigir_vantagem_selecao):
            return False
        if not recente:
            return False
        # Trilha de resiliência estrutural (Damodaran, opcional em qualquer modo):
        # ROIC acima do risco-livre na média E na maioria dos anos.
        if exigir_resiliencia:
            _rs = float(res.get("roic_spread_mean", float("nan")))
            _hr = float(res.get("roic_hit_rate", float("nan")))
            if not np.isfinite(_rs) or _rs < thr_roic_spread:
                return False
            if np.isfinite(_hr) and _hr < 0.5:
                return False
        return True

    aprovados  = [r for r in resultados if _aprovado(r)]
    reprovados = [r for r in resultados if not _aprovado(r)]

    # ── CUSTO DO FILTRO DE RESILIÊNCIA ───────────────────────────────────────
    # Medido em 29/07/2026 rodando o motor sem navegador: com o filtro
    # DESLIGADO a carteira saiu com 10 nomes e 23% defensivos; ligado a 5 p.p.,
    # caiu para 6 nomes e 83% cíclicos. Não é bug — é o corte por ROIC pesando
    # contra setores regulados (só 20% das utilities superam a Selic em 5 p.p.,
    # contra 27% das cíclicas). O usuário precisa VER esse custo, não deduzi-lo.
    if exigir_resiliencia and resultados:
        from core.b3_holdings_health import classify_cycle

        def _sem_resiliencia(res: dict) -> bool:
            _rs = float(res.get("roic_spread_mean", float("nan")))
            _hr = float(res.get("roic_hit_rate", float("nan")))
            reprova_rs = (not np.isfinite(_rs)) or _rs < thr_roic_spread
            reprova_hr = np.isfinite(_hr) and _hr < 0.5
            return reprova_rs or reprova_hr

        _cortados = [r for r in reprovados if _sem_resiliencia(r)]
        if _cortados:
            _por_classe: dict[str, int] = {}
            for _res in _cortados:
                _classe = classify_cycle(_res.get("setor"))
                _por_classe[_classe] = _por_classe.get(_classe, 0) + 1
            _def = _por_classe.get("defensivo", 0)
            _cic = _por_classe.get("ciclico", 0)
            _detalhe = (f" — {_def} defensivo(s) e {_cic} cíclico(s)"
                        if (_def or _cic) else "")
            st.info(
                f"**Custo do filtro de resiliência**: {len(_cortados)} segmento(s) "
                f"reprovado(s) por ROIC abaixo de Selic + {thr_roic_spread:.0%}"
                f"{_detalhe}. O corte por ROIC prejudica setores REGULADOS "
                "(utilidade pública, saneamento), cujo retorno tem limite por "
                "contrato de concessão. Desligue o filtro para comparar a "
                "carteira sem ele.",
                icon="🔎")

    # ── AUDITORIA DE SEGMENTOS: a tabela saiu da tela ─────────────────────────
    # Pedido do dono do projeto (30/10/2026). A aprovação acima é a mesma; o
    # que a tabela declarava sobre os limites dela vai para Configurações →
    # Restrições.
    cobertura_validacao_total = PITCoverage()
    for resultado in resultados:
        cobertura = resultado.get("pit_coverage_validacao")
        if isinstance(cobertura, PITCoverage):
            cobertura_validacao_total = cobertura_validacao_total + cobertura
    if cobertura_validacao_total.cobertura_medida < 1.0:
        detalhe_tecnico(
            "A aprovação quantitativa dos segmentos permanece uma "
            "diligência/simulação metodológica na parcela sem vintage medido; "
            "não é validação point-in-time integral.",
            codigo="portfolio_b3.validacao_pit_parcial")
    if criterio_modo == "economico":
        _modo_txt = (
            "**Critério: Econômico (Brasil).** A aprovação é ECONÔMICA e medida "
            "no **histórico cheio** — ou seja, **dentro da amostra** (*in-sample*): "
            "a estratégia precisa bater a Selic pela margem configurada e, se o "
            "piso vs Pesos Iguais estiver ligado, também o ingênuo 1/N. É robusto "
            "a amostra pequena e adequado a mercado instável, mas **não é prova "
            "fora da amostra**: parte da margem pode ser ajuste ao passado. A "
            "estatística vira **guarda-corpo** — só reprova sinal claramente "
            "anti-preditivo (Rank-IC < −0,05); **não exige** significância. "
            "⚠️ Para medir quanto do resultado é ajuste ao passado, rode também "
            "em **Sinal fundamental (Rank-IC)** e compare os aprovados."
        )
    elif usar_gate_sinal:
        _modo_txt = (
            "**Critério: Sinal fundamental (Rank-IC).** A aprovação exige que o poder "
            "preditivo (Rank-IC) seja estatisticamente significativo — **valor-p do "
            "sinal abaixo de 10%** — medido em muitos anos × nomes (macro-neutro, alto "
            "poder). São **três** desfechos, não dois: **(1)** valor-p abaixo de 10% → "
            "aprova; **(2)** valor-p de 10% ou mais → não aprova, porque o Rank-IC "
            "médio não se distingue do acaso nesta amostra; **(3)** **sem valor-p** → "
            "os Rank-ICs anuais não variaram o bastante entre si para estimar o "
            "erro-padrão, então **o teste não chegou a ser feito**. No terceiro caso o "
            "segmento também não é aprovado — um critério que exige prova positiva não "
            "aprova sem teste —, mas isso é **ausência de medição, não evidência "
            "contra**: o segmento fica 🟡 *Inconclusivo (sem significância)*, nunca "
            "❌ *Reprovado (evidência contra)* por esse motivo. "
            "O valor-p do retorno de 24m vira **diagnóstico** e não reprova."
        )
    else:
        _modo_txt = (
            "**Critério: Retorno de 24m (FDR).** A aprovação exige **q-valor ≤ 10%** "
            "após o controle de falsos positivos de Benjamini-Hochberg sobre o retorno "
            "recente. Mais frágil: penaliza empresas boas num ciclo macro adverso."
        )
    _resil_txt = (
        " **+ Resiliência (Damodaran):** também exige ROIC das líderes acima da "
        "Selic (piso do custo de capital) — na média (spread mínimo configurado) e "
        "em pelo menos metade dos anos — para separar deterioração real de "
        "adversidade conjuntural."
        if exigir_resiliencia else ""
    )
    _wf_txt = (
        " **Validação: walk-forward.** As margens e o valor-p do retorno cobrem "
        "TODO o histórico point-in-time (vários regimes), não só os últimos meses."
        if walk_forward else ""
    )
    _comum_txt = (
        " Todos os modos exigem liderança recente e passam pelo teste de "
        "seleção: excesso mensal sobre Pesos Iguais na validação com intervalo "
        "de 90% inteiro abaixo de zero reprova"
        + (" — e, com a opção ligada, só aprova intervalo inteiro acima de zero."
           if exigir_vantagem_selecao else ".")
        if criterio_modo == "economico" else
        " Os modos estatísticos exigem ainda pelo menos 2 anos de poder preditivo "
        "(Rank-IC) com média positiva, bater os Pesos Iguais do segmento e "
        "liderança recente; segmentos sem retornos mensais úteis ficam reprovados "
        "por dados insuficientes."
    )
    detalhe_tecnico(_modo_txt + _comum_txt + _resil_txt + _wf_txt,
                    codigo="portfolio_b3.criterio_de_aprovacao")
    # A tabela que mostrava o efeito mínimo detectável saiu da tela; o limite
    # do teste continua valendo e segue registrado em Restrições.
    detalhe_tecnico(
        "O teste de poder preditivo (Rank-IC) por segmento tem efeito mínimo "
        "detectável alto: com mediana de 3 empresas por segmento na B3, fica "
        "cego para efeitos moderados.",
        codigo="portfolio_b3.efeito_minimo_detectavel")

    # ── SEGMENTOS APROVADOS ───────────────────────────────────────────────────
    if aprovados and mostrar_audit:
        st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                    unsafe_allow_html=True)
        _sec_hdr(f"✅ Segmentos Aprovados ({len(aprovados)})")
        for res in sorted(aprovados,
                          key=lambda r: _margem_pct(r["val_est"], r["val_selic"]),
                          reverse=True):
            _bloco_segmento(res, df_set, thr_selic, thr_ew, max_anos_lid)

    # ── EVIDÊNCIA NO UNIVERSO (amplitude real, sem multiplicidade) ───────────
    _render_evidencia_universo(resultados)

    # ── ESTRATÉGIA: rota de valor é a padrão (decisão de 26/11/2026) ─────────
    # A escolha vem antes do portão qualitativo: a rota de valor e a nota +
    # fatores não passam por ele, e abrir a aba na padrão não gasta chamada
    # de LLM. A líder de cada segmento continua inteira atrás da terceira opção.
    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _estrategia = _nota_fatores.escolher_estrategia()
    if _estrategia == _nota_fatores.ESTRATEGIA_ROTA_VALOR:
        _rota_rota_valor(
            aprovados or resultados, df_precos_all,
            selic_hist=selic_hist, taxa_selic_aa=taxa_selic_aa,
            resultados=resultados, df_set=df_set,
        )
        return
    if _estrategia == _nota_fatores.ESTRATEGIA_NOTA_FATORES:
        _rota_nota_fatores(
            aprovados or resultados, df_precos_all,
            selic_hist=selic_hist, taxa_selic_aa=taxa_selic_aa,
        )
        return

    # ── EMPRESAS LÍDERES PARA O PRÓXIMO ANO ──────────────────────────────────
    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr(f"📋 Empresas líderes para o próximo ano ({ano_atual})")
    st.caption(f"Apenas segmentos aprovados · Para compra em {ano_atual}")
    # Filtro nota + fatores (em teste, 22/11/2026): os piores 30% do sinal do
    # universo não entram; o próximo do mesmo segmento herda a vaga. Desligado
    # por padrão até a medição fora da amostra mostrar ganho.
    _filtro_nf_ligado, _piores_nf = _nota_fatores.escolher_filtro_lider()
    _barra_nf = _piores_nf.__contains__ if _piores_nf else None
    filtro_nf_log: list[dict] = []

    # ── Gate qualitativo: pré-avalia as candidatas com barra de progresso ────
    # (as avaliações são cacheadas — reruns e substitutos reaproveitam)
    quali_log: dict = {"vetados": [], "substituicoes": [], "ressalvas": {},
                       "nao_avaliados": {}, "avisos_ancoragem": {}}
    _gate_ativo = bool(st.session_state.get("pb3_gate_quali")) and quali_gate_disponivel()
    # Piso absoluto de qualidade (determinístico, sem rede). Ligado por padrão:
    # sem ele o app entrega o líder do segmento seja ele qual for, e a única
    # defesa é o usuário ler a seção de saúde.
    piso_log: dict = {"reprovados": [], "substituicoes": [], "sem_substituto": [],
                "afrouxado_por_viabilidade": []}
    _piso_ativo = bool(st.session_state.get("pb3_piso_qualidade", True))
    intel_log: dict = veredito.novo_log_selecao()
    if aprovados:
        # Pré-avalia as candidatas do portão da Inteligência: a primeira
        # montagem lê fundamentos, valuation e notícias de cada uma.
        _pend_i = []
        for res in aprovados:
            _rp = sorted(res["score_proximo"].items(),
                         key=lambda x: (-float(x[1]), str(x[0])))
            _pend_i += [(str(t), res.get("setor")) for t, _ in _rp[:2]]
        _cache_i = st.session_state.get("pb3_intel_cache", {})
        _pend_i = [(t, s_) for t, s_ in dict.fromkeys(_pend_i)
                   if t.upper().replace(".SA", "") not in _cache_i]
        if _pend_i:
            with st.spinner("Inteligência dos Ativos: avaliando "
                            f"{len(_pend_i)} candidatas…"):
                for _tk, _st in _pend_i:
                    try:
                        _intel_avaliar_cached(_tk, _st)
                    except Exception:  # noqa: BLE001 - o portão nomeia a falha
                        pass
    if _gate_ativo and aprovados:
        _pend: list[str] = []
        for res in aprovados:
            _rp = sorted(res["score_proximo"].items(),
                         key=lambda x: (-float(x[1]), str(x[0])))
            if _rp:
                _pend.append(str(_rp[0][0]))
                _tm = res.get("ticker_maior_part")
                if _tm and str(_tm) != str(_rp[0][0]):
                    _pend.append(str(_tm))
        _pend = [t for t in dict.fromkeys(_pend)
                 if t not in st.session_state.get("pb3_quali_cache", {})]
        if _pend:
            _pg = st.progress(0, text="Parecer qualitativo (LLM) das líderes…")
            for _i, _tk in enumerate(_pend):
                _pg.progress(_i / len(_pend), text=f"Parecer qualitativo: {_tk}…")
                _quali_avaliar_cached(_tk)
            _pg.empty()

    proximos: list[dict] = []
    for res in aprovados:
        score_prox = res["score_proximo"]
        pesos_p    = dict(res["pesos_prox"])  # cópia: o gate pode realocar peso
        part_hist  = res["participacao"]
        ano_ref    = int(res.get("ano_ref_score", ano_atual - 1))
        ranked_prox = sorted(score_prox.items(),
                             key=lambda x: (-float(x[1]), str(x[0])))
        if not ranked_prox:
            continue

        ticker_lider = ranked_prox[0][0]
        ticker_maior = res.get("ticker_maior_part")
        selecionados = [ticker_lider]
        maior_info: tuple[bool, str, int | None, int | None] | None = None

        if ticker_maior and ticker_maior != ticker_lider:
            maior_info = _pode_incluir_maior_participacao(
                str(ticker_maior), res.get("ultimo_lid", {}), score_prox,
                ano_ref, int(max_anos_lid),
            )
            if maior_info[0]:
                selecionados.append(str(ticker_maior))

        # PISO ABSOLUTO antes do gate de LLM: é determinístico e não custa
        # chamada de API, então filtrar aqui evita pedir parecer sobre nome que
        # já está reprovado. A vaga do segmento é preservada por substituição —
        # é o que permite exigir qualidade SEM abrir mão de diversificação.
        if _piso_ativo:
            selecionados = _aplicar_piso_qualidade(
                selecionados, ranked_prox, df_mult_todos, pesos_p,
                f"{res['setor']} › {res['segmento']}", piso_log,
                float(taxa_selic_aa),
            )

        # FILTRO NOTA + FATORES (opcional): depois do piso, antes dos portões.
        # O substituto passa na guarda e no piso; os piores seguem barrados nas
        # trocas seguintes (``exclui_extra``). A medição refaz o mesmo passo
        # (scripts/medir_lider_filtro_nota_fatores_b3.py).
        if _piores_nf:
            from core.b3_nota_fatores import trocar_piores as _trocar_piores_nf
            from core.b3_quality_floor import reprovados as _reprovados_piso
            _rep_piso = (_reprovados_piso(df_mult_todos, [t for t, _ in ranked_prox],
                                          selic=float(taxa_selic_aa))
                         if _piso_ativo else frozenset())
            selecionados, pesos_p, _trocas_nf = _trocar_piores_nf(
                selecionados, ranked_prox, pesos_p, _piores_nf,
                exclui=lambda c, _r=_rep_piso: (_entry_guard_exclui(entry_guard, c)
                                                or c in _r))
            filtro_nf_log.extend({**t, "segmento": f"{res['setor']} › {res['segmento']}"}
                                 for t in _trocas_nf)

        # PORTÃO DA INTELIGÊNCIA DOS ATIVOS, sempre ligado: o mesmo veredito
        # da aba Inteligência e dos chats. Determinístico; antes do parecer
        # de LLM pelo mesmo motivo do piso.
        selecionados = _aplicar_portao_inteligencia(
            selecionados, ranked_prox, entry_guard, pesos_p,
            f"{res['setor']} › {res['segmento']}", intel_log,
            setor=res.get("setor"), exclui_extra=_barra_nf,
        )

        if _gate_ativo:
            selecionados = _aplicar_gate_qualitativo(
                selecionados, ranked_prox, entry_guard, pesos_p,
                f"{res['setor']} › {res['segmento']}", quali_log,
                exclui_extra=_barra_nf,
            )

        for tk in selecionados:
            score = score_prox.get(tk, 0.0)
            peso  = pesos_p.get(tk, 0.0)
            entry = entry_guard.get(str(tk).upper().replace(".SA", ""), {}) if isinstance(entry_guard, dict) else {}
            has_entry = bool(entry)
            status_entrada = str(entry.get("status_entrada", ""))
            score_entrada = float(entry.get("score_entrada", 0.0) or 0.0)
            if float(peso or 0.0) <= 0.0:
                continue
            status_norm = status_entrada.lower()
            if has_entry and (status_norm.startswith("exclu") or score_entrada < 30.0):
                continue
            motivos = []
            if has_entry and status_norm.startswith("observ"):
                motivos.append(f"Score Entrada em observacao ({score_entrada:.1f})")
            if tk == ticker_lider:
                motivos.append(f"Líder no Score ({ano_ref})")
            max(part_hist, key=part_hist.get) if part_hist else None
            if ticker_maior == tk:
                if maior_info and maior_info[1]:
                    motivos.append(maior_info[1])
                else:
                    motivos.append("Maior participação no segmento")
            if _piso_ativo:
                _sub_piso = next((s["sai"] for s in piso_log["substituicoes"]
                                  if s["entra"] == tk), None)
                if _sub_piso:
                    motivos.append(f"Entrou por piso de qualidade sobre {_sub_piso}")
                _motivo_afr = _motivo_afrouxamento_lider(tk, piso_log)
                if _motivo_afr:
                    motivos.append(_motivo_afr)
            _sub_nf = next((t["sai"] for t in filtro_nf_log if t["entra"] == tk), None)
            if _sub_nf:
                motivos.append(f"Entrou pelo filtro nota + fatores sobre {_sub_nf}")
            _sub_intel = next((s["sai"] for s in intel_log["substituicoes"]
                               if s["entra"] == tk), None)
            if _sub_intel:
                motivos.append(f"Entrou pela Inteligência dos Ativos sobre {_sub_intel}")
            if any(s["tk"] == tk for s in intel_log["indisponiveis"]):
                motivos.append("Não avaliado pela Inteligência dos Ativos (avaliação indisponível)")
            motivos.extend(_motivos_dy_sustentavel(tk, df_mult_todos))
            _aval_quali = (st.session_state.get("pb3_quali_cache", {}).get(tk)
                           if _gate_ativo else None)
            if _gate_ativo:
                _sub_de = next((s["sai"] for s in quali_log["substituicoes"]
                                if s["entra"] == tk), None)
                if _sub_de:
                    motivos.append(f"Entrou por veto qualitativo a {_sub_de}")
                if tk in quali_log["ressalvas"]:
                    motivos.append("Parecer LLM com ressalva")
                if tk in quali_log["nao_avaliados"]:
                    motivos.append("Não avaliado pelo portão (parecer LLM indisponível)")
            nome_row = df_set[df_set["ticker"] == tk]
            nome = nome_row["nome_empresa"].iloc[0][:24] if not nome_row.empty else tk
            proximos.append({
                "tk": tk, "nome": nome, "score": score, "peso": peso,
                "score_sem_par": bool(res.get("score_sem_par")),
                "score_entrada": score_entrada,
                "status_entrada": status_entrada,
                "motivos": motivos,
                "setor": res["setor"],
                "subsetor": res["subsetor"],
                "segmento": res["segmento"],
                "alpha_selic": _margem_pct(res.get("val_est_oos", 0.0), res.get("val_selic_oos", 0.0)),
                "alpha_ew": _margem_pct(res.get("val_est_oos", 0.0), res.get("val_ew_oos", 0.0)),
                "rank_score": _rank_ticker(score_prox, tk),
                "ano_lider": ano_ref if tk == ticker_lider else res.get("ultimo_lid", {}).get(tk),
                "quali": ({"classificacao": _aval_quali.get("classificacao"),
                           "motivo": str(_aval_quali.get("motivo", ""))[:300]}
                          if _aval_quali else None),
            })

    # Orçamento explícito: cada segmento aprovado recebe a mesma fração da
    # carteira; dentro dele, os líderes selecionados dividem o orçamento pelos
    # pesos do score. Pesos internos de segmentos distintos não são comparáveis.
    _seg_groups: dict[tuple[str, str, str], list[dict]] = {}
    for item in proximos:
        key = (item["setor"], item["subsetor"], item["segmento"])
        _seg_groups.setdefault(key, []).append(item)
    _seg_budget = 1.0 / len(_seg_groups) if _seg_groups else 0.0
    for group_items in _seg_groups.values():
        local_total = sum(float(item.get("peso") or 0.0) for item in group_items)
        for item in group_items:
            item["peso"] = (
                _seg_budget * float(item.get("peso") or 0.0) / local_total
                if local_total > 0 else _seg_budget / len(group_items)
            )

    # Remove duplicatas (mesmo ticker em múltiplos segmentos), somando os
    # orçamentos atribuídos e preservando a melhor ficha/motivos.
    mapa_prox: dict[str, dict] = {}
    for p in sorted(proximos, key=lambda x: x["score"], reverse=True):
        tk = p["tk"]
        if tk not in mapa_prox:
            mapa_prox[tk] = p
            continue
        cur = mapa_prox[tk]
        combined_weight = float(cur.get("peso") or 0.0) + float(p.get("peso") or 0.0)
        combined_motivos = list(dict.fromkeys(
            (cur.get("motivos") or []) + (p.get("motivos") or [])
        ))
        if float(p.get("score", 0.0)) > float(cur.get("score", 0.0)):
            cur.update({k: v for k, v in p.items() if k != "motivos"})
        cur["peso"] = combined_weight
        cur["motivos"] = combined_motivos
    proximos_uniq = sorted(mapa_prox.values(),
                           key=lambda x: (-float(x.get("score") or 0.0), str(x["tk"])))

    # ── PISO DE NEGOCIABILIDADE POR CLASSE ───────────────────────────────────
    # ANTES da correlação, porque dali em diante o ticker é usado para buscar
    # série de preços: trocar depois mediria a correlação de um papel que não
    # está na carteira.
    #
    # Sem toggle, de propósito. Os perfis existem porque parâmetro demais degrada
    # a carteira em silêncio; este não tem contrapartida a calibrar — troca ON
    # por PN da MESMA empresa quando a irmã negocia muito mais. A tese não muda,
    # só a facilidade de sair. Nunca exclui ativo: isso sim custaria
    # diversificação e seria decisão do usuário.
    liq_trocas: list[dict] = []
    liq_avisos: list[str] = []
    if proximos_uniq:
        from core.b3_holdings_health import CRITICO, check_holdings
        from core.b3_liquidity import LiquidityPolicy, aplicar_piso_de_liquidez
        try:
            _giro = _db.load_giro_diario(trocas=_trocas)
            # o código substituído ainda ativo não é classe irmã do atual
            _irmas = _troca.dobrar_irmas(_db.load_classes_irmas(), _mapa_troca)
        except Exception:  # noqa: BLE001 - dado ausente não decide, mas é nomeado
            logger.exception("Giro diário/classes irmãs indisponíveis; piso de "
                             "negociabilidade não aplicado")
            _giro, _irmas = {}, {}

        if not (_giro and _irmas):
            # INF-M4: dado ausente não decide — mas a carteira sai sem o piso,
            # e antes isso era indistinguível de "nenhuma troca necessária".
            liq_avisos.append(
                "Piso de negociabilidade **não aplicado**: "
                + ("giro diário" if not _giro else "classes irmãs")
                + " indisponível. Ordinárias pouco negociadas não foram "
                "trocadas pela classe irmã."
            )
        else:
            _candidatas = sorted({
                t for tk in (str(i["tk"]).upper() for i in proximos_uniq)
                for t in _irmas.get(tk, (tk,))
            })
            _saude_liq = {
                h.ticker: h for h in check_holdings(
                    df_mult_todos, _candidatas, selic=float(taxa_selic_aa))
            }

            def _veto_liquidez(candidata: str) -> str | None:
                """Impede que a troca entre com papel que o piso reprovaria."""
                # Filtro nota + fatores ligado: a classe irmã entre os piores
                # não volta pela troca ON/PN (a barreira das outras trocas).
                if _barra_nf and _barra_nf(str(candidata).upper()):
                    return "entre os 30% piores da nota + fatores"
                h = _saude_liq.get(str(candidata).upper())
                if h is None:
                    return "sem dados de saúde para a classe irmã"
                if h.nivel == CRITICO:
                    return f"reprovada no piso de qualidade ({h.resumo})"
                return None

            proximos_uniq, liq_trocas, liq_avisos = aplicar_piso_de_liquidez(
                proximos_uniq, _irmas, _giro,
                policy=LiquidityPolicy(), veto=_veto_liquidez,
            )
            for _t in liq_trocas:
                for _item in proximos_uniq:
                    if _item["tk"] == _t["entra"]:
                        _nome_row = df_set[df_set["ticker"] == _t["entra"]]
                        if not _nome_row.empty:
                            _item["nome"] = _nome_row["nome_empresa"].iloc[0][:24]
                        _item["motivos"] = list(_item.get("motivos") or []) + [
                            f"Classe trocada de {_t['sai']} (mais negociável)"]

    # ── DIVERSIFICAÇÃO POR CORRELAÇÃO ────────────────────────────────────────
    # A seleção por segmento é decidida sem olhar para os OUTROS segmentos —
    # produz diversificação nominal (segmentos distintos, mesmo fator de risco
    # macro). Aqui, sobre a lista já deduplicada: (1) troca o mais fraco de um
    # par muito correlacionado pelo próximo do ranking do MESMO segmento, se
    # isso reduzir a correlação média; (2) repondera por min-variance
    # (Ledoit-Wolf), encolhendo quem carrega risco redundante mesmo sem sair
    # da carteira.
    from core.b3_correlation_diversification import (
        MIN_OBS_CORRELACAO,
        average_pairwise_correlation,
        common_returns_for_comparison,
        correlation_coverage,
        correlation_matrix,
        diversification_index,
        high_correlation_pairs,
        monthly_returns_for,
    )

    corr_log: list[dict] = []
    corr_diag: dict = {"aplicado": False, "motivo_pulado": None}
    if diversificar_corr and proximos_uniq:
        _universo_tickers = [it["tk"] for it in proximos_uniq] + [
            str(tk) for res in aprovados for tk in res["score_proximo"]
        ]
        _returns_universo = monthly_returns_for(df_precos_all, _universo_tickers)
        # O diagnóstico usa a mesma carteira integral da decisão. Um ticker
        # sem série torna a evidência insuficiente, em vez de desaparecer da
        # métrica de correlação exibida.
        _cols_antes = [it["tk"] for it in proximos_uniq]
        if len(_cols_antes) < 2:
            corr_diag["motivo_pulado"] = "menos de 2 ativos na carteira para comparar"
        else:
            _returns_antes = common_returns_for_comparison(
                _returns_universo, _cols_antes, MIN_OBS_CORRELACAO
            )
            if _returns_antes.empty:
                corr_diag["motivo_pulado"] = (
                    "sem janela comum suficiente para comparar a carteira "
                    f"(mínimo de {MIN_OBS_CORRELACAO} retornos mensais)"
                )
            else:
                _ok_pares, _tot_pares = correlation_coverage(
                    _returns_universo[_cols_antes], MIN_OBS_CORRELACAO
                )
                if _tot_pares and (_ok_pares / _tot_pares) < _MIN_CORR_PAIR_COVERAGE:
                    corr_diag["motivo_pulado"] = (
                        f"sobreposição de preço insuficiente entre os ativos "
                        f"({_ok_pares}/{_tot_pares} pares com ≥{MIN_OBS_CORRELACAO} "
                        "meses em comum)"
                    )
                else:
                    _corr_antes = correlation_matrix(_returns_antes)
                    avg_antes = average_pairwise_correlation(_corr_antes)
                    div_antes = diversification_index(
                        {it["tk"]: float(it.get("peso") or 0.0) for it in proximos_uniq}
                    )

                    proximos_uniq, corr_log = _aplicar_diversificacao_correlacao(
                        proximos_uniq, aprovados, _returns_universo, entry_guard,
                        threshold=corr_threshold, exclui_extra=_barra_nf,
                    )

                    _cols_dep = [it["tk"] for it in proximos_uniq]
                    _returns_depois = common_returns_for_comparison(
                        _returns_universo, _cols_dep, MIN_OBS_CORRELACAO
                    )
                    _corr_depois = (
                        correlation_matrix(_returns_depois)
                        if len(_cols_dep) >= 2 and not _returns_depois.empty else pd.DataFrame()
                    )
                    avg_depois_subst = average_pairwise_correlation(_corr_depois)

                    _mk_res = None
                    _ret_final = _returns_depois
                    if len(_cols_dep) >= 2 and len(_ret_final) >= MIN_OBS_CORRELACAO:
                        try:
                            from core.markowitz import (
                                min_variance_capped,
                                pesos_hibridos_score_markowitz,
                            )
                            _mk_res = min_variance_capped(
                                _cols_dep, _ret_final[_cols_dep].to_numpy(),
                                cap=cap, shrinkage=True,
                            )
                            _score_weights = {
                                it["tk"]: float(it.get("peso") or 0.0) for it in proximos_uniq
                            }
                            _blended = pesos_hibridos_score_markowitz(
                                _score_weights, _mk_res, alpha=corr_alpha, cap=cap,
                            )
                            for item in proximos_uniq:
                                if item["tk"] in _blended:
                                    item["peso"] = _blended[item["tk"]]
                        except Exception as exc:
                            corr_diag["reponderacao_pulada"] = (
                                f"otimização min-variance falhou ({type(exc).__name__})"
                            )

                    div_depois = diversification_index(
                        {it["tk"]: float(it.get("peso") or 0.0) for it in proximos_uniq}
                    )
                    corr_diag.update({
                        "aplicado": True,
                        "avg_corr_antes": avg_antes,
                        "avg_corr_apos_substituicao": avg_depois_subst,
                        "div_index_antes": div_antes,
                        "div_index_depois": div_depois,
                        "markowitz_method": _mk_res.method if _mk_res else None,
                        "markowitz_convergiu": _mk_res.converged if _mk_res else None,
                        "pares_alta_correlacao_restantes": (
                            high_correlation_pairs(_corr_depois, corr_threshold)
                            if len(_cols_dep) >= 2 else []
                        ),
                    })

    from core.portfolio_constraints import (
        minimum_assets_for_cap,
        project_capped_simplex,
        project_dual_capped,
    )
    _required_global = minimum_assets_for_cap(cap)
    _portfolio_viavel = len(proximos_uniq) >= _required_global
    # Limites que não fecham NÃO trocam mais a carteira pela composição para
    # revisão (decisão do usuário de 16/11/2026): a tela fica na rota normal,
    # com os líderes dos segmentos aprovados, e diz quais limites ficaram de
    # fora. A revisão escolhe por outra regra (uma por segmento, inclusive dos
    # reprovados), que nenhuma medição cobre. Os pesos aqui seguem a conta de
    # `core.b3_oos_carteira.montar_carteira`: poucos ativos para o cap -> sem
    # projeção, normalizado; tetos que não fecham -> o que a projeção conjunta
    # devolve, normalizado. Como a carteira relaxada não pode ser salva, a
    # medição OOS (achado D1: poucos ativos desde a oos-carteira-2.4.0, tetos
    # desde a 2.6.0) conta a safra relaxada nos DOIS casos como CAIXA a Selic;
    # estes pesos entram só na sensibilidade. A regra mora em
    # `core.b3_oos_carteira.carteira_salvavel`, que espelha o `disabled` do
    # botão de salvar abaixo. A revisão fica só para quando não sobra nenhum
    # líder.
    _limites_relaxados: list[str] = []
    # A rota de revisão mostra a composição possível e, em seguida, os MESMOS
    # painéis analíticos da rota normal. De 10/09 a 13/11/2026 ela dava
    # `return` logo após os cards, e a tela perdia os Patches 1-5, o desempenho
    # da safra vigente e as safras ano a ano contra Selic/EW sem aviso nenhum.
    _args_revisao = dict(
        resultados=resultados, aprovados=aprovados, proximos_uniq=proximos_uniq,
        df_mult_todos=df_mult_todos, df_set=df_set, entry_guard=entry_guard,
        cap=cap, teto_setor=float(teto_setor), teto_ciclico=float(teto_ciclico),
        taxa_selic_aa=float(taxa_selic_aa),
        vetados={item["tk"] for item in quali_log["vetados"]},
        df_precos_all=df_precos_all, selic_hist=selic_hist,
    )
    if proximos_uniq and _portfolio_viavel:
        if not corr_diag.get("aplicado"):
            # Comportamento original: pesos só do orçamento/score, projetados no cap.
            _projected = project_capped_simplex(
                {item["tk"]: float(item.get("peso") or 0.0) for item in proximos_uniq},
                cap,
            )
            for item in proximos_uniq:
                item["peso"] = _projected[item["tk"]]
        elif any(float(it.get("peso") or 0.0) > cap + 1e-6 for it in proximos_uniq):
            # A reponderação por correlação já aplica o cap internamente; isto é
            # só uma salvaguarda para quando ela foi pulada por dados insuficientes.
            _projected = project_capped_simplex(
                {item["tk"]: float(item.get("peso") or 0.0) for item in proximos_uniq},
                cap,
            )
            for item in proximos_uniq:
                item["peso"] = _projected[item["tk"]]

        # ── TETOS DE CONCENTRAÇÃO (setor + classe de ciclo) ───────────────
        # Segmento não é setor, e setor não é fator: quatro segmentos podem
        # viver em dois setores e num único fator de risco. Os dois tetos são
        # aplicados EM CONJUNTO — aplicá-los em sequência fazia o segundo
        # desfazer o primeiro em silêncio (a varredura automatizada de
        # 29/07/2026 flagrou Utilidade Pública a 25,2% com teto de 25%).
        if teto_setor < 1.0 or teto_ciclico < 1.0:
            from core.b3_holdings_health import classify_cycle
            _mapa_setor: dict[str, str] = {}
            if df_set is not None and not df_set.empty and "SETOR" in df_set.columns:
                _ctk = "ticker" if "ticker" in df_set.columns else "Ticker"
                if _ctk in df_set.columns:
                    _mapa_setor = {str(r[_ctk]).upper(): str(r["SETOR"] or "")
                                   for _, r in df_set.iterrows()}
            _pesos_ini = {item["tk"]: float(item.get("peso") or 0.0)
                          for item in proximos_uniq}
            _grupos = {item["tk"]: _mapa_setor.get(str(item["tk"]).upper(), "")
                       for item in proximos_uniq}
            _eh_ciclico = {
                item["tk"]: classify_cycle(
                    _mapa_setor.get(str(item["tk"]).upper(), "")) == "ciclico"
                for item in proximos_uniq
            }
            _pesos_fin, _avisos_tetos = project_dual_capped(
                _pesos_ini, _grupos, _eh_ciclico, cap,
                float(teto_setor), float(teto_ciclico),
            )
            # A projeção legada pode devolver pesos normalizados com excesso
            # quando os grupos não comportam 100%. Usar capital residual.
            exceeds = (
                any(weight > cap+1e-6 for weight in _pesos_fin.values())
                or any(sum(_pesos_fin[tk] for tk in _pesos_fin if _grupos[tk] == sector)
                       > float(teto_setor)+1e-6 for sector in set(_grupos.values()))
                or sum(_pesos_fin[tk] for tk in _pesos_fin if _eh_ciclico[tk])
                > float(teto_ciclico)+1e-6
            )
            for item in proximos_uniq:
                item["peso"] = _pesos_fin[item["tk"]]
            if exceeds:
                _limites_relaxados.append(
                    "os tetos por ativo, por setor e por classe de ciclo não "
                    "cabem juntos nestes ativos")
            _n_ciclicos = sum(1 for v in _eh_ciclico.values() if v)
            for _aviso in _avisos_tetos:
                _sufixo = ("" if "classe" not in _aviso.lower() else
                           f" Há {_n_ciclicos} cíclico(s) de "
                           f"{len(proximos_uniq)} ativos — o gargalo está na "
                           "SELEÇÃO, não na ponderação.")
                st.warning(_aviso + _sufixo, icon="⚠️")
    elif proximos_uniq:
        _limites_relaxados.append(
            f"o limite de {cap:.0%} por ativo exige pelo menos "
            f"{_required_global} ativos e a carteira tem {len(proximos_uniq)}")

    if not proximos_uniq:
        _rota_revisao(**_args_revisao)
        return

    _rota_relaxada = bool(_limites_relaxados)
    if _rota_relaxada:
        _normalizar_pesos_relaxados(proximos_uniq)
        _maior = max(proximos_uniq, key=lambda it: float(it.get("peso") or 0.0))
        st.warning(
            "A carteira segue a regra normal, mas não fecha nos limites de "
            "concentração: " + "; ".join(_limites_relaxados) + ". "
            f"Maior peso: {_maior['tk']} com {float(_maior.get('peso') or 0.0):.1%}. "
            "A camada macro não é aplicada e o botão de salvar fica desligado; "
            "por isso a medição fora da amostra conta esta safra como caixa a "
            "Selic, não com estes pesos, que só entram numa sensibilidade à parte. "
            "Para uma carteira dentro dos limites, ligue o cap adaptativo, "
            "afrouxe os tetos ou amplie o universo.",
            icon="⚠️",
        )

    # ── CAMADA MACRO LOCAL ────────────────────────────────────────────────
    # É aplicada depois da correlação e novamente projetada nos mesmos tetos.
    # Assim, o contexto não escolhe empresas nem enfraquece restrições.
    macro_snapshot = None
    macro_turnover = 0.0
    macro_fonte = None
    if proximos_uniq and _portfolio_viavel and not _rota_relaxada:
        macro_fonte = get_macro_source()
        if macro_fonte is not None:
            try:
                macro_snapshot = load_portfolio_macro_snapshot(
                    macro_fonte,
                    asset_class="b3",
                    assets={item["tk"]: item["setor"] for item in proximos_uniq},
                )
            except (SQLAlchemyError, ValueError):
                macro_snapshot = None
        if macro_snapshot is not None:
            from core.macro_data.b3_weights import apply_b3_macro

            base_weights = {
                item["tk"]: float(item.get("peso") or 0.0)
                for item in proximos_uniq
            }
            macro_frame = apply_b3_macro(
                pd.DataFrame([{
                    "symbol": item["tk"], "sector": item["setor"], "weight": item["peso"],
                    "score": item.get("score", 0.0),
                } for item in proximos_uniq]),
                macro_snapshot.impacts,
                mode=macro_mode,
                cap=cap, sector_cap=float(teto_setor), cyclical_cap=float(teto_ciclico),
            )
            proposed = dict(zip(macro_frame["symbol"], macro_frame["weight"]))
            for warning in macro_frame.attrs.get("macro_warnings", []):
                aviso_lacuna("Projeção macro: " + str(warning),
                             codigo="tela.portfolio_b3.projecao_macro_aviso")
            macro_turnover = 0.5 * sum(
                abs(float(proposed[ticker]) - base_weights[ticker])
                for ticker in base_weights
            )
            metadata = macro_frame.set_index("symbol").to_dict("index")
            for item in proximos_uniq:
                item["peso_fundamental"] = base_weights[item["tk"]]
                item["peso"] = float(proposed[item["tk"]])
                item["macro_impact"] = metadata[item["tk"]].get("macro_impact")
                item["macro_score_adjustment"] = metadata[item["tk"]].get(
                    "macro_score_adjustment"
                )
                item["score_contextual"] = metadata[item["tk"]].get(
                    "contextual_score"
                )
        st.session_state["pb3_macro_snapshot"] = macro_snapshot

    if proximos_uniq and not _rota_relaxada:
        if macro_snapshot is None:
            aviso_lacuna(
                "Camada macro indisponível (sem Docker local e sem arquivo publicado recente); os pesos permanecem "
                "fundamentalistas.",
                codigo="tela.portfolio_b3.camada_macro_indisponivel")
        else:
            st.info("O ajuste macro não é previsão.")
            detalhe_tecnico(
                f"{descrever_fonte_macro(macro_fonte)} · corte {macro_snapshot.as_of:%d/%m/%Y %H:%M UTC} · "
                f"cobertura {macro_snapshot.coverage:.0%} · "
                f"turnover macro {macro_turnover:.1%}.",
                codigo="portfolio_b3.macro_fonte_corte")
            from functools import partial

            from core.macro_data.b3_weights import apply_b3_macro
            from design.macro_portfolio import render_historical_macro_path

            render_historical_macro_path(
                asset_class="b3",
                holdings=pd.DataFrame(proximos_uniq).rename(columns={
                    "tk": "symbol", "setor": "sector", "peso": "weight",
                }),
                symbol_column="symbol", sector_column="sector",
                score_column="score", mode=macro_mode,
                key="b3_portfolio_macro_history",
                rebuild=partial(apply_b3_macro, cap=cap, sector_cap=float(teto_setor),
                                cyclical_cap=float(teto_ciclico)),
                signature_context={"caps": [cap, teto_setor, teto_ciclico],
                                   "snapshot": macro_snapshot.snapshot_id},
            )

    _constraint_warnings = sorted({
        warning
        for result in resultados
        for warning in (result.get("constraint_warnings") or [])
    })
    if _constraint_warnings:
        detalhe_tecnico(
            f"Restrições inviáveis em {len(_constraint_warnings)} combinação(ões): "
            "esses casos usaram a carteira de Pesos Iguais apenas dentro do "
            "diagnóstico do segmento. O limite máximo por ativo é reaplicado à "
            "carteira global antes de salvar.\n"
            + "\n".join(_constraint_warnings[:100]),
            codigo="portfolio_b3.restricoes_inviaveis")

    if proximos_uniq:
        _render_cards_empresas(proximos_uniq, ano_atual)
    else:
        st.info("Nenhum líder identificado com os parâmetros atuais.")

    if _piores_nf:
        _nota_fatores.render_trocas_filtro(filtro_nf_log, len(_piores_nf))
        for _t in filtro_nf_log:
            if not _t.get("entra"):
                aviso_lacuna(
                    f"Segmento {_t['segmento']} ficou sem representante: "
                    f"{_t['sai']} está entre os piores do filtro nota + fatores e "
                    "nenhum candidato do mesmo segmento passou.",
                    codigo="tela.portfolio_b3.filtro_nf_vaga_sem_substituto",
                    entidade=_t["segmento"], nivel="warning")

    # ── PISO ABSOLUTO: a seção de transparência saiu da tela ─────────────────
    # Pedido do dono do projeto (30/10/2026). Quem entrou pelo piso, ou por
    # afrouxamento, segue etiquetado no card da líder; o que o card não mostra
    # — o afrouxamento por segmento e a vaga que ficou sem substituto — vai
    # para Configurações → Restrições, para não virar silêncio.
    if _piso_ativo:
        for _msg_afr in _avisos_afrouxamento_piso(piso_log):
            aviso_lacuna(_msg_afr, codigo="tela.portfolio_b3.piso_afrouxado",
                         nivel="warning")
        for vazio in piso_log["sem_substituto"]:
            aviso_lacuna(
                f"Segmento {vazio['segmento']} ficou sem representante: "
                f"{vazio['tk']} foi reprovado pelo piso de qualidade e nenhum "
                "candidato do mesmo segmento passou.",
                codigo="tela.portfolio_b3.piso_vaga_sem_substituto",
                entidade=vazio["segmento"], nivel="warning")

    # ── PORTÃO DA INTELIGÊNCIA: a seção de transparência saiu da tela ────────
    # Mesmo pedido e mesmo critério do piso: a troca segue no card da líder;
    # a vaga que o veto esvaziou e o nome que entrou sem ser avaliado vão
    # para Configurações → Restrições.
    for vazio in intel_log["vagas_vazias"]:
        aviso_lacuna(
            f"Segmento {vazio['segmento']} ficou sem representante: "
            f"{vazio['sai']} foi barrado pela Inteligência dos Ativos e nenhum "
            "candidato do mesmo segmento passou.",
            codigo="tela.portfolio_b3.inteligencia_vaga_vazia",
            entidade=vazio["segmento"], nivel="warning")
    for indisp in intel_log["indisponiveis"]:
        detalhe_tecnico(f"Avaliação indisponível: {indisp['erro']}",
                        codigo="inteligencia.portao_avaliacao_indisponivel",
                        entidade=str(indisp["tk"]))

    # ── SAÚDE DAS SELECIONADAS (cruza as duas rotas) ─────────────────────────
    _render_saude_da_carteira(
        [item["tk"] for item in proximos_uniq] if proximos_uniq else [],
        df_mult_todos, df_set, taxa_selic_aa,
        # Pesos JÁ projetados pelos tetos (project_dual_capped roda acima), que
        # é o que torna a concentração comparável com o limite configurado.
        pesos={item["tk"]: float(item.get("peso") or 0.0)
               for item in (proximos_uniq or [])},
    )

    # ── TRANSPARÊNCIA DO GATE QUALITATIVO ────────────────────────────────────
    if _gate_ativo:
        st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                    unsafe_allow_html=True)
        _sec_hdr("🧠 Gate qualitativo (parecer LLM) — vetos e substituições")
        st.caption(
            "Vem DEPOIS do ranking estatístico. A IA lê o dossiê fixo "
            "(fundamentos, dividendo recorrente e extraordinário, eventos "
            "societários da CVM e alertas sobre os dados) e só veta caso grave "
            "e documentado. Quem entra no lugar é o próximo do ranking do MESMO "
            "segmento. Nada aqui altera score, FDR ou Rank-IC. Se a IA falhar, "
            "ninguém é vetado, mas ninguém é aprovado também: o ativo fica "
            "marcado como não avaliado."
        )
        if quali_log["nao_avaliados"]:
            st.warning(
                f"{len(quali_log['nao_avaliados'])} ativo(s) da carteira NÃO "
                "foram avaliados pelo portão: "
                + ", ".join(f"**{_tk}**" for _tk in quali_log["nao_avaliados"])
                + ". Estão na carteira só pela estatística.",
                icon="⚠️")
            for _tk, _mot in quali_log["nao_avaliados"].items():
                detalhe_tecnico(f"Não avaliado pelo portão (parecer LLM indisponível): {_mot}",
                                codigo="portfolio_b3.gate_nao_avaliado", entidade=str(_tk))
        if not (quali_log["vetados"] or quali_log["substituicoes"]
                or quali_log["ressalvas"] or quali_log["nao_avaliados"]):
            st.markdown("✅ Nenhum veto ou ressalva — todas as líderes "
                        "estatísticas passaram no parecer qualitativo.")
        for v in quali_log["vetados"]:
            st.markdown(f"❌ **{v['tk']}** ({v['segmento']}) — vetada: "
                        f"{v['motivo'] or 'sem motivo declarado'}")
        for s in quali_log["substituicoes"]:
            st.markdown(f"🔁 **{s['entra']}** herda a vaga de **{s['sai']}** "
                        f"({s['segmento']})")
        if quali_log["ressalvas"]:
            with st.expander(
                f"⚠️ Aprovadas com ressalva ({len(quali_log['ressalvas'])})",
                expanded=False,
            ):
                for _tk, _mot in quali_log["ressalvas"].items():
                    st.markdown(f"• **{_tk}**: {_mot}")
        # Conferência dos números do parecer (LLM-A9): alerta, não veto -- o
        # portão é fail-open e a classificação acima não muda por isso.
        _avisos_anc = quali_log.get("avisos_ancoragem") or {}
        for _tk, _aviso in _avisos_anc.items():
            detalhe_tecnico(
                f"Parecer com número a conferir: {_aviso}",
                codigo="portfolio_b3.gate_numero_a_conferir", entidade=str(_tk))

    # ── TRANSPARÊNCIA DO PISO DE NEGOCIABILIDADE ─────────────────────────────
    for _av in liq_avisos:
        aviso_lacuna(str(_av), codigo="tela.portfolio_b3.piso_negociabilidade_aviso")
    if liq_trocas:
        st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                    unsafe_allow_html=True)
        from core.b3_liquidity import formata_reais as _liq_reais
        _sec_hdr("💧 Negociabilidade — troca de classe da mesma empresa")
        st.caption(
            "O filtro de porte olha o valor de mercado da EMPRESA, que é o mesmo "
            "para todas as classes de ação. Por isso uma ordinária que quase não "
            "negocia passava junto com a companhia. Aqui a carteira troca para a "
            "classe irmã mais negociada da mesma empresa. A tese não muda, só a "
            "facilidade de entrar e sair. Nenhum ativo é excluído por falta de "
            "liquidez (facilidade de negociar)."
        )
        for _t in liq_trocas:
            _cA, _cB = st.columns(2)
            with _cA:
                card_metrica(f"Saiu · {_t['sai']}",
                             f"R$ {_liq_reais(_t['giro_sai'] / 1000)} mil/dia",
                             positivo=False)
            with _cB:
                card_metrica(f"Entrou · {_t['entra']}",
                             f"R$ {_liq_reais(_t['giro_entra'] / 1000)} mil/dia",
                             delta=f"{_t['giro_entra'] / max(_t['giro_sai'], 1.0):.0f}× mais negociável",
                             positivo=True)
        if liq_trocas:
            st.caption(
                "A troca NÃO resolve tudo: ordinária e preferencial diferem no "
                "direito a voto e no tag-along (a venda do controle com a mesma "
                "oferta aos minoritários). Aqui a escolha é pela facilidade de "
                "negociar, não pelos direitos de sócio."
            )

    # ── TRANSPARÊNCIA DA DIVERSIFICAÇÃO POR CORRELAÇÃO ───────────────────────
    if diversificar_corr and proximos_uniq:
        st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                    unsafe_allow_html=True)
        _sec_hdr("🔗 Diversificação por correlação")
        if corr_diag.get("motivo_pulado"):
            aviso_lacuna(
                f"Diversificação por correlação não aplicada: "
                f"{corr_diag['motivo_pulado']}. A carteira segue com os pesos "
                "de orçamento por segmento, sem ajuste de correlação — trate "
                "como não verificada quanto a risco redundante entre segmentos.",
                codigo="tela.portfolio_b3.diversificacao_correlacao_nao_aplicada")
        elif corr_diag.get("aplicado"):
            st.caption(
                "Vem DEPOIS da estatística e do parecer qualitativo, sobre a "
                "lista final. Nunca troca ativos entre segmentos diferentes: "
                "só desempata dentro do ranking do próprio segmento, como o "
                "filtro qualitativo já faz."
            )
            _d_corr = (corr_diag["avg_corr_apos_substituicao"]
                       - corr_diag["avg_corr_antes"])
            _d_div = corr_diag["div_index_depois"] - corr_diag["div_index_antes"]
            _mcol1, _mcol2 = st.columns(2)
            with _mcol1:
                card_metrica(
                    "Correlação média da seleção",
                    f"{corr_diag['avg_corr_apos_substituicao']:.2f}",
                    delta=(f"{_d_corr:+.2f} vs "
                           f"{corr_diag['avg_corr_antes']:.2f} antes"),
                    # Correlação MENOR é melhor: queda diversifica.
                    positivo=(None if abs(_d_corr) < 5e-3 else _d_corr < 0),
                    ajuda="Média dos pares de correlação (Pearson, retornos "
                          "mensais) entre os ativos finais. Quanto menor, menos "
                          "os ativos repetem o mesmo risco.",
                )
            with _mcol2:
                card_metrica(
                    "Índice de diversificação (1−HHI)",
                    f"{corr_diag['div_index_depois']:.2f}",
                    delta=(f"{_d_div:+.2f} vs "
                           f"{corr_diag['div_index_antes']:.2f} antes"),
                    positivo=(None if abs(_d_div) < 5e-3 else _d_div > 0),
                    ajuda="0 = tudo num único ativo; perto de 1 = peso bem "
                          "espalhado entre os ativos da carteira.",
                )
            # O NOME do otimizador (slsqp etc.) não diz nada a quem investe.
            # O que importa é se os pesos são confiáveis: só avisa quando NÃO
            # são, e em português.
            if corr_diag.get("markowitz_method") and not corr_diag.get("markowitz_convergiu"):
                detalhe_tecnico(
                    "O ajuste fino de pesos não convergiu — a carteira usa uma "
                    "aproximação. Os ativos escolhidos não mudam; só a divisão "
                    "entre eles fica menos precisa.",
                    codigo="portfolio_b3.markowitz_nao_convergiu")
            if corr_diag.get("reponderacao_pulada"):
                detalhe_tecnico(
                    f"{corr_diag['reponderacao_pulada']} — os pesos vieram só da "
                    "substituição de ativos, sem ajuste fino.",
                    codigo="portfolio_b3.reponderacao_pulada")
            if corr_log:
                for s in corr_log:
                    st.markdown(
                        f"🔁 **{s['entra']}** herda a vaga de **{s['sai']}** "
                        f"({s['segmento']}) — correlação {s['rho']:.2f}"
                    )
            else:
                st.markdown("✅ Nenhuma substituição necessária — nenhum par "
                            f"da seleção passou de ρ={corr_threshold:.2f}.")
            _pares_restantes = corr_diag.get("pares_alta_correlacao_restantes") or []
            if _pares_restantes:
                with st.expander(
                    f"⚠️ Pares ainda correlacionados após o ajuste ({len(_pares_restantes)})",
                    expanded=False,
                ):
                    st.caption(
                        "Não havia substituto no próprio segmento, ou a troca não "
                        "baixava a correlação média. O peso desses ativos já "
                        "foi reduzido pelo ajuste de mínima variância, mas o risco "
                        "continua. Considere não comprar os dois juntos."
                    )
                    for tk_a, tk_b, rho in _pares_restantes:
                        st.markdown(f"• **{tk_a}** × **{tk_b}**: ρ = {rho:.2f}")

    if proximos_uniq:
        st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                    unsafe_allow_html=True)
        _sec_hdr("💾 Salvar como portfólio padrão")
        st.caption(
            "Ao salvar, esta carteira vira o seu modelo B3 ativo e aparece "
            "resumida no Dashboard Geral. Divisão do dinheiro: o mesmo valor "
            "para cada segmento aprovado; dentro de cada segmento, os pesos "
            "vêm do score."
        )
        params_modelo = {
            "score_version": SCORE_VERSION,
            "model_schema_version": MODEL_SCHEMA_VERSION,
            "allocation_policy": "equal_approved_segment_budget",
            "global_cap": float(cap),
            "segment_selection_fdr": 0.10,
            "validation_policy": "holdout_24m_bh_fdr",
            "ano_compra": ano_atual,
            "thr_selic": float(thr_selic),
            "thr_ew": float(thr_ew),
            "uso_equal_weight": uso_ew,
            "max_anos_lideranca": int(max_anos_lid),
            "aporte_mensal_simulado": float(aporte),
            "ano_inicio_backtest": int(ano_inicio),
            "min_anos_dre": int(min_anos_dre),
            "segmentos_analisados": len(resultados),
            "segmentos_aprovados": len(aprovados),
            "fundamentos_corrigidos_web": int(quality_summary.get("correcoes_web", 0) or 0),
            "fundamentos_invalidos": int(quality_summary.get("celulas_invalidas", 0) or 0),
            "status_invest_reconciliacao": bool(quality_summary.get("usa_status_invest", False)),
            "qualitative_gate": bool(_gate_ativo),
            # Filtro em teste: a carteira salva diz se ele rodou e o que trocou.
            "filtro_nota_fatores": bool(_piores_nf),
            "filtro_nota_fatores_versao": (_nota_fatores.nf.VERSAO_FILTRO_LIDER
                                           if _piores_nf else None),
            "filtro_nota_fatores_trocas": filtro_nf_log,
            "quali_vetados": quali_log["vetados"],
            "quali_substituicoes": quali_log["substituicoes"],
            "quali_nao_avaliados": quali_log["nao_avaliados"],
            **veredito.log_para_payload(intel_log),
            "correlation_diversification": bool(diversificar_corr),
            "correlation_threshold": float(corr_threshold),
            "correlation_score_alpha": float(corr_alpha),
            "correlation_substituicoes": corr_log,
            "macro_mode": macro_mode,
            "macro_snapshot": macro_snapshot.to_payload() if macro_snapshot else None,
            "macro_as_of": (
                macro_snapshot.as_of.isoformat() if macro_snapshot else None
            ),
            "macro_coverage": (
                macro_snapshot.coverage if macro_snapshot else 0.0
            ),
            "macro_turnover": macro_turnover,
        }
        metrics_modelo = {
            "num_empresas": len(proximos_uniq),
            "alpha_selic_medio": float(np.mean([p.get("alpha_selic", 0.0) for p in proximos_uniq])),
            "alpha_ew_medio": float(np.mean([p.get("alpha_ew", 0.0) for p in proximos_uniq])),
            # Sem as notas "sem par comparável"; None quando nenhuma compara.
            "score_medio": media_scores_comparaveis(proximos_uniq),
            "score_entrada_medio": float(np.mean([p.get("score_entrada", 0.0) for p in proximos_uniq])),
            "q_value_max_aprovados": float(max(
                (r.get("q_value_oos", 1.0) for r in aprovados),
                default=1.0,
            )),
            "correlacao_media_final": corr_diag.get("avg_corr_apos_substituicao"),
            "indice_diversificacao_final": corr_diag.get("div_index_depois"),
            "macro_turnover": macro_turnover,
            "macro_coverage": (
                macro_snapshot.coverage if macro_snapshot else 0.0
            ),
        }
        c_save, c_info = st.columns([1, 3], gap="medium")
        with c_save:
            # Grava no on_click, antes do rerun: com ``if st.button`` o clique
            # só valia quando o script chegava a esta linha, e trocar de tela
            # antes disso perdia a gravação sem erro (design/gravacao_carteira.py).
            st.button(
                "Salvar portfólio padrão",
                type="primary",
                key="pb3_save_model",
                disabled=(not _portfolio_viavel) or _rota_relaxada,
                on_click=_gravacao.ao_clicar_gravar(
                    "pb3_save_model",
                    lambda: save_b3_portfolio_model(
                        proximos_uniq,
                        params=params_modelo,
                        metrics=metrics_modelo,
                        name=f"Portfolio B3 Modelo {ano_atual}",
                    ),
                    sucesso="Portfólio padrão salvo no banco. ID: {id}",
                    falha="Não foi possível salvar o portfólio padrão.",
                ),
            )
            _gravacao.mostrar_resultado("pb3_save_model")
        with c_info:
            _r1, _r2, _r3 = st.columns(3)
            with _r1:
                card_metrica("Empresas selecionadas", str(len(proximos_uniq)),
                             accent="#4A9EFF")
            with _r2:
                card_metrica("Segmentos aprovados", str(len(aprovados)),
                             accent="#4A9EFF")
            with _r3:
                _sm = metrics_modelo["score_medio"]
                card_metrica("Score médio",
                             f"{_sm:.2f}" if _sm is not None else "—",
                             accent="#4A9EFF")
        _render_b3_portfolio_version_history("pb3_save_model")

    # Carteira final exposta para auditoria automatizada (scripts/audit_portfolio_b3.py
    # varre configurações e verifica invariantes). Só leitura — nada aqui muda a
    # carteira; a exposição é o que permite testar o motor sem navegador.
    st.session_state["pb3_carteira_final"] = [
        {"tk": item.get("tk"), "peso": float(item.get("peso") or 0.0)}
        for item in (proximos_uniq or [])
    ]

    _render_analises_da_carteira(
        resultados, aprovados, proximos_uniq, df_precos_all,
        selic_hist=selic_hist, taxa_selic_aa=taxa_selic_aa,
    )


def _render_cards_empresas(itens: list[dict], ano_atual: int,
                           motivo_padrao: str = "Líder do segmento") -> None:
    """Cartões das empresas da carteira, três por linha: logo, ticker, nome
    e motivos.

    Função única da líder e da rota de valor (28/11/2026): até então os
    cartões só existiam no corpo da líder, e a rota de valor, padrão desde
    26/11, mostrava só a tabela. Item sem motivo mostra ``motivo_padrao``.
    """
    for i in range(0, len(itens), 3):
        cols_p = st.columns(3, gap="small")
        for j, item in enumerate(itens[i:i+3]):
            mot_html = "".join(
                f'<div class="pb3-lider-motivo">• {html.escape(str(m))}</div>'
                for m in (item.get("motivos") or [])
            ) or f'<div class="pb3-lider-motivo">{html.escape(motivo_padrao)}</div>'
            _tk_html = html.escape(str(item["tk"]))
            _nome_html = html.escape(str(item.get("nome") or item["tk"]))
            with cols_p[j]:
                st.markdown(
                    f'<div class="pb3-lider-card">'
                    f'{company_logo_html(item["tk"], _logo_url(item["tk"]), css_class="pb3-logo")}'
                    f'<div class="pb3-lider-ticker">({_tk_html})</div>'
                    f'<div class="pb3-emp-nome">{_nome_html}</div>'
                    f'{mot_html}'
                    f'<div class="pb3-lider-ano">Para compra em {ano_atual}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )


def _itens_rota_valor(estado: dict | None, resultados: list[dict],
                      df_set: pd.DataFrame) -> list[dict]:
    """A carteira rota de valor de hoje no formato de `proximos_uniq`.

    Setor, segmento, alfa e rank vêm de `_itens_da_revisao` (o segmento em
    que o ticker tem o maior score do próximo ano); o peso é o da rota
    (partes iguais). Cada item ganha o motivo da rota, a nota da rota e a
    margem, e a lista sai na ordem da tabela (`tabela_para_exibicao`).
    """
    estado = estado or {}
    pesos = estado.get("pesos") or {}
    exibir = _rota_valor.tabela_para_exibicao(estado.get("tabela"))
    if not pesos or exibir.empty:
        return []
    def _norm(t) -> str:
        return str(t).upper().replace(".SA", "")

    pesos = {_norm(t): p for t, p in pesos.items()}
    exibir = exibir.assign(Ticker=exibir["Ticker"].map(_norm)).drop_duplicates("Ticker")
    ordem = [t for t in exibir["Ticker"] if t in pesos]
    ordem += sorted(t for t in pesos if t not in set(ordem))
    itens = _itens_da_revisao(
        {"items": [{"ticker": t, "weight": pesos[t]} for t in ordem]},
        [], resultados, df_set)
    por_tk = exibir.set_index("Ticker")
    for item in itens:
        tk = item["tk"]
        if tk in por_tk.index:
            linha = por_tk.loc[tk]
            item["nota_rota"] = float(linha["Nota da rota"])
            item["motivos"] = [str(linha["Por quê"])]
    return itens


def _render_distribuicao_setorial(proximos_uniq: list[dict]) -> None:
    """Pizza do peso de cada setor na carteira em tela.

    Função única das duas rotas: até 15/11/2026 a pizza ficava só no corpo da
    rota normal, e a rota de revisão, que reaproveita os demais painéis por
    `_render_analises_da_carteira`, saía sem ela. Setor ausente vira "Não
    classificado" em vez de uma fatia sem nome, e o capital que a revisão
    deixa sem aplicar vira a fatia "Não alocado".
    """
    if not proximos_uniq:
        return
    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr("🍕 Distribuição Setorial do Portfólio Sugerido")

    dist: dict[str, float] = {}
    for p in proximos_uniq:
        setor = p.get("setor") or "Não classificado"
        dist[setor] = dist.get(setor, 0.0) + float(p.get("peso") or 0.0)
    # A revisão pode deixar capital sem aplicar; sem esta fatia a pizza
    # reescalaria os setores para 100% e esconderia a sobra.
    sobra = 1.0 - sum(dist.values())
    if sobra > 1e-3:
        dist["Não alocado"] = sobra
    df_dist = pd.DataFrame(
        {"Setor": list(dist.keys()), "Peso": list(dist.values())}
    )
    fig_pie = px.pie(
        df_dist, names="Setor", values="Peso",
        color_discrete_sequence=px.colors.qualitative.Set3,
    )
    fig_pie.update_traces(textposition="inside", textinfo="percent+label",
                          textfont_size=11)
    fig_pie.update_layout(**_plot_layout(420))
    fig_pie.update_layout(showlegend=False)
    st.plotly_chart(fig_pie, width="stretch",
                    config={"displayModeBar": False}, key="pb3_pie")


def _render_analises_da_carteira(
    resultados: list[dict],
    aprovados: list[dict],
    proximos_uniq: list[dict],
    df_precos_all: pd.DataFrame,
    *,
    selic_hist: dict[int, float],
    taxa_selic_aa: float,
    safras_base: list[dict] | None = None,
) -> None:
    """Painéis analíticos que acompanham qualquer carteira desta aba.

    Patches 1-5, desempenho da safra vigente, safras ano a ano contra Selic e
    Pesos Iguais e a metodologia. É chamada pela rota normal e pela rota de
    revisão (`_rota_revisao`): as duas mostram os mesmos painéis, a começar
    pela distribuição setorial.
    """
    _render_distribuicao_setorial(proximos_uniq)
    _render_paineis_analiticos(resultados, proximos_uniq, df_precos_all)

    # ── DESEMPENHO PARCIAL ANO ATUAL ─────────────────────────────────────────
    if proximos_uniq and "pb3_precos_all" not in st.session_state:
        st.session_state["pb3_precos_all"] = st.session_state.get(
            "pb3_precos_all", pd.DataFrame()
        )

    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _hoje_vig = pd.Timestamp.now()
    _safra_vig = safra_vigente_em(_hoje_vig)
    _ini_vig, _fim_vig = janela_de_vigencia(_safra_vig)
    _sec_hdr(
        f"📈 Desempenho da safra {_safra_vig} "
        f"(balanços de {ano_base_do_score(_safra_vig)})"
    )
    st.caption(
        f"Aportes mensais de R$1.000 desde **abril/{_safra_vig}**, quando a "
        f"safra entrou em vigor. A janela vai até {_fim_vig:%m/%Y}. Antes de "
        "abril a carteira não existia: os balanços do ano-base só ficam "
        "públicos até 31/03. Começar em janeiro mostraria o resultado de "
        "uma carteira que ninguém poderia ter montado."
    )
    detalhe_tecnico(
        "Look-ahead residual: a carteira aqui simulada usa o piso de "
        "liquidez e a diversificação por correlação com dados de hoje, "
        "não de abril. A distorção é a do intervalo abril→hoje, não a do ano "
        "inteiro — mas não é zero.",
        codigo="portfolio_b3.safra_vigente_lookahead_residual")

    if proximos_uniq:
        tks_prox = tuple(sorted({p["tk"] for p in proximos_uniq}))
        df_prec_prox = _batch_yf_precos_mensais(tks_prox, period="1y")
        _avisar_fonte_precos(df_prec_prox, "a simulação do ano vigente")

        if not df_prec_prox.empty:
            df_ano = df_prec_prox[
                (df_prec_prox.index >= _ini_vig) & (df_prec_prox.index <= _fim_vig)
            ].copy()
            if not df_ano.empty:
                aporte_sim  = 1000.0
                taxa_m_sim  = (1 + taxa_selic_aa) ** (1 / 12) - 1
                # Portfolio sugerido: igual weight entre os proximos_uniq
                cotas_pf: dict[str, float]   = {tk: 0.0 for tk in tks_prox if tk in df_ano.columns}
                cotas_selic: float            = 0.0
                rows_perf: list[dict]         = []

                for dt, row in df_ano.iterrows():
                    cotas_selic = cotas_selic * (1 + taxa_m_sim) + aporte_sim
                    disp = [tk for tk in cotas_pf
                            if pd.notna(row.get(tk)) and float(row.get(tk, 0) or 0) > 0]
                    if disp:
                        for tk in disp:
                            cotas_pf[tk] += aporte_sim / len(disp) / float(row[tk])
                    val_pf = sum(
                        cotas_pf[tk] * float(row[tk])
                        for tk in cotas_pf
                        if pd.notna(row.get(tk)) and float(row.get(tk, 0) or 0) > 0
                    )
                    rows_perf.append({"Data": dt,
                                      "Estratégia de Aporte": val_pf,
                                      "Tesouro Selic": cotas_selic})

                df_perf = pd.DataFrame(rows_perf)
                if not df_perf.empty:
                    st.markdown(
                        f'<div style="font-weight:700;font-size:0.9rem;'
                        f'color:var(--app-text);margin-bottom:8px;">'
                        f'Safra {_safra_vig} — abril/{_safra_vig} em diante</div>',
                        unsafe_allow_html=True,
                    )
                    melt_p = df_perf.melt("Data", var_name="Carteira",
                                          value_name="Valor acumulado (R$)")
                    fig_perf = px.line(
                        melt_p, x="Data", y="Valor acumulado (R$)", color="Carteira",
                        color_discrete_map={
                            "Estratégia de Aporte": _COR_INF,
                            "Tesouro Selic":        _COR_ALT,
                        },
                    )
                    fig_perf.update_traces(line_width=2)
                    fig_perf.update_layout(**_plot_layout(360))
                    st.plotly_chart(fig_perf, width="stretch",
                                    config={"displayModeBar": False},
                                    key="pb3_perf_chart")
            else:
                st.caption("Esta análise não está disponível no momento.")
                aviso_lacuna(
                    f"Sem preços mensais na janela da safra {_safra_vig} "
                    f"(a partir de abril/{_safra_vig}).",
                    codigo="tela.portfolio_b3.safra_vigente_sem_precos")
        else:
            st.caption("Esta análise não está disponível no momento.")
            aviso_lacuna("Não foi possível baixar preços para as empresas selecionadas.",
                         codigo="tela.portfolio_b3.safra_vigente_preco_indisponivel")
    else:
        st.caption("Nenhuma empresa selecionada para mostrar desempenho.")

    # `aprovados` (nao `resultados`) e a carteira que esta aba publica: as
    # safras do Bloco 1 tem que ser reconstruidas com o MESMO conjunto de
    # segmentos que a tela recomenda. Na rota de revisao sem nenhum segmento
    # aprovado, a composicao sai de todos os segmentos analisados
    # (`b3_review`), e as safras seguem esse mesmo conjunto -- dito na tela.
    selic_mensal = _selic_mensal()
    render_safras(
        safras_base if safras_base is not None else aprovados,
        df_precos_all,
        selic_por_ano=selic_hist,
        taxa_selic_aa=taxa_selic_aa,
        selic_mensal=selic_mensal,
    )

    # A rota de valor (padrão desde 26/11/2026) e a nota + fatores têm rotas
    # próprias (`_rota_rota_valor`, `_rota_nota_fatores`); aqui só a líder de
    # cada segmento.

    # ── Metodologia e referências científicas ────────────────────────────────
    _render_metodologia_portfolio()


def _selic_mensal() -> dict[tuple[int, int], float]:
    """Selic realizada mês a mês para as safras (achado D13, 17/11/2026).

    A meta do fim do ano não é o que o caixa rendeu na janela abr->mar. Falha
    de leitura não derruba a tela: `render_safras` cai na meta e a legenda
    diz isso.
    """
    try:
        return _db.load_selic_mensal()
    except Exception as exc:  # noqa: BLE001 -- fonte opcional, nomeada na legenda
        logger.warning("Selic mensal indisponivel (%s); safras usam a meta", exc)
        return {}


def _rota_rota_valor(
    base_safras: list[dict],
    df_precos_all: pd.DataFrame,
    *,
    selic_hist: dict[int, float],
    taxa_selic_aa: float,
    resultados: list[dict] | None = None,
    df_set: pd.DataFrame | None = None,
) -> None:
    """Estratégia padrão da aba (26/11/2026): a carteira rota de valor.

    Mostra a medição da §29 e a lista de hoje; depois, os cartões das
    empresas, a pizza por setor e os Patches 1-5 (de volta em 28/11/2026, a
    pedido do usuário: até então só a líder os tinha), as safras ano a ano
    (referência de pesos iguais, Selic e Ibovespa) e a metodologia. Como na
    medição, não passa pelo portão qualitativo, pela guarda de entrada nem
    pelos tetos, e por isso não chama LLM. `base_safras` tem o mesmo papel
    que em `_rota_nota_fatores`; `resultados` são todos os segmentos
    analisados, aprovados ou não, porque o universo da rota é esse.
    """
    _estado_rv = st.session_state.get(_rota_valor.CHAVE_ESTADO) or {}
    _rota_valor.render_rota_valor(perfil_ativo=_estado_rv.get("perfil") or None)
    _res = resultados if resultados is not None else base_safras
    _set = df_set if df_set is not None else pd.DataFrame()
    itens_rv = _itens_rota_valor(_estado_rv, _res, _set)
    if itens_rv:
        st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                    unsafe_allow_html=True)
        _safra_rv = int(_estado_rv.get("safra") or pd.Timestamp.now().year)
        _sec_hdr(f"📋 Empresas da carteira ({len(itens_rv)}, safra {_safra_rv})")
        st.caption("Cada empresa tem a mesma fração da carteira. O motivo é o "
                   "da rota de valor.")
        _render_cards_empresas(itens_rv, _safra_rv, motivo_padrao="Rota de valor")
        _render_distribuicao_setorial(itens_rv)
        _render_paineis_analiticos(_res, itens_rv, df_precos_all,
                                   rota_valor=True)
    render_safras(
        base_safras,
        df_precos_all,
        selic_por_ano=selic_hist,
        taxa_selic_aa=taxa_selic_aa,
        selic_mensal=_selic_mensal(),
        estrategia="rota_valor",
    )
    _render_metodologia_portfolio()


def _rota_nota_fatores(
    base_safras: list[dict],
    df_precos_all: pd.DataFrame,
    *,
    selic_hist: dict[int, float],
    taxa_selic_aa: float,
) -> None:
    """Opção do seletor: a carteira ampla nota + fatores.

    Mostra a lista de hoje e a medição dela; depois, as safras ano a ano
    (onde a nota + fatores aparece ao lado da líder, de pesos iguais, da Selic
    e do Ibovespa) e a metodologia. Não passa pelo portão qualitativo, pela
    guarda de entrada nem pelos tetos -- a medição também não passou --, e
    por isso não chama LLM.

    `base_safras` só alimenta a reconstrução de reserva de `render_safras`
    (quando falta a medição gravada da líder): os segmentos aprovados, ou
    todos os analisados se nenhum foi aprovado, como na rota de revisão.
    """
    _estado_nf = st.session_state.get(_nota_fatores.CHAVE_ESTADO) or {}
    _nota_fatores.render_nota_fatores(perfil_ativo=_estado_nf.get("perfil"))
    selic_mensal = _selic_mensal()
    render_safras(
        base_safras,
        df_precos_all,
        selic_por_ano=selic_hist,
        taxa_selic_aa=taxa_selic_aa,
        selic_mensal=selic_mensal,
    )
    _render_metodologia_portfolio()


def _itens_da_revisao(
    proposal: dict,
    proximos_uniq: list[dict],
    resultados: list[dict],
    df_set: pd.DataFrame,
) -> list[dict]:
    """Converte a composição de `b3_review` no formato de `proximos_uniq`.

    Os painéis analíticos leem setor, segmento, alfa e rank de cada ativo. O
    ticker que já era líder aproveita a ficha montada pela rota normal; os
    demais recebem a ficha do segmento em que têm o maior score do próximo
    ano. O peso é sempre o da composição para revisão.
    """
    fichas = {str(p["tk"]).upper().replace(".SA", ""): p for p in proximos_uniq or []}
    por_chave = {(r.get("setor") or "Não classificado", r.get("subsetor"),
                  r.get("segmento")): r for r in resultados or []}
    melhor_seg: dict[str, tuple[float, dict]] = {}
    for res in resultados or []:
        for tk, score in (res.get("score_proximo") or {}).items():
            chave = str(tk).upper().replace(".SA", "")
            try:
                valor = float(score)
            except (TypeError, ValueError):
                continue
            if not np.isfinite(valor):
                continue
            if chave not in melhor_seg or valor > melhor_seg[chave][0]:
                melhor_seg[chave] = (valor, res)

    _ctk = "ticker" if df_set is not None and "ticker" in df_set.columns else None
    itens: list[dict] = []
    for row in proposal.get("items") or []:
        tk = str(row.get("ticker") or "").upper().replace(".SA", "")
        peso = float(row.get("weight") or 0.0)
        if not tk or peso <= 0:
            continue
        if tk in fichas:
            item = dict(fichas[tk])
        else:
            # O segmento de onde a composição tirou o ticker manda; o de maior
            # score só vale para proposta montada sem essa informação.
            res = por_chave.get((row.get("setor"), row.get("subsetor"), row.get("segmento")))
            if res is not None and row.get("score_segmento") is not None:
                score = float(row["score_segmento"])
            else:
                score, res = melhor_seg.get(
                    tk, (float(row.get("score_segmento") or 0.0), {}))
            nome = tk
            if _ctk and "nome_empresa" in df_set.columns:
                _n = df_set.loc[df_set[_ctk] == tk, "nome_empresa"]
                if not _n.empty and isinstance(_n.iloc[0], str):
                    nome = _n.iloc[0][:24]
            item = {
                "tk": tk, "nome": nome, "score": score,
                "score_sem_par": bool(res.get("score_sem_par")) if res else False,
                "setor": res.get("setor") or row.get("setor"),
                "subsetor": res.get("subsetor"),
                "segmento": res.get("segmento"),
                "alpha_selic": _margem_pct(res.get("val_est_oos", 0.0),
                                           res.get("val_selic_oos", 0.0)) if res else 0.0,
                "alpha_ew": _margem_pct(res.get("val_est_oos", 0.0),
                                        res.get("val_ew_oos", 0.0)) if res else 0.0,
                "rank_score": _rank_ticker(res.get("score_proximo") or {}, tk) if res else None,
            }
        item["peso"] = peso
        itens.append(item)
    return itens


def _barrado_inteligencia(tk: str, setor: str | None) -> bool:
    """O mesmo veto da Inteligência dos Ativos que a rota normal aplica em
    ``_aplicar_portao_inteligencia``. Exceção sobe: ``b3_review`` a trata
    como fail-open e nomeia o ticker nos motivos."""
    cod, _motivo = veredito.limite(_intel_avaliar_cached(tk, setor))
    return cod in veredito.VETA_SELECAO


def _normalizar_pesos_relaxados(itens: list[dict]) -> None:
    """Normaliza os pesos da rota normal quando os limites não fecham.

    Mesma conta de `core.b3_oos_carteira.montar_carteira` para a safra marcada
    como inviável: os pesos ficam como a montagem os deixou e só são
    reescalados para somar 100%. Peso ausente ou não finito conta como zero.
    """
    pesos = []
    for it in itens:
        try:
            w = float(it.get("peso") or 0.0)
        except (TypeError, ValueError):
            w = 0.0
        pesos.append(w if np.isfinite(w) and w > 0 else 0.0)
    total = sum(pesos)
    if total <= 0:
        return
    for it, w in zip(itens, pesos):
        it["peso"] = w / total


def _rota_revisao(
    *,
    resultados: list[dict],
    aprovados: list[dict],
    proximos_uniq: list[dict],
    df_mult_todos: pd.DataFrame,
    df_set: pd.DataFrame,
    entry_guard: dict,
    cap: float,
    teto_setor: float,
    teto_ciclico: float,
    taxa_selic_aa: float,
    vetados: set[str],
    df_precos_all: pd.DataFrame,
    selic_hist: dict[int, float],
) -> None:
    """Composição para revisão seguida dos mesmos painéis da rota normal."""
    from core.portfolio_review_routes import b3_review
    from design.portfolio_review import render_portfolio_review

    proposal = b3_review(resultados, df_mult_todos, entry_guard, cap=cap,
                         sector_cap=teto_setor, cycle_cap=teto_ciclico,
                         selic=taxa_selic_aa, vetoed=vetados, approved=aprovados,
                         barrado=_barrado_inteligencia)
    render_portfolio_review(proposal, key="b3_review")

    itens = _itens_da_revisao(proposal, proximos_uniq, resultados, df_set)
    safras_base = None
    if not aprovados:
        safras_base = resultados
        aviso_lacuna(
            "Nenhum segmento foi aprovado nesta execução. As safras ano a ano "
            "abaixo reconstroem os líderes de todos os segmentos analisados, o "
            "mesmo conjunto de onde sai a composição para revisão.",
            codigo="tela.portfolio_b3.revisao_safras_sem_aprovados")
    _render_analises_da_carteira(
        resultados, aprovados, itens, df_precos_all,
        selic_hist=selic_hist, taxa_selic_aa=taxa_selic_aa,
        safras_base=safras_base,
    )


def _render_metodologia_portfolio() -> None:
    """Análises aplicadas para chegar às empresas do portfólio + referências.

    Lista apenas as técnicas efetivamente usadas por ESTA aba (engine
    PORTFOLIO), reforçando a credibilidade da seleção sem alegar métodos de
    outras abas.
    """
    try:
        from core import metodologia as _met
    except Exception:
        return

    st.markdown("<hr style='margin:24px 0;border-color:var(--app-border);'>",
                unsafe_allow_html=True)
    _sec_hdr("🔬 Como chegamos a estas empresas — metodologia e referências")
    st.caption(
        f"A carteira sugerida vem de "
        f"**{_met.total_metodos(_met.ENG_PF)} análises quantitativas** em "
        "sequência, cada uma baseada em estudos acadêmicos de finanças. "
        "Abaixo, o que cada etapa faz e o estudo que a apoia, para você ver "
        "o porquê de cada ticker selecionado."
    )

    with st.expander("📚 Ver as análises aplicadas e suas referências científicas",
                     expanded=False):
        for etapa, metodos in _met.catalogo_por_etapa(_met.ENG_PF).items():
            st.markdown(f"#### {etapa}")
            linhas = [
                f"- **{m.nome}** — {m.o_que_faz}  \n"
                f"  <span style='color:var(--app-muted);font-size:0.85em'>📖 {m.referencia}</span>"
                for m in metodos
            ]
            st.markdown("\n".join(linhas), unsafe_allow_html=True)
            st.markdown("")

        st.divider()
        st.markdown("#### 📑 Referências bibliográficas")
        st.caption("Estudos e autores que fundamentam as técnicas acima "
                   "(ordem alfabética):")
        refs = "\n".join(
            f"{i}. {r}" for i, r in enumerate(_met.referencias_ordenadas(_met.ENG_PF), 1)
        )
        st.markdown(refs)

        st.info(
            "⚠️ Um método sólido melhora a triagem, mas não elimina o risco de "
            "mercado. Use como apoio à decisão, não como recomendação "
            "automática."
        )
