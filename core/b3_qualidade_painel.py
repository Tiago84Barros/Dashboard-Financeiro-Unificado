"""Métricas da Qualidade das Empresas compartilhadas entre Streamlit e Web."""
import numpy as np
import pandas as pd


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


def ordenar_qualidade(dfm: pd.DataFrame) -> pd.DataFrame:
    """Posição pela soma ponderada de percentis. Indicadores incompletos ficam no fim."""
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
    return dfm.sort_values(["_ord", "ticker"], ascending=[False, True]).reset_index(drop=True)


def indicadores(ticker, historico, dre, precos):
    """Frações decimais, dívida em múltiplos. Usa apenas as séries do armazém."""
    dy = _mean_last_years(historico, "DY")
    divs = _first_annual_series(dre, (
        "Dividendos", "Dividendos_Pagos", "Dividendos_e_JCP", "JCP", "Proventos",
        "Dividendos_Distribuidos",
    ))
    divida, rotulo = _latest_debt_ratio(dre)
    return {
        "ticker": ticker,
        "roic": _mean_last_years(historico, "ROIC"),
        "dy": dy if _valid_dy(dy) else np.nan,
        "div_growth": _growth_from_annual(divs),
        "rec_growth": _growth_from_annual(_annual_series(dre, "Receita_Liquida")),
        "lucro_growth": _growth_from_annual(_annual_series(dre, "Lucro_Liquido")),
        "debt_ratio": divida, "debt_label": rotulo,
        **_price_metrics(precos, ticker),
    }
