"""Score das empresas B3: universo, pesos por setor e reconstrução histórica PIT.

Movido de ``views/empresas_b3.py`` sem mudança de regra, para que a geração da
carteira B3 rode fora do Streamlit (a API da web não importa ``views/``). A tela
reimporta estes nomes; os números são os mesmos.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

import core.analise_empresa_b3 as _ae
import core.b3_company_score as _company_score
import core.data_quality as _dq
import core.pesos_por_score as _pps
from core.b3_methodology import SCORE_VERSION
from core.b3_vigencia import REBAL_MONTH as _REBAL_MONTH

logger = logging.getLogger(__name__)


def _marcar_degradacao(df, codigo: str, mensagem: str) -> None:
    """Anota em ``df.attrs["degradacoes"]`` que parte do cálculo falhou.

    Lista nova a cada chamada (não ``append``): ``attrs`` é copiado de quadro
    em quadro, e mutar a lista vazaria a marca para o quadro de origem.
    """
    atuais = list(df.attrs.get("degradacoes") or [])
    if not any(d.get("codigo") == codigo for d in atuais):
        atuais.append({"codigo": codigo, "mensagem": mensagem})
    df.attrs["degradacoes"] = atuais


def _degradacoes(obj) -> list[dict]:
    """Degradações anotadas por ``_marcar_degradacao`` (lista vazia se íntegro)."""
    attrs = getattr(obj, "attrs", None) or {}
    return list(attrs.get("degradacoes") or [])


_DIV_POR_ACAO_MAX = 20.0  # teto sanitizador: acima disso é provavelmente total contábil


def _div_mes_sanitizado(
    s: "pd.Series | None",
    ano: int,
    mes: int,
    ticker: str,
    px_ref: float | None = None,
) -> float:
    """
    Dividendo mensal por ação (R$/ação) com sanitização de outliers.
    Zera se: série vazia, valor > _DIV_POR_ACAO_MAX, ou > 50% do preço de referência.
    """
    if s is None or s.empty:
        return 0.0
    try:
        val = float(s[(s.index.year == ano) & (s.index.month == mes)].sum())
    except Exception:
        return 0.0
    if not np.isfinite(val) or val <= 0:
        return 0.0
    if val > _DIV_POR_ACAO_MAX:
        return 0.0
    if px_ref is not None and np.isfinite(px_ref) and px_ref > 0:
        if val > 0.5 * px_ref:
            return 0.0
    return val


# {indicador: (peso_relativo, melhor_alto)}
_PESOS_SETOR: dict[str, dict[str, tuple[float, bool]]] = {
    "financeiro": {
        "ROE": (30, True), "Margem_Liquida": (20, True), "DY": (20, True),
        "P/VP": (10, False), "Liquidez_Corrente": (10, True), "Endividamento_Total": (10, False),
    },
    "tecnologia": {
        "ROIC": (22, True), "Margem_Liquida": (18, True), "Margem_Operacional": (15, True),
        "ROE": (12, True), "EV_EBIT": (8, False),
        "ROE_slope_log": (13, True), "ROIC_slope_log": (12, True),
    },
    "energia": {
        "DY": (30, True), "ROE": (20, True), "Margem_Operacional": (20, True),
        "Endividamento_Total": (15, False), "P/VP": (15, False),
    },
    "industrial": {
        "ROIC": (18, True), "Margem_Operacional": (18, True), "ROE": (14, True),
        "EV_EBIT": (10, False), "Liquidez_Corrente": (10, True),
        "ROE_slope_log": (15, True), "Margem_Operacional_slope_log": (15, True),
    },
    "consumo ciclico": {
        "ROE": (18, True), "Margem_Liquida": (18, True), "ROIC": (14, True),
        "P/L": (10, False), "Endividamento_Total": (10, False),
        "ROE_slope_log": (15, True), "Margem_Liquida_slope_log": (15, True),
    },
    "consumo nao ciclico": {
        "DY": (25, True), "ROE": (25, True), "Margem_Liquida": (20, True),
        "Payout": (15, True), "Endividamento_Total": (15, False),
    },
    "materiais basicos": {
        "ROIC": (25, True), "Margem_Operacional": (25, True), "EV_EBIT": (20, False),
        "DY": (15, True), "Endividamento_Total": (15, False),
    },
    "petroleo": {
        "DY": (30, True), "Margem_Operacional": (25, True), "ROE": (20, True),
        "Endividamento_Total": (15, False), "P/VP": (10, False),
    },
    "saude": {
        "ROIC": (25, True), "Margem_Liquida": (25, True), "ROE": (20, True),
        "EV_EBIT": (15, False), "Liquidez_Corrente": (15, True),
    },
    "utilidade publica": {
        "DY": (35, True), "ROE": (20, True), "Endividamento_Total": (20, False),
        "Margem_Operacional": (15, True), "P/VP": (10, False),
    },
    "comunicacoes": {
        "ROE": (25, True), "Margem_Operacional": (25, True), "ROIC": (20, True),
        "EV_EBIT": (15, False), "Endividamento_Total": (15, False),
    },
    "bens industriais": {
        "ROIC": (30, True), "Margem_Operacional": (25, True), "ROE": (20, True),
        "Liquidez_Corrente": (15, True), "EV_EBIT": (10, False),
    },
}


_PESOS_GENERICO: dict[str, tuple[float, bool]] = {
    "ROE": (25, True), "ROIC": (20, True), "Margem_Liquida": (15, True),
    "DY": (10, True), "Endividamento_Total": (20, False), "Liquidez_Corrente": (10, True),
}


# Fonte unica da verdade das faixas: core/data_quality.py (margens apertadas
# para [-100%, +100%], o que captura outliers como UGPA3=190%).
_SCORE_RANGES = _dq.CANONICAL_RANGES


_score_value_usable = _ae.valor_utilizavel


def _clean_score_inputs(df: pd.DataFrame, cols: list[str] | tuple[str, ...] | None = None) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    target_cols = cols or [c for c in _SCORE_RANGES if c in out.columns]
    for col in target_cols:
        if col not in out.columns:
            continue
        vals = pd.to_numeric(out[col], errors="coerce")
        out[col] = vals.where(vals.map(lambda v, c=col: _score_value_usable(c, v)))
    return out


def _sem_acentos(texto: str) -> str:
    """Remove acentos (NFD) p/ matching robusto de nomes de setor B3."""
    import unicodedata
    return "".join(
        ch for ch in unicodedata.normalize("NFD", texto)
        if unicodedata.category(ch) != "Mn"
    )


def _norm_pesos(conf: dict[str, tuple[float, bool]]) -> dict[str, tuple[float, bool]]:
    total = sum(v[0] for v in conf.values()) or 1.0
    return {k: (v[0] / total, v[1]) for k, v in conf.items()}


def _get_pesos_setor(setor: str,
                     pesos_usuario: dict[str, float] | None = None
                     ) -> dict[str, tuple[float, bool]]:
    if pesos_usuario:
        conf: dict[str, tuple[float, bool]] = {}
        for k, v in pesos_usuario.items():
            if float(v) <= 0:
                continue
            melhor_alto = k not in ("P/L", "P/VP", "EV_EBIT", "P_FCO") and \
                          "endiv" not in k.lower()
            conf[k] = (float(v), melhor_alto)
        return _norm_pesos(conf) if conf else _norm_pesos(_PESOS_GENERICO)

    # Fix auditoria 2026-07: matching determinístico. O matching antigo por
    # palavra solta mandava "Consumo não Cíclico" para o perfil CÍCLICO
    # (palavra "consumo") e "Saúde"/"Comunicações" para o genérico (acentos
    # não normalizados). Agora: normaliza acentos dos dois lados e exige a
    # chave COMPLETA como substring, testando da mais longa para a mais
    # curta ("consumo nao ciclico" antes de "consumo ciclico").
    s_norm = _sem_acentos((setor or "").lower())
    for key in sorted(_PESOS_SETOR, key=len, reverse=True):
        if key in s_norm:
            return _norm_pesos(_PESOS_SETOR[key])
    return _norm_pesos(_PESOS_GENERICO)


# Múltiplos de preço (menor = mais barato). Já existem nas vintages históricas.
_CHEAPNESS_FACTORS: tuple[str, ...] = ("P/L", "P/VP", "EV_EBIT")


def _aplicar_cheapness(
    pesos: dict[str, tuple[float, bool]], w: float
) -> dict[str, tuple[float, bool]]:
    """Mistura fatores de barganha (preço baixo) ao score de qualidade.

    w em [0,1]: reduz o peso da qualidade por (1-w) e adiciona os múltiplos de
    preço (P/L, P/VP, EV/EBIT, menor=melhor) com peso total w, dividido entre
    eles. Como os pesos de entrada somam 1, a saída também soma ~1. Fatores
    ausentes nos dados são ignorados pelo motor de score (não quebram).
    w=0 devolve os pesos originais (comportamento padrão: só qualidade).
    """
    try:
        w = float(w)
    except (TypeError, ValueError):
        return pesos
    if not (w > 0.0):
        return pesos
    w = min(w, 1.0)
    out: dict[str, tuple[float, bool]] = {
        k: (v[0] * (1.0 - w), v[1]) for k, v in pesos.items()
    }
    por_fator = w / len(_CHEAPNESS_FACTORS)
    for f in _CHEAPNESS_FACTORS:
        prev = out.get(f, (0.0, False))[0]
        out[f] = (prev + por_fator, False)  # False = menor é melhor
    return out


def _winsorize_series(s: pd.Series, p_low: float = 0.05, p_high: float = 0.95) -> pd.Series:
    lo = s.quantile(p_low)
    hi = s.quantile(p_high)
    return s.clip(lower=lo, upper=hi)


def _percentile_score(s: pd.Series, melhor_alto: bool = True) -> pd.Series:
    result = pd.Series(0.5, index=s.index, dtype=float)
    valid  = s.notna()
    if valid.sum() >= 2:
        result[valid] = s[valid].rank(pct=True, ascending=melhor_alto)
    return result


def _resolve_group_col_df(df: pd.DataFrame, prefer: str = "SEGMENTO",
                           min_n: int = 3) -> str:
    for col in [prefer, "SUBSETOR", "SETOR"]:
        if col in df.columns:
            if df.groupby(col).size().median() >= min_n:
                return col
    for col in [prefer, "SUBSETOR", "SETOR"]:
        if col in df.columns:
            return col
    return prefer


# Ponto único em core.pesos_por_score (a carteira de safras FII usa as
# mesmas regras); os nomes antigos seguem para portfolio_b3 e os testes.
_select_n_heuristica = _pps.select_n_heuristica


_weights_from_scores = _pps.weights_from_scores


_apply_cap_soft = _pps.apply_cap_soft


_apply_decay_penalty = _pps.apply_decay_penalty


def _apply_crowding_penalty(
    df: pd.DataFrame,
    group_col: str,
    pvp_col: str = "P/VP",
    n_buckets: int = 5,
    max_pen: float = 0.10,
) -> pd.Series:
    """
    Penaliza empresas no bucket de P/VP mais congestionado dentro do grupo.
    Empresas em múltiplos muito populares recebem desconto de até max_pen=10%.
    """
    penalty = pd.Series(0.0, index=df.index)
    if pvp_col not in df.columns or group_col not in df.columns:
        return penalty

    uniform_share = 1.0 / n_buckets
    for _, idx in df.groupby(group_col).groups.items():
        g = pd.to_numeric(df.loc[idx, pvp_col], errors="coerce").dropna()
        if len(g) < n_buckets:
            continue
        try:
            buckets    = pd.qcut(g, q=n_buckets, duplicates="drop")
        except Exception:
            continue
        counts        = buckets.value_counts()
        if counts.empty:
            continue
        crowded_label = counts.idxmax()
        crowd_frac    = counts.max() / len(g)
        if crowd_frac <= uniform_share:
            continue
        pen = min((crowd_frac - uniform_share) * max_pen * n_buckets, max_pen)
        in_crowd = buckets[buckets == crowded_label].index
        penalty.loc[in_crowd] = pen

    return penalty


def _macro_for_year(
    macro_by_year: dict[int, dict[str, float]] | None,
    ano_ref: int | None = None,
) -> dict[str, float]:
    """Seleciona o regime macro disponivel sem olhar anos futuros no backtest."""
    if not macro_by_year:
        return {}
    years = sorted(int(y) for y in macro_by_year)
    if not years:
        return {}
    if ano_ref is None:
        return macro_by_year.get(years[-1], {}) or {}
    eligible = [y for y in years if y <= int(ano_ref)]
    if not eligible:
        return {}
    return macro_by_year.get(eligible[-1], {}) or {}


def _quality_rank(df: pd.DataFrame, col: str, high_good: bool = True) -> pd.Series:
    """Rank de qualidade 0..1 para ajustes contextuais pequenos."""
    if col not in df.columns:
        return pd.Series(0.5, index=df.index, dtype=float)
    s = pd.to_numeric(df[col], errors="coerce")
    if s.notna().sum() < 2:
        return pd.Series(0.5, index=df.index, dtype=float)
    return _percentile_score(_winsorize_series(s.dropna()).reindex(s.index), high_good).fillna(0.5)


def _macro_score_adjustment(
    df: pd.DataFrame,
    macro_context: dict[str, float] | None,
    max_abs: float = 0.05,
) -> pd.Series:
    """
    Ajuste pequeno por regime macro. Ele interage com caracteristicas da empresa
    (divida, liquidez, margens e crescimento), evitando que macro vire fator
    dominante igual para todo o segmento.
    """
    adj = pd.Series(0.0, index=df.index, dtype=float)
    if df.empty or not macro_context:
        return adj

    selic = macro_context.get("selic")
    real = macro_context.get("juros_real_ex_ante")
    ipca = macro_context.get("ipca")
    icc_delta = macro_context.get("icc_delta")

    debt_quality = _quality_rank(df, "Endividamento_Total", high_good=False)
    liq_quality = _quality_rank(df, "Liquidez_Corrente", high_good=True)
    margin_cols = [c for c in ("Margem_Operacional", "Margem_Liquida") if c in df.columns]
    margin_quality = (
        pd.concat([_quality_rank(df, c, True) for c in margin_cols], axis=1).mean(axis=1)
        if margin_cols else pd.Series(0.5, index=df.index, dtype=float)
    )
    growth_cols = [c for c in ("Receita_slope_log", "Lucro_slope_log", "ROE_slope_log", "ROIC_slope_log") if c in df.columns]
    growth_quality = (
        pd.concat([_quality_rank(df, c, True) for c in growth_cols], axis=1).mean(axis=1)
        if growth_cols else pd.Series(0.5, index=df.index, dtype=float)
    )

    high_rates = False
    if real is not None and pd.notna(real):
        high_rates = float(real) >= 5.0
    if selic is not None and pd.notna(selic):
        high_rates = high_rates or float(selic) >= 0.12
    if high_rates:
        adj += 0.030 * (debt_quality - 0.5)
        adj += 0.018 * (liq_quality - 0.5)

    if ipca is not None and pd.notna(ipca) and float(ipca) >= 4.5:
        adj += 0.022 * (margin_quality - 0.5)

    if icc_delta is not None and pd.notna(icc_delta):
        if float(icc_delta) < 0:
            adj += 0.014 * (margin_quality - 0.5)
            adj += 0.014 * (debt_quality - 0.5)
        elif float(icc_delta) > 0:
            adj += 0.016 * (growth_quality - 0.5)

    return adj.clip(lower=-max_abs, upper=max_abs)


def _score_universo(
    df_mult: pd.DataFrame,
    tickers_universo: list[str],
    pesos: dict[str, tuple[float, bool]],
    df_hist_batch: dict[str, pd.DataFrame] | None = None,
    group_col_prefer: str = "SEGMENTO",
    macro_context: dict[str, float] | None = None,
) -> pd.DataFrame:
    """
    Score v2: winsorize → percentil intra-grupo → penalidade instabilidade (CV).
    pesos: {indicador: (peso_normalizado, melhor_alto)}
    """
    if df_mult.empty or not tickers_universo:
        return pd.DataFrame({"Ticker": tickers_universo, "score": 0.0, "ranking": 0})

    df = df_mult[df_mult["Ticker"].isin(tickers_universo)].copy()
    if df.empty:
        return pd.DataFrame({"Ticker": tickers_universo, "score": 0.0, "ranking": 0})
    # Motor único (A-101/A-105 no motor oficial): múltiplo de preço vira
    # rendimento ANTES da limpeza de faixa. A faixa canônica começa em 0,01
    # para P/L, P/VP, EV_EBIT e P_FCO, então a limpeza transformava prejuízo
    # em ausência e ausência vale o neutro 0,5 — a deficitária ficava na
    # mediana do segmento, mais "barata" que metade das lucrativas. O
    # diagnóstico (core.b3_company_score) já corrigia isso; o oficial, que
    # decide ranking e carteira, não. Agora os dois usam a mesma regra.
    rendimentos = {
        col: _company_score._numeric_metric(df, col)
        for col in pesos
        if col in _company_score._RECIPROCO and col in df.columns
    }
    df = _clean_score_inputs(df, list(pesos.keys()))

    group_col = _resolve_group_col_df(df, prefer=group_col_prefer)
    score = pd.Series(0.0, index=df.index)

    for col, (peso, melhor_alto) in pesos.items():
        if peso == 0:
            continue
        if col not in df.columns:
            s = pd.Series(np.nan, index=df.index, dtype=float)
        elif col in rendimentos:
            # Rendimento: maior é melhor, e a ordem entre lucrativas é a
            # mesma do múltiplo (o recíproco é monótono nos positivos).
            s, melhor_alto = rendimentos[col], True
        else:
            # Fonte limpa (market.*): nulo segue para o rank neutro, não é
            # reconstruído por imputação.
            s = pd.to_numeric(df[col], errors="coerce")
        if s.notna().sum() < 2:
            # Sem dois valores não há ordem: o indicador vale o neutro para
            # todos, a mesma regra do valor ausente (``fillna(0.5)`` abaixo).
            # Antes o indicador era pulado e somava ZERO -- o segmento de uma
            # empresa só saía com score 0 (o pior possível), e o ``_scale``
            # dos ajustes de resiliência caía para 1,0. Achado D2 de 17/11/2026.
            score += 0.5 * peso * 100.0
            continue
        s_win = _winsorize_series(s.dropna()).reindex(s.index)

        if group_col in df.columns:
            pct = pd.Series(np.nan, index=df.index, dtype=float)
            for _, idx in df.groupby(group_col).groups.items():
                g_s = s_win.loc[idx]
                if g_s.notna().sum() >= 2:
                    pct.loc[idx] = _percentile_score(g_s, melhor_alto)
                else:
                    pct.loc[idx] = _percentile_score(s_win, melhor_alto).loc[idx]
        else:
            pct = _percentile_score(s_win, melhor_alto)

        score += pct.fillna(0.5) * peso * 100.0

    df["score_raw"] = score

    # Penalidade de instabilidade via Coeficiente de Variação histórico
    if df_hist_batch:
        cv_pen = pd.Series(0.0, index=df.index)
        cands  = [c for c in ("ROE", "ROIC", "Margem_Liquida", "Margem_Operacional")
                  if c in df.columns]
        for i, row in df.iterrows():
            tk   = row["Ticker"]
            df_h = df_hist_batch.get(tk)
            if df_h is None or df_h.empty:
                continue
            pen = 0.0
            for c in cands:
                if c not in df_h.columns:
                    continue
                sh = pd.to_numeric(df_h[c], errors="coerce").dropna()
                if len(sh) < 3 or abs(sh.mean()) < 1e-9:
                    continue
                cv = sh.std() / abs(sh.mean())
                pen += (cv / (cv + 1)) ** 1.5 * 0.25 * 0.60
            cv_pen[i] = min(pen / max(len(cands), 1), 0.25)
        df["score_raw"] *= (1.0 - cv_pen)

    # ── Ajustes de resiliência histórica + saúde financeira ──────────────
    # A: bônus para empresa temporariamente abaixo da própria média histórica
    #    mas acima da mediana setorial — sinal de oportunidade, não fraqueza.
    # B: penalidade de risco de sobrevivência (balanço frágil).
    # C: bônus de valuation abaixo do próprio histórico sem deterioração de
    #    fundamentais — margem de segurança à la Graham, adaptada ao Brasil.
    #
    # Tudo ou nada (B3-05): A, C e B mexem em `score_raw` em sequência; uma
    # falha em B deixava A e C aplicados pela metade. O snapshot abaixo volta
    # o score ao estado anterior e a falha vira degradação nomeada. Antes, o
    # `except` chamava `df.setdefault` — que DataFrame não tem —, então a
    # falha derrubava o ranking inteiro com um AttributeError sem relação com
    # a causa; e a intenção declarada (zerar e seguir) mantinha a versão do
    # score na tela como se o número estivesse íntegro.
    _score_antes_resiliencia = df["score_raw"].copy()
    try:
        from core.resilience_score import (
            financial_health_penalty,
            historical_reversion_adj,
            valuation_history_adj,
        )
        _scale = float(df["score_raw"].mean()) or 1.0

        if df_hist_batch:
            # A — reversão à média histórica
            _hist_bonus = historical_reversion_adj(df, df_hist_batch, group_col)
            df["score_raw"] += _hist_bonus * _scale
            df["hist_bonus"] = (_hist_bonus * 100).round(1)

            # C — desconto de valuation vs histórico próprio
            _val_bonus = valuation_history_adj(df, df_hist_batch)
            df["score_raw"] += _val_bonus * _scale
            df["val_hist_bonus"] = (_val_bonus * 100).round(1)
        else:
            df["hist_bonus"]     = 0.0
            df["val_hist_bonus"] = 0.0

        # B — saúde financeira (independe de histórico)
        _health_pen = financial_health_penalty(df)
        df["score_raw"]     *= (1.0 - _health_pen)
        df["health_penalty"] = (_health_pen * 100).round(1)

    except Exception as exc:  # noqa: BLE001 - qualquer falha vira degradação nomeada, não número
        logger.exception("Ajustes de resiliência do score B3 falharam (%d empresas)",
                         len(df))
        df["score_raw"] = _score_antes_resiliencia
        # NaN, não 0,0: zero afirma "sem bônus e balanço saudável" — a tabela
        # de resiliência pintava 🟢 Saudável em todas. Sem cálculo, não há
        # veredito.
        for _col in ("hist_bonus", "val_hist_bonus", "health_penalty"):
            df[_col] = np.nan
        _marcar_degradacao(
            df, "tela.b3.score_sem_resiliencia",
            f"Score B3 {SCORE_VERSION} calculado **sem** os ajustes de "
            f"resiliência e saúde financeira (falha: {type(exc).__name__}). "
            "O ranking não desconta balanço frágil nem dá o bônus de reversão "
            "histórica — não é a metodologia completa.",
        )

    # Penalidade de crowding — desconta empresas no bucket de P/VP mais populoso do grupo
    crow_pen = _apply_crowding_penalty(df, group_col)
    df["score_raw"] *= (1.0 - crow_pen)

    macro_adj = _macro_score_adjustment(df, macro_context)
    df["macro_adj"] = macro_adj
    df["score_raw"] *= (1.0 + macro_adj)

    df["score"]   = df["score_raw"].round(1)
    df["ranking"] = df["score"].rank(ascending=False, method="min").astype(int)
    df["score_version"] = SCORE_VERSION  # fix banca A7
    return df.sort_values("score", ascending=False).reset_index(drop=True)


_DY_MAX_DECIMAL = 1.0   # DY > 100% em escala decimal = dado contaminado


_DY_MAX_RAW_PCT = 50.0  # DY > 50% em escala raw % = dado contaminado


def _sanitize_dy(row: dict) -> dict:
    """Zera DY obviamente contaminado (ex-dividendo total ou erro de escala)."""
    dy = row.get("DY")
    if dy is None:
        return row
    try:
        v = float(dy)
        if v > _DY_MAX_RAW_PCT or (v < 1.0 and v > _DY_MAX_DECIMAL):
            row = dict(row)
            row["DY"] = None
    except (TypeError, ValueError):
        pass
    return row


# ── Disponibilidade contábil: MEDIDA vs MODELADA ──────────────────────────────
# Prazo legal de publicação das demonstrações financeiras anuais (CVM 480/2009,
# art. 25, II): até 3 meses do encerramento do exercício social — 31/03 do ano
# seguinte para o exercício encerrado em 31/12, que é o caso da quase totalidade
# das companhias abertas brasileiras. É desta constante, e não do mês de
# rebalance, que sai o modelo de disponibilidade usado quando NÃO há vintage
# medida; se o mês de rebalance mudar, o modelo continua correto.
_CVM_DF_DEADLINE_MES = 3


_CVM_DF_DEADLINE_DIA = 31


def _prazo_publicacao_cvm(ano_fiscal: int) -> pd.Timestamp:
    """Data a partir da qual o exercício `ano_fiscal` é presumidamente público."""
    return pd.Timestamp(int(ano_fiscal) + 1, _CVM_DF_DEADLINE_MES, _CVM_DF_DEADLINE_DIA)


def _classificar_disponibilidade_pit(
    validos: pd.DataFrame, decision_date: pd.Timestamp
) -> tuple[pd.Series, pd.Series]:
    """Classifica cada linha do histórico em MEDIDA/MODELADA e aceita/barra.

    Retorna (medida, aceita) — duas máscaras booleanas alinhadas a `validos`.

    Por que duas categorias: `core/market_read.py::_annual_long()` ANULA o
    `available_at` das vintages `migration_baseline`, porque nelas o carimbo é a
    data da INGESTÃO (recente), não a disponibilidade histórica. A linha sem
    carimbo não é "disponível desde sempre": ela simplesmente não tem
    disponibilidade MEDIDA, e o sistema a substitui por um MODELO — o prazo
    legal de publicação. Tratar as duas como a mesma coisa é o que transformava
    um modelo em fato.

    Regras (fail-closed):
      • vintage MEDIDA nunca é contornada: só passa se `AvailableAt` for anterior
        ou igual à data de decisão. Se uma vintage real concorrente do mesmo
        exercício for posterior (ou inválida), ela também impede o fallback de
        uma linha baseline (`NaT`) desse exercício;
      • linha MODELADA só passa se a data de decisão for POSTERIOR ao prazo legal
        de publicação daquele exercício. Fora dessa janela a disponibilidade não
        é medida nem justificável pelo modelo — aceitá-la é look-ahead (era o
        caso latente com lag=0 ou rebalance antes de 31/03).
    """
    if validos.empty:
        vazio = pd.Series(dtype=bool, index=validos.index)
        return vazio, vazio
    if "AvailableAt" in validos.columns:
        # `NaT` é a proveniência explícita do backfill baseline (logo, pode usar
        # o modelo de prazo CVM). Um valor PRESENTE mas impossível de converter
        # não é baseline: não sabemos quando ficou disponível e ele deve falhar
        # fechado, em vez de ser silenciosamente rebaixado a disponibilidade
        # modelada.
        baseline = validos["AvailableAt"].isna()
        available_at = pd.to_datetime(
            validos["AvailableAt"], errors="coerce", utc=True
        ).dt.tz_convert(None)
        malformado = (~baseline) & available_at.isna()
    else:
        available_at = pd.Series(pd.NaT, index=validos.index)
        malformado = pd.Series(False, index=validos.index)
    # Para contagem e fail-closed, timestamp malformado se comporta como uma
    # vintage não utilizável (não como baseline); assim entra em
    # `linhas_barradas_vintage` e nunca em `linhas_modeladas`.
    medida = available_at.notna() | malformado
    prazo = pd.to_datetime(validos["_ano"].map(_prazo_publicacao_cvm))
    aceita_medida = medida & (available_at <= decision_date)
    # O histórico pode conter simultaneamente uma baseline de migração e uma
    # vintage real para o mesmo ticker/exercício. Como esta função recebe um
    # ticker por vez, `_ano` é a chave do snapshot concorrente. Sem esta
    # redução por exercício, uma vintage posterior seria barrada por linha,
    # mas a NaT do mesmo ano passaria pelo prazo CVM e a reabilitaria.
    vintage_concorrente_barrada = medida & (~aceita_medida)
    ano_com_vintage_concorrente_barrada = (
        vintage_concorrente_barrada.groupby(validos["_ano"]).transform("any")
    )
    aceita = aceita_medida | (
        (~medida)
        & (~ano_com_vintage_concorrente_barrada)
        & (prazo <= decision_date)
    )
    return medida, aceita


@dataclass(frozen=True)
class PITCoverage:
    """Cobertura point-in-time de um (ou vários) snapshots históricos.

    Unidade: contagem de linhas anuais e de snapshots (1 por ticker/decisão).
    `cobertura_medida` é adimensional (0..1) e mede a fração dos snapshots que
    efetivamente entraram no score cuja disponibilidade foi MEDIDA — o restante
    foi MODELADO pelo prazo CVM.
    """

    linhas_avaliadas: int = 0          # linhas que passaram no corte fiscal
    linhas_medidas: int = 0            # aceitas com AvailableAt real
    linhas_modeladas: int = 0          # aceitas pelo prazo CVM (sem vintage)
    linhas_barradas_vintage: int = 0   # vintage real/concor. posterior à decisão
    linhas_barradas_prazo: int = 0     # sem vintage e decisão antes do prazo
    snapshots_medidos: int = 0         # linha usada no score veio de vintage
    snapshots_modelados: int = 0       # linha usada no score veio do modelo
    decisoes: int = 0                  # nº de datas de decisão agregadas

    def __add__(self, other: PITCoverage) -> PITCoverage:
        if not isinstance(other, PITCoverage):
            return NotImplemented
        return PITCoverage(
            linhas_avaliadas=self.linhas_avaliadas + other.linhas_avaliadas,
            linhas_medidas=self.linhas_medidas + other.linhas_medidas,
            linhas_modeladas=self.linhas_modeladas + other.linhas_modeladas,
            linhas_barradas_vintage=(
                self.linhas_barradas_vintage + other.linhas_barradas_vintage),
            linhas_barradas_prazo=(
                self.linhas_barradas_prazo + other.linhas_barradas_prazo),
            snapshots_medidos=self.snapshots_medidos + other.snapshots_medidos,
            snapshots_modelados=(
                self.snapshots_modelados + other.snapshots_modelados),
            decisoes=self.decisoes + other.decisoes,
        )

    @property
    def snapshots(self) -> int:
        return self.snapshots_medidos + self.snapshots_modelados

    @property
    def cobertura_medida(self) -> float:
        """Fração dos snapshots usados com disponibilidade MEDIDA (0..1).

        Sem nenhum snapshot não existe cobertura a reportar: devolve 0.0, que é
        o valor conservador (nada foi medido) — nunca 1.0 por vacuidade.
        """
        return self.snapshots_medidos / self.snapshots if self.snapshots else 0.0

    @property
    def nivel(self) -> str:
        """'medida' | 'mista' | 'modelada' | 'indisponivel'."""
        if not self.snapshots:
            return "indisponivel"
        cob = self.cobertura_medida
        if cob >= 1.0:
            return "medida"
        return "modelada" if cob <= 0.0 else "mista"

    def as_dict(self) -> dict[str, float | int | str]:
        return {
            "linhas_avaliadas": self.linhas_avaliadas,
            "linhas_medidas": self.linhas_medidas,
            "linhas_modeladas": self.linhas_modeladas,
            "linhas_barradas_vintage": self.linhas_barradas_vintage,
            "linhas_barradas_prazo": self.linhas_barradas_prazo,
            "snapshots_medidos": self.snapshots_medidos,
            "snapshots_modelados": self.snapshots_modelados,
            "decisoes": self.decisoes,
            "cobertura_medida": round(self.cobertura_medida, 4),
            "nivel": self.nivel,
        }


class _MapaScores(dict):
    """``{ticker: score}`` que carrega as degradações do score daquele ano.

    O ``_score_universo`` anota em ``attrs`` quando o score saiu sem os
    ajustes de resiliência, mas o mapa devolvido ao backtest é um dict — a
    marca se perdia ali e o resultado era lido como da metodologia completa
    (INF-M4). Subclasse de dict para não mudar o contrato dos chamadores.
    """

    def __init__(self, *args, degradacoes: list[dict] | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.degradacoes: list[dict] = list(degradacoes or [])


def _mapa_sem_resiliencia(score_map) -> bool:
    """O score daquele ano saiu sem os ajustes de resiliência?

    Ponto único da pergunta para backtest, Rank-IC e Criação de Portfólio:
    três cópias da mesma checagem tendem a divergir quando o código muda.
    """
    return any(d.get("codigo") == "tela.b3.score_sem_resiliencia"
               for d in getattr(score_map, "degradacoes", ()))


def _score_historico_ano_com_cobertura(
    df_hist_batch: dict[str, pd.DataFrame],
    tickers: list[str],
    ano_ref: int,
    pesos: dict[str, tuple[float, bool]],
    tk_grupos: dict[str, dict] | None = None,
    lag: int = 1,
    macro_by_year: dict[int, dict[str, float]] | None = None,
    rebal_month: int = _REBAL_MONTH,
) -> tuple[dict[str, float], PITCoverage]:
    """Score histórico do ano ``ano_ref`` (lag=1) e a cobertura PIT da medição.

    Nasceu como irmã de ``_score_historico_ano``, que devolvia só o mapa de
    scores para o backtest, a calibração e o Rank-IC da Análise Avançada. A aba
    saiu em 30/10/2026 e levou a irmã; esta ficou, porque o motor da Criação de
    Portfólio precisa DECLARAR se a disponibilidade dos dados foi medida ou
    modelada.
    """
    ano_cutoff = ano_ref - lag
    decision_date = pd.Timestamp(ano_ref, int(rebal_month), 1)
    rows = []
    cov = PITCoverage(decisoes=1)
    for tk in tickers:
        df_h = df_hist_batch.get(tk)
        if df_h is None or df_h.empty or "Data" not in df_h.columns:
            continue
        df_h = df_h.copy()
        df_h["_ano"] = pd.to_datetime(df_h["Data"], errors="coerce").dt.year
        # reset_index: o snapshot é localizado por rótulo mais adiante; índice
        # duplicado vindo do batch faria `.loc` devolver Series em vez de bool.
        validos = df_h[df_h["_ano"] <= ano_cutoff].reset_index(drop=True)
        medida, aceita = _classificar_disponibilidade_pit(validos, decision_date)
        prazo = pd.to_datetime(validos["_ano"].map(_prazo_publicacao_cvm))
        # Uma baseline cujo prazo já venceu só pode ter sido recusada por uma
        # vintage real concorrente do mesmo exercício; atribuí-la ao prazo CVM
        # esconderia a causa do bloqueio na declaração de cobertura.
        baseline_barrada_por_vintage = (
            (~medida) & (~aceita) & (prazo <= decision_date)
        )
        cov = cov + PITCoverage(
            linhas_avaliadas=len(validos),
            linhas_medidas=int((medida & aceita).sum()),
            linhas_modeladas=int(((~medida) & aceita).sum()),
            linhas_barradas_vintage=int(
                (medida & (~aceita)).sum() + baseline_barrada_por_vintage.sum()
            ),
            linhas_barradas_prazo=int(
                ((~medida) & (~aceita) & (~baseline_barrada_por_vintage)).sum()
            ),
        )
        validos = validos[aceita] if len(validos) else validos
        if validos.empty:
            continue
        ordenadas = validos.sort_values("_ano")
        idx_snap = ordenadas.index[-1]
        row = ordenadas.iloc[-1].to_dict()
        row["Ticker"] = tk
        row = _sanitize_dy(row)
        if tk_grupos:
            row.update(tk_grupos.get(tk) or {})
        rows.append(row)
        cov = cov + (
            PITCoverage(snapshots_medidos=1) if bool(medida.loc[idx_snap])
            else PITCoverage(snapshots_modelados=1)
        )

    if not rows:
        return {}, cov

    df_snap = pd.DataFrame(rows)
    df_sc   = _score_universo(
        df_snap, tickers, pesos,
        macro_context=_macro_for_year(macro_by_year, ano_cutoff),
    )
    if df_sc.empty or "score" not in df_sc.columns:
        return {}, cov
    # descarta scores não-finitos (NaN/inf): empresa sem score computável naquele
    # ano não entra no ranking — evita poluir pesos/backtest com NaN (alpha NaN).
    sc = pd.to_numeric(df_sc["score"], errors="coerce")
    return _MapaScores(
        {tk: float(s) for tk, s in zip(df_sc["Ticker"], sc)
         if pd.notna(s) and np.isfinite(s)},
        degradacoes=_degradacoes(df_sc),
    ), cov
