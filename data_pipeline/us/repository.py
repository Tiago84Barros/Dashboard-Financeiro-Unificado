"""
data_pipeline/us/repository.py
Gravação idempotente em market_us.* (warehouse local).

Padrão (espelha data_pipeline/market/repository.py):
  - Chave natural + INSERT ... ON CONFLICT DO UPDATE (upsert).
  - Gravação atômica por lote (transação); falha parcial não corrompe válidos.
  - Estado de execução em ingestion_runs (retomada) e erros em ingestion_errors.

O construtor de SQL (build_upsert) é puro e coberto por teste; a execução usa a
engine central (core.database.get_engine) — nenhuma engine nova é criada aqui.
"""
from __future__ import annotations

import logging
from typing import Any, Optional, Sequence

from sqlalchemy import text

logger = logging.getLogger("us_repository")

SCHEMA = "market_us"


# ── Construtor de upsert (puro) ───────────────────────────────────────────────
def build_upsert(table: str, columns: Sequence[str], conflict: Sequence[str],
                 update: Optional[Sequence[str]] = None) -> str:
    """Monta um INSERT ... ON CONFLICT (...) DO UPDATE parametrizado (:col).

    `update=None` atualiza todas as colunas exceto as de conflito. `update=[]`
    faz DO NOTHING (útil para tabelas append-only com dedup).
    """
    if not columns:
        raise ValueError("columns vazio")
    cols = ", ".join(columns)
    binds = ", ".join(f":{c}" for c in columns)
    conflict_cols = ", ".join(conflict)
    if update is None:
        update = [c for c in columns if c not in set(conflict)]
    if update:
        setters = ", ".join(f"{c} = EXCLUDED.{c}" for c in update)
        action = f"DO UPDATE SET {setters}"
    else:
        action = "DO NOTHING"
    return (f"INSERT INTO {SCHEMA}.{table} ({cols}) VALUES ({binds}) "
            f"ON CONFLICT ({conflict_cols}) {action}")


def _engine():
    from core.database import get_engine
    eng = get_engine()
    if eng is None:
        raise RuntimeError("engine indisponível — configure SUPABASE_UNIFICADO_URL "
                           "apontando para o warehouse local (127.0.0.1:5433).")
    return eng


def _exec_many(conn, table: str, rows: list[dict], conflict: Sequence[str],
               update: Optional[Sequence[str]] = None) -> int:
    if not rows:
        return 0
    # A-161: as colunas sao a UNIAO das chaves, nao as da primeira linha.
    # As linhas nao vem homogeneas -- `filed_at` so existe onde a SEC datou o
    # arquivamento --, e decidir pela primeira falhava dos dois lados: primeira
    # linha SEM a chave levantava InvalidRequestError e abortava a empresa
    # inteira; primeira linha COM a chave e as demais sem gravava a coluna
    # apenas para algumas, sem erro. O segundo caso e o perigoso: some do INSERT
    # e ninguem ve. A chave que falta vira NULL explicito -- nao herda o valor
    # antigo de proposito, porque preencher lacuna sem nunca contradizer e como
    # dado errado sobrevive a uma releitura correta.
    columns: list[str] = []
    vistas: set[str] = set()
    for r in rows:
        for c in r:
            if c not in vistas:
                vistas.add(c)
                columns.append(c)
    payload = [{c: r.get(c) for c in columns} for r in rows]
    sql = build_upsert(table, columns, conflict, update)
    conn.execute(text(sql), payload)
    return len(payload)


# ── Empresa / ativo (identidade) ──────────────────────────────────────────────
def upsert_company(conn, profile: dict) -> int:
    """Upsert por cik (ou name quando cik ausente). Retorna company_id."""
    fields = {
        "cik": profile.get("cik"), "isin": profile.get("isin"),
        "cusip": profile.get("cusip"), "name": profile.get("name") or "?",
        "sector": profile.get("sector"), "industry": profile.get("industry"),
        "country": profile.get("country"), "currency": profile.get("currency") or "USD",
        "description": profile.get("description"), "website": profile.get("website"),
        "ceo": profile.get("ceo"), "employees": profile.get("employees"),
        "ipo_date": profile.get("ipo_date"), "is_reit": bool(profile.get("is_reit")),
        "is_investment_company": bool(profile.get("is_investment_company")),
        "is_adr": bool(profile.get("is_adr")), "is_active": bool(profile.get("is_active", True)),
        "source": profile.get("source") or "fmp",
    }
    if fields["cik"]:
        _exec_many(conn, "companies", [fields], conflict=["cik"])
        row = conn.execute(text(f"SELECT id FROM {SCHEMA}.companies WHERE cik = :cik"),
                           {"cik": fields["cik"]}).fetchone()
    else:
        # sem CIK: usa name como âncora fraca (não cria índice único — busca-e-insere)
        row = conn.execute(text(f"SELECT id FROM {SCHEMA}.companies WHERE cik IS NULL AND name = :n"),
                           {"n": fields["name"]}).fetchone()
        if row is None:
            conn.execute(text(build_upsert("companies", list(fields.keys()),
                                           conflict=["cik"])), fields)
            row = conn.execute(text(f"SELECT id FROM {SCHEMA}.companies WHERE cik IS NULL AND name = :n"),
                               {"n": fields["name"]}).fetchone()
    return int(row[0]) if row else 0


def upsert_asset(conn, company_id: int, profile: dict) -> None:
    fields = {
        "company_id": company_id,
        "symbol": profile.get("symbol"),
        "exchange": profile.get("exchange") or "NASDAQ",
        "security_type": profile.get("security_type") or "common",
        "currency": profile.get("currency") or "USD",
        "is_active": bool(profile.get("is_active", True)),
        "is_delisted": not bool(profile.get("is_active", True)),
    }
    _exec_many(conn, "assets", [fields], conflict=["symbol", "exchange"])


# ── Demonstrações / métricas ──────────────────────────────────────────────────
_STMT_CONFLICT = ["company_id", "period", "fiscal_year", "fiscal_quarter"]


def colunas_da_tabela(conn, table: str) -> set[str]:
    rows = conn.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = :s AND table_name = :t"),
        {"s": SCHEMA, "t": table}).fetchall()
    return {r[0] for r in rows}


# Colunas de procedencia que so as linhas de emissor estrangeiro (20-F/40-F) levam.
COLUNAS_PROCEDENCIA_ESTRANGEIRA = ("source_form", "source_taxonomy")
TABELAS_DEMONSTRACOES = ("income_statements", "balance_sheets", "cash_flow_statements")


def faltam_colunas_de_procedencia(conn) -> list[str]:
    """`tabela.coluna` que faltam para gravar emissor estrangeiro (migration 091)."""
    return [f"{t}.{c}" for t in TABELAS_DEMONSTRACOES
            for c in COLUNAS_PROCEDENCIA_ESTRANGEIRA
            if c not in colunas_da_tabela(conn, t)]


def equity_identity_expr(colunas: set[str]) -> str:
    """PL da identidade ativo = passivo + PL: o consolidado quando a coluna existe.

    O PL guardado em `total_equity` e o do controlador; a identidade contabil e
    consolidada. Sem a coluna (migration 087 nao aplicada), cai no estrito.
    """
    if "total_equity_incl_nci" in colunas:
        return "COALESCE(total_equity_incl_nci, total_equity)"
    return "total_equity"


def upsert_statements(conn, table: str, company_id: int, symbol: str,
                      rows: list[dict]) -> int:
    """Grava as linhas anuais/trimestrais. `filed_at` vira JSON (coluna JSONB).

    A serializacao acontece aqui, e nao no parser, porque `_build_rows` tambem
    alimenta a medicao offline, que quer o dict. Sem isto o bind manda um dict
    Python para uma coluna JSONB e o driver levanta -- ou pior, grava a repr.
    """
    payload = []
    if table == "balance_sheets" and any("total_equity_incl_nci" in r for r in rows):
        # tolerancia ao deploy anterior a migration 087: sem a coluna, o campo
        # extra derrubaria o INSERT da empresa inteira
        if "total_equity_incl_nci" not in colunas_da_tabela(conn, table):
            rows = [{k: v for k, v in r.items() if k != "total_equity_incl_nci"}
                    for r in rows]
    if any(c in r for r in rows for c in COLUNAS_PROCEDENCIA_ESTRANGEIRA):
        # Procedencia do emissor estrangeiro (migration 091). Sem as colunas o
        # campo extra derrubaria o INSERT; quem GRAVA estrangeiro confere antes
        # (`faltam_colunas_de_procedencia`) e recusa, para a procedencia nunca
        # sumir calada. Linha americana nunca traz estas chaves.
        presentes = colunas_da_tabela(conn, table)
        rows = [{k: v for k, v in r.items()
                 if k not in COLUNAS_PROCEDENCIA_ESTRANGEIRA or k in presentes}
                for r in rows]
    for r in rows:
        linha = {**r, "company_id": company_id, "symbol": symbol}
        if "filed_at" in linha:
            linha["filed_at"] = _json(linha["filed_at"]) if linha["filed_at"] else None
        payload.append(linha)
    return _exec_many(conn, table, payload, conflict=_STMT_CONFLICT)


def upsert_prices_daily(conn, symbol: str, rows: list[dict], *, source: str) -> int:
    """Grava as barras diárias; barra sem fechamento fica de fora.

    ``source`` é quem de fato entregou a barra (``ingest.fonte_de_mercado``).
    Até 07/12/2026 a coluna levava "fmp" fixo, e o preço de toda a tabela vinha
    do Yahoo. O rótulo mentia sobre a origem justo onde a investigação de
    saltos e quebras de ajuste precisa saber de quem desconfiar.

    Em 02/10/2026 o provedor devolveu o pregão com abertura, máxima, mínima e
    volume, mas sem ``Close`` -- 2.560 de 2.627 símbolos --, e a barra nula
    virou "o último preço" de quase todo o universo. Pular a linha não apaga
    nada: a barra que já está no banco fica como está, e a janela incremental
    (``ingest._janela`` recua alguns dias) volta nela quando o fechamento vier.
    """
    payload = [{
        "symbol": symbol, "date": r.get("date"),
        "open": r.get("open"), "high": r.get("high"), "low": r.get("low"),
        "close": r.get("close"), "adjusted_close": r.get("adjClose") or r.get("adjusted_close"),
        "volume": r.get("volume"), "source": source,
    } for r in rows if r.get("date") and r.get("close") is not None]
    return _exec_many(conn, "prices_daily", payload, conflict=["symbol", "date"])


def upsert_dividends(conn, symbol: str, rows: list[dict], *, source: str) -> int:
    payload = [{
        "symbol": symbol, "ex_date": r.get("date") or r.get("ex_date"),
        "payment_date": r.get("paymentDate"), "record_date": r.get("recordDate"),
        "declaration_date": r.get("declarationDate"),
        "amount": r.get("dividend") or r.get("amount"),
        "adjusted_amount": r.get("adjDividend"), "currency": "USD", "source": source,
    } for r in rows if (r.get("dividend") or r.get("amount")) is not None]
    # dividendos: dedup por chave natural, sem sobrescrever (append idempotente)
    return _exec_many(conn, "dividends", payload,
                      conflict=["symbol", "event_date", "amount"], update=[])


def upsert_splits(conn, symbol: str, rows: list[dict], *, source: str) -> int:
    payload = [{
        "symbol": symbol, "split_date": r.get("date") or r.get("split_date"),
        "numerator": r.get("numerator"), "denominator": r.get("denominator"),
        "source": source,
    } for r in rows if r.get("date") or r.get("split_date")]
    return _exec_many(conn, "splits", payload, conflict=["symbol", "split_date"])



def ajustados_guardados(conn, symbol: str, desde) -> dict:
    """{data: adjusted_close} já guardado de ``symbol`` a partir de ``desde``.

    É o lado do armazém na comparação que detecta o retroajuste do Yahoo
    (``ingest.passado_retroajustado``)."""
    linhas = conn.execute(text(
        f"SELECT date, adjusted_close FROM {SCHEMA}.prices_daily "
        f"WHERE symbol = :s AND date >= :d AND adjusted_close IS NOT NULL"),
        {"s": symbol, "d": desde}).fetchall()
    return {r[0]: r[1] for r in linhas}


def splits_vigiados(conn, symbols, *, desde) -> dict:
    """{símbolo: split guardado mais antigo desde ``desde``}, fator ≠ 1."""
    alvo = sorted({str(x).strip().upper() for x in symbols or [] if x})
    if not alvo:
        return {}
    linhas = conn.execute(text(
        f"SELECT symbol, min(split_date) FROM {SCHEMA}.splits "
        f"WHERE symbol = ANY(:syms) AND split_date >= :d "
        f"AND numerator > 0 AND denominator > 0 AND numerator <> denominator "
        f"GROUP BY symbol"), {"syms": alvo, "d": desde}).fetchall()
    return {str(r[0]).upper(): r[1] for r in linhas if r[1] is not None}

# ── Estado de ingestão / erros / qualidade ────────────────────────────────────
def start_run(conn, run_key: str, domain: str, params: dict | None = None) -> int:
    sql = build_upsert("ingestion_runs",
                       ["run_key", "domain", "status", "params"],
                       conflict=["run_key", "domain"],
                       update=["status", "params", "cursor", "calls_made",
                               "rows_written", "started_at", "finished_at", "note"])
    conn.execute(text(sql), {"run_key": run_key, "domain": domain,
                             "status": "running", "params": _json(params),
                             "cursor": None, "calls_made": 0, "rows_written": 0,
                             "started_at": _now(), "finished_at": None, "note": None})
    row = conn.execute(text(f"SELECT id FROM {SCHEMA}.ingestion_runs "
                            f"WHERE run_key=:k AND domain=:d"),
                       {"k": run_key, "d": domain}).fetchone()
    return int(row[0]) if row else 0


def checkpoint_run(conn, run_id: int, cursor: str | None,
                   calls: int = 0, rows: int = 0) -> None:
    conn.execute(text(
        f"UPDATE {SCHEMA}.ingestion_runs SET cursor=:c, "
        f"calls_made=calls_made+:calls, rows_written=rows_written+:rows "
        f"WHERE id=:id"),
        {"c": cursor, "calls": calls, "rows": rows, "id": run_id})


def finish_run(conn, run_id: int, status: str = "completed",
               note: str | None = None) -> None:
    conn.execute(text(
        f"UPDATE {SCHEMA}.ingestion_runs SET status=:s, finished_at=NOW(), note=:n "
        f"WHERE id=:id"), {"s": status, "n": note, "id": run_id})


def log_error(conn, run_id: int | None, *, symbol=None, domain=None, endpoint=None,
              error_type=None, http_status=None, attempts=1, message=None) -> None:
    conn.execute(text(
        f"INSERT INTO {SCHEMA}.ingestion_errors "
        f"(run_id, symbol, domain, endpoint, error_type, http_status, attempts, message) "
        f"VALUES (:r,:s,:d,:e,:t,:h,:a,:m)"),
        {"r": run_id, "s": symbol, "d": domain, "e": endpoint, "t": error_type,
         "h": http_status, "a": attempts, "m": (message or "")[:2000]})


def log_quality(conn, *, table_name: str, check_name: str, passed: bool | None,
                severity: str = "info", symbol=None, field_name=None,
                detail=None) -> None:
    conn.execute(text(
        f"INSERT INTO {SCHEMA}.data_quality_audit "
        f"(symbol, table_name, field_name, check_name, severity, passed, detail) "
        f"VALUES (:s,:t,:f,:c,:sev,:p,:d)"),
        {"s": symbol, "t": table_name, "f": field_name, "c": check_name,
         "sev": severity, "p": passed, "d": detail})


def get_open_run(conn, run_key: str, domain: str) -> dict | None:
    row = conn.execute(text(
        f"SELECT id, status, cursor FROM {SCHEMA}.ingestion_runs "
        f"WHERE run_key=:k AND domain=:d"), {"k": run_key, "d": domain}).fetchone()
    if row is None:
        return None
    return {"id": int(row[0]), "status": row[1], "cursor": row[2]}


def _json(obj: Any) -> Optional[str]:
    if obj is None:
        return None
    import json
    return json.dumps(obj, default=str)


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)
