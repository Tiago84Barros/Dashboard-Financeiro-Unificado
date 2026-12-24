"""
core/us_read.py
Camada de LEITURA de market_us.* (warehouse local) — offline-first.

Princípios (do enunciado):
  - A interface lê SÓ o banco local; nunca chama a FMP.
  - Se o schema/dados não existirem ou o banco cair, retorna estruturas VAZIAS e
    seguras (a view não quebra) — nunca levanta para a UI.
  - Informa a data da última atualização; não apaga nem inventa dados.

Usa a engine central (core.database.get_engine). Nenhuma engine nova é criada.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from functools import lru_cache

import pandas as pd
from sqlalchemy import bindparam, text

from core.us_instrumento import motivo_exclusao_ativo

logger = logging.getLogger("us_read")

_FACT_TABLES = ("income_statements", "balance_sheets", "cash_flow_statements",
                "prices_daily", "dividends", "key_metrics")


def _engine():
    try:
        from core.database import get_engine
        return get_engine()
    except Exception as exc:  # noqa: BLE001
        logger.warning("engine indisponível: %s", exc)
        return None


def schema_ready() -> bool:
    """True se o schema market_us e a tabela companies existirem."""
    eng = _engine()
    if eng is None:
        return False
    try:
        with eng.connect() as conn:
            return bool(conn.execute(text(
                "SELECT to_regclass('market_us.companies')")).scalar())
    except Exception as exc:  # noqa: BLE001
        logger.warning("schema_ready falhou: %s", exc)
        return False


def _db_is_local() -> bool:
    """True se a engine atual aponta para o warehouse local (não Supabase)."""
    try:
        from core.config import settings
        url = (settings.db_url or "").lower()
        return "localhost" in url or "127.0.0.1" in url
    except Exception:  # noqa: BLE001
        return False


def snapshot_ready() -> bool:
    """True se a vitrine (company_snapshots) existir e tiver linhas."""
    eng = _engine()
    if eng is None:
        return False
    try:
        with eng.connect() as conn:
            if not conn.execute(text(
                    "SELECT to_regclass('market_us.company_snapshots')")).scalar():
                return False
            return bool(conn.execute(text(
                "SELECT 1 FROM market_us.company_snapshots LIMIT 1")).scalar())
    except Exception as exc:  # noqa: BLE001
        logger.warning("snapshot_ready falhou: %s", exc)
        return False


def data_status() -> dict:
    """Status para os badges da view (conexão, schema/vitrine, defasagem)."""
    eng = _engine()
    is_local = _db_is_local()
    if eng is None:
        return {"connected": False, "schema_ready": False, "offline": True,
                "mode": "none", "db_is_local": is_local, "last_update": None,
                "companies": 0, "reason": "banco não configurado"}
    if not schema_ready():
        # Sem as tabelas completas, a vitrine (snapshot publicado) ainda serve
        # a leitura — é assim que o deploy no Streamlit Cloud mostra dados.
        if snapshot_ready():
            try:
                with eng.connect() as conn:
                    n = conn.execute(text(
                        "SELECT COUNT(*) FROM market_us.company_snapshots")).scalar() or 0
                    last = conn.execute(text(
                        "SELECT MAX(generated_at) FROM market_us.company_snapshots")).scalar()
            except Exception:  # noqa: BLE001
                n, last = 0, None
            return {"connected": True, "schema_ready": True, "offline": False,
                    "mode": "snapshot", "db_is_local": is_local,
                    "last_update": last, "companies": int(n),
                    "reason": ("Dados via vitrine (snapshot publicado do warehouse "
                               "local). Backtests e sincronização rodam só localmente.")}
        # Nem tabelas completas nem vitrine: a instrução muda conforme o ambiente.
        if is_local:
            reason = ("schema market_us ausente — rode "
                      "`python run_us_ingest.py init-schema --warehouse` e depois o bootstrap")
        else:
            reason = ("Esta seção usa o warehouse LOCAL. Para o deploy mostrar "
                      "dados, publique a vitrine: `python run_us_ingest.py snapshot "
                      "--warehouse` e depois `python scripts/publish_us_snapshot.py` "
                      "(ver aba Sincronização).")
        return {"connected": True, "schema_ready": False, "offline": True,
                "mode": "none", "db_is_local": is_local, "last_update": None,
                "companies": 0, "reason": reason}
    try:
        with eng.connect() as conn:
            companies = conn.execute(text(
                "SELECT COUNT(*) FROM market_us.companies")).scalar() or 0
            last = conn.execute(text(
                "SELECT MAX(ingested_at) FROM market_us.income_statements")).scalar()
        return {"connected": True, "schema_ready": True,
                "offline": companies == 0, "mode": "warehouse",
                "db_is_local": is_local, "last_update": last,
                "companies": int(companies), "reason": None}
    except Exception as exc:  # noqa: BLE001
        logger.warning("data_status falhou: %s", exc)
        return {"connected": False, "schema_ready": False, "offline": True,
                "mode": "none", "db_is_local": is_local, "last_update": None,
                "companies": 0, "reason": str(exc)[:120]}


def load_overview() -> dict:
    """KPIs da aba Visão Geral (contagens, cobertura, última atualização)."""
    eng = _engine()
    base = {"companies": 0, "assets": 0, "sectors": 0, "delisted": 0,
            "reits": 0, "last_update": None, "with_statements": 0}
    if eng is None or not schema_ready():
        return base
    try:
        with eng.connect() as conn:
            base["companies"] = int(conn.execute(text(
                "SELECT COUNT(*) FROM market_us.companies")).scalar() or 0)
            base["assets"] = int(conn.execute(text(
                "SELECT COUNT(*) FROM market_us.assets")).scalar() or 0)
            base["sectors"] = int(conn.execute(text(
                "SELECT COUNT(DISTINCT sector) FROM market_us.companies "
                "WHERE sector IS NOT NULL")).scalar() or 0)
            base["delisted"] = int(conn.execute(text(
                "SELECT COUNT(*) FROM market_us.assets WHERE is_delisted")).scalar() or 0)
            base["reits"] = int(conn.execute(text(
                "SELECT COUNT(*) FROM market_us.companies WHERE is_reit")).scalar() or 0)
            base["with_statements"] = int(conn.execute(text(
                "SELECT COUNT(DISTINCT company_id) FROM market_us.income_statements"
            )).scalar() or 0)
            base["last_update"] = conn.execute(text(
                "SELECT MAX(ingested_at) FROM market_us.income_statements")).scalar()
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_overview falhou: %s", exc)
    return base


def load_companies(sector: str | None = None, search: str | None = None,
                   limit: int = 500) -> pd.DataFrame:
    """Lista de empresas para a aba Explorar (join com o ativo primário)."""
    eng = _engine()
    cols = ["symbol", "name", "sector", "industry", "exchange", "security_type",
            "is_reit", "is_active", "cik"]
    if eng is None or not schema_ready():
        return pd.DataFrame(columns=cols)
    where = ["a.analysis_status='eligible'"]
    params: dict = {"lim": int(limit)}
    if sector:
        where.append("c.sector = :sector")
        params["sector"] = sector
    if search:
        where.append("(a.symbol ILIKE :q OR c.name ILIKE :q)")
        params["q"] = f"%{search}%"
    sql = (
        "SELECT a.symbol, c.name, c.sector, c.industry, a.exchange, a.security_type, "
        "c.is_reit, c.is_active, c.cik "
        "FROM market_us.assets a "
        "JOIN market_us.companies c ON c.id = a.company_id "
        f"WHERE {' AND '.join(where)} "
        "ORDER BY a.symbol LIMIT :lim")
    try:
        with eng.connect() as conn:
            return pd.read_sql(text(sql), conn, params=params)
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_companies falhou: %s", exc)
        return pd.DataFrame(columns=cols)


_COMPANY_FINANCIAL_COLS = [
    "fiscal_year", "revenue", "operating_income", "ebit", "ebitda",
    "net_income", "total_assets", "total_equity", "cash_and_equivalents",
    "short_term_debt", "long_term_debt", "total_debt", "net_debt",
    "current_assets", "current_liabilities", "invested_capital",
    "shares_outstanding", "operating_cash_flow", "investing_cash_flow",
    "capex", "free_cash_flow", "dividends_paid", "dividends_per_share",
    # ações na base dos preços retroajustados (core.us_acoes.acoes_base_atual)
    "shares_outstanding_ajustada",
]


def _anexar_acoes_ajustadas(df: pd.DataFrame, splits) -> pd.DataFrame:
    """Põe as ações do exercício na base do preço e recalcula o DPA nela.

    Gêmeo de ``data_pipeline.us.snapshot.compact_financials`` (mesma função de
    ``core.us_acoes``): a vitrine publicada usa aquela, o armazém usa esta.
    """
    from core.us_acoes import acoes_base_atual

    ajustadas = [acoes_base_atual(r, splits) for r in df.to_dict("records")]
    df = df.assign(shares_outstanding_ajustada=pd.to_numeric(
        pd.Series(ajustadas, index=df.index), errors="coerce"))
    base = df["shares_outstanding_ajustada"].where(
        df["shares_outstanding"] >= 100000)
    df["dividends_per_share"] = (
        pd.to_numeric(df["dividends_paid"], errors="coerce").abs() / base)
    return df.drop(columns=["reference_date", "available_at"])


def load_company_financials(symbol: str) -> pd.DataFrame:
    """Série anual GAAP consolidada para a análise individual da empresa."""
    eng = _engine()
    cols = list(_COMPANY_FINANCIAL_COLS)
    if eng is None or not schema_ready() or not symbol:
        return pd.DataFrame(columns=cols)
    sql = (
        "SELECT i.fiscal_year, i.revenue, i.operating_income, i.ebit, i.ebitda, "
        "i.net_income, b.total_assets, b.total_equity, b.cash_and_equivalents, "
        "b.short_term_debt, b.long_term_debt, b.total_debt, b.net_debt, "
        "b.current_assets, b.current_liabilities, b.invested_capital, "
        "b.shares_outstanding, b.reference_date, b.available_at, "
        "cf.operating_cash_flow, "
        "CASE WHEN cf.capex IS NULL AND cf.acquisitions IS NULL AND cf.investments IS NULL "
        "THEN NULL ELSE COALESCE(cf.capex, 0) + COALESCE(cf.acquisitions, 0) + "
        "COALESCE(cf.investments, 0) END AS investing_cash_flow, "
        "cf.capex, cf.free_cash_flow, cf.dividends_paid, "
        # O piso repete `ACOES_IMPLICITAS_MINIMAS`: o exercício que publica 26,70
        # ou 100 ações traz a contagem em milhões, ou não a traz. Dividir por ele
        # dava 254 mil dólares de dividendo por ação — e este valor vai para o
        # gráfico anual da tela, não só para o score. Fica de fora a troca de
        # escala só no último exercício (FLS): essa precisa da série ao lado, que
        # `acoes_em_circulacao` confronta no caminho das métricas.
        "CASE WHEN b.shares_outstanding >= 100000 "
        "THEN ABS(cf.dividends_paid) / b.shares_outstanding END AS dividends_per_share "
        "FROM market_us.income_statements i "
        "LEFT JOIN market_us.balance_sheets b "
        "  ON b.company_id=i.company_id AND b.period=i.period "
        "  AND b.fiscal_year=i.fiscal_year AND b.fiscal_quarter=i.fiscal_quarter "
        "  AND b.quality_status IN ('raw','validated') "
        "LEFT JOIN market_us.cash_flow_statements cf "
        "  ON cf.company_id=i.company_id AND cf.period=i.period "
        "  AND cf.fiscal_year=i.fiscal_year AND cf.fiscal_quarter=i.fiscal_quarter "
        "  AND cf.quality_status IN ('raw','validated') "
        "WHERE i.symbol=:sym AND i.period='annual' "
        "AND i.quality_status IN ('raw','validated') "
        "ORDER BY i.fiscal_year")
    try:
        with eng.connect() as conn:
            df = pd.read_sql(text(sql), conn, params={"sym": symbol.upper()})
            splits = _splits_do_simbolo(conn, symbol.upper())
        return _anexar_acoes_ajustadas(df, splits)
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_company_financials falhou: %s", exc)
        return pd.DataFrame(columns=cols)


def load_company_market_data(symbol: str) -> dict:
    """Preço, dividendos e múltiplos históricos do warehouse, sem chamadas externas."""
    empty = {
        "prices": pd.DataFrame(columns=["date", "price"]),
        "dividends": pd.DataFrame(columns=["date", "amount"]),
        "metrics": pd.DataFrame(columns=["fiscal_year", "metric_name", "metric_value"]),
    }
    eng = _engine()
    if eng is None or not schema_ready() or not symbol:
        return empty
    sym = symbol.upper()
    try:
        with eng.connect() as conn:
            prices = pd.read_sql(text(
                "SELECT date, COALESCE(adjusted_close, close) AS price "
                "FROM market_us.prices_daily WHERE symbol=:s ORDER BY date"),
                conn, params={"s": sym})
            dividends = pd.read_sql(text(
                "SELECT event_date AS date, COALESCE(adjusted_amount, amount) AS amount "
                "FROM market_us.dividends WHERE symbol=:s ORDER BY event_date"),
                conn, params={"s": sym})
            metrics = pd.read_sql(text(
                "SELECT fiscal_year, metric_name, metric_value "
                "FROM market_us.key_metrics WHERE symbol=:s AND period='annual' "
                "ORDER BY fiscal_year, metric_name"), conn, params={"s": sym})
        return {"prices": prices, "dividends": dividends, "metrics": metrics}
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_company_market_data(%s) falhou: %s", sym, exc)
        return empty


def load_quality_audit(limit: int = 200) -> pd.DataFrame:
    eng = _engine()
    cols = ["created_at", "symbol", "table_name", "check_name", "severity", "passed", "detail"]
    if eng is None or not schema_ready():
        return pd.DataFrame(columns=cols)
    try:
        with eng.connect() as conn:
            return pd.read_sql(text(
                "SELECT created_at, symbol, table_name, check_name, severity, passed, detail "
                "FROM market_us.data_quality_audit ORDER BY created_at DESC LIMIT :l"),
                conn, params={"l": int(limit)})
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_quality_audit falhou: %s", exc)
        return pd.DataFrame(columns=cols)


# `cost_of_revenue` entra porque lucro bruto E receita menos custo: quando a
# empresa tagueia os dois extremos e nao o meio, a margem bruta era registrada
# como ausente -- e ausencia derruba a cobertura da trilha de Qualidade.
_INCOME_COLS = ("fiscal_year", "revenue", "gross_profit", "cost_of_revenue",
                "operating_income", "ebit", "ebitda", "net_income",
                "interest_expense", "eps")
_BALANCE_COLS = ("fiscal_year", "total_assets", "total_equity", "total_debt",
                 "net_debt", "cash_and_equivalents", "current_assets",
                 "current_liabilities", "invested_capital", "shares_outstanding",
                 "total_liabilities", "short_term_debt", "long_term_debt",
                 "retained_earnings")
# As duas datas que a contagem de ações precisa para valer (idade e desdobramento
# desde a entrega): ver core.us_acoes. Só entram onde o valor de mercado nasce.
_BALANCE_COLS_COM_DATAS = _BALANCE_COLS + ("reference_date", "available_at")
_CASHFLOW_COLS = ("fiscal_year", "operating_cash_flow", "capex", "free_cash_flow",
                  "acquisitions", "investments", "dividends_paid",
                  "stock_repurchase", "stock_issuance", "depreciation_and_amortization",
                  # SBC alimenta sbc_to_revenue/fcf_ex_sbc_margin no score (v0.5.0).
                  "stock_based_compensation")


# "Último preço" é o último pregão COM fechamento. Em 02/10/2026 a barra chegou
# com 2.560 de 2.627 closes nulos (o provedor devolveu o pregão sem o Close);
# ordenar por data e pegar a primeira linha devolvia None e apagava o valor de
# mercado derivado de ~97% do universo no próximo load_scoring_frame.
_SQL_ULTIMO_PRECO = (
    "SELECT COALESCE(adjusted_close, close), date FROM market_us.prices_daily "
    "WHERE symbol=:s AND COALESCE(adjusted_close, close) IS NOT NULL "
    "ORDER BY date DESC LIMIT 1")

_SQL_ULTIMO_PRECO_POR_SIMBOLO = (
    "SELECT DISTINCT ON (symbol) symbol, COALESCE(adjusted_close, close) AS px, "
    "date AS px_date "
    "FROM market_us.prices_daily "
    "WHERE COALESCE(adjusted_close, close) IS NOT NULL "
    "ORDER BY symbol, date DESC")


def _latest_close(conn, symbol: str):
    try:
        return conn.execute(text(_SQL_ULTIMO_PRECO), {"s": symbol}).scalar()
    except Exception:  # noqa: BLE001
        return None


def _latest_close_e_data(conn, symbol: str):
    """``(preço, data)`` do último pregão com fechamento, ou ``(None, None)``."""
    try:
        linha = conn.execute(text(_SQL_ULTIMO_PRECO), {"s": symbol}).first()
    except Exception:  # noqa: BLE001
        return None, None
    return (linha[0], linha[1]) if linha else (None, None)


def _splits_do_simbolo(conn, symbol: str) -> list:
    """Desdobramentos de ``market_us.splits`` (``split_date, numerador, denominador``).

    Tabela ausente (vitrine publicada) devolve lista vazia: sobra a idade máxima
    da contagem como única guarda, e isso fica no log.
    """
    try:
        return [tuple(r) for r in conn.execute(text(
            "SELECT split_date, numerator, denominator FROM market_us.splits "
            "WHERE symbol=:s"), {"s": symbol}).fetchall()]
    except Exception as exc:  # noqa: BLE001
        logger.warning("splits de %s indisponiveis (%s); so a idade guarda as acoes",
                       symbol, type(exc).__name__)
        return []


def _splits_por_simbolo(conn) -> dict:
    """``{símbolo: [(data, numerador, denominador)]}`` de todo o universo."""
    try:
        linhas = conn.execute(text(
            "SELECT symbol, split_date, numerator, denominator "
            "FROM market_us.splits")).fetchall()
    except Exception as exc:  # noqa: BLE001
        logger.warning("splits indisponiveis (%s); so a idade guarda as acoes",
                       type(exc).__name__)
        try:
            conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        return {}
    saida: dict = {}
    for r in linhas:
        saida.setdefault(r[0], []).append((r[1], r[2], r[3]))
    return saida


def _latest_shares(balance_rows, data_preco=None, splits=None) -> float | None:
    """Ações vigentes, na base do preço de ``data_preco`` (float).

    Idade máxima de 18 meses e ajuste de desdobramento: ver ``core.us_acoes``.
    Sem ``data_preco`` não há como medir a idade e o resultado é ``None``.
    """
    from core.us_acoes import ultimas_acoes

    v = ultimas_acoes(balance_rows, data_preco, splits)
    return float(v) if v is not None else None


def _latest_market_cap(conn, symbol: str, balance_rows=None, income_rows=None):
    """Valor de mercado validado: publicado (market_cap_history) x derivado.

    A ingestao atual nao popula market_cap_history para todo mundo (EDGAR nao da
    cotacao), entao na falta dele derivamos do ultimo preco (yfinance) x acoes em
    circulacao (balanco). Sem isso valuation e Altman Z ficariam vazios.

    O que faltava aqui era a checagem: saia o publicado cru, e `market_cap_history`
    tem 54 simbolos (2,1%) com escala errada. Este e o valor que vai para o dossie
    e para a **vitrine publicada** -- a PSKY chegava ao app com dividend yield de
    13.508% ao ano. A cross-section (`load_scoring_frame`) ja confrontava as duas
    fontes com `market_cap_confiavel` e saia com 0,52 de maximo; o dossie e a
    vitrine, nao. Mesma pergunta, duas respostas, e a que o usuario le era a
    errada. A guarda passa a morar no unico lugar que produz
    `bundle["market_cap"]`, em vez de ser repetida em cada consumidor.
    """
    from core.us_acoes import _como_data
    from core.us_metrics import _no_ano, ano_de_referencia, market_cap_confiavel

    publicado_em = None
    try:
        linha = conn.execute(text(
            "SELECT market_cap, date FROM market_us.market_cap_history "
            "WHERE symbol=:s ORDER BY date DESC LIMIT 1"), {"s": symbol}).first()
        publicado, publicado_em = (linha[0], linha[1]) if linha else (None, None)
    except Exception:  # noqa: BLE001
        publicado = None
    close, data_preco = _latest_close_e_data(conn, symbol)
    shares = _latest_shares(balance_rows, data_preco,
                            _splits_do_simbolo(conn, symbol))
    try:
        preco = float(close) if close is not None else None
    except (TypeError, ValueError):
        preco = None
    derivado = preco * shares if preco and shares else None
    try:
        publicado = float(publicado) if publicado is not None else None
    except (TypeError, ValueError):
        publicado = None
    return market_cap_confiavel(
        publicado, derivado, preco,
        _no_ano(income_rows or [], "revenue", ano_de_referencia(income_rows or [])),
        publicado_em=_como_data(publicado_em), preco_em=_como_data(data_preco))


def load_company_bundle(symbol: str) -> dict | None:
    """Séries anuais + identidade + market cap de UMA empresa (para o dossiê)."""
    eng = _engine()
    if eng is None or not schema_ready() or not symbol:
        return None
    sym = symbol.upper()
    try:
        with eng.connect() as conn:
            ident = conn.execute(text(
                "SELECT c.id, c.name, c.sector, c.industry "
                "FROM market_us.assets a JOIN market_us.companies c ON c.id=a.company_id "
                "WHERE a.symbol=:s AND a.analysis_status='eligible' LIMIT 1"),
                {"s": sym}).fetchone()
            if ident is None:
                return None
            cid = int(ident[0])

            def _series(table, cols):
                q = (f"SELECT {', '.join(cols)} FROM market_us.{table} "
                     f"WHERE company_id=:c AND period='annual' "
                     f"AND quality_status IN ('raw','validated') ORDER BY fiscal_year")
                return [dict(r._mapping) for r in conn.execute(text(q), {"c": cid})]

            balance = _series("balance_sheets", _BALANCE_COLS_COM_DATAS)
            income = _series("income_statements", _INCOME_COLS)
            return {
                "name": ident[1], "sector": ident[2], "industry": ident[3],
                "income": income,
                "balance": balance,
                "cashflow": _series("cash_flow_statements", _CASHFLOW_COLS),
                "market_cap": _latest_market_cap(conn, sym, balance, income),
                "price": None,
            }
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_company_bundle(%s) falhou: %s", sym, exc)
        return None


def load_scoring_frame(limit_companies: int | None = None) -> pd.DataFrame:
    """Cross-section de métricas (uma linha por empresa) para o score/comparação.

    Puxa as séries anuais em lote e calcula as métricas em Python (core.us_metrics).
    Retorna vazio se não houver dados — a UI trata offline.
    """
    from core.us_acoes import _como_data
    from core.us_metrics import (
        _no_ano,
        ano_de_referencia,
        compute_company_metrics,
        market_cap_confiavel,
    )
    cols = ["symbol", "name", "sector", "industry"]
    eng = _engine()
    if eng is None or not schema_ready():
        return pd.DataFrame(columns=cols)
    try:
        with eng.connect() as conn:
            q = ("SELECT c.id, MIN(a.symbol) AS symbol, MAX(c.name) AS name, "
                 "MAX(c.sector) AS sector, MAX(c.industry) AS industry "
                 "FROM market_us.companies c JOIN market_us.assets a ON a.company_id=c.id "
                 "AND a.analysis_status='eligible' "
                 "WHERE EXISTS (SELECT 1 FROM market_us.income_statements i "
                 "              WHERE i.company_id=c.id AND i.period='annual') "
                 "GROUP BY c.id ORDER BY c.id")
            params: dict = {}
            if limit_companies:               # None/0 = universo inteiro
                q += " LIMIT :lim"
                params["lim"] = int(limit_companies)
            comp = pd.read_sql(text(q), conn, params=params)
            if comp.empty:
                return pd.DataFrame(columns=cols)
            ids = [int(x) for x in comp["id"].tolist()]

            def _bulk(table, cols_):
                q = text(f"SELECT company_id, {', '.join(cols_)} "
                          f"FROM market_us.{table} WHERE period='annual' "
                          f"AND quality_status IN ('raw','validated') "
                          f"AND company_id IN :ids ORDER BY company_id, fiscal_year"
                         ).bindparams(bindparam("ids", expanding=True))
                return pd.read_sql(q, conn, params={"ids": ids})

            inc = _bulk("income_statements", _INCOME_COLS)
            bal = _bulk("balance_sheets", _BALANCE_COLS_COM_DATAS)
            cfw = _bulk("cash_flow_statements", _CASHFLOW_COLS)
            mcaps = pd.read_sql(text(
                "SELECT DISTINCT ON (symbol) symbol, market_cap, date AS mc_date "
                "FROM market_us.market_cap_history ORDER BY symbol, date DESC"), conn)
            # último preço por símbolo (deriva market cap quando não há histórico)
            closes = pd.read_sql(text(_SQL_ULTIMO_PRECO_POR_SIMBOLO), conn)
            splits_por_simbolo = _splits_por_simbolo(conn)
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_scoring_frame falhou: %s", exc)
        return pd.DataFrame(columns=cols)

    mcap_by_symbol = dict(zip(mcaps.get("symbol", []), mcaps.get("market_cap", []))) \
        if not mcaps.empty else {}
    close_by_symbol = dict(zip(closes.get("symbol", []), closes.get("px", []))) \
        if not closes.empty else {}
    data_preco_by_symbol = dict(zip(closes.get("symbol", []), closes.get("px_date", [])))         if not closes.empty else {}
    mcap_em_by_symbol = dict(zip(mcaps.get("symbol", []), mcaps.get("mc_date", [])))         if not mcaps.empty else {}
    inc_g = {k: v.to_dict("records") for k, v in inc.groupby("company_id")} if not inc.empty else {}
    bal_g = {k: v.to_dict("records") for k, v in bal.groupby("company_id")} if not bal.empty else {}
    cfw_g = {k: v.to_dict("records") for k, v in cfw.groupby("company_id")} if not cfw.empty else {}

    rows = []
    for _, c in comp.iterrows():
        cid = int(c["id"])
        bal_rows = bal_g.get(cid, [])
        # Valor de mercado: as duas fontes se conferem uma à outra. Antes
        # o derivado era só reserva para quando o histórico faltava, e um
        # histórico presente porém absurdo passava direto — ver
        # market_cap_confiavel.
        shares = _latest_shares(bal_rows, data_preco_by_symbol.get(c["symbol"]),
                                splits_por_simbolo.get(c["symbol"]))
        px = close_by_symbol.get(c["symbol"])
        derivado = float(px) * shares if px is not None and shares else None
        publicado = mcap_by_symbol.get(c["symbol"])
        mcap = market_cap_confiavel(
            float(publicado) if publicado is not None else None, derivado,
            float(px) if px is not None else None,
            _no_ano(inc_g.get(cid, []), "revenue", ano_de_referencia(inc_g.get(cid, []))),
            publicado_em=_como_data(mcap_em_by_symbol.get(c["symbol"])),
            preco_em=_como_data(data_preco_by_symbol.get(c["symbol"])))
        m = compute_company_metrics(
            inc_g.get(cid, []), bal_rows, cfw_g.get(cid, []), market_cap=mcap)
        rows.append({"symbol": c["symbol"], "name": c["name"],
                     "sector": c["sector"], "industry": c["industry"], **m})
    return pd.DataFrame(rows)


def load_advanced_snapshot(symbol: str) -> dict | None:
    """Indicadores avançados (Piotroski/Altman/Sloan/ROIC incremental) de 1 empresa."""
    from core.us_advanced import advanced_snapshot
    bundle = load_company_bundle(symbol)
    if not bundle or not bundle.get("income"):
        return None
    snap = advanced_snapshot(bundle["income"], bundle.get("balance", []),
                             bundle.get("cashflow", []), bundle.get("market_cap"))
    snap["symbol"] = (symbol or "").upper()
    snap["name"] = bundle.get("name")
    snap["sector"] = bundle.get("sector")
    return snap


def load_asymmetry_frame(limit_companies: int | None = None) -> pd.DataFrame:
    """Cross-section de assimetria (Empresas Fora da Curva). Uma linha por empresa.

    Reaproveita as séries anuais e calcula métricas + trajetória + score de
    assimetria (core.us_asymmetry). Vazio se não houver dados.
    """
    from core.us_asymmetry import build_trajectory, score_asymmetry
    from core.us_metrics import compute_company_metrics
    cols = ["symbol", "name", "sector", "asymmetry_score", "confidence", "stage"]
    eng = _engine()
    if eng is None or not schema_ready():
        return pd.DataFrame(columns=cols)
    try:
        with eng.connect() as conn:
            q = ("SELECT c.id, MIN(a.symbol) AS symbol, MAX(c.name) AS name, "
                 "MAX(c.sector) AS sector, MAX(c.industry) AS industry "
                 "FROM market_us.companies c JOIN market_us.assets a ON a.company_id=c.id "
                 "AND a.analysis_status='eligible' "
                 "WHERE EXISTS (SELECT 1 FROM market_us.income_statements i "
                 "  WHERE i.company_id=c.id AND i.period='annual') "
                 "GROUP BY c.id ORDER BY c.id")
            params = {}
            if limit_companies:
                q += " LIMIT :lim"
                params["lim"] = int(limit_companies)
            comp = pd.read_sql(text(q), conn, params=params)
            if comp.empty:
                return pd.DataFrame(columns=cols)
            ids = [int(x) for x in comp["id"]]

            def _bulk(table, cols_):
                q = text(f"SELECT company_id, {', '.join(cols_)} "
                         f"FROM market_us.{table} WHERE period='annual' "
                         f"AND quality_status IN ('raw','validated') "
                         f"AND company_id IN :ids ORDER BY company_id, fiscal_year"
                         ).bindparams(bindparam("ids", expanding=True))
                return pd.read_sql(q, conn, params={"ids": ids})

            inc = _bulk("income_statements", _INCOME_COLS)
            bal = _bulk("balance_sheets", _BALANCE_COLS)
            cfw = _bulk("cash_flow_statements", _CASHFLOW_COLS)
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_asymmetry_frame falhou: %s", exc)
        return pd.DataFrame(columns=cols)

    inc_g = {k: v.to_dict("records") for k, v in inc.groupby("company_id")} if not inc.empty else {}
    bal_g = {k: v.to_dict("records") for k, v in bal.groupby("company_id")} if not bal.empty else {}
    cfw_g = {k: v.to_dict("records") for k, v in cfw.groupby("company_id")} if not cfw.empty else {}

    rows = []
    for _, c in comp.iterrows():
        cid = int(c["id"])
        i, b, f = inc_g.get(cid, []), bal_g.get(cid, []), cfw_g.get(cid, [])
        m = compute_company_metrics(i, b, f)
        if m.get("_years", 0) < 3:
            continue
        a = score_asymmetry(m, build_trajectory(i, b, f))
        rows.append({"symbol": c["symbol"], "name": c["name"], "sector": c["sector"],
                     "industry": c["industry"], **a})
    df = pd.DataFrame(rows)
    return df.sort_values("asymmetry_score", ascending=False).reset_index(drop=True) \
        if not df.empty else df


# ── Vitrine (snapshot) — leitura no deploy/Supabase ───────────────────────────
_SNAP_IDENTITY = ("symbol", "cik", "name", "sector", "industry", "exchange",
                  "security_type", "is_reit", "is_active",
                  "is_investment_company", "reit_election")

# Colunas que podem faltar numa vitrine publicada antes da migration que as
# criou. Pedi-las incondicionalmente derruba a consulta inteira e a tela fica
# vazia -- foi assim que a ausencia de `score_confidence` zerou o ranking uma
# vez. A leitura descobre o que existe antes de pedir.
_SNAP_OPCIONAIS = frozenset({"is_investment_company", "reit_election"})


@lru_cache(maxsize=4)
def _colunas_da_vitrine() -> frozenset:
    eng = _engine()
    if eng is None:
        return frozenset()
    try:
        with eng.connect() as conn:
            return frozenset(r[0] for r in conn.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema='market_us' "
                "AND table_name='company_snapshots'")))
    except Exception as exc:  # noqa: BLE001
        logger.warning("_colunas_da_vitrine falhou: %s", exc)
        return frozenset()
_SNAP_SCORES = ("score", "score_quality", "score_growth", "score_solidity",
                 "score_capital_efficiency", "score_valuation", "score_shareholder",
                 "coverage", "score_confidence", "score_status", "critical_missing",
                 "impairment_flags", "unanswerable_tracks")


def _parse_json_col(value):
    """JSONB pode chegar como dict (psycopg2) ou str — normaliza para objeto."""
    if value is None or isinstance(value, (dict, list)):
        return value
    try:
        import json
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def _receita_apurada(row) -> bool | None:
    """Receita observada na linha da vitrine — tri-estado (A-157).

    True quando há receita positiva em algum exercício, False quando o bloco de
    métricas existe e não achou nenhuma, e None quando não há bloco de métricas
    para consultar. O terceiro estado importa: sem ele, uma vitrine antiga (ou
    uma consulta que não trouxe `metrics`) faria toda companhia com "Acquisition"
    no nome sumir da tela por falta de apuração, e não por evidência.
    """
    if hasattr(row, "get") and "_receita_json" in getattr(row, "index", ()):
        cru = row.get("_receita_json")
        # NULL aqui é "não há bloco de métricas" -- não apurado. String vazia é
        # "apurado e não achou receita". A diferença é a que separa dúvida de
        # evidência, e só a segunda exclui.
        if cru is None or (isinstance(cru, float) and cru != cru):
            return None
        if str(cru).strip() == "":
            return False
        try:
            return float(cru) > 0
        except (TypeError, ValueError):
            return False
    bruto = row.get("metrics") if hasattr(row, "get") else None
    metricas = _parse_json_col(bruto)
    if not isinstance(metricas, dict) or "_revenue" not in metricas:
        return None
    valor = metricas.get("_revenue")
    try:
        return valor is not None and float(valor) > 0
    except (TypeError, ValueError):
        return False


def _apenas_acoes(df: pd.DataFrame) -> pd.DataFrame:
    """Remove da vitrine o que não é ação (A-140).

    O filtro roda na LEITURA, e não só na ingestão, porque a vitrine publicada é
    anterior a esta regra: os 128 REITs já gravados continuariam na tela até a
    próxima republicação. Depois dela o filtro vira idempotente -- não sobra o
    que remover -- e continua sendo a rede de segurança se uma vitrine antiga
    for restaurada.
    """
    if df.empty:
        return df
    fora = df.apply(
        lambda r: motivo_exclusao_ativo(
            r.get("symbol"), r.get("security_type"), r.get("sector"),
            industry=r.get("industry"), name=r.get("name"),
            is_reit=r.get("is_reit"),
            is_investment_company=r.get("is_investment_company"),
            reit_election=r.get("reit_election"),
            tem_receita=_receita_apurada(r)) is not None,
        axis=1)
    if fora.any():
        logger.info("vitrine EUA: %d linhas fora do universo de ações", int(fora.sum()))
    return df.loc[~fora].reset_index(drop=True)


def _snapshot_df(extra_json: str | None = None,
                 extra_jsons: tuple[str, ...] = ()) -> pd.DataFrame:
    eng = _engine()
    if eng is None:
        return pd.DataFrame()
    presentes = _colunas_da_vitrine()
    cols = [c for c in list(_SNAP_IDENTITY) + list(_SNAP_SCORES)
            if c not in _SNAP_OPCIONAIS or not presentes or c in presentes]
    if extra_json:
        cols.append(extra_json)
    cols.extend(c for c in extra_jsons if c not in cols)
    # A-157 precisa saber se a receita foi apurada, e o filtro roda em TODA
    # leitura -- inclusive nas que não trazem `metrics` (a tela por setor é
    # uma delas). Buscar só o escalar `metrics->>'_revenue'` custa um campo de
    # texto por linha em vez dos 24 MB do bloco inteiro.
    escalares = ("CASE WHEN metrics IS NULL THEN NULL "
                 "ELSE coalesce(metrics->>'_revenue', '') END AS _receita_json",) if (
        not presentes or "metrics" in presentes) else ()
    try:
        with eng.connect() as conn:
            df = pd.read_sql(text(
                f"SELECT {', '.join([*cols, *escalares])} "
                f"FROM market_us.company_snapshots "
                f"ORDER BY score DESC NULLS LAST"), conn)
    except Exception as exc:  # noqa: BLE001
        logger.warning("_snapshot_df falhou: %s", exc)
        return pd.DataFrame()
    out = _apenas_acoes(_apenas_ativas(df))
    # Coluna de trabalho: sai antes de chegar a quem consome, para não virar
    # rótulo repetido na junção com o bloco `metrics`.
    return out.drop(columns=["_receita_json"], errors="ignore")


def _apenas_ativas(df: pd.DataFrame) -> pd.DataFrame:
    """Remove o que a própria publicação já tinha marcado como fora do universo.

    A publicação faz `is_active = FALSE, score_status = 'stale'` em toda linha
    ausente do snapshot novo (`_build_deactivate_stale`), justamente para
    preservar o histórico sem manter a empresa em análise. A leitura ignorava
    essa marca — escritor e leitor liam listas diferentes sobre a mesma linha.

    Passou despercebido porque `_apenas_acoes` varria quase todos os restos: em
    31/08/2026 eram 205 linhas desativadas, das quais 166 REITs caíam nele. As
    outras 39 eram BDCs (fundos fechados de crédito: FS KKR, Goldman Sachs BDC,
    Gladstone Capital) — não são REIT, então passavam pelo filtro de ações e
    chegavam à tela com nota de seis dias antes, dentro de um módulo que declara
    analisar só ações.

    Só o FALSE explícito remove: vitrine antiga pode ter a coluna nula, e nulo
    ali significa "nunca foi desativada", não "inativa".
    """
    if df.empty or "is_active" not in df.columns:
        return df
    fora = df["is_active"].map(lambda v: v is False or v == 0).astype(bool)
    if fora.any():
        logger.info("vitrine EUA: %d linha(s) desativadas na publicação",
                    int(fora.sum()))
    return df.loc[~fora].reset_index(drop=True)


def _concat_sem_colidir(blocos: list[pd.DataFrame]) -> pd.DataFrame:
    """Junta coluna da vitrine com bloco JSON sem gerar rótulo repetido.

    `metrics` guarda o mesmo dicionário que originou colunas físicas da
    vitrine. Quando uma delas é promovida a coluna -- foi o caso de
    `impairment_flags` na migration 061 -- o `concat` cru passa a devolver
    DUAS colunas com o mesmo nome, e aí `linha["impairment_flags"]` deixa de
    ser uma lista e vira uma Series com as duas. O consumidor não quebra: ele
    imprime. A tela chegou a mostrar
    "o que trava o selo de decisão é o balanço: ['patrimonio_liquido_negativo'],
    ['patrimonio_liquido_negativo']" -- o nome cru, duplicado, no lugar do
    rótulo em português.

    A coluna física ganha, e não o eco do JSON: é ela que a publicação escreve
    e que o restante do projeto consulta.
    """
    vistas: set[str] = set()
    limpos: list[pd.DataFrame] = []
    for bloco in blocos:
        repetidas = [c for c in bloco.columns if c in vistas]
        if repetidas:
            bloco = bloco.drop(columns=repetidas)
        vistas.update(bloco.columns)
        limpos.append(bloco)
    return pd.concat(limpos, axis=1)


def load_snapshot_scored() -> pd.DataFrame:
    """Frame equivalente ao scored_universe, lido da vitrine (métricas incluídas).

    Expande também o bloco ``advanced`` (Altman Z, Piotroski F, accruals de
    Sloan, ROIC incremental). Esses indicadores eram calculados e gravados para
    TODAS as empresas, mas só apareciam na análise individual — nunca chegavam
    à construção de carteira. Trazê-los ao frame é o que permite usá-los como
    penalidade de risco em ``core/us_advanced_lab.build_entry_scores``.
    """
    # `financials` NÃO entra aqui. Medido em 03/08/2026 sobre a vitrine
    # publicada: a consulta inteira trafega 29 MB descomprimidos, dos quais
    # **24 MB (83%) são esse bloco** — e ele só serve de reserva para derivar
    # payout_ratio em vitrine antiga. Buscá-lo sempre fazia a leitura estourar a
    # conexão ("SSL connection has been closed unexpectedly") antes de terminar;
    # sem ele, as mesmas 3.052 linhas chegam em 70s.
    #
    # Continua havendo reserva: se payout_ratio faltar, uma segunda consulta traz
    # só symbol+financials. Vitrine atual não precisa dela (2.830 de 2.830 têm a
    # chave), então o caminho caro deixou de ser o caminho normal.
    df = _snapshot_df("metrics", extra_jsons=("advanced",))
    if df.empty:
        return df
    metric_dicts = [(_parse_json_col(v) or {}) for v in df.pop("metrics")]
    metrics_df = pd.DataFrame(metric_dicts, index=df.index)
    blocos = [df, metrics_df]
    if "advanced" in df.columns:
        avancado = [(_parse_json_col(v) or {}) for v in blocos[0].pop("advanced")]
        blocos.append(pd.DataFrame(avancado, index=df.index))
    out = _concat_sem_colidir(blocos)

    # payout_ratio passou a ser calculado em core.us_metrics, mas uma vitrine
    # gerada antes disso não o tem. Derivar de `financials` (que traz
    # dividends_paid e net_income por exercício) faz a verificação valer sem
    # exigir re-publicação — e continua correta depois dela.
    if "payout_ratio" not in out.columns or out["payout_ratio"].isna().all():
        out["payout_ratio"] = _payout_da_vitrine_antiga(out.get("symbol"))
    return out


def _payout_da_vitrine_antiga(symbols) -> list | None:
    """Deriva payout_ratio do bloco `financials`, só quando ele falta.

    Consulta separada e deliberadamente rara: é o bloco mais pesado da vitrine.
    Falha de leitura devolve None em vez de levantar — a ausência do payout
    reduz a evidência de uma verificação, mas não pode esvaziar a aba inteira.
    """
    eng = _engine()
    if eng is None or symbols is None:
        return None
    try:
        with eng.connect() as conn:
            bruto = dict(conn.execute(text(
                "SELECT symbol, financials FROM market_us.company_snapshots"
            )).fetchall())
    except Exception as exc:  # noqa: BLE001
        logger.warning("payout de reserva indisponível: %s", exc)
        return None
    return [_payout_do_historico(_parse_json_col(bruto.get(s)) or [])
            for s in symbols]


def _payout_do_historico(historico) -> float | None:
    """Payout do último exercício com lucro positivo. None se indeterminável."""
    if not isinstance(historico, list) or not historico:
        return None
    anos = [linha for linha in historico
            if isinstance(linha, dict) and linha.get("fiscal_year") is not None]
    for linha in sorted(anos, key=lambda x: x["fiscal_year"], reverse=True):
        lucro, dividendos = linha.get("net_income"), linha.get("dividends_paid")
        if lucro is None or dividendos is None:
            continue
        try:
            lucro, dividendos = float(lucro), abs(float(dividendos))
        except (TypeError, ValueError):
            continue
        if lucro > 0:                      # payout sobre prejuízo não é razão
            return dividendos / lucro
    return None


def load_snapshot_asymmetry() -> pd.DataFrame:
    """Frame equivalente ao asymmetry_universe, lido da vitrine."""
    df = _snapshot_df("asymmetry")
    if df.empty:
        return df
    asym = [(_parse_json_col(v) or {}) for v in df.pop("asymmetry")]
    asym_df = pd.DataFrame(asym, index=df.index)
    out = pd.concat([df[["symbol", "name", "sector", "industry"]], asym_df], axis=1)
    out = out.dropna(subset=["asymmetry_score"])
    return out.sort_values("asymmetry_score", ascending=False).reset_index(drop=True)


def _snapshot_json_for(symbol: str, column: str):
    eng = _engine()
    if eng is None or not symbol:
        return None
    try:
        with eng.connect() as conn:
            val = conn.execute(text(
                f"SELECT {column} FROM market_us.company_snapshots WHERE symbol=:s"),
                {"s": symbol.upper()}).scalar()
        return _parse_json_col(val)
    except Exception as exc:  # noqa: BLE001
        logger.warning("_snapshot_json_for(%s,%s) falhou: %s", symbol, column, exc)
        return None


def load_snapshot_dossie(symbol: str) -> dict | None:
    return _snapshot_json_for(symbol, "dossie")


def load_snapshot_advanced(symbol: str) -> dict | None:
    return _snapshot_json_for(symbol, "advanced")


def load_snapshot_financials(symbol: str) -> pd.DataFrame:
    rows = _snapshot_json_for(symbol, "financials") or []
    if not rows:
        return pd.DataFrame(columns=_COMPANY_FINANCIAL_COLS)
    df = pd.DataFrame(rows)
    # Campo ausente (vitrine anterior a `shares_outstanding_ajustada`) nao e o
    # mesmo que campo nulo (ajuste ambiguo): so o segundo vira NaN, o primeiro
    # deixa a coluna de fora e `derive_metric_history` le a base antiga.
    cols = [c for c in _COMPANY_FINANCIAL_COLS
            if c != "shares_outstanding_ajustada" or c in df.columns]
    return df.reindex(columns=cols)


def load_snapshot_financials_for_symbols(symbols) -> dict[str, list[dict]]:
    """Lê ``financials`` somente para os símbolos pedidos pela carteira.

    O histórico anual compactado ocupa a maior parte da vitrine EUA. Por isso
    esta função não é chamada por ``load_snapshot_scored``: a criação de
    carteira a aciona depois de ter decidido quais símbolos precisa avaliar.
    A lista é normalizada e vinculada como parâmetro expandido; não há SQL
    construído a partir de ticker.
    """
    candidatos = [] if symbols is None else symbols
    normalizados = list(dict.fromkeys(
        str(symbol).strip().upper() for symbol in candidatos
        if symbol is not None and str(symbol).strip()))
    if not normalizados:
        return {}
    eng = _engine()
    if eng is None:
        return {}
    consulta = text(
        "SELECT symbol, financials FROM market_us.company_snapshots "
        "WHERE symbol IN :symbols"
    ).bindparams(bindparam("symbols", expanding=True))
    try:
        with eng.connect() as conn:
            frame = pd.read_sql(consulta, conn, params={"symbols": normalizados})
    except Exception as exc:  # noqa: BLE001
        logger.warning("histórico anual sob demanda indisponível: %s", exc)
        return {}
    if frame.empty or not {"symbol", "financials"}.issubset(frame.columns):
        return {}
    resultado: dict[str, list[dict]] = {}
    for _, row in frame.iterrows():
        dados = _parse_json_col(row["financials"])
        if isinstance(dados, list):
            resultado[str(row["symbol"]).strip().upper()] = dados
    return resultado


def enrich_with_renda_sustentavel(frame: pd.DataFrame) -> pd.DataFrame:
    """Anexa evidência histórica de renda ao frame da criação de carteira.

    Ausência do bloco ``financials`` permanece ausência na nota de
    sustentabilidade; jamais é convertida em payout nulo ou risco inexistente.
    A consulta pesada fica limitada aos símbolos do próprio ``frame``.
    """
    if frame is None or frame.empty or "symbol" not in frame.columns:
        return frame.copy() if frame is not None else pd.DataFrame()
    from core.us_renda_sustentavel import leitura_da_serie

    out = frame.copy()
    symbols = out["symbol"].astype(str).str.strip().str.upper()
    historicos = load_snapshot_financials_for_symbols(symbols.tolist())
    leituras = []
    for (_, row), symbol in zip(out.iterrows(), symbols):
        reit = row.get("is_reit", False)
        is_reit = bool(reit) if not pd.isna(reit) else False
        leituras.append(leitura_da_serie(historicos.get(symbol, []), is_reit=is_reit))
    metricas = pd.DataFrame(leituras, index=out.index).drop(columns=["is_reit"])
    # Campos preexistentes no frame são substituídos pela leitura pedida agora;
    # isso evita usar uma métrica de safra diferente sem deixar colunas duplicadas.
    out = out.drop(columns=[c for c in metricas if c in out], errors="ignore")
    return pd.concat([out, metricas], axis=1)


def load_snapshot_company_market_data(symbol: str) -> dict:
    """Históricos compactos publicados dentro do dossiê da vitrine."""
    dossie = load_snapshot_dossie(symbol) or {}
    payload = dossie.get("_company_analysis", {}) if isinstance(dossie, dict) else {}
    return {
        "prices": pd.DataFrame(payload.get("prices", []), columns=["date", "price"]),
        "dividends": pd.DataFrame(
            payload.get("dividends", []), columns=["date", "amount"]),
        "metrics": pd.DataFrame(
            payload.get("metrics", []),
            columns=["fiscal_year", "metric_name", "metric_value"]),
    }


def load_snapshot_companies(sector: str | None = None, search: str | None = None,
                            limit: int = 500) -> pd.DataFrame:
    df = _snapshot_df()
    if df.empty:
        return df[[c for c in _SNAP_IDENTITY if c in df.columns]] \
            if len(df.columns) else pd.DataFrame(columns=list(_SNAP_IDENTITY))
    out = df[list(_SNAP_IDENTITY)].copy()
    if sector:
        out = out[out["sector"] == sector]
    if search:
        q = search.lower()
        out = out[out["symbol"].str.lower().str.contains(q, na=False)
                  | out["name"].str.lower().str.contains(q, na=False)]
    return out.sort_values("symbol").head(limit).reset_index(drop=True)


def load_snapshot_overview() -> dict:
    df = _snapshot_df()
    base = {"companies": 0, "assets": 0, "sectors": 0, "delisted": 0,
            "reits": 0, "last_update": None, "with_statements": 0}
    if df.empty:
        return base
    base["companies"] = base["assets"] = base["with_statements"] = len(df)
    base["sectors"] = int(df["sector"].dropna().nunique())
    # A-140: REIT nao entra mais no universo de analise, entao contar `is_reit`
    # no frame ja filtrado devolveria zero sempre. O numero que interessa ao
    # usuario e quantos ficaram DE FORA -- medido na vitrine crua.
    base["reits"] = _contagem_fora_do_universo()
    # Mesmo motivo do `reits` acima: `df` já saiu de `_apenas_ativas`, então
    # contar desativadas nele devolveria zero sempre. O número que interessa é
    # quantas ficaram DE FORA — medido na vitrine crua.
    base["delisted"] = _contagem_desativadas()
    eng = _engine()
    try:
        with eng.connect() as conn:
            base["last_update"] = conn.execute(text(
                "SELECT MAX(generated_at) FROM market_us.company_snapshots")).scalar()
    except Exception:  # noqa: BLE001
        pass
    return base


def _tabelas_ausentes(conn, *nomes: str) -> list[str]:
    """Quais de `nomes` não existem em market_us, na ordem pedida.

    O painel PIT verificava prontidão por `market_us.companies`, que ele não lê.
    Na vitrine publicada `companies` nunca existiu -- ela publica
    `company_snapshots` -- então o painel se declarava sem schema mesmo depois
    de a safra e o preço mensal chegarem lá, e a tela culpava a ausência errada.
    Verificador e escritor lendo listas diferentes é o defeito; a checagem tem
    de nomear exatamente as tabelas da consulta que vem logo abaixo.

    A sonda é um SELECT que não devolve linha, e não `to_regclass`, porque a
    suíte exercita este caminho em SQLite.
    """
    ausentes = []
    for nome in nomes:
        try:
            conn.execute(text(f"SELECT 1 FROM market_us.{nome} WHERE 1=0"))
        except Exception:  # noqa: BLE001
            ausentes.append(nome)
            # No PostgreSQL o erro aborta a transação inteira: sem o rollback,
            # a tabela seguinte -- e a consulta de verdade -- falhariam por
            # arrasto e a causa reportada seria a errada.
            try:
                conn.rollback()
            except Exception:  # noqa: BLE001
                pass
    return ausentes


# Só as linhas de preço que `build_annual_panel` consulta, por símbolo da safra:
# a última cotação <= cada data-base (p0), a primeira >= data-base + horizonte
# (saída; a tolerância é checada lá) e a última de todas (deslistagem). A linha
# final carrega o mês mais recente da tabela inteira, que o painel usa como "fim
# do dado" para separar deslistou de inobservável. Ler a tabela toda (368 mil
# linhas) era o maior egress do Supabase -- ver supabase-cota-excedida.
_SQL_PRECOS_PAINEL = """
WITH d AS (
    SELECT DISTINCT CAST(as_of_date AS date) AS a FROM market_us.score_vintages
     WHERE track = 'fundamental' AND score_version = :v
), s AS (
    SELECT DISTINCT symbol FROM market_us.score_vintages
     WHERE track = 'fundamental' AND score_version = :v
), p AS (
    SELECT pm.symbol, pm.month_end, pm.adjusted_close
      FROM market_us.prices_monthly pm JOIN s ON s.symbol = pm.symbol
     WHERE pm.adjusted_close IS NOT NULL
), k AS (
    SELECT p.symbol, MAX(p.month_end) AS me
      FROM p JOIN d ON p.month_end <= d.a GROUP BY p.symbol, d.a
    UNION
    SELECT p.symbol, MIN(p.month_end)
      FROM p JOIN d ON p.month_end >= d.a + make_interval(months => CAST(:h AS int))
     GROUP BY p.symbol, d.a
    UNION
    SELECT symbol, MAX(month_end) FROM p GROUP BY symbol
)
SELECT p.symbol, p.month_end, p.adjusted_close
  FROM p JOIN k ON k.symbol = p.symbol AND k.me = p.month_end
UNION ALL
(SELECT symbol, month_end, adjusted_close FROM market_us.prices_monthly
  WHERE adjusted_close IS NOT NULL ORDER BY month_end DESC LIMIT 1)
"""


def _precos_do_painel(conn, score_version: str, horizon_months: int) -> pd.DataFrame:
    """Preços mensais que o painel PIT de fato usa (mesmo resultado, ~1/6 das linhas).

    Fora do PostgreSQL (a suíte roda em SQLite) lê a tabela inteira, como antes.
    """
    if conn.dialect.name != "postgresql":
        return pd.read_sql(text(
            "SELECT symbol, month_end, adjusted_close "
            "FROM market_us.prices_monthly"), conn)
    return pd.read_sql(text(_SQL_PRECOS_PAINEL), conn,
                       params={"v": score_version, "h": int(horizon_months)})


# Painel PIT já montado, publicado por scripts/publish_us_score_panel.py. Ler
# 22 mil linhas prontas custa menos egress que ler safras + preços + desfechos
# e montar tudo a cada visita. A meta guarda a "impressão" das três fontes no
# momento da montagem; se alguma mudou desde então (safra republicada, mês novo
# de preço, desfecho novo), o painel publicado está velho e o leitor volta a
# montar ao vivo -- painel velho servido como atual é o defeito que isto evita.
PAINEL_PUB = "score_panel_pub"
PAINEL_PUB_META = "score_panel_pub_meta"
_ATTRS_PUBLICADOS = ("n_censored", "n_inobservavel", "n_convencionado",
                     "n_desfechos")


def impressao_do_painel(conn, score_version: str) -> dict:
    """Estado das fontes do painel: contagens e o último mês de preço.

    Uma consulta só, com resposta de uma linha -- o custo de verificar é
    desprezível perto do de montar.
    """
    # Conta os desfechos na MESMA fonte que `_ler_desfechos` lê. Contar só a
    # vitrine deixava, no armazém (sem vitrine), um painel montado sem as
    # saídas passar por atual depois que o leitor passou a lê-las da origem.
    sql_desfechos = _sql_desfechos(conn)
    sub_desfechos = (f"(SELECT COUNT(*) FROM ({sql_desfechos}) d)"
                     if sql_desfechos else "NULL")
    row = conn.execute(text(
        "SELECT (SELECT COUNT(*) FROM market_us.score_vintages "
        "         WHERE track='fundamental' AND score_version=:v), "
        "       (SELECT COUNT(*) FROM market_us.prices_monthly), "
        "       (SELECT MAX(month_end) FROM market_us.prices_monthly), "
        f"       {sub_desfechos}"), {"v": score_version}).fetchone()
    fim = row[2]
    return {
        "n_safras": int(row[0] or 0),
        "n_precos": int(row[1] or 0),
        "fim_do_dado": None if fim is None else pd.Timestamp(fim).date().isoformat(),
        "n_desfechos": None if row[3] is None else int(row[3]),
    }


def _painel_publicado(conn, score_version: str, horizon_months: int):
    """O painel publicado, se existir e ainda corresponder às fontes; senão None."""
    import json
    if _tabelas_ausentes(conn, PAINEL_PUB, PAINEL_PUB_META):
        return None
    meta = conn.execute(text(
        f"SELECT impressao, atributos FROM market_us.{PAINEL_PUB_META} "
        "WHERE score_version=:v AND horizon_months=:h"),
        {"v": score_version, "h": int(horizon_months)}).fetchone()
    if meta is None:
        return None
    gravada, atributos = (json.loads(m) if isinstance(m, str) else dict(m)
                          for m in meta)
    atual = impressao_do_painel(conn, score_version)
    if gravada != atual:
        logger.info("painel PIT publicado está velho (%s != %s); montando ao vivo",
                    gravada, atual)
        return None
    if conn.dialect.name == "postgresql":
        # As sessões do pooler do Supabase vêm com extra_float_digits=0: o
        # float8 sai com 15 dígitos e o retorno lido difere do montado na 14ª
        # casa (19 mil de 22 mil linhas). LOCAL não vaza para o próximo
        # cliente do pooler em modo transação.
        conn.execute(text("SET LOCAL extra_float_digits = 3"))
    painel = pd.read_sql(text(
        f"SELECT date, symbol, score, fwd_return, censored "
        f"FROM market_us.{PAINEL_PUB} "
        "WHERE score_version=:v AND horizon_months=:h ORDER BY ordem"),
        conn, params={"v": score_version, "h": int(horizon_months)})
    if painel.empty:
        return None
    painel["censored"] = painel["censored"].astype(bool)
    painel.attrs.update({k: atributos[k] for k in _ATTRS_PUBLICADOS
                         if k in atributos})
    painel.attrs["fonte"] = "publicado"
    return painel


def _painel_vazio(motivo: str) -> pd.DataFrame:
    """Painel vazio que diz POR QUE está vazio.

    Sem isto, três causas muito diferentes -- não há banco, não há safra
    nenhuma, e há safras mas gravadas sob outra versão de metodologia --
    chegam à tela como o mesmo quadro vazio, e a tela escolhe uma explicação.
    Escolheu a errada: a mensagem culpava a vitrine publicada enquanto o
    warehouse local tinha 55 mil linhas de safra sob 0.3.0/0.4.0 enquanto o
    código já pedia 0.5.0. O backtest, o Rank-IC por indústria e a caixa
    "exigir validação histórica" ficaram desligados em silêncio.
    """
    vazio = pd.DataFrame(columns=["date", "symbol", "score", "fwd_return"])
    vazio.attrs["motivo"] = motivo
    return vazio


def tem_historico_de_scores(score_version: str | None = None) -> bool:
    """Há safra PIT da versão atual e preço mensal para montar o painel?

    Sonda barata (duas linhas) para a tela saber se o histórico existe sem
    esperar `load_score_panel`, que lê centenas de milhares de preços. Só o
    "sim" conclui: no "não" ou na falha, quem chama monta o painel, que nomeia
    o motivo.
    """
    if score_version is None:
        from core.us_methodology import US_FUNDAMENTAL_SCORE_VERSION
        score_version = US_FUNDAMENTAL_SCORE_VERSION
    eng = _engine()
    if eng is None:
        return False
    try:
        with eng.connect() as conn:
            return all(conn.execute(text(sql), params).scalar() is not None
                       for sql, params in (
                ("SELECT 1 FROM market_us.score_vintages WHERE track='fundamental' "
                 "AND score_version=:v LIMIT 1", {"v": score_version}),
                ("SELECT 1 FROM market_us.prices_monthly LIMIT 1", {})))
    except Exception as exc:  # noqa: BLE001 - sem resposta, o painel decide
        logger.info("sonda do histórico de scores falhou: %s", exc)
        return False


def load_score_panel(score_version: str | None = None,
                     horizon_months: int = 12, *,
                     publicado: bool = True, engine=None) -> pd.DataFrame:
    """Painel PIT (date, symbol, score, fwd_return) para o backtest da Fase 6.

    Junta market_us.score_vintages (histórico PIT) a prices_monthly. Vazio até o
    histórico de scores ser computado (run_us_ingest.py score-history). Quando
    vazio, `attrs["motivo"]` nomeia a causa -- ver `_painel_vazio`.

    Com ``publicado`` (padrão), serve o painel já montado da vitrine quando ele
    corresponde às fontes atuais (`_painel_publicado`); o publicador passa
    ``publicado=False`` para montar sempre a partir das fontes, e ``engine``
    para montá-lo contra a vitrine fora do Streamlit.
    """
    from data_pipeline.us.scoring_history import build_annual_panel
    if score_version is None:
        from core.us_methodology import US_FUNDAMENTAL_SCORE_VERSION
        score_version = US_FUNDAMENTAL_SCORE_VERSION
    eng = engine if engine is not None else _engine()
    if eng is None:
        return _painel_vazio("sem banco de dados configurado")
    try:
        with eng.connect() as conn:
            faltando = _tabelas_ausentes(conn, "score_vintages", "prices_monthly")
            if faltando:
                return _painel_vazio(
                    "a vitrine não tem market_us.{} -- publique com "
                    "scripts/publish_us_score_vintages.py --apply".format(
                        " nem market_us.".join(faltando)))
            if publicado:
                try:
                    pronto = _painel_publicado(conn, score_version, horizon_months)
                except Exception as exc:  # noqa: BLE001 - ao vivo ainda serve
                    logger.info("painel publicado ilegível: %s", exc)
                    pronto = None
                    try:
                        conn.rollback()
                    except Exception:  # noqa: BLE001
                        pass
                if pronto is not None:
                    return pronto
            vq = ("SELECT as_of_date, symbol, score FROM market_us.score_vintages "
                  "WHERE track='fundamental'")
            params: dict = {}
            vq += " AND score_version=:v"
            params["v"] = score_version
            vintages = pd.read_sql(text(vq), conn, params=params)
            if vintages.empty:
                return _painel_vazio(_motivo_sem_safra(conn, score_version))
            monthly = _precos_do_painel(conn, score_version, horizon_months)
            saidas = _ler_desfechos(conn)
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_score_panel falhou: %s", exc)
        return _painel_vazio(f"consulta ao histórico falhou: {exc}")
    painel = build_annual_panel(vintages, monthly, horizon_months=horizon_months,
                                saidas=saidas)
    if painel.empty:
        return _painel_vazio(
            "há {} safras da versão {}, mas nenhuma casou com preço mensal".format(
                len(vintages), score_version))
    # Quantos desfechos a leitura enxergou. Sem isto, "a convenção não mudou
    # nada" e "a tabela não foi publicada" são indistinguíveis na tela.
    painel.attrs["n_desfechos"] = len(saidas)
    painel.attrs["fonte"] = "ao vivo"
    return painel


# Fonte de origem do desfecho: `market_us.assets`, que so existe no armazem
# local. A vitrine (`delisting_outcomes`) e a copia publicada dela. O mesmo SQL
# alimenta a publicacao (`scripts/publish_us_score_vintages.publicar_desfechos`),
# para que medir no armazem e medir na vitrine contem as mesmas saidas.
SQL_DESFECHOS_ORIGEM = """
  SELECT DISTINCT ON (a.symbol)
         a.symbol, a.delisted_date, a.delisting_cause
  FROM market_us.assets a
  WHERE a.delisted_date IS NOT NULL AND a.delisting_cause IS NOT NULL
  ORDER BY a.symbol, a.delisted_date DESC
"""


def _tabela_existe(conn, nome: str) -> bool:
    """Pergunta ao catalogo, sem provocar erro: no Postgres um SELECT que falha
    aborta a transacao e derruba as consultas seguintes do mesmo `conn`."""
    try:
        if conn.dialect.name == "postgresql":
            return conn.execute(text("SELECT to_regclass(:n)"),
                                {"n": nome}).scalar() is not None
        from sqlalchemy import inspect as _inspect
        esquema, tabela = nome.split(".", 1)
        return bool(_inspect(conn).has_table(tabela, schema=esquema))
    except Exception:  # noqa: BLE001
        return False


def _sql_desfechos(conn) -> str | None:
    """De onde vêm os desfechos: a vitrine, senão a origem local, senão nada."""
    if _tabela_existe(conn, "market_us.delisting_outcomes"):
        return ("SELECT symbol, delisted_date, cause "
                "FROM market_us.delisting_outcomes")
    if _tabela_existe(conn, "market_us.assets"):
        return SQL_DESFECHOS_ORIGEM
    return None


def _ler_desfechos(conn) -> dict:
    """Desfecho de cada saída, para a convenção de retorno de deslistagem.

    Lê a vitrine (`delisting_outcomes`) e, quando ela não existe -- caso do
    armazém local, onde rodam a medição oficial e a rotina --, a origem
    (`market_us.assets`). Antes desta queda a medição no armazém voltava `{}`
    em silêncio e as ~840 saídas sumiam da conta: era o defeito "registrar a
    saída não é consumir a saída" do lado de quem mede.

    Vazio só quando nenhuma das duas existe: o painel inteiro não pode cair
    por causa de uma tabela acessória, e o número de desfechos carregados vai
    para `attrs` para que a ausência não passe por presença.
    """
    sql = _sql_desfechos(conn)
    if sql is None:
        logger.info("sem desfechos de saída: nem vitrine nem market_us.assets")
        return {}
    try:
        linhas = conn.execute(text(sql)).fetchall()
    except Exception as exc:  # noqa: BLE001
        logger.info("desfechos de saída ilegíveis: %s", exc)
        return {}
    return {r[0]: {"delisted_date": r[1], "cause": r[2]} for r in linhas}


def _motivo_sem_safra(conn, score_version: str) -> str:
    """Distingue "não há histórico" de "há histórico de outra versão"."""
    try:
        outras = [str(r[0]) for r in conn.execute(text(
            "SELECT DISTINCT score_version FROM market_us.score_vintages "
            "WHERE track='fundamental' ORDER BY 1"))]
    except Exception:  # noqa: BLE001
        outras = []
    if not outras:
        return "não há safras gravadas (rode score-history)"
    return ("há safras gravadas, mas nas versões {} -- a metodologia corrente é "
            "{}. Reconstrua com score-history.".format(", ".join(outras), score_version))


def load_ingestion_runs() -> pd.DataFrame:
    eng = _engine()
    cols = ["run_key", "domain", "status", "calls_made", "rows_written",
            "started_at", "finished_at"]
    if eng is None or not schema_ready():
        return pd.DataFrame(columns=cols)
    try:
        with eng.connect() as conn:
            return pd.read_sql(text(
                "SELECT run_key, domain, status, calls_made, rows_written, "
                "started_at, finished_at FROM market_us.ingestion_runs "
                "ORDER BY started_at DESC LIMIT 50"), conn)
    except Exception as exc:  # noqa: BLE001
        logger.warning("load_ingestion_runs falhou: %s", exc)
        return pd.DataFrame(columns=cols)


def load_us_giro_diario(dias: int = 180) -> dict[str, dict]:
    """{symbol: {"giro_diario_usd": float, "giro_diario_usd_at": iso str|None}}.

    Diferente do B3, aqui a série é DIÁRIA de verdade (``prices_daily``), então
    não há a aproximação de dividir barra mensal por 21 pregões. Mediana e não
    média: um dia de leilão ou de entrada em índice não vira liquidez
    permanente.

    ``giro_diario_usd_at`` é a data da observação de preço mais recente dentro
    da janela (``MAX(date)``), em meia-noite UTC — é o timestamp que
    ``core.us_liquidity._timestamp_atual`` usa para decidir se a medição de
    negociabilidade está atual (gate de liquidez). Sem esta chave, nenhuma
    medição de giro tinha como ser considerada "atual" em lugar nenhum do
    pipeline, e o piso de negociabilidade ficava permanentemente
    inatingível — achado descoberto ao investigar por que a Criação de
    Portfólio bloqueava 100% do universo mesmo com preços recém-atualizados.
    """
    eng = _engine()
    if eng is None or not schema_ready():
        return {}
    with eng.connect() as conn:
        df = pd.read_sql_query(text("""
        SELECT p.symbol,
               percentile_cont(0.5) WITHIN GROUP (
                   ORDER BY (p.close * p.volume)::double precision) AS giro,
               MAX(p.date) AS ultima_data
        FROM market_us.prices_daily p
        WHERE p.date >= CURRENT_DATE - make_interval(days => :dias)
          AND p.volume > 0 AND p.close > 0
        GROUP BY p.symbol
        """), conn, params={"dias": int(dias)})
    if df is None or df.empty:
        return {}
    out: dict[str, dict] = {}
    for _, row in df.iterrows():
        try:
            giro = float(row["giro"])
        except (TypeError, ValueError):
            continue
        symbol = str(row["symbol"]).strip().upper()
        ultima_data = row.get("ultima_data")
        as_of = None
        if ultima_data is not None and pd.notna(ultima_data):
            ts = pd.Timestamp(ultima_data)
            as_of = datetime(ts.year, ts.month, ts.day, tzinfo=timezone.utc).isoformat()
        out[symbol] = {"giro_diario_usd": giro, "giro_diario_usd_at": as_of}
    return out


def load_us_estilos() -> dict[str, dict]:
    """{symbol: chaves de ``core.us_estilos.ESTILOS_COLS``}: momento 12-1 e P&D.

    O momento sai do diário (``adjusted_close``, retorno total) dos últimos 400
    dias; o P&D, do último exercício anual já disponível de cada símbolo. No
    mesmo exercício, a linha com P&D preenchido vence a sem.
    """
    from core.us_estilos import estilos_da_empresa, momento_12_1

    eng = _engine()
    if eng is None or not schema_ready():
        return {}
    with eng.connect() as conn:
        precos = pd.read_sql_query(text("""
        SELECT symbol, date, adjusted_close
        FROM market_us.prices_daily
        WHERE date >= CURRENT_DATE - 400 AND adjusted_close > 0
        """), conn)
        pesquisa = pd.read_sql_query(text("""
        SELECT DISTINCT ON (symbol) symbol, fiscal_year, rnd_expenses
        FROM market_us.income_statements
        WHERE period = 'annual' AND symbol IS NOT NULL
          AND (available_at IS NULL OR available_at <= CURRENT_DATE)
        ORDER BY symbol, fiscal_year DESC, (rnd_expenses IS NULL), updated_at DESC
        """), conn)
    momento = momento_12_1(precos)
    pd_por_symbol: dict[str, dict] = {}
    for _, row in pesquisa.iterrows():
        valor = pd.to_numeric(row.get("rnd_expenses"), errors="coerce")
        if pd.isna(valor):
            continue
        pd_por_symbol[str(row["symbol"]).strip().upper()] = {
            "pd_anual_usd": float(valor), "pd_exercicio": int(row["fiscal_year"])}
    return {s: estilos_da_empresa(s, momento, pd_por_symbol)
            for s in set(momento) | set(pd_por_symbol)}


def load_us_resiliencia() -> dict[str, dict]:
    """Margem operacional nas recessões vs anos normais, por símbolo.

    Devolve também quantos exercícios caem em CADA janela de crise, porque o
    consumidor precisa saber se o número vem de 2008 (recessão de demanda) ou só
    da COVID (choque de oferta, curto e com estímulo fiscal). Ver
    core.us_cycle_evidence para por que só a primeira sustenta veredito.
    """
    from core.us_cycle_evidence import (
        CRISE_2008,
        CRISE_COVID,
        MARGEM_NORMAL_MINIMA,
    )

    crises = list(CRISE_2008) + list(CRISE_COVID)
    eng = _engine()
    if eng is None or not schema_ready():
        return {}
    with eng.connect() as conn:
        df = pd.read_sql_query(text("""
        WITH m AS (
            SELECT symbol, fiscal_year,
                   operating_income::double precision / NULLIF(revenue, 0) AS margem
            FROM market_us.income_statements
            WHERE period = 'annual' AND revenue > 0 AND symbol IS NOT NULL
              AND operating_income IS NOT NULL
        )
        SELECT symbol,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY margem)
                 FILTER (WHERE fiscal_year = ANY(:crises))       AS margem_crise,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY margem)
                 FILTER (WHERE NOT (fiscal_year = ANY(:crises))) AS margem_normal,
               count(*) FILTER (WHERE fiscal_year = ANY(:c2008)) AS anos_2008,
               count(*) FILTER (WHERE fiscal_year = ANY(:covid)) AS anos_covid
        FROM m GROUP BY symbol
        """), conn, params={"crises": crises, "c2008": list(CRISE_2008),
                            "covid": list(CRISE_COVID)})
    if df is None or df.empty:
        return {}

    out: dict[str, dict] = {}
    for _, row in df.iterrows():
        try:
            normal = float(row["margem_normal"])
            crise = float(row["margem_crise"])
        except (TypeError, ValueError):
            continue
        # Margem normal <= 0 torna a razão sem sentido: dois negativos dão
        # positivo, o mesmo defeito do ROE sobre patrimônio negativo no B3.
        #
        # E margem normal PERTO de zero explode a razão sem que nada tenha
        # acontecido com o negócio: medido em 03/08/2026, AZTA tinha margem
        # normal de 0,10% e aparecia com razão de 59,74. O piso de 2% custa 25
        # das 525 empresas com a crise de 2008 e elimina a cauda inventada.
        if normal != normal or crise != crise or normal < MARGEM_NORMAL_MINIMA:
            continue
        out[str(row["symbol"]).strip().upper()] = {
            "razao": crise / normal, "margem_normal": normal,
            "margem_crise": crise,
            "anos_2008": int(row["anos_2008"] or 0),
            "anos_covid": int(row["anos_covid"] or 0),
        }
    return out


def load_us_macro() -> dict:
    """Último valor observado de cada indicador macro (market_us.macro_observations).

    Offline: lê só o warehouse. Devolve {} quando a tabela não existe ou está
    vazia — nesse caso a interface cai na premissa e diz que caiu, em vez de
    exibir número sem procedência.
    """
    eng = _engine()
    if eng is None:
        return {}
    try:
        with eng.connect() as conn:
            existe = conn.execute(text("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.tables
                    WHERE table_schema = 'market_us'
                      AND table_name = 'macro_observations'
                )
            """)).scalar()
            if not existe:
                return {}
            linhas = conn.execute(text("""
                SELECT DISTINCT ON (indicator)
                       indicator, observed_at, value
                FROM market_us.macro_observations
                ORDER BY indicator, observed_at DESC
            """)).mappings().all()
    except Exception as exc:  # noqa: BLE001 - leitura opcional nunca quebra a UI
        logger.warning("load_us_macro falhou: %s", exc)
        return {}
    if not linhas:
        return {}

    from core.us_macro import FONTE_OBSERVADO

    snapshot: dict = {}
    datas = []
    for linha in linhas:
        try:
            snapshot[str(linha["indicator"])] = float(linha["value"])
        except (TypeError, ValueError):
            continue
        if linha["observed_at"] is not None:
            datas.append(linha["observed_at"])
    if not snapshot:
        return {}
    snapshot["fonte"] = FONTE_OBSERVADO
    # A data-base do conjunto é a do indicador MAIS DEFASADO: o regime só vale
    # até onde a série mais antiga alcança.
    snapshot["as_of"] = min(datas).isoformat() if datas else None
    return snapshot


# ── Câmbio para o backtest em reais (auditoria app4, EUA-J) ──────────────────

def _serie_mensal(frame: pd.DataFrame, coluna_data: str, coluna_valor: str) -> pd.Series:
    datas = pd.to_datetime(frame[coluna_data], errors="coerce", utc=True).dt.tz_localize(None)
    valores = pd.to_numeric(frame[coluna_valor], errors="coerce")
    serie = pd.Series(valores.to_numpy(), index=pd.DatetimeIndex(datas)).dropna()
    serie = serie[serie > 0]
    if serie.empty:
        return pd.Series(dtype="float64")
    serie.index = serie.index.normalize() + pd.offsets.MonthEnd(0)
    return serie.groupby(level=0).last().sort_index()


def load_usdbrl_mensal(*, engine=None) -> pd.Series:
    """USDBRL de fim de mês para converter o walk-forward dos EUA em reais.

    Fonte principal: ``public.info_economica_mensal."Cambio_Final"`` -- mensal
    desde 2010-01, cobre todas as datas-base do painel (30/jun de 2010 a
    2025). A cotação diária de ``asset_quotes`` (USDBRL, desde 2021-08) só
    preenche o mês que a mensal ainda não fechou: o fim do último período do
    painel (jun/2026) caiu fora dela em 04/10/2026. As duas diferem pouco
    (30/06/2025: 5,4571 na mensal, 5,4784 na diária); a mensal tem
    precedência para que o histórico inteiro saia da mesma régua.

    Série vazia quando nenhuma das duas existe -- o backtest em reais diz
    que faltou câmbio em vez de assumir câmbio constante.
    """
    eng = engine if engine is not None else _engine()
    if eng is None:
        return pd.Series(dtype="float64")
    partes: list[pd.Series] = []
    fontes: list[str] = []
    consultas = (
        ("info_economica_mensal.Cambio_Final",
         'SELECT data, "Cambio_Final" AS valor FROM public.info_economica_mensal',
         "data"),
        ("asset_quotes.USDBRL",
         "SELECT aq.timestamp AS data, aq.close AS valor FROM asset_quotes aq "
         "JOIN assets a ON a.id = aq.asset_id "
         "WHERE UPPER(TRIM(a.ticker)) = 'USDBRL' AND aq.close > 0",
         "data"),
    )
    try:
        conn_ctx = eng.connect()
    except Exception as exc:  # noqa: BLE001 - sem câmbio, o bloco em reais avisa
        logger.warning("load_usdbrl_mensal sem conexão: %s", exc)
        return pd.Series(dtype="float64")
    with conn_ctx as conn:
        for nome, sql, coluna in consultas:
            try:
                frame = pd.read_sql(text(sql), conn)
            except Exception as exc:  # noqa: BLE001 - a outra fonte ainda serve
                logger.info("câmbio %s ilegível: %s", nome, exc)
                try:
                    conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                continue
            serie = _serie_mensal(frame, coluna, "valor") if not frame.empty                 else pd.Series(dtype="float64")
            if not serie.empty:
                partes.append(serie)
                fontes.append(nome)
    if not partes:
        return pd.Series(dtype="float64")
    serie = partes[0]
    for complemento in partes[1:]:
        serie = serie.combine_first(complemento)
    serie.attrs["fonte"] = " + ".join(fontes)
    return serie.sort_index()


# ── Série mensal (formato do análogo da B3) ───────────────────────────────────

def load_precos_mensais_us(symbols: tuple[str, ...], *, engine=None) -> pd.DataFrame:
    """Preços mensais dos EUA (adjusted_close = retorno total) no MESMO formato
    de core.market_read.load_precos_mensais: DatetimeIndex mensal × colunas =
    símbolos. Necessário porque core.global_portfolio.returns.retornos_mensais
    consome as duas fontes pelo mesmo caminho e as concatena alinhando por
    data — um formato divergente aqui viraria coluna duplicada ou índice
    desalinhado, e o defeito apareceria como cobertura estranha, não como erro.

    `engine` é injetável (os testes usam SQLite em memória); por padrão resolve
    pelo motor do módulo. SQLite não tem schema, então o nome da tabela muda
    por dialeto — mesmo truque de scripts.publish_us_prices_monthly.
    Símbolos vazios, ou tabela ausente, devolvem DataFrame vazio (nunca levanta).
    """
    if not symbols:
        return pd.DataFrame()
    syms = [s.strip().upper() for s in symbols if s and s.strip()]
    if not syms:
        return pd.DataFrame()
    eng = engine if engine is not None else _engine()
    if eng is None:
        return pd.DataFrame()
    tabela = ("prices_monthly" if eng.dialect.name == "sqlite"
              else "market_us.prices_monthly")
    try:
        with eng.connect() as conn:
            df = pd.read_sql_query(
                text(f"SELECT symbol, month_end, adjusted_close FROM {tabela} "
                     # A-122: preço <= 0 não é preço (ver core.market_read)
                     "WHERE symbol IN :symbols AND adjusted_close > 0 "
                     "ORDER BY symbol, month_end").bindparams(
                         bindparam("symbols", expanding=True)),
                conn, params={"symbols": syms})
    except Exception as exc:  # noqa: BLE001 - tabela ausente/schema não criado
        logger.warning("load_precos_mensais_us falhou: %s", exc)
        return pd.DataFrame()
    if df.empty:
        return pd.DataFrame()
    df["month_end"] = pd.to_datetime(df["month_end"], errors="coerce")
    df = df.dropna(subset=["month_end"])
    wide = df.pivot_table(index="month_end", columns="symbol",
                          values="adjusted_close", aggfunc="last")
    mensal = wide.resample("ME").last()           # último preço válido de cada mês
    mensal.columns = [str(c).strip().upper() for c in mensal.columns]
    return mensal.dropna(how="all")


def _contagem_desativadas() -> int:
    """Quantas linhas da vitrine crua a publicação marcou como inativas.

    Medido na vitrine crua pelo mesmo motivo de `_contagem_fora_do_universo`:
    a leitura já as removeu (ver `_apenas_ativas`), então perguntar ao frame
    filtrado devolveria zero e leria como "nenhuma empresa saiu".
    """
    eng = _engine()
    if eng is None:
        return 0
    try:
        with eng.connect() as conn:
            return int(conn.execute(text(
                "SELECT count(*) FROM market_us.company_snapshots "
                "WHERE is_active IS FALSE")).scalar() or 0)
    except Exception as exc:  # noqa: BLE001
        logger.warning("_contagem_desativadas falhou: %s", exc)
        return 0


def _contagem_fora_do_universo() -> int:
    """Quantas linhas da vitrine crua o filtro de ações remove (A-140).

    Existe porque a Visão Geral mostrava "REITs: 128" lendo o frame já filtrado,
    onde a resposta é sempre zero. Um zero ali leria como "não há REIT na base",
    quando o certo é "128 REITs foram excluídos da análise".
    """
    eng = _engine()
    if eng is None:
        return 0
    try:
        with eng.connect() as conn:
            disponiveis = _colunas_da_vitrine()
            extra = "".join(
                f", {c}" for c in ("is_investment_company", "reit_election")
                if c in disponiveis)
            bruto = pd.read_sql(text(
                "SELECT symbol, name, sector, industry, security_type, is_reit"
                f"{extra} FROM market_us.company_snapshots"), conn)
    except Exception as exc:  # noqa: BLE001
        logger.warning("_contagem_fora_do_universo falhou: %s", exc)
        return 0
    if bruto.empty:
        return 0
    return int(bruto.apply(
        lambda r: motivo_exclusao_ativo(
            r.get("symbol"), r.get("security_type"), r.get("sector"),
            industry=r.get("industry"), name=r.get("name"),
            is_reit=r.get("is_reit"),
            is_investment_company=r.get("is_investment_company"),
            reit_election=r.get("reit_election")) is not None,
        axis=1).sum())
