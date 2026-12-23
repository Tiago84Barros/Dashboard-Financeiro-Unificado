"""Preços mensais ajustados das ações da B3, para a geração de carteira.

Saiu de ``views/empresas_b3.py`` para o núcleo, sem mudar a conta: a Criação de
Portfólio B3 da web roda a mesma geração da tela antiga e não pode importar a
camada de tela. A tela reexporta os nomes.

O cache da tela que estava sobre ``_period_to_years`` (e não sobre a busca
de preços) ficou para trás: a função é uma conta de texto, e o cache não mudava
resultado nenhum.
"""

from __future__ import annotations

import logging

import pandas as pd

import core.market_read as _mr
from core import yahoo_lote

logger = logging.getLogger(__name__)

def _period_to_years(period: str) -> int | None:
    """'10y'->10, '5y'->5, '1y'->1; None se não reconhecer (sem corte)."""
    try:
        p = str(period).strip().lower()
        if p.endswith("y"):
            return int(p[:-1])
    except Exception:
        pass
    return None


def _rotulado(df: pd.DataFrame, fonte: str, erro: str | None) -> pd.DataFrame:
    df.attrs["fonte_precos"] = fonte
    if erro:
        df.attrs["fonte_precos_erro"] = erro
    return df


def _ler_armazem(tickers: tuple[str, ...], period: str,
                 trocas: tuple[tuple[str, str], ...]) -> pd.DataFrame:
    """Lê ``market.historical_prices`` e corta pelos anos de ``period``.

    Levanta a falha do banco: quem chama decide se cai no yfinance.
    """
    kw = {"trocas": tuple(trocas)} if trocas else {}
    df_db = _mr.load_precos_mensais(tuple(tickers), **kw)
    if not df_db.empty:
        anos = _period_to_years(period)
        if anos and df_db.index.notna().any():
            corte = df_db.index.max() - pd.DateOffset(years=anos)
            df_db = df_db[df_db.index >= corte]
        df_db.attrs["fonte_precos"] = "market.historical_prices"
    return df_db


def precos_mensais_do_armazem(tickers: tuple[str, ...], period: str = "5y",
                              trocas: tuple[tuple[str, str], ...] = ()) -> pd.DataFrame:
    """Os mesmos preços de ``_batch_yf_precos_mensais``, sem cair no yfinance.

    A Criação B3 da web lê só o banco: buscar na internet é decisão do
    usuário, tela a tela. Sem dado no banco, devolve vazio rotulado
    ``indisponivel``, com a falha em ``attrs["fonte_precos_erro"]``.
    """
    if not tickers:
        return pd.DataFrame()
    try:
        df_db = _ler_armazem(tuple(tickers), period, tuple(trocas))
    except Exception as exc:  # noqa: BLE001 - falha do banco vira estado rotulado
        logger.exception("Preços mensais do market.* falharam para %d ticker(s)",
                         len(tickers))
        vazio = _rotulado(pd.DataFrame(), "indisponivel", type(exc).__name__)
        vazio.attrs["fonte_precos_so_armazem"] = True
        return vazio
    if df_db.empty:
        df_db = _rotulado(df_db, "indisponivel", None)
        df_db.attrs["fonte_precos_so_armazem"] = True
    return df_db


def texto_fonte_precos(df: pd.DataFrame, uso: str) -> tuple[str, str] | None:
    """(código, texto) do aviso de procedência dos preços, ou None.

    Um texto só para a tela antiga e a web. O de ``indisponivel`` cita o
    yfinance apenas quando ele foi tentado (a web não tenta).
    """
    attrs = getattr(df, "attrs", None) or {}
    fonte, erro = attrs.get("fonte_precos"), attrs.get("fonte_precos_erro")
    if fonte == "yfinance":
        causa = (f"a leitura do market.historical_prices falhou ({erro})"
                 if erro else "o market.historical_prices não cobre estes tickers")
        return ("tela.b3.precos_fallback_yfinance",
                f"Preços de {uso} vieram do **yfinance ao vivo**: {causa}. "
                "É outra fonte e outro ajuste de proventos que os do ranking; "
                "leia o resultado como estimativa.")
    if fonte == "indisponivel":
        if attrs.get("fonte_precos_so_armazem"):
            return ("tela.b3.precos_indisponiveis",
                    f"Preços de {uso} indisponíveis: market.historical_prices "
                    f"não respondeu ({erro or 'sem dado'}).")
        return ("tela.b3.precos_indisponiveis",
                f"Preços de {uso} indisponíveis: market.historical_prices e "
                f"yfinance falharam ({erro or 'sem dado'}).")
    return None


def _batch_yf_precos_mensais(tickers: tuple[str, ...], period: str = "5y",
                             trocas: tuple[tuple[str, str], ...] = ()) -> pd.DataFrame:
    """
    Preços mensais de fechamento AJUSTADOS (retorno total) p/ múltiplos tickers.

    market-first: lê de market.historical_prices (sem rede) quando o market.*
    está ativo; senão cai no yfinance (auto_adjust=True). Retorna DataFrame com
    DatetimeIndex mensal e colunas = tickers sem .SA. ``trocas`` ((antigo,
    atual), ...) chega só ao banco, que une as duas fitas no diário
    (``market_read.load_precos_mensais``); do yfinance as colunas vêm separadas.

    Procedência (B3-05): ``attrs["fonte_precos"]`` diz de onde a série veio
    (``market.historical_prices`` | ``yfinance`` | ``indisponivel``) e
    ``attrs["fonte_precos_erro"]`` guarda a falha que forçou a troca. Antes a
    queda para o yfinance era um ``except: pass`` — o backtest, a calibração e
    o Rank-IC rodavam sobre outra fonte sem que a tela soubesse.
    """
    if not tickers:
        return pd.DataFrame()
    erro_market: str | None = None
    # Fonte primária: banco (market.*) — adjusted_close, sem rede.
    try:
        df_db = _ler_armazem(tuple(tickers), period, tuple(trocas))
        if not df_db.empty:
            return df_db
    except Exception as exc:  # noqa: BLE001 - qualquer falha do banco cai no yfinance, rotulada
        erro_market = type(exc).__name__
        logger.exception("Preços mensais do market.* falharam para %d ticker(s); "
                         "caindo no yfinance", len(tickers))
    tks_sa = [f"{t.strip().upper().replace('.SA', '')}.SA" for t in tickers]

    try:
        if len(tks_sa) == 1:
            raw = yahoo_lote.baixar(tks_sa[0], period=period, interval="1mo",
                                    auto_adjust=True, progress=False)
            if raw is None or raw.empty:
                return _rotulado(pd.DataFrame(), "indisponivel", erro_market)
            tk_clean = tks_sa[0].replace(".SA", "").upper()
            close = pd.DataFrame({tk_clean: raw["Close"]})
        else:
            raw = yahoo_lote.baixar(tks_sa, period=period, interval="1mo",
                                    auto_adjust=True, progress=False)
            if raw is None or raw.empty:
                return _rotulado(pd.DataFrame(), "indisponivel", erro_market)
            close = (
                raw["Close"].copy()
                if isinstance(raw.columns, pd.MultiIndex)
                else raw.copy()
            )
        if hasattr(close.index, "tz") and close.index.tz is not None:
            close.index = close.index.tz_localize(None)
        close.columns = [str(c).replace(".SA", "").strip().upper() for c in close.columns]
        return _rotulado(close.dropna(how="all"), "yfinance", erro_market)
    except Exception as exc:  # noqa: BLE001 - rede/parse do yfinance; vira estado rotulado
        logger.exception("Preços mensais do yfinance falharam para %d ticker(s)",
                         len(tickers))
        erro = "; ".join(e for e in (erro_market, f"yfinance: {type(exc).__name__}") if e)
        return _rotulado(pd.DataFrame(), "indisponivel", erro)
