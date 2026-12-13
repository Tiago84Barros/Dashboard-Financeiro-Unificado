"""
data_pipeline/market/repository.py
Persistência no schema market.* com UPSERT idempotente (ON CONFLICT).
Inclui salvamento do payload bruto e log de qualidade.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import date as _date

from sqlalchemy import text

logger = logging.getLogger(__name__)

_QUALITY_SEVERITIES = frozenset({"info", "warn", "critical"})
_QUALITY_SEVERITY_ALIASES = {"warning": "warn", "error": "critical"}

# tabelas cujo updated_at não tem gatilho: o UPSERT carimba a hora quando a
# linha muda de fato. Sem isso o carimbo ficava na hora da inserção, e a
# cotação intradiária corrigida depois pelo fechamento parecia intradiária
# para sempre (scripts/carteira20_desempenho.py lê o carimbo).
_CARIMBA_UPDATED_AT = frozenset({"historical_prices"})

# colunas atualizadas no ON CONFLICT (exclui chaves e created_at)
_UPDATE_COLS = {
    "companies": ("name", "cnpj", "sector", "subsector", "segment", "website",
                  "description", "logo_url", "codigo_cvm",
                  # 078: datas do cadastro CVM (omitidas se a migration faltar)
                  "dt_constituicao", "dt_registro_cvm", "categoria_registro",
                  "controle_acionario"),
    "assets": ("company_id", "asset_type", "exchange", "currency", "is_active"),
    "historical_prices": ("open", "high", "low", "close", "adjusted_close", "volume",
                          "source", "raw_payload_id", "knowledge_at",
                          "availability_quality", "content_hash"),
    "historical_price_observations": (),
    # migration 089: cotação corrente da ação (fechamento cru do COTAHIST)
    "b3_cotacao_atual": ("price", "price_at", "trade_date", "price_source"),
    # point-in-time (019): period_end_date/raw_payload_id ATUALIZAM no conflito;
    # first_seen_at NUNCA entra aqui nem nas linhas — o DEFAULT NOW() preenche
    # no primeiro INSERT e re-ingestões não apagam o histórico de disponibilidade.
    "income_statements": ("revenue", "gross_profit", "ebit", "ebitda", "net_income", "eps",
                          "period_end_date", "raw_payload_id"),
    "balance_sheets": ("total_assets", "total_liabilities", "equity", "cash",
                       "gross_debt", "net_debt", "current_assets", "current_liabilities",
                       "period_end_date", "raw_payload_id"),
    "cash_flow_statements": ("operating_cash_flow", "investing_cash_flow",
                             "financing_cash_flow", "capex", "free_cash_flow",
                             "period_end_date", "raw_payload_id"),
    "dividends": ("source",),
    "macro_indicators": ("value", "source"),
    "calculated_metrics": ("metric_value", "calculation_method", "source", "confidence_score"),
    "ticker_cvm": ("codigo_cvm",),
    "fiis": ("name", "segmento", "price", "pvp", "dy_12m", "liquidez_diaria", "score",
             "cnpj", "isin", "segmento_cvm", "tipo", "tipo_gestao", "patrimonio_liquido",
             "vpa", "num_cotistas", "pct_imoveis", "pct_papel", "pct_caixa", "pct_fundos",
             "cvm_ref_date", "vacancia", "vacancia_ref_date", "num_imoveis",
             "score_version", "score_calculated_at", "metrics_fetched_at", "mandate",
             "administrator_name", "administrator_cnpj",
             # migration 088: data da cotação. Sem a coluna, o upsert a omite.
             "price_at"),
    # snapshot mensal de score+inputs (migração 020, auditoria FII 2026-07):
    # as colunas de score só atualizam quando presentes na linha — o backfill
    # CVM e o snapshot de score preservam as colunas um do outro.
    "fii_metrics_monthly": ("vpa", "patrimonio_liquido", "num_cotistas",
                            "dy_patrimonial_mes", "pct_imoveis", "pct_papel",
                            "pct_caixa", "pct_fundos",
                            "score", "score_version", "price", "dy_12m",
                            "pvp", "liquidez_diaria"),
    "fii_imoveis": ("area_m2", "vacancia", "cidade", "uf", "regiao",
                    "segmento_imovel", "pct_receita", "fonte"),
    "fii_metric_observations": ("value_numeric", "value_text", "value_json",
                                "source_url", "raw_payload_id", "quality_status",
                                "metadata_json", "observed_at", "source_published_at",
                                "knowledge_at", "availability_quality", "content_hash",
                                "source_release_id"),
    "fii_exposures": ("exposure_weight", "raw_payload_id", "metadata_json",
                      "source_published_at", "knowledge_at", "availability_quality",
                      "content_hash", "source_release_id"),
    "cri_security_observations": ("value_numeric", "value_text", "value_json",
                                  "source_url", "raw_payload_id", "source_release_id",
                                  "content_hash", "quality_status", "metadata_json",
                                  "observed_at"),
    "fii_universe_history": ("active_status", "successor_ticker", "source", "metadata_json"),
    "fii_score_snapshots": ("formula_version", "fii_type", "type_score", "confidence",
                            "coverage", "components_json", "inputs_json",
                            "missing_metrics_json", "publication_status",
                            "publication_reasons_json", "validation_run_id",
                            "data_readiness_status"),
}
_CONFLICT = {
    "ticker_cvm": "ticker",
    "companies": "codigo_cvm",
    "assets": "ticker",
    "historical_prices": "ticker, date",
    "historical_price_observations": "ticker, date, source, content_hash",
    "b3_cotacao_atual": "ticker",
    "income_statements": "ticker, period, year, quarter",
    "balance_sheets": "ticker, period, year, quarter",
    "cash_flow_statements": "ticker, period, year, quarter",
    "dividends": "ticker, event_date, type, amount",
    "macro_indicators": "indicator, date",
    "calculated_metrics": "ticker, period, year, quarter, metric_name",
    "fiis": "ticker",
    "fii_metrics_monthly": "ticker, ref_month",
    "fii_imoveis": "ticker, nome_imovel",
    "fii_metric_observations": "ticker, metric_name, reference_date, available_at, vintage, source",
    "fii_exposures": "ticker, exposure_type, exposure_name, reference_date, available_at, vintage, source",
    "cri_security_observations": "security_key, metric_name, reference_date, available_at, vintage, source",
    "fii_universe_history": "ticker, reference_date, available_at",
    "fii_score_snapshots": "ticker, reference_date, available_at, methodology_version",
}


# chaves naturais por tabela (para checagem de duplicidade pós-upsert)
_NATURAL_KEY = {
    "companies": ("codigo_cvm",),
    "assets": ("ticker",),
    "historical_prices": ("ticker", "date"),
    "historical_price_observations": ("ticker", "date", "source", "content_hash"),
    "b3_cotacao_atual": ("ticker",),
    "income_statements": ("ticker", "period", "year", "quarter"),
    "balance_sheets": ("ticker", "period", "year", "quarter"),
    "cash_flow_statements": ("ticker", "period", "year", "quarter"),
    "dividends": ("ticker", "event_date", "type", "amount"),
    "macro_indicators": ("indicator", "date"),
    "calculated_metrics": ("ticker", "period", "year", "quarter", "metric_name"),
    "ticker_cvm": ("ticker",),
    "fiis": ("ticker",),
    "fii_metrics_monthly": ("ticker", "ref_month"),
    "fii_imoveis": ("ticker", "nome_imovel"),
    "fii_metric_observations": ("ticker", "metric_name", "reference_date", "available_at", "vintage", "source"),
    "fii_exposures": ("ticker", "exposure_type", "exposure_name", "reference_date", "available_at", "vintage", "source"),
    "cri_security_observations": ("security_key", "metric_name", "reference_date",
                                  "available_at", "vintage", "source"),
    "fii_universe_history": ("ticker", "reference_date", "available_at"),
    "fii_score_snapshots": ("ticker", "reference_date", "available_at", "methodology_version"),
}


def market_table_stats(conn) -> dict:
    """Contagem e duplicidade (count - count distinct da chave) por tabela market.*."""
    out: dict[str, dict] = {}
    for table in ("companies", "assets", "historical_prices", "income_statements",
                  "balance_sheets", "cash_flow_statements", "dividends",
                  "calculated_metrics", "macro_indicators", "ticker_cvm",
                  "brapi_raw_payloads", "data_quality_logs"):
        try:
            total = conn.execute(text(f"SELECT count(*) FROM market.{table}")).scalar() or 0
        except Exception:
            out[table] = {"total": None, "duplicados": None}
            continue
        dups = None
        key = _NATURAL_KEY.get(table)
        if key:
            kcols = ", ".join(f'"{c}"' for c in key)
            try:
                distinct = conn.execute(text(
                    f"SELECT count(*) FROM (SELECT 1 FROM market.{table} GROUP BY {kcols}) s"
                )).scalar() or 0
                dups = int(total) - int(distinct)
            except Exception:
                dups = None
        out[table] = {"total": int(total), "duplicados": dups}
    return out


def schema_exists(conn) -> bool:
    return bool(conn.execute(text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name='market')"
    )).scalar())


def _row_key(table: str, row: dict):
    """Chave natural da linha (para dedup intra-lote). dividends usa event_date
    derivado = COALESCE(payment_date, ex_date) e amount ARREDONDADO à escala da
    coluna NUMERIC(18,6) — senão dois floats que arredondam ao mesmo valor viram
    a mesma chave no banco mas escapam do dedup, quebrando o ON CONFLICT."""
    if table == "dividends":
        amt = row.get("amount")
        try:
            amt = round(float(amt), 6)
        except (TypeError, ValueError):
            amt = None
        return (row.get("ticker"), row.get("payment_date") or row.get("ex_date"),
                row.get("type"), amt)
    key = _NATURAL_KEY.get(table)
    return tuple(row.get(c) for c in key) if key else None


def _dedup(table: str, rows: list[dict]) -> list[dict]:
    """Remove duplicatas pela chave natural dentro do lote (último vence).
    Evita o erro 'ON CONFLICT cannot affect row a second time' no execute_values."""
    if table not in _NATURAL_KEY and table != "dividends":
        return rows
    seen: dict = {}
    for r in rows:
        seen[_row_key(table, r)] = r
    return list(seen.values())


# cache de colunas existentes por tabela (1 consulta por processo) — permite
# que o código novo rode contra banco SEM a migração 019 aplicada: colunas
# ausentes no banco são simplesmente omitidas do INSERT em vez de quebrá-lo.
_DB_COLS_CACHE: dict[str, set[str]] = {}


def reset_db_cols_cache() -> None:
    """Invalida o cache de colunas — chamar no início de cada run do
    pipeline: a migração 019 pode ter sido aplicada com o processo vivo."""
    _DB_COLS_CACHE.clear()


def _db_cols(conn, table: str) -> set[str]:
    cached = _DB_COLS_CACHE.get(table)
    if cached is not None:
        return cached
    try:
        res = conn.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='market' AND table_name=:t"), {"t": table}).fetchall()
        cols = {r[0] for r in res}
    except Exception as exc:
        # Fix revisão 2026-07: NÃO cachear falha transitória — set() vazio
        # ficava para sempre e desativava o filtro exatamente no cenário
        # (banco sem a migração 019) para o qual ele existe. Sem cache,
        # a próxima chamada re-tenta a introspecção.
        logger.warning("_db_cols %s: introspecção falhou (%s) — sem filtro "
                       "nesta chamada, retry na próxima", table, str(exc)[:120])
        return set()
    _DB_COLS_CACHE[table] = cols
    return cols


_CHAVE_BARRA_AGREGADA = "_barra_agregada"  # = normalize.CHAVE_BARRA_AGREGADA
_PERIODOS_DA_VELA = ("week", "month", "quarter")


def _inicio_do_periodo(d: _date, periodo: str) -> _date:
    """Mesmo corte que o ``date_trunc`` do Postgres (semana começa na segunda)."""
    if periodo == "week":
        return _date.fromordinal(d.toordinal() - d.weekday())
    if periodo == "quarter":
        return d.replace(month=3 * ((d.month - 1) // 3) + 1, day=1)
    return d.replace(day=1)


def _sem_barra_que_pisa_no_diario(conn, rows: list[dict]) -> list[dict]:
    """Tira do lote de ``historical_prices`` a vela agregada que pisaria no diário.

    ``normalize.price_rows`` marca a vela agregada da brapi com o período que
    ela resume (a mensal vem datada no 1º dia útil, com o fechamento do fim do
    mês; a semanal, na segunda-feira). Ela só entra se o período DELA ainda
    não tem pregão em OUTRA data: período vazio recebe a vela (histórico só
    mensal continua inteiro, e o leitor faz ``resample("ME").last()``);
    período com a mesma vela gravada antes a atualiza (o mês corrente fecha);
    período com pregão diário em outra data fica como está. A comparação é
    por período, não por mês: duas velas semanais do mesmo mês são duas
    semanas e não travam a terceira (achado do Codex no #808). Limite: a
    tabela não diz se a linha da data da vela veio de vela ou de pregão;
    período só com ela recebe a vela (numa série diária completa, foi o único
    pregão do período e os números batem). A marca sai de todas as linhas —
    não é coluna. Ponto único: todo caminho que grava preço da brapi passa
    aqui (``ingest_ticker``, ``renormalize``, ``ingest_benchmark``,
    ``backfill_series``)."""
    marcadas = [r for r in rows if r.get(_CHAVE_BARRA_AGREGADA)]
    limpas = [{k: v for k, v in r.items() if k != _CHAVE_BARRA_AGREGADA}
              for r in rows]
    if not marcadas:
        return limpas
    def _dia(v):
        return v if isinstance(v, _date) else _date.fromisoformat(str(v)[:10])

    def _periodo(r):
        p = r.get(_CHAVE_BARRA_AGREGADA)
        return p if p in _PERIODOS_DA_VELA else "month"  # marca antiga (True)

    ocupados: dict[tuple, tuple] = {}
    for periodo in sorted({_periodo(r) for r in marcadas}):
        do_periodo = [r for r in marcadas if _periodo(r) == periodo]
        tickers = sorted({str(r["ticker"]) for r in do_periodo})
        ini = min(_inicio_do_periodo(_dia(r["date"]), periodo) for r in do_periodo)
        # `periodo` vem da lista fechada acima, nunca do payload
        res = conn.execute(text(
            f"SELECT ticker, date_trunc('{periodo}', date)::date AS inicio, "
            "       min(date) AS primeira, max(date) AS ultima "
            "FROM market.historical_prices "
            "WHERE ticker = ANY(:t) AND date >= :ini "
            "GROUP BY 1, 2"), {"t": tickers, "ini": ini})
        for t, inicio, p, u in res.fetchall():
            ocupados[(periodo, str(t), inicio)] = (p, u)
    saida: list[dict] = []
    puladas = 0
    for r, limpa in zip(rows, limpas):
        if r.get(_CHAVE_BARRA_AGREGADA):
            d = _dia(r["date"])
            periodo = _periodo(r)
            ja = ocupados.get((periodo, str(r["ticker"]),
                               _inicio_do_periodo(d, periodo)))
            if ja is not None and (ja[0] != d or ja[1] != d):
                puladas += 1
                continue
        saida.append(limpa)
    if puladas:
        logger.info("upsert historical_prices: %d vela(s) agregada(s) puladas "
                    "— o período já tem pregão diário", puladas)
    return saida


def _sem_copia_de_provento_conhecido(conn, rows: list[dict], hoje=None) -> list[dict]:
    """Tira do lote de ``dividends`` a cópia de um provento já gravado.

    Desde a coleta de 14/11/2026 a brapi devolve o provento antigo dividido
    pelos desdobramentos posteriores, sem aviso
    (``core.proventos_b3.CORTE_BASE_DE_HOJE``). Como o valor está na chave
    única, o novo entrava ao lado do velho e a soma contava o provento duas
    vezes: 12.928 linhas assim em 14/11. A regra é
    ``core.proventos_b3.copias_de_evento_conhecido``, a mesma da quarentena;
    a data-ex dentro de ``JANELA_CORRECAO_DIAS`` passa, porque ali o valor
    novo pode ser correção. O valor guardado é o primeiro que a tabela viu,
    na base da data. Ponto único: todo caminho que grava provento da brapi
    passa aqui (``ingest_ticker``, ``backfill_series`` e a ingestão de FII)."""
    from datetime import timedelta

    from core.proventos_b3 import JANELA_CORRECAO_DIAS, copias_de_evento_conhecido

    tickers = sorted({str(r.get("ticker") or "").strip().upper() for r in rows} - {""})
    if not tickers:
        return rows
    res = conn.execute(text(
        "SELECT ticker, type, ex_date, payment_date, amount "
        "FROM market.dividends WHERE ticker = ANY(:t)"), {"t": tickers})
    gravados = [dict(zip(("ticker", "type", "ex_date", "payment_date", "amount"), r))
                for r in res.fetchall()]
    if not gravados:
        return rows
    ex_ate = (hoje or _date.today()) - timedelta(days=JANELA_CORRECAO_DIAS)
    copia = copias_de_evento_conhecido(gravados, rows, ex_ate)
    puladas = sum(copia)
    if puladas:
        logger.info("upsert dividends: %d cópia(s) de provento já gravado "
                    "fora do lote (%s)", puladas, ", ".join(tickers[:5]))
    return [r for r, c in zip(rows, copia) if not c]


def _upsert(conn, table: str, rows: list[dict], page_size: int = 500) -> int:
    """
    UPSERT em LOTE via psycopg2.execute_values (centenas de linhas por statement,
    na mesma transação do SQLAlchemy). Deduplica por chave natural antes (chaves
    repetidas no mesmo lote quebram ON CONFLICT). Fallback só se execute_values
    não existir (ImportError) — erros de SQL reais propagam.

    Em ``historical_prices``, a vela agregada que pisaria num pregão diário
    sai antes (``_sem_barra_que_pisa_no_diario``); o retorno conta só as
    linhas enviadas ao banco.
    """
    if not rows:
        return 0
    if table == "historical_prices":
        rows = _sem_barra_que_pisa_no_diario(conn, rows)
        if not rows:
            return 0
    rows = _dedup(table, rows)
    if table == "dividends":
        rows = _sem_copia_de_provento_conhecido(conn, rows)
        if not rows:
            return 0
    cols = list(rows[0].keys())
    db_cols = _db_cols(conn, table)
    if db_cols:
        ausentes = [c for c in cols if c not in db_cols]
        if ausentes:
            logger.info("upsert %s: colunas %s ausentes no banco (migração "
                        "pendente?) — omitidas do INSERT", table, ausentes)
            cols = [c for c in cols if c in db_cols]
            if not cols:
                return 0
    collist = ", ".join(f'"{c}"' for c in cols)
    upd = _UPDATE_COLS[table]
    novos: dict[str, str] = {}  # coluna -> expressão do valor que o SET gravaria
    for c in upd:
        if c not in cols:
            continue
        if table == "assets" and c == "asset_type":
            # Não rebaixa uma classificação forte já confirmada por pipelines
            # especializados (FII/ETF/BDR) para inferências fracas de quote.
            novos[c] = ("CASE WHEN alvo.asset_type IN ('fii','etf','bdr') "
                        " AND EXCLUDED.asset_type IN ('stock','unit','other') "
                        "THEN alvo.asset_type ELSE EXCLUDED.asset_type END")
        else:
            novos[c] = f'EXCLUDED."{c}"'
    conflict = _CONFLICT[table]
    if novos:
        # Só reescreve a linha se algum valor mudaria. Sem o WHERE, cada
        # re-ingestão regravava a linha idêntica: 3,25 milhões de UPDATEs em
        # dividends e 718 mil em historical_prices, cada um deixando uma
        # tupla morta para o autovacuum num banco com teto de 500 MB.
        setlist = ", ".join(f'"{c}" = {e}' for c, e in novos.items())
        if table in _CARIMBA_UPDATED_AT and "updated_at" in db_cols:
            setlist += ', "updated_at" = now()'
        atuais = ", ".join(f'alvo."{c}"' for c in novos)
        action = (f"DO UPDATE SET {setlist} "
                  f"WHERE ({atuais}) IS DISTINCT FROM ({', '.join(novos.values())})")
    else:
        action = "DO NOTHING"

    vals = ", ".join(f":{c}" for c in cols)
    single_sql = (f'INSERT INTO market.{table} AS alvo ({collist}) VALUES ({vals}) '
                  f'ON CONFLICT ({conflict}) {action}')

    def _row_by_row():
        for r in rows:
            conn.execute(text(single_sql), r)

    try:
        from psycopg2.extras import execute_values
    except ImportError:  # lib ausente → linha-a-linha
        _row_by_row()
        return len(rows)

    batch_sql = (f'INSERT INTO market.{table} AS alvo ({collist}) VALUES %s '
                 f'ON CONFLICT ({conflict}) {action}')
    values = [tuple(r.get(c) for c in cols) for r in rows]
    sp = conn.begin_nested()  # SAVEPOINT: isola falha do lote
    try:
        cur = conn.connection.cursor()
        try:
            execute_values(cur, batch_sql, values, page_size=page_size)
        finally:
            cur.close()
        sp.commit()
    except Exception as exc:  # rede de segurança: duplicata intra-lote imprevista
        sp.rollback()
        logger.warning("upsert %s: lote falhou (%s) — fallback linha-a-linha",
                       table, str(exc)[:120])
        _row_by_row()
    return len(rows)


def apagar_composicao_omitida(conn, ticker: str, rows: list[dict]) -> int:
    """Apaga as linhas spot de ``acoes.METRICAS_DE_COMPOSICAO`` que ``rows``
    não trouxe. Só para o quote que tem a composição: nele, a ausência quer
    dizer que o valor não é derivável, e a linha antiga mentiria."""
    from data_pipeline.market import acoes as ac
    emitidas = {str(r.get("metric_name")) for r in rows or []
                if str(r.get("period")) == "spot"}
    faltam = [m for m in ac.METRICAS_DE_COMPOSICAO if m not in emitidas]
    if not faltam:
        return 0
    res = conn.execute(text(
        "DELETE FROM market.calculated_metrics "
        "WHERE ticker = :t AND period = 'spot' AND metric_name = ANY(:m)"),
        {"t": str(ticker).upper(), "m": faltam})
    return max(int(getattr(res, "rowcount", 0) or 0), 0)


def upsert(conn, table: str, rows: list[dict]) -> int:
    """Upsert genérico para uma tabela market.* conhecida."""
    if table not in _CONFLICT:
        raise ValueError(f"tabela desconhecida: {table}")
    return _upsert(conn, table, rows)


def upsert_por_colunas(conn, table: str, rows: list[dict]) -> int:
    """Upsert de linhas com chaves diferentes, um lote por conjunto de colunas.

    `_upsert` tira as colunas da primeira linha. Num lote heterogêneo, a linha
    que não trouxe uma coluna gravaria NULL nela, e a que trouxe uma coluna a
    mais a perderia. Aqui cada linha atualiza só o que trouxe, e um nulo
    explícito (chave presente, valor None) continua sendo gravado.
    """
    if table not in _CONFLICT:
        raise ValueError(f"tabela desconhecida: {table}")
    lotes: dict[tuple, list[dict]] = {}
    for r in rows:
        lotes.setdefault(tuple(sorted(r)), []).append(r)
    return sum(_upsert(conn, table, lote) for lote in lotes.values())


def _publicacao_cvm(conn, tickers: list[str]) -> dict[tuple[str, int], object]:
    """(ticker, exercício) -> quando a DFP daquele exercício foi protocolada.

    A-155. Tabela ausente devolve dicionário vazio: banco sem a migration 052
    continua operando com o proxy, e a qualidade declarada continua dizendo a
    verdade sobre ele.

    O ``JOIN`` passa por ``market.companies.codigo_cvm`` porque é o que amarra
    ticker a companhia na CVM. Uma companhia com várias classes (ON/PN/UNIT)
    recebe a mesma data nas três, e está certo: a DFP é da companhia.
    """
    if not tickers:
        return {}
    existe = conn.execute(text("""
        SELECT to_regclass('market.cvm_filing_publications') IS NOT NULL
    """)).scalar()
    if not existe:
        return {}
    linhas = conn.execute(text("""
        SELECT a.ticker, p.exercicio, p.disponivel_em
        FROM market.cvm_filing_publications p
        JOIN market.companies c ON c.codigo_cvm = p.codigo_cvm
        JOIN market.assets a ON a.company_id = c.id
        WHERE p.categoria = 'DFP' AND a.ticker = ANY(:tickers)
    """), {"tickers": tickers}).fetchall()
    return {(str(t), int(y)): d for t, y, d in linhas}


def append_metric_vintages(conn, rows: list[dict]) -> int:
    """Acrescenta versões imutáveis quando uma métrica efetivamente muda.

    Bancos sem a migration 021 continuam operando, mas retornam zero.

    Para demonstrações anuais há duas fontes de ``available_at``, e a ordem
    importa (A-155):

    1. ``market.cvm_filing_publications`` — o ``DT_RECEB`` da DFP, isto é o dia
       em que a companhia protocolou e o mercado passou a poder saber. É a
       única que sustenta backtest, e marca ``availability_quality`` como
       ``published_at``.
    2. o maior ``first_seen_at`` das três demonstrações do exercício — proxy do
       dia em que o ETL viu. Se o ETL rodou hoje, ele afirma que o balanço de
       2019 ficou disponível hoje. Serve de fallback, nunca de evidência.

    O fallback nunca contradiz a fonte 1 porque só é consultado quando ela não
    tem a linha; e a fonte 1 é usada mesmo quando é MAIS TARDIA que o proxy,
    que é o caso das reapresentações — adiantar a disponibilidade é justamente
    o erro que a validação PIT existe para pegar.
    """
    if not rows:
        return 0
    exists = conn.execute(text("""
        SELECT to_regclass('market.calculated_metric_vintages') IS NOT NULL
    """)).scalar()
    if not exists:
        return 0

    deduped = _dedup("calculated_metrics", rows)
    tickers = sorted({str(row.get("ticker") or "") for row in deduped})
    availability: dict[tuple[str, int], object] = {}
    if tickers:
        available_rows = conn.execute(text("""
            SELECT ticker, year, MAX(first_seen_at) AS available_at
            FROM (
                SELECT ticker, year, first_seen_at FROM market.income_statements
                 WHERE period='annual' AND ticker = ANY(:tickers)
                UNION ALL
                SELECT ticker, year, first_seen_at FROM market.balance_sheets
                 WHERE period='annual' AND ticker = ANY(:tickers)
                UNION ALL
                SELECT ticker, year, first_seen_at FROM market.cash_flow_statements
                 WHERE period='annual' AND ticker = ANY(:tickers)
            ) s
            GROUP BY ticker, year
        """), {"tickers": tickers}).fetchall()
        availability = {(str(t), int(y)): value for t, y, value in available_rows}

    publicacao = _publicacao_cvm(conn, tickers)

    has_cutover = conn.execute(text("""
        SELECT to_regclass('market.pipeline_cutovers') IS NOT NULL
    """)).scalar()
    cutoff = (
        conn.execute(text("""
            SELECT cutoff_at FROM market.pipeline_cutovers
            WHERE name='point_in_time_v1'
        """)).scalar()
        if has_cutover else None
    )
    incoming = []
    for row in deduped:
        ticker = str(row.get("ticker") or "")
        period = str(row.get("period") or "")
        year = int(row.get("year") or 0)
        publicado = publicacao.get((ticker, year)) if period == "annual" else None
        if publicado is not None:
            available_at, quality = publicado, "published_at"
        else:
            available_at = availability.get((ticker, year)) if period == "annual" else None
            quality = (
                "first_seen_proxy"
                if available_at is not None and cutoff is not None and available_at > cutoff
                else "migration_baseline"
            )
        incoming.append({
            **row,
            "quarter": int(row.get("quarter") or 0),
            "available_at": available_at.isoformat() if available_at else None,
            "availability_quality": quality,
        })

    result = conn.execute(text("""
        WITH incoming AS (
            SELECT *
            FROM jsonb_to_recordset(CAST(:payload AS jsonb)) AS i(
                ticker text, period text, year int, quarter int,
                metric_name text, metric_value numeric,
                calculation_method text, source text, confidence_score numeric,
                available_at timestamptz, availability_quality text
            )
        )
        INSERT INTO market.calculated_metric_vintages (
            ticker, period, year, quarter, metric_name, metric_value,
            calculation_method, source, confidence_score,
            available_at, availability_quality
        )
        SELECT i.ticker, i.period, i.year, i.quarter, i.metric_name,
               i.metric_value, i.calculation_method, i.source,
               i.confidence_score, COALESCE(i.available_at, NOW()),
               i.availability_quality
        FROM incoming i
        LEFT JOIN LATERAL (
            SELECT v.id, v.metric_value, v.calculation_method, v.confidence_score
            FROM market.calculated_metric_vintages v
            WHERE v.ticker=i.ticker AND v.period=i.period
              AND v.year=i.year AND v.quarter=i.quarter
              AND v.metric_name=i.metric_name
            ORDER BY v.recorded_at DESC, v.id DESC
            LIMIT 1
        ) latest ON TRUE
        WHERE latest.id IS NULL
           OR latest.metric_value IS DISTINCT FROM i.metric_value
           OR latest.calculation_method IS DISTINCT FROM i.calculation_method
           OR latest.confidence_score IS DISTINCT FROM i.confidence_score
    """), {
        "payload": json.dumps(incoming, ensure_ascii=False, default=str),
    })
    return max(int(result.rowcount or 0), 0)


def replace_metric_snapshot(
    conn,
    ticker: str,
    rows: list[dict],
    periods: tuple[str, ...] = ("ttm", "annual"),
) -> int:
    """Substitui atomicamente o snapshot calculado e remove métricas obsoletas.

    UPSERT isolado não remove valores que deixaram de ser calculáveis. Isso
    preservava valuations aproximados antigos mesmo depois de o ETL passar a
    exigir ações históricas confiáveis.
    """
    filtered = [
        row for row in rows
        if str(row.get("period") or "") in periods
    ]
    keys = [{
        "period": str(row.get("period") or ""),
        "year": int(row.get("year") or 0),
        "quarter": int(row.get("quarter") or 0),
        "metric_name": str(row.get("metric_name") or ""),
    } for row in filtered]
    payload = json.dumps(keys, ensure_ascii=False)
    result = conn.execute(text("""
        DELETE FROM market.calculated_metrics cm
        WHERE cm.ticker=:ticker
          AND cm.period = ANY(:periods)
          AND NOT EXISTS (
              SELECT 1
              FROM jsonb_to_recordset(CAST(:keys AS jsonb))
                   AS k(period text, year int, quarter int, metric_name text)
              WHERE k.period=cm.period AND k.year=cm.year
                AND k.quarter=cm.quarter AND k.metric_name=cm.metric_name
          )
    """), {
        "ticker": str(ticker).upper(),
        "periods": list(periods),
        "keys": payload,
    })
    upsert(conn, "calculated_metrics", filtered)
    return max(int(result.rowcount or 0), 0)


def save_raw_payload(conn, ticker, endpoint, payload, status="success", error=None, *,
                     request_params: dict | None = None,
                     response_headers: dict | None = None,
                     http_status: int | None = None,
                     collected_at=None,
                     source_published_at=None,
                     request_fingerprint: str | None = None,
                     source: str = "brapi.dev",
                     fetched_at=None) -> int | None:
    """Persiste payload bruto de forma idempotente e retorna sua proveniência.

    A mesma resposta para a mesma requisição reutiliza o id anterior. Uma
    resposta diferente cria nova versão e aponta para a anterior por
    ``supersedes_id``. Bancos sem a migration 024 usam o formato legado.

    Com ``BRAPI_RAW_ARQUIVO`` definido (os jobs do GitHub), NÃO toca o banco:
    acrescenta o registro ao arquivo (``brapi_raw_arquivo``) e devolve ``None``.
    ``scripts/importar_brapi_raw_actions.py`` repete esta mesma chamada no
    armazém, com ``fetched_at`` e ``collected_at`` da coleta.
    """
    from data_pipeline.market import brapi_raw_arquivo as _arquivo

    caminho = _arquivo.destino()
    if caminho is not None:
        _arquivo.acrescentar(caminho, _arquivo.registro(
            ticker=ticker, endpoint=endpoint, payload=payload, status=status,
            error=error, request_params=request_params,
            response_headers=response_headers, http_status=http_status,
            source=source, source_published_at=source_published_at,
            request_fingerprint=request_fingerprint, collected_at=collected_at))
        return None
    payload_text = (json.dumps(payload, ensure_ascii=False, default=str,
                               sort_keys=True, separators=(",", ":"))
                    if payload is not None else None)
    params_text = json.dumps(request_params or {}, ensure_ascii=False, default=str,
                             sort_keys=True, separators=(",", ":"))
    semantic_payload = dict(payload) if isinstance(payload, dict) else payload
    if isinstance(semantic_payload, dict):
        semantic_payload.pop("requestedAt", None)
        semantic_payload.pop("took", None)
        pagination = semantic_payload.get("pagination")
        if isinstance(pagination, dict):
            semantic_payload["pagination"] = {
                key: value for key, value in pagination.items()
                if key not in {"fetchedPages"}
            }
    semantic_text = (json.dumps(semantic_payload, ensure_ascii=False, default=str,
                                sort_keys=True, separators=(",", ":"))
                     if semantic_payload is not None else None)
    content_sha = hashlib.sha256(semantic_text.encode("utf-8")).hexdigest() if semantic_text else None
    fingerprint = request_fingerprint or hashlib.sha256(
        f"{endpoint}|{ticker or ''}|{params_text}".encode("utf-8")).hexdigest()
    db_cols = _db_cols(conn, "brapi_raw_payloads")
    if "content_sha256" not in db_cols:
        res = conn.execute(text("""
            INSERT INTO market.brapi_raw_payloads
              (ticker, endpoint, payload_json, source, request_status, error_message)
            VALUES (:tk, :ep, CAST(:pl AS jsonb), :source, :st, :err)
            RETURNING id
        """), {"tk": ticker, "ep": endpoint, "pl": payload_text,
        "st": status, "err": (str(error)[:500] if error else None),
        "source": source})
        value = res.scalar()
        return int(value) if value is not None else None

    if status == "success" and content_sha:
        existing = conn.execute(text("""
            SELECT id FROM market.brapi_raw_payloads
            WHERE endpoint=:ep AND request_fingerprint=:fp
              AND content_sha256=:sha AND request_status='success'
            ORDER BY id DESC LIMIT 1
        """), {"ep": endpoint, "fp": fingerprint, "sha": content_sha}).scalar()
        if existing is not None:
            return int(existing)
    previous = conn.execute(text("""
        SELECT id FROM market.brapi_raw_payloads
        WHERE endpoint=:ep AND request_fingerprint=:fp AND request_status='success'
        ORDER BY collected_at DESC NULLS LAST, id DESC LIMIT 1
    """), {"ep": endpoint, "fp": fingerprint}).scalar()
    res = conn.execute(text("""
        INSERT INTO market.brapi_raw_payloads (
          ticker, endpoint, payload_json, source, request_status, error_message,
          request_fingerprint, request_params_json, response_headers_json,
          content_sha256, http_status, source_published_at, collected_at,
          supersedes_id, revision_detected, fetched_at
        ) VALUES (
          :tk, :ep, CAST(:pl AS jsonb), :source, :st, :err,
          :fp, CAST(:params AS jsonb), CAST(:headers AS jsonb),
          :sha, :http, :published, COALESCE(:collected, now()), :previous,
          CASE WHEN :previous IS NULL THEN false ELSE true END,
          COALESCE(CAST(:fetched AS timestamptz), now())
        )
        ON CONFLICT DO NOTHING
        RETURNING id
    """), {
        "tk": ticker, "ep": endpoint, "pl": payload_text, "st": status,
        "err": (str(error)[:500] if error else None), "fp": fingerprint,
        "params": params_text,
        "headers": json.dumps(response_headers or {}, ensure_ascii=False, default=str),
        "sha": content_sha, "http": http_status, "published": source_published_at,
        "collected": collected_at, "previous": previous, "source": source,
        "fetched": fetched_at,
    })
    value = res.scalar()
    if value is not None:
        return int(value)
    if content_sha:
        value = conn.execute(text("""
            SELECT id FROM market.brapi_raw_payloads
            WHERE endpoint=:ep AND request_fingerprint=:fp AND content_sha256=:sha
            ORDER BY id DESC LIMIT 1
        """), {"ep": endpoint, "fp": fingerprint, "sha": content_sha}).scalar()
    return int(value) if value is not None else None


def record_lineage_for_raw_payload(conn, raw_payload_id: int | None) -> int:
    """Liga o payload às métricas e exposições materializadas por ele."""
    if raw_payload_id is None or not conn.execute(text(
            "SELECT to_regclass('market.fii_lineage_edges') IS NOT NULL")).scalar():
        return 0
    result = conn.execute(text("""
        WITH raw AS (
            SELECT CASE WHEN source='brapi.dev' THEN 'brapi_raw_payload'
                        ELSE 'source_raw_payload' END AS parent_type
            FROM market.brapi_raw_payloads WHERE id=:raw
        )
        INSERT INTO market.fii_lineage_edges
            (parent_type, parent_id, child_type, child_id, relation)
        SELECT raw.parent_type, CAST(:raw AS text), 'fii_metric_observation',
               CAST(id AS text), 'normalized_into'
        FROM market.fii_metric_observations CROSS JOIN raw WHERE raw_payload_id=:raw
        UNION ALL
        SELECT raw.parent_type, CAST(:raw AS text), 'fii_exposure',
               CAST(id AS text), 'normalized_into'
        FROM market.fii_exposures CROSS JOIN raw WHERE raw_payload_id=:raw
        ON CONFLICT DO NOTHING
    """), {"raw": int(raw_payload_id)})
    count = max(int(result.rowcount or 0), 0)
    historical_has_lineage = conn.execute(text("""
        SELECT EXISTS (
            SELECT 1 FROM information_schema.columns
            WHERE table_schema='market' AND table_name='historical_prices'
              AND column_name='raw_payload_id'
        )
    """)).scalar()
    if historical_has_lineage:
        extra = conn.execute(text("""
            INSERT INTO market.fii_lineage_edges
                (parent_type, parent_id, child_type, child_id, relation)
            SELECT CASE WHEN p.source='brapi.dev' THEN 'brapi_raw_payload'
                        ELSE 'source_raw_payload' END,
                   CAST(:raw AS text), 'historical_price',
                   CAST(h.id AS text), 'normalized_into'
            FROM market.historical_price_observations h
            JOIN market.brapi_raw_payloads p ON p.id=h.raw_payload_id
            WHERE h.raw_payload_id=:raw
            ON CONFLICT DO NOTHING
        """), {"raw": int(raw_payload_id)})
        count += max(int(extra.rowcount or 0), 0)
    if conn.execute(text(
            "SELECT to_regclass('market.cri_security_observations') IS NOT NULL")).scalar():
        extra = conn.execute(text("""
            INSERT INTO market.fii_lineage_edges
                (parent_type, parent_id, child_type, child_id, relation)
            SELECT CASE WHEN p.source='brapi.dev' THEN 'brapi_raw_payload'
                        ELSE 'source_raw_payload' END,
                   CAST(:raw AS text), 'cri_security_observation',
                   CAST(o.id AS text), 'normalized_into'
            FROM market.cri_security_observations o
            JOIN market.brapi_raw_payloads p ON p.id=o.raw_payload_id
            WHERE o.raw_payload_id=:raw
            ON CONFLICT DO NOTHING
        """), {"raw": int(raw_payload_id)})
        count += max(int(extra.rowcount or 0), 0)
    return count


def _normalize_quality_severity(severity: str) -> str:
    normalized = str(severity).strip().lower()
    normalized = _QUALITY_SEVERITY_ALIASES.get(normalized, normalized)
    if normalized not in _QUALITY_SEVERITIES:
        allowed = ", ".join(sorted(_QUALITY_SEVERITIES))
        raise ValueError(f"severity invalida: {severity!r}; use {allowed}")
    return normalized


def log_quality(conn, *, ticker=None, table_name, field_name=None, issue_type,
                old_value=None, new_value=None, severity="info", source="brapi.dev") -> None:
    normalized_severity = _normalize_quality_severity(severity)
    conn.execute(text("""
        INSERT INTO market.data_quality_logs
          (ticker, table_name, field_name, issue_type, old_value, new_value, severity, source)
        VALUES (:tk, :tb, :fn, :it, :ov, :nv, :sev, :src)
    """), {"tk": ticker, "tb": table_name, "fn": field_name, "it": issue_type,
           "ov": (str(old_value)[:200] if old_value is not None else None),
           "nv": (str(new_value)[:200] if new_value is not None else None),
           "sev": normalized_severity, "src": source})


def company_id_by_codigo(conn, codigo_cvm: int) -> int | None:
    if codigo_cvm is None:
        return None
    return conn.execute(text(
        "SELECT id FROM market.companies WHERE codigo_cvm = :c"), {"c": int(codigo_cvm)}).scalar()


def load_cvm_to_ticker(conn) -> dict[str, int]:
    """
    Mapa ticker->codigo_cvm. Fonte primária: public.cvm_to_ticker (colunas
    "Ticker"/"CVM"); reforçado por public.docs_corporativos (codigo_cvm,ticker)
    para maximizar a cobertura de empresas.
    """
    out: dict[str, int] = {}
    try:  # fonte primária: market.ticker_cvm (CVM cad+FCA, muitos tickers/empresa)
        rows = conn.execute(text("SELECT ticker, codigo_cvm FROM market.ticker_cvm")).fetchall()
        for t, c in rows:
            if t and c is not None:
                out[str(t).upper().replace(".SA", "")] = int(c)
    except Exception:
        pass
    try:  # legado (não sobrescreve o primário)
        rows = conn.execute(text('SELECT "Ticker", "CVM" FROM public.cvm_to_ticker')).fetchall()
        for t, c in rows:
            if t and c is not None:
                out.setdefault(str(t).upper().replace(".SA", ""), int(c))
    except Exception as exc:
        logger.warning("load_cvm_to_ticker (cvm_to_ticker): %s", exc)
    try:
        rows = conn.execute(text(
            "SELECT DISTINCT ticker, codigo_cvm FROM public.docs_corporativos "
            "WHERE codigo_cvm IS NOT NULL AND ticker IS NOT NULL"
        )).fetchall()
        for t, c in rows:
            out.setdefault(str(t).upper().replace(".SA", ""), int(c))
    except Exception:
        pass
    return out
