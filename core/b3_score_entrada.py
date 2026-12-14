"""Score de Entrada das ações da B3 (camadas avançadas sobre o score base).

Saiu de ``views/empresas_b3.py`` para o núcleo, sem mudar a conta: a Criação de
Portfólio B3 da web roda a mesma geração da tela antiga e não pode importar a
camada de tela. A tela reexporta os nomes.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from core.b3_methodology import SCORE_VERSION
from core.b3_score_universo import (
    _marcar_degradacao,
    _percentile_score,
    _winsorize_series,
)

logger = logging.getLogger(__name__)

# ══════════════════════════════════════════════════════════════════════════════
# CAMADAS AVANÇADAS — Score de Entrada
# Evolução do score_base (v2) sem substituí-lo.
# Fórmula:
#   score_entrada = score_base*0.60 + q_bonus*0.20 + c_bonus*0.10 + cq_bonus*0.10
#                   − risk_penalty
#   clamped [0, 100]
# ══════════════════════════════════════════════════════════════════════════════

def _quality_engine(df: pd.DataFrame) -> pd.Series:
    """
    Quality Engine: avalia indicadores complementares ao score_base.
    Usa P_FCO, ROA e coerência Payout — indicadores ausentes ou pouco ponderados
    nos perfis setoriais existentes.
    Retorna série 0-100 (50 = neutro quando sem dados).
    """
    idx = df.index
    parts: list[pd.Series] = []
    weights: list[float] = []

    # P_FCO — preço / fluxo de caixa operacional; menor = empresa mais barata em caixa
    if "P_FCO" in df.columns:
        pfco = pd.to_numeric(df["P_FCO"], errors="coerce")
        valid = pfco.notna() & (pfco > 0)
        if valid.sum() >= 2:
            pfco_w = _winsorize_series(pfco[valid]).reindex(pfco.index)
            pct = _percentile_score(pfco_w, melhor_alto=False) * 100.0
            parts.append(pct.fillna(50.0))
            weights.append(0.45)

    # ROA — retorno sobre ativos; complementa ROE sem confundir alavancagem
    if "ROA" in df.columns:
        roa = pd.to_numeric(df["ROA"], errors="coerce")
        if roa.notna().sum() >= 2:
            roa_w = _winsorize_series(roa.dropna()).reindex(roa.index)
            pct = _percentile_score(roa_w, melhor_alto=True) * 100.0
            parts.append(pct.fillna(50.0))
            weights.append(0.35)

    # Payout saudável: entre 5% e 100% do lucro distribuído = sinal de maturidade
    if "Payout" in df.columns:
        payout = pd.to_numeric(df["Payout"], errors="coerce")
        ps = pd.Series(50.0, index=idx)
        ps[payout.between(0.05, 1.00)] = 75.0   # distribuição saudável
        ps[payout > 1.00]              = 30.0   # distribuindo mais do que lucra
        ps[payout <= 0.0]              = 40.0   # sem distribuição
        parts.append(ps)
        weights.append(0.20)

    if not parts:
        return pd.Series(50.0, index=idx)

    total_w = sum(weights)
    result = sum(p * w for p, w in zip(parts, weights)) / total_w
    return result.clip(0, 100).round(1)


def _risk_engine(df: pd.DataFrame) -> pd.Series:
    """
    Risk Engine: penalizações por sinais fundamentalistas graves.
    Impede que red flags sejam mascarados por pontos fortes isolados.
    Retorna série 0-20 (pontos subtraídos do score_entrada).

    Fix banca C5 (2026-05-26): delega para core/risk_logit.py, que calcula
    probabilidade de distress via logit calibravel e converte para penalidade
    suavizada. Os coeficientes default podem ser trocados depois por ajuste
    em historico rotulado de distress/bankruptcy.
    """
    try:
        from core.risk_logit import distress_risk_score
        return distress_risk_score(df)["r_penalty"]
    except Exception:  # noqa: BLE001 - quem chama marca a degradação; aqui só o registro
        logger.exception("Risk engine B3 (distress_risk_score) falhou; penalidade 0")
        return pd.Series(0.0, index=df.index)


def _consistency_engine(df: pd.DataFrame,
                         anos_hist: dict[str, int] | None = None) -> pd.Series:
    """
    Consistency Engine: bônus baseado em crescimento histórico consistente.
    Usa slope_log (já calculados no df) e anos de dados — sem duplicar penalidade
    de CV (já aplicada no score_base).
    Retorna série 0-100 (50 = neutro).
    """
    idx = df.index
    parts: list[pd.Series] = []
    weights: list[float] = []

    slope_map = [
        ("ROE_slope_log",              0.28, True),
        ("ROIC_slope_log",             0.24, True),
        ("Margem_Liquida_slope_log",   0.20, True),
        ("Receita_slope_log",          0.16, True),
        ("Margem_Operacional_slope_log", 0.12, True),
    ]
    for col, w, alta in slope_map:
        if col not in df.columns:
            continue
        sl = pd.to_numeric(df[col], errors="coerce")
        if sl.notna().sum() < 2:
            continue
        pct = _percentile_score(_winsorize_series(sl.dropna()).reindex(sl.index), alta) * 100.0
        parts.append(pct.fillna(50.0))
        weights.append(w)

    # Anos de histórico disponível: quanto mais dados, mais confiança
    if anos_hist and "Ticker" in df.columns:
        anos_s = df["Ticker"].map(lambda t: anos_hist.get(t, 0)).astype(float)
        anos_norm = (anos_s.clip(0, 15) / 15.0) * 100.0
        parts.append(anos_norm)
        weights.append(0.22)

    if not parts:
        return pd.Series(50.0, index=idx)

    # Re-normaliza pesos para somar 1
    total_w = sum(weights)
    result = sum(p * w for p, w in zip(parts, weights)) / total_w
    return result.clip(0, 100).round(1)


def _cash_quality_engine(df: pd.DataFrame) -> pd.Series:
    """
    Cash Quality Engine: diferencia lucro contábil de geração real de caixa.
    Usa P_FCO como proxy primário; coerência ROIC×MargemOp como secundário.
    Retorna série 0-100 (50 = neutro quando sem dados).
    """
    idx = df.index
    parts: list[pd.Series] = []
    weights: list[float] = []

    # P_FCO: empresas baratas em relação ao caixa gerado têm maior qualidade
    if "P_FCO" in df.columns:
        pfco = pd.to_numeric(df["P_FCO"], errors="coerce")
        valid = pfco.notna() & (pfco > 0) & (pfco < 200)
        if valid.sum() >= 2:
            pfco_w = _winsorize_series(pfco[valid]).reindex(pfco.index)
            pct = _percentile_score(pfco_w, melhor_alto=False) * 100.0
            parts.append(pct.fillna(50.0))
            weights.append(0.60)

    # Coerência ROIC × Margem Operacional:
    # quando ambos são positivos e ROIC não é muito > MargemOp, lucro é real
    if "ROIC" in df.columns and "Margem_Operacional" in df.columns:
        roic = pd.to_numeric(df["ROIC"], errors="coerce")
        mop  = pd.to_numeric(df["Margem_Operacional"], errors="coerce")
        cq   = pd.Series(50.0, index=idx)
        cq[(roic > 0) & (mop > 0) & (roic < mop * 5)]          = 72.0  # coerente
        cq[(roic > 0) & (mop > 0) & (roic >= mop * 5)]         = 38.0  # ROIC suspeitamente alto
        cq[(roic < 0) | (mop < 0)]                              = 25.0  # operação não rentável
        parts.append(cq)
        weights.append(0.40)

    if not parts:
        return pd.Series(50.0, index=idx)

    total_w = sum(weights)
    result = sum(p * w for p, w in zip(parts, weights)) / total_w
    return result.clip(0, 100).round(1)


def _explicar_score_entrada(row: pd.Series) -> list[tuple[str, str, str]]:
    """
    Gera lista de (fator, valor_fmt, sinal) para exibição na UI.
    sinal ∈ {"positivo", "negativo", "neutro"}
    """
    fatores: list[tuple[str, str, str]] = []

    sb = float(row.get("score_base", 0))
    fatores.append(("Score Base (v2)", f"{sb:.0f}/100", "neutro"))

    # Quality Engine
    qb = float(row.get("q_bonus", 50))
    if qb >= 65:
        fatores.append(("Quality Engine",       f"▲ {qb:.0f}", "positivo"))
    elif qb <= 35:
        fatores.append(("Quality Engine",       f"▼ {qb:.0f}", "negativo"))

    # Consistency Engine
    cb = float(row.get("c_bonus", 50))
    if cb >= 65:
        fatores.append(("Crescimento Consistente", f"▲ {cb:.0f}", "positivo"))
    elif cb <= 35:
        fatores.append(("Histórico Fraco",          f"▼ {cb:.0f}", "negativo"))

    # Cash Quality
    cqb = float(row.get("cq_bonus", 50))
    if cqb >= 65:
        fatores.append(("Geração de Caixa",       f"▲ {cqb:.0f}", "positivo"))
    elif cqb <= 35:
        fatores.append(("Qualidade de Caixa Baixa", f"▼ {cqb:.0f}", "negativo"))

    # Risk penalties
    rp = float(row.get("r_penalty", 0))
    if rp > 0:
        prob = float(row.get("risk_probability", 0) or 0)
        driver = str(row.get("risk_driver", "none") or "none").replace("_", " ").title()
        fatores.append((f"Risco Logit ({driver})", f"{prob:.1f}% / -{rp:.1f} pts", "negativo"))
        if pd.notna(row.get("ROE")) and float(row.get("ROE", 0)) < 0:
            fatores.append(("ROE Negativo", f"−{rp:.0f} pts", "negativo"))
        if pd.notna(row.get("Endividamento_Total")) and float(row.get("Endividamento_Total", 0)) > 6:
            fatores.append(("Endividamento Alto",     f"−{rp:.0f} pts", "negativo"))
        if pd.notna(row.get("Margem_Liquida")) and float(row.get("Margem_Liquida", 0)) < 0:
            fatores.append(("Margem Líquida Negativa", f"−{rp:.0f} pts", "negativo"))
        if pd.notna(row.get("Liquidez_Corrente")) and float(row.get("Liquidez_Corrente", 0)) < 0.5:
            fatores.append(("Liquidez Baixa",         f"−{rp:.0f} pts", "negativo"))
        if not any(s == "negativo" for _, _, s in fatores[1:]):
            fatores.append(("Risco Identificado",     f"−{rp:.0f} pts", "negativo"))

    return fatores


def _compute_score_entrada(
    df_scored: pd.DataFrame,
    anos_hist: dict[str, int] | None = None,
) -> pd.DataFrame:
    """
    Orquestra as 4 novas camadas sobre o score_base existente.

    score_entrada = score_base * 0.60
                  + q_bonus   * 0.20
                  + c_bonus   * 0.10
                  + cq_bonus  * 0.10
                  − risk_penalty
    [0, 100]

    status_entrada:
      Aprovada   → score_entrada ≥ 60 e risk_penalty < 10
      Observação → 30 ≤ score_entrada < 60 e risk_penalty < 10
      Excluída   → score_entrada < 30 ou risk_penalty ≥ 10
    """
    if df_scored.empty:
        return df_scored.copy()

    df = df_scored.copy()
    df["score_base"] = df["score"]                    # preserva o score original

    df["q_bonus"]    = _quality_engine(df)
    try:
        from core.risk_logit import distress_risk_score
        risk_df = distress_risk_score(df)
        df["r_penalty"] = risk_df["r_penalty"]
        df["risk_probability"] = risk_df["risk_probability"]
        df["risk_driver"] = risk_df["risk_driver"]
    except Exception as exc:  # noqa: BLE001 - qualquer falha vira degradação nomeada
        # O "fallback" `_risk_engine` reimporta o mesmo distress_risk_score e,
        # falhando de novo, devolve 0 — o portão "Excluída por risco" (r ≥ 10)
        # fica desligado. Antes isso saía com probabilidade 0,0 e driver
        # "none", que se lê como "sem risco"; agora o risco fica não apurado
        # (NaN / "indisponivel") e a tela avisa que o portão não rodou.
        logger.exception("Risco de distress do Score de Entrada falhou (%d empresas)",
                         len(df))
        df["r_penalty"] = _risk_engine(df)
        df["risk_probability"] = np.nan
        df["risk_driver"] = "indisponivel"
        _marcar_degradacao(
            df, "tela.b3.score_entrada_sem_risco",
            f"Risco de distress não calculado (falha: {type(exc).__name__}): "
            "o portão que exclui empresas com penalidade de risco ≥ 10 **não "
            "rodou** — \"Aprovada\" aqui não passou pelo filtro de risco.",
        )
    df["c_bonus"]    = _consistency_engine(df, anos_hist)
    df["cq_bonus"]   = _cash_quality_engine(df)

    df["score_entrada"] = (
        df["score_base"] * 0.60
        + df["q_bonus"]  * 0.20
        + df["c_bonus"]  * 0.10
        + df["cq_bonus"] * 0.10
        - df["r_penalty"]
    ).clip(0, 100).round(1)

    def _status(row: pd.Series) -> str:
        se, rp = float(row["score_entrada"]), float(row["r_penalty"])
        if rp >= 10 or se < 30:
            return "Excluída"
        if se >= 60:
            return "Aprovada"
        return "Observação"

    df["status_entrada"] = df.apply(_status, axis=1)
    df["explicacao"]     = df.apply(_explicar_score_entrada, axis=1)
    df["score_version"]  = SCORE_VERSION   # fix banca A7
    return df


_GAMMA_DEF, _CAP_DEF, _SOFT_DEF = 0.90, 0.25, 0.05
