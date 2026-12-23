"""Correlação entre ativos de Investimentos, sem Streamlit.

Saiu de views/investimentos.py (etapa 4c da migração web) sem mudar de conta:
a carga de preços, a matriz e os textos da seção. A view guarda o cache
(``user_cache_data``) e desenha; a API web lê ``secao`` para o mesmo conteúdo.
"""
from __future__ import annotations

import re

import pandas as pd

from core import yahoo_lote
from core.correlation_analysis import (
    DEFAULT_CORR_PERIOD,
    JANELA_CORR_MESES,
    MIN_CORR_MONTHS,
    calcular_correlacao_mensal,
    classificar_correlacao,
    converter_precos_para_brl,
    correlacao_media_ponderada,
    intervalo_confianca_correlacao,
)
from core.mesmo_ativo import sql_ticker_do_ativo

ICONE = "\U0001F9EC"
TITULO = "Correlação entre ativos"
SUBTITULO = "Retornos dos ativos negociáveis para medir a força da diversificação"
RELACOES = "Relações entre os pares"
LIMITE_SIMBOLOS = 28
POR_GRUPO = 8
SEM_SERIES = (
    "Não há séries suficientes para montar a matriz de correlação. "
    "Ativos de renda fixa e Tesouro entram na diversificação por classe, mas não possuem preço diário comparável."
)
INDISPONIVEL = "Esta análise não está disponível no momento."

_TICKER_B3 = re.compile(r"^[A-Z]{4}\d{1,2}$")


# ══════════════════════════════════════════════════════════════════════════════
# Carga de preços
# ══════════════════════════════════════════════════════════════════════════════

def com_fracionario(tickers: list[str]) -> dict[str, str]:
    """Ticker a consultar → ticker da carteira, com o fracionário de cada B3.

    A carteira chega pelo ticker-base (BBAS3), mas cotações e fotos de
    posição podem estar gravadas só no asset do fracionário (BBAS3F). Só
    ticker no formato da B3 ganha o F: no exterior o sufixo é outro papel.
    """
    mapa = {tk: tk for tk in tickers}
    for tk in tickers:
        if _TICKER_B3.match(tk or ""):
            mapa.setdefault(f"{tk}F", tk)
    return mapa


def preco_por_ticker_base(df: pd.DataFrame, mapa: dict[str, str]) -> pd.DataFrame:
    """Uma linha por (data, ticker da carteira); o lote padrão vence o F.

    ``mapa`` é o de `com_fracionario`. Pede ``data``, ``ticker`` e ``preco``
    já limpas.
    """
    df = df.copy()
    df["_frac"] = df["ticker"].map(lambda t: mapa.get(t, t) != t)
    df["ticker"] = df["ticker"].map(lambda t: mapa.get(t, t))
    return (
        df.sort_values(["data", "_frac"], ascending=[True, False])
        .drop_duplicates(["data", "ticker"], keep="last")
        .drop(columns="_frac")
    )


def simbolo_yf(pos: dict) -> str | None:
    ticker = str(pos.get("ticker") or "").upper().strip()
    if not ticker:
        return None
    classe = str(pos.get("classe") or "").lower()
    pais = str(pos.get("pais") or "BR").upper().strip()
    if "tesouro" in classe or "renda fixa" in classe or "fundo rf" in classe:
        return None
    if pais not in ("", "BR"):
        return ticker
    if ticker.endswith("F") and len(ticker) > 4:
        ticker = ticker[:-1]
    if any(k in classe for k in ("aç", "fii", "etf")):
        return f"{ticker}.SA"
    return None


def eh_tesouro(pos: dict) -> bool:
    return "tesouro" in str(pos.get("classe") or "").lower()


def pu_tesouro(tesouro: tuple[str, ...]) -> pd.DataFrame:
    """PU diário de venda dos títulos, lido de `tesouro_market_rates`."""
    try:
        from core.database import get_engine
        from core.tesouro_curva import pu_diario
        return pu_diario(get_engine(), list(tesouro))
    except Exception:
        return pd.DataFrame()


def juntar_pu_tesouro(precos: pd.DataFrame, tesouro: tuple[str, ...], *, pu=pu_tesouro) -> pd.DataFrame:
    """Acrescenta o PU do Tesouro à grade diária de preços em BRL.

    O Tesouro não tem símbolo no provedor público, mas a curva oficial guarda
    o PU diário de cada título com a mesma chave do ticker da carteira. Sem
    esta junção a matriz excluía por classe títulos cuja série estava no banco.
    Título sem PU não vira coluna: a ausência é declarada por quem chama.
    ``pu`` é quem lê o PU (a view passa o seu, que os testes trocam).
    """
    if not tesouro:
        return precos
    pu_df = pu(tuple(tesouro))
    if pu_df is None or pu_df.empty:
        return precos
    pu_df = pu_df[[c for c in pu_df.columns if c in tesouro]].copy()
    pu_df.index = pd.to_datetime(pu_df.index, errors="coerce")
    if precos is None or precos.empty:
        return pu_df
    base = precos.copy()
    base.index = pd.to_datetime(base.index, errors="coerce")
    if getattr(base.index, "tz", None) is not None:
        base.index = base.index.tz_localize(None)
    return base.join(pu_df, how="outer").sort_index()


def carregar_precos_db(
    symbol_map: tuple[tuple[str, str, str], ...],
    period: str = DEFAULT_CORR_PERIOD,
    tesouro: tuple[str, ...] = (),
    *,
    pu=pu_tesouro,
) -> dict:
    """Fallback: usa asset_quotes/snapshots do banco quando yfinance nao esta disponivel."""
    tickers = [tk for tk, _, _ in symbol_map]
    moedas = {tk: moeda for tk, _, moeda in symbol_map}
    precisa_usd = any(moeda == "USD" for moeda in moedas.values())
    if len(tickers) + len(tesouro) < 2:
        return {"corr": pd.DataFrame(), "returns": pd.DataFrame(), "symbols_ok": []}

    try:
        from sqlalchemy import bindparam, text

        from core.config import settings
        from core.database import get_engine
    except Exception:
        return {"corr": pd.DataFrame(), "returns": pd.DataFrame(), "symbols_ok": []}

    engine = get_engine()
    owner = getattr(settings, "OWNER_USER_ID", None)
    if engine is None or not owner:
        return {"corr": pd.DataFrame(), "returns": pd.DataFrame(), "symbols_ok": []}

    quote_frame = pd.DataFrame()
    frames = []
    with engine.connect() as conn:
        try:
            q_quotes = text("""
                SELECT a.ticker, aq.timestamp::date AS data, aq.close AS preco
                FROM asset_quotes aq
                JOIN assets a ON a.id = aq.asset_id
                WHERE a.ticker IN :tickers
                  AND aq.close IS NOT NULL
                  AND aq.timestamp >= CURRENT_DATE - INTERVAL '3 years'
                ORDER BY aq.timestamp
            """).bindparams(bindparam("tickers", expanding=True))
            consulta = com_fracionario(tickers)
            tickers_consulta = [*consulta, *(["USDBRL"] if precisa_usd else [])]
            rows = conn.execute(q_quotes, {"tickers": tickers_consulta}).mappings().all()
            if rows:
                quote_frame = pd.DataFrame(rows)
        except Exception:
            pass

        if not quote_frame.empty:
            dfq = quote_frame.copy()
            dfq["data"] = pd.to_datetime(dfq["data"], errors="coerce")
            dfq["preco"] = pd.to_numeric(dfq["preco"], errors="coerce")
            dfq = dfq.dropna(subset=["data", "ticker", "preco"])
            cambio_para_brl = {}
            if precisa_usd:
                fx = dfq.loc[dfq["ticker"] == "USDBRL", ["data", "preco"]]
                if not fx.empty:
                    cambio_para_brl["USD"] = fx.set_index("data")["preco"]
            dfq = preco_por_ticker_base(dfq, com_fracionario(tickers))
            dfq = dfq[dfq["ticker"].isin(tickers)]
            daily = (
                dfq.sort_values("data")
                .pivot(index="data", columns="ticker", values="preco")
                .sort_index()
            )
            conversao = converter_precos_para_brl(daily, moedas, cambio_para_brl)
            diag = calcular_correlacao_mensal(
                juntar_pu_tesouro(conversao["prices"], tesouro, pu=pu), MIN_CORR_MONTHS)
            corr = diag["corr"]
            if corr.shape[1] >= 2:
                return {
                    **diag,
                    "symbols_ok": list(corr.columns),
                    "source": "asset_quotes",
                    "return_kind": "retorno de preço em BRL",
                    "base_currency": "BRL",
                    "fx_source": "asset_quotes: USDBRL" if conversao["converted"] else "não aplicável",
                    "converted": conversao["converted"],
                    "missing_fx": conversao["missing_fx"],
                }

        try:
            q_snap = text("""
                SELECT
                    """ + sql_ticker_do_ativo("a") + """ AS ticker,
                    pps.report_date::date AS data,
                    COALESCE(
                        NULLIF(pps.market_price, 0),
                        NULLIF(pps.market_value, 0) / NULLIF(pps.quantity, 0)
                    ) AS preco
                FROM portfolio_position_snapshots pps
                JOIN assets a ON a.id = pps.asset_id
                WHERE pps.user_id = :uid
                  AND """ + sql_ticker_do_ativo("a") + """ IN :tickers
                  AND pps.report_date >= CURRENT_DATE - INTERVAL '5 years'
                  AND COALESCE(
                        NULLIF(pps.market_price, 0),
                        NULLIF(pps.market_value, 0) / NULLIF(pps.quantity, 0)
                  ) IS NOT NULL
                ORDER BY pps.report_date
            """).bindparams(bindparam("tickers", expanding=True))
            rows = conn.execute(
                q_snap, {"uid": owner, "tickers": list(com_fracionario(tickers))}
            ).mappings().all()
            if rows:
                frames.append(pd.DataFrame(rows))
        except Exception:
            pass

    close = pd.DataFrame()
    if frames:
        df = pd.concat(frames, ignore_index=True)
        df["data"] = pd.to_datetime(df["data"], errors="coerce")
        df["preco"] = pd.to_numeric(df["preco"], errors="coerce")
        df = df.dropna(subset=["data", "ticker", "preco"])
        if not df.empty:
            close = (
                preco_por_ticker_base(df, com_fracionario(tickers))
                .pivot(index="data", columns="ticker", values="preco")
                .sort_index()
            )
    close = juntar_pu_tesouro(close, tesouro, pu=pu)
    if close.empty:
        return {"corr": pd.DataFrame(), "returns": pd.DataFrame(), "symbols_ok": []}
    diag = calcular_correlacao_mensal(close, MIN_CORR_MONTHS)
    corr = diag["corr"]
    return {
        **diag,
        "symbols_ok": list(corr.columns),
        "source": "portfolio_position_snapshots",
        "return_kind": "retorno de preço em BRL informado no snapshot",
        "base_currency": "BRL",
        "fx_source": "taxa registrada no snapshot",
        "converted": [tk for tk, moeda in moedas.items() if moeda != "BRL"],
        "missing_fx": [],
    }


def carregar_precos(
    symbol_map: tuple[tuple[str, str, str], ...],
    period: str = DEFAULT_CORR_PERIOD,
    tesouro: tuple[str, ...] = (),
    *,
    pu=pu_tesouro,
    carregar_db=carregar_precos_db,
) -> dict:
    """Baixa preços públicos e calcula correlação mensal na moeda-base BRL.

    ``tesouro`` são títulos do Tesouro Direto: entram pelo PU diário da curva
    oficial, não pelo provedor público. ``carregar_db`` é o fallback do banco
    (a view passa o seu, com cache).
    """
    if len(symbol_map) + len(tesouro) < 2:
        return {"corr": pd.DataFrame(), "returns": pd.DataFrame(), "symbols_ok": []}
    asset_symbols = [sym for _, sym, _ in symbol_map]
    symbol_to_ticker = {sym: tk for tk, sym, _ in symbol_map}
    moedas = {tk: moeda for tk, _, moeda in symbol_map}
    precisa_usd = any(moeda == "USD" for moeda in moedas.values())
    download_symbols = [*asset_symbols, *(["USDBRL=X"] if precisa_usd else [])]

    def _close_from_download(raw_data: pd.DataFrame, symbols: list[str]) -> pd.DataFrame:
        if raw_data is None or raw_data.empty:
            return pd.DataFrame()
        if isinstance(raw_data.columns, pd.MultiIndex):
            if "Close" in raw_data.columns.get_level_values(0):
                close_data = raw_data["Close"]
            elif "Adj Close" in raw_data.columns.get_level_values(0):
                close_data = raw_data["Adj Close"]
            else:
                close_data = raw_data.xs(raw_data.columns.get_level_values(0)[0], axis=1, level=0)
        else:
            close_data = raw_data[["Close"]] if "Close" in raw_data.columns else raw_data
            if len(symbols) == 1 and close_data.shape[1] == 1:
                close_data.columns = symbols
        return close_data.rename(columns=symbol_to_ticker)

    try:
        raw = yahoo_lote.baixar(
            download_symbols,
            period=period,
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=True,
        )
    except Exception:
        return carregar_db(symbol_map, period, tesouro)

    close = _close_from_download(raw, download_symbols)
    ativos_disponiveis = [c for c in close.columns if c in moedas]
    if close.empty or close[ativos_disponiveis].dropna(axis=1, thresh=30).shape[1] < 2:
        series = {}
        for ticker, symbol, _ in symbol_map:
            try:
                hist = yahoo_lote.baixar(
                    symbol,
                    period=period,
                    interval="1d",
                    auto_adjust=True,
                    progress=False,
                    threads=False,
                )
                item_close = _close_from_download(hist, [symbol])
                if not item_close.empty:
                    series[ticker] = item_close.iloc[:, 0]
            except Exception:
                continue
        close = pd.DataFrame(series)

    cambio_para_brl = {}
    if precisa_usd:
        if "USDBRL=X" in close.columns:
            cambio_para_brl["USD"] = close.pop("USDBRL=X")
        else:
            try:
                fx_raw = yahoo_lote.baixar(
                    "USDBRL=X",
                    period=period,
                    interval="1d",
                    auto_adjust=True,
                    progress=False,
                    threads=False,
                )
                fx_close = _close_from_download(fx_raw, ["USDBRL=X"])
                if not fx_close.empty:
                    cambio_para_brl["USD"] = fx_close.iloc[:, 0]
            except Exception:
                pass

    close = close[[c for c in close.columns if c in moedas]].dropna(axis=1, thresh=30)
    if close.shape[1] + len(tesouro) < 2:
        return carregar_db(symbol_map, period, tesouro)

    conversao = converter_precos_para_brl(close, moedas, cambio_para_brl)
    diag = calcular_correlacao_mensal(
        juntar_pu_tesouro(conversao["prices"], tesouro, pu=pu), MIN_CORR_MONTHS)
    corr = diag["corr"]
    metadata = {
        "symbols_ok": list(corr.columns),
        "source": "yfinance",
        "return_kind": "retorno de preço ajustado em BRL",
        "base_currency": "BRL",
        "fx_source": "yfinance: USDBRL=X" if conversao["converted"] else "não aplicável",
        "converted": conversao["converted"],
        "missing_fx": conversao["missing_fx"],
    }
    if corr.shape[1] < 2:
        db_data = carregar_db(symbol_map, period, tesouro)
        return db_data if not db_data.get("corr", pd.DataFrame()).empty else {
            **diag,
            **metadata,
        }
    return {**diag, **metadata}


def montar_dados(posicoes: list[dict], carregar) -> dict:
    """Matriz da carteira: ``carregar(symbol_map, tesouro=...)`` traz os preços.

    ``carregar`` tem a assinatura de `carregar_precos` sem os nomeados; a view
    passa o seu, com cache.
    """
    from core.tesouro_curva import chave_da_curva

    symbol_map = []
    pesos = {}
    seen = set()
    skipped = []
    tesouro = []
    ticker_da_tela = {}
    for pos in sorted(posicoes, key=lambda p: float(p.get("valor_mercado") or 0), reverse=True):
        tk = str(pos.get("ticker") or "").upper().strip()
        if tk and eh_tesouro(pos):
            # A curva é chaveada pelo título: a foto chama o cupom pelo ticker
            # do principal (TIPCA2032 para TIPCAJ2032). Sem a chave da curva a
            # matriz pedia o PU de outro título, de outra história.
            chave = chave_da_curva(tk, pos.get("nome"))
            if chave not in seen:
                tesouro.append(chave)
                ticker_da_tela[chave] = tk
                pesos[chave] = float(pos.get("valor_mercado") or 0.0)
                seen.add(chave)
            continue
        sym = simbolo_yf(pos)
        if sym:
            if tk not in seen:
                moeda = str(pos.get("moeda") or "BRL").upper().strip()
                if moeda not in {"BRL", "USD"}:
                    skipped.append(f"{tk} (câmbio {moeda} indisponível)")
                    continue
                symbol_map.append((tk, sym, moeda))
                pesos[tk] = float(pos.get("valor_mercado") or 0.0)
                seen.add(tk)
        elif tk:
            skipped.append(tk)
    data = carregar(tuple(symbol_map[:LIMITE_SIMBOLOS]), tesouro=tuple(tesouro))
    # Título pedido que não chegou à matriz continua declarado, com o motivo:
    # PU ausente na curva ou menos meses que o mínimo exigido.
    # Quem lê o aviso conhece o título pelo ticker da tela; quando a curva o
    # guarda sob outra chave, ela vai junto para a ausência poder ser conferida.
    na_matriz = set(data.get("corr", pd.DataFrame()).columns)
    motivo = f"PU do Tesouro sem {MIN_CORR_MONTHS} meses de histórico"
    skipped.extend(
        f"{ticker_da_tela[ch]} ({ch} na curva: {motivo})"
        if ticker_da_tela[ch] != ch else f"{ch} ({motivo})"
        for ch in tesouro if ch not in na_matriz
    )
    data["skipped"] = skipped
    data["requested"] = [tk for tk, _, _ in symbol_map[:LIMITE_SIMBOLOS]] + tesouro
    data["weights"] = {
        **{tk: pesos[tk] for tk, _, _ in symbol_map[:LIMITE_SIMBOLOS]},
        **{tk: pesos[tk] for tk in tesouro},
    }
    data["portfolio_market_total"] = sum(
        max(float(pos.get("valor_mercado") or 0.0), 0.0) for pos in posicoes
    )
    data["period"] = DEFAULT_CORR_PERIOD
    return data


# ══════════════════════════════════════════════════════════════════════════════
# Conta da seção
# ══════════════════════════════════════════════════════════════════════════════

_COLUNAS_PARES = ["Par", "Correlação", "|Correlação|", "Observações", "Intervalo 95%", "Leitura"]


def _num(valor: float, decimal: str) -> str:
    return f"{valor:.2f}".replace(".", decimal)


def intervalo_texto(ic: tuple[float, float] | None, decimal: str = ".") -> str:
    """``"0.12 a 0.45"`` (ou com o separador pedido); ``"—"`` sem intervalo."""
    if ic is None:
        return "—"
    return f"{_num(ic[0], decimal)} a {_num(ic[1], decimal)}"


def tabela_pares(corr: pd.DataFrame, overlap: pd.DataFrame | None = None,
                 decimal: str = ".") -> pd.DataFrame:
    """Lista pares com direção, cobertura e incerteza da correlação.

    Sem nenhum par válido devolve o quadro vazio com as seis colunas (a
    versão da view quebrava ao ordenar um quadro sem colunas).
    """
    if corr.empty:
        return pd.DataFrame()

    rows = []
    cols = list(corr.columns)
    for i, ativo_a in enumerate(cols):
        for ativo_b in cols[i + 1:]:
            val = corr.loc[ativo_a, ativo_b]
            if pd.isna(val):
                continue
            abs_val = abs(float(val))
            observacoes = (
                int(overlap.loc[ativo_a, ativo_b])
                if overlap is not None
                and ativo_a in overlap.index
                and ativo_b in overlap.columns
                else None
            )
            ic = (
                intervalo_confianca_correlacao(float(val), observacoes)
                if observacoes is not None
                else None
            )
            rows.append({
                "Par": f"{ativo_a} x {ativo_b}",
                "Correlação": float(val),
                "|Correlação|": abs_val,
                "Observações": observacoes,
                "Intervalo 95%": intervalo_texto(ic, decimal),
                "Leitura": classificar_correlacao(float(val)),
            })
    if not rows:
        return pd.DataFrame(columns=_COLUNAS_PARES)
    return pd.DataFrame(rows).sort_values("|Correlação|", ascending=False)


def legenda_par(row, decimal: str = ".") -> tuple[str, bool]:
    """Legenda do card de destaque: par, nº de meses e se o IC cruza zero.

    A-123. Medido em 24/08/2026 sobre 3.610 pares de 60 carteiras aleatórias
    da B3: **82% têm IC 95% cruzando zero** — não são distinguíveis de
    independência. E janela curta infla |corr| (média 0,188 com n<=34 contra
    0,150 com n>60), então os pares de janela curta vencem 90% dos cards de
    destaque sendo 75% dos pares. O card mostrava só a estimativa pontual, e
    "inversa mais forte -0,34" lido sem o IC [-0,63; +0,07] afirma uma relação
    que o dado não sustenta.
    """
    if row is None:
        return "", False
    par = str(row["Par"])
    n = row.get("Observações")
    if n is None or pd.isna(n):
        return par, False
    n = int(n)
    ic = intervalo_confianca_correlacao(float(row["Correlação"]), n)
    if ic is None:
        return f"{par} · {n} meses", False
    incerto = ic[0] < 0 < ic[1]
    texto = f"{par} · {n} meses · intervalo 95% {intervalo_texto(ic, decimal)}"
    if incerto:
        texto += " — não distinguível de independência"
    return texto, incerto


def _linha_par(row) -> dict:
    n = row["Observações"]
    return {
        "par": str(row["Par"]),
        "correlacao": float(row["Correlação"]),
        "observacoes": None if n is None or pd.isna(n) else int(n),
        "intervalo": str(row["Intervalo 95%"]),
        "leitura": str(row["Leitura"]),
    }


def secao(dados: dict, decimal: str = ".") -> dict:
    """Tudo o que a seção mostra, menos o mapa de calor: cartões, pares e avisos.

    ``dados`` é o de `montar_dados`. ``decimal`` troca o separador dos números
    em texto (a web usa vírgula; a tela Streamlit segue com ponto).
    """
    corr = dados.get("corr", pd.DataFrame())
    if corr.empty:
        return {"vazio": True, "kpis": [], "detalhe_ic": None, "grupos": [],
                "aviso_fora": None, "legenda_janela": None, "metodologia": None,
                "aviso_sem_cambio": None}

    overlap = dados.get("overlap", pd.DataFrame())
    pares = tabela_pares(corr, overlap, decimal)
    kpis: list[dict] = []
    grupos: list[dict] = []
    detalhe_ic = None
    if not pares.empty:
        positivas = pares[pares["Correlação"] > 0].sort_values("Correlação", ascending=False)
        inversas = pares[pares["Correlação"] < 0].sort_values("Correlação")
        independentes = pares.sort_values("|Correlação|")
        dependencia = correlacao_media_ponderada(corr, dados.get("weights", {}))
        maior_positiva = positivas.iloc[0] if not positivas.empty else None
        maior_inversa = inversas.iloc[0] if not inversas.empty else None
        sub_pos, pos_incerta = legenda_par(maior_positiva, decimal)
        sub_inv, inv_incerta = legenda_par(maior_inversa, decimal)
        kpis = [
            {"id": "dependencia", "titulo": "Dependência ponderada",
             "valor": float(dependencia) if dependencia is not None else None,
             "detalhe": "Média de |corr.| ponderada pelos pesos; diagnóstico, não nota",
             "tom": "info"},
            {"id": "maior_positiva", "titulo": "Maior positiva",
             "valor": float(maior_positiva["Correlação"]) if maior_positiva is not None else None,
             "detalhe": sub_pos or "Nenhum par positivo",
             "tom": "neutro" if pos_incerta
             else ("negativo" if maior_positiva is not None
                   and maior_positiva["Correlação"] >= 0.70 else "alerta")},
            {"id": "inversa_mais_forte", "titulo": "Inversa mais forte",
             "valor": float(maior_inversa["Correlação"]) if maior_inversa is not None else None,
             "detalhe": sub_inv or "Nenhum par inverso",
             "tom": "neutro" if inv_incerta or maior_inversa is None else "positivo"},
        ]
        n_incertos = 0
        for _, _r in pares.iterrows():
            _, _inc = legenda_par(_r)
            n_incertos += int(_inc)
        if n_incertos:
            detalhe_ic = (
                f"{n_incertos} de {len(pares)} pares têm IC 95% cruzando "
                "zero: a correlação medida não é distinguível de "
                "independência, e a proteção que ela sugere pode não "
                "existir. Janela curta infla |correlação|, então o par de "
                "menos histórico tende a vencer o destaque."
            )
        grupos = [
            {"id": gid, "rotulo": rotulo,
             "pares": [_linha_par(r) for _, r in df.head(POR_GRUPO).iterrows()]}
            for gid, rotulo, df in (
                ("positivas", "Positivas", positivas),
                ("inversas", "Inversas", inversas),
                ("independentes", "Independentes", independentes),
            )
        ]

    pulados = dados.get("skipped", [])
    aviso_fora = None
    if pulados:
        aviso_fora = (
            "Fora da matriz de correlação: " + ", ".join(pulados[:12]) +
            ("..." if len(pulados) > 12 else "") +
            ". Normalmente são renda fixa privada, Tesouro com histórico curto de PU "
            "ou ativos sem série de preços comparável."
        )
    obs_validas = [int(v) for v in pares.get("Observações", []) if pd.notna(v)]
    faixa_obs = (
        f"{min(obs_validas)}–{max(obs_validas)} observações sobrepostas por par"
        if obs_validas else "cobertura não disponível"
    )
    pesos = dados.get("weights", {})
    total_carteira = float(dados.get("portfolio_market_total") or 0.0)
    valor_coberto = sum(float(pesos.get(str(tk), 0.0) or 0.0) for tk in corr.columns)
    cobertura_peso = valor_coberto / total_carteira * 100 if total_carteira > 0 else None
    convertidos = dados.get("converted", [])
    sem_cambio = dados.get("missing_fx", [])
    # A-135: a legenda dizia "janela solicitada" e parava aí. Solicitar não é
    # medir: os caminhos que leem do banco usavam a série inteira, e a mesma
    # matriz misturava pares de 32 e de 556 meses. Agora a janela é comum e
    # o período efetivamente medido é declarado ao lado dela.
    jan = dados.get("janela_meses", JANELA_CORR_MESES)
    medido = dados.get("periodo_medido")
    janela_txt = (f"janela comum: últimos {jan} meses" if jan
                  else "janela: histórico completo")
    if medido:
        janela_txt += (f" ({medido[0]:%m/%Y} a {medido[1]:%m/%Y})")
    cobertura_txt = (
        f"{cobertura_peso:.1f}".replace(".", decimal) if cobertura_peso is not None else None
    )
    metodologia = (
        f"Correlação de Pearson sobre retornos mensais ({dados.get('return_kind', 'preço')}); "
        f"{janela_txt}; "
        f"fonte: {dados.get('source', 'não identificada')}; moeda-base: "
        f"{dados.get('base_currency', 'não identificada')}; {faixa_obs}; mínimo exigido: "
        f"{dados.get('min_obs', MIN_CORR_MONTHS)} meses"
        + (f"; cobertura: {cobertura_txt}% do valor da carteira" if cobertura_txt is not None else "")
        + (f"; convertidos por {dados.get('fx_source')}: {', '.join(convertidos)}" if convertidos else "")
        + (f"; sem câmbio histórico e fora da matriz: {', '.join(sem_cambio)}" if sem_cambio else "")
        + ". Pares insuficientes não são exibidos; os intervalos de 95% são aproximações de Fisher."
    )
    aviso_sem_cambio = (
        "Sem câmbio histórico e fora da matriz de correlação: " + ", ".join(sem_cambio) + "."
        if sem_cambio else None
    )
    return {
        "vazio": False,
        "kpis": kpis,
        "detalhe_ic": detalhe_ic,
        "grupos": grupos,
        "aviso_fora": aviso_fora,
        "legenda_janela": "Correlação de Pearson sobre retornos mensais; " + janela_txt + ".",
        "metodologia": metodologia,
        "aviso_sem_cambio": aviso_sem_cambio,
    }
