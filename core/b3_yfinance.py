"""Leituras ao vivo do yfinance para a aba 🔍 Análise de Empresa de Empresas B3.

Regra única da tela do Streamlit (``views/empresas_b3.py``) e da API web
(``api/empresas_b3_payload.py``). Sem Streamlit: o cache fica com quem chama.

Por que yfinance e não ``market.*`` (A-011): ``market.historical_prices`` só
guarda UM candle por mês; o gráfico diário perderia a granularidade. Falha de
rede vira estado observável (status ``falha_rede`` ou
``df.attrs["load_error"]``), distinto de ausência real de dado.

``yf_mod`` deixa o chamador decidir qual módulo ``yfinance`` usar: o
Streamlit passa o seu, e as guardas de teste que o trocam continuam valendo.
"""
from __future__ import annotations

from typing import Any, Callable

import pandas as pd
import requests
import yfinance as yf

from core.proventos_b3 import FOTO_MAXIMA_DIAS, idade_da_foto, procedencia

TIMEOUT_SEGUNDOS = 10

_ERROS_DE_REDE = (requests.RequestException, TimeoutError, OSError)


def _variantes(ticker: str) -> list[str]:
    tk = ticker.strip().upper().replace(".SA", "")
    return [f"{tk}.SA", tk]


def preco_atual_com_status(ticker: str, yf_mod: Any = None) -> tuple[float | None, str]:
    """Cotação pontual. Devolve (preço, status); status é 'ok', 'sem_dado'
    (ticker sem cotação — ausência real) ou 'falha_rede' (timeout/erro de
    conexão — não confundir com ausência de dado, A-011)."""
    yf_mod = yf_mod or yf
    falhou_rede = False
    for var in _variantes(ticker):
        try:
            p = yf_mod.Ticker(var).fast_info.last_price
            if p and float(p) > 0:
                return float(p), "ok"
        except _ERROS_DE_REDE:
            falhou_rede = True
        except Exception:
            pass
    return None, ("falha_rede" if falhou_rede else "sem_dado")


def dividendos_anuais(ticker: str, yf_mod: Any = None) -> pd.DataFrame:
    """DataFrame [Data, Dividendos] com totais anuais."""
    yf_mod = yf_mod or yf
    for var in _variantes(ticker):
        try:
            divs = yf_mod.Ticker(var).dividends
            if divs is not None and not divs.empty:
                if hasattr(divs.index, "tz") and divs.index.tz is not None:
                    divs.index = divs.index.tz_localize(None)
                anuais = divs.resample("YE").sum()
                anuais = anuais[anuais > 0]
                if not anuais.empty:
                    return pd.DataFrame({"Data": anuais.index, "Dividendos": anuais.values})
        except Exception:
            pass
    return pd.DataFrame()


def precos_diarios(ticker: str, yf_mod: Any = None) -> pd.DataFrame:
    """Histórico DIÁRIO de preços ajustados — colunas [Data, Preco].

    Falha de rede marca ``df.attrs["load_error"] = "falha_rede"`` num quadro
    vazio, distinto de ausência real de dado (vazio sem attrs).
    """
    yf_mod = yf_mod or yf
    falhou_rede = False
    for var in _variantes(ticker):
        try:
            hist = yf_mod.Ticker(var).history(
                period="max", auto_adjust=True, timeout=TIMEOUT_SEGUNDOS,
            )
            if hist is not None and not hist.empty:
                if hasattr(hist.index, "tz") and hist.index.tz is not None:
                    hist.index = hist.index.tz_localize(None)
                df = hist[["Close"]].reset_index()
                df.columns = ["Data", "Preco"]
                df["Data"] = pd.to_datetime(df["Data"])
                return df
        except _ERROS_DE_REDE:
            falhou_rede = True
        except Exception:
            pass
    out = pd.DataFrame()
    if falhou_rede:
        out.attrs["load_error"] = "falha_rede"
    return out


def proventos_anuais(ticker: str, carregar_mercado: Callable[[str], pd.DataFrame],
                     carregar_yf: Callable[[str], pd.DataFrame]
                     ) -> tuple[pd.DataFrame, str, list[dict]]:
    """Dividendos anuais market-first (A-011), com o que deve ser registrado.

    Lê ``market.*`` (``carregar_mercado``) e só cai no yfinance
    (``carregar_yf``) quando o banco não cobre o ticker ou está fora. São somas
    anuais dos dois lados: não há perda de granularidade.

    O dia da resposta da brapi é procedência e vai em ``registros`` como
    detalhe técnico; a resposta que parou de renovar vai como aviso (fila de
    Restrições). Cada registro é ``{"tipo", "codigo", "mensagem"}``.
    """
    try:
        df_market = carregar_mercado(ticker)
    except Exception:
        df_market = pd.DataFrame()
    if df_market.empty:
        return carregar_yf(ticker), "yfinance", []
    registros: list[dict] = []
    foto = idade_da_foto(df_market.attrs)
    if foto is not None:
        registros.append({"tipo": "detalhe", "codigo": "b3.proventos_procedencia",
                          "mensagem": f"Proventos anuais de {ticker}: "
                                      f"{procedencia(df_market.attrs)}."})
        if foto[1] > FOTO_MAXIMA_DIAS:
            registros.append({"tipo": "aviso", "codigo": "tela.b3.proventos_foto_velha",
                              "mensagem": (f"Proventos de {ticker}: a resposta mais nova da "
                                           f"brapi é de {foto[0]:%d/%m/%Y}, {foto[1]} dias sem "
                                           "renovação.")})
    return df_market, df_market.attrs.get("fonte") or "market.dividends", registros


__all__ = ["TIMEOUT_SEGUNDOS", "dividendos_anuais", "precos_diarios",
           "preco_atual_com_status", "proventos_anuais"]
