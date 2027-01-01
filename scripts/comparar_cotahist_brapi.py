"""Mede a serie da Brapi contra o COTAHIST oficial da B3, no armazem local.

So leitura. Le `market.historical_prices` (linhas `brapi%`) e o COTAHIST
(`market.b3_security_history` de 2010 em diante, `..._pre2010` antes disso e
`market.fii_b3_security_history` para os FIIs).
O armazem guarda uma copia da serie Brapi que a nuvem tem; por isso a
comparacao roda aqui, sem tocar no Supabase.

Uso
---
    python scripts/comparar_cotahist_brapi.py
    python scripts/comparar_cotahist_brapi.py --saida relatorio.json

Logica da comparacao: `data_pipeline/market/comparacao_cotahist_brapi.py`.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_pipeline.market.comparacao_cotahist_brapi import comparar  # noqa: E402
from scripts.construir_memoria_mercado import warehouse_url  # noqa: E402

_BRAPI = text("""
    SELECT ticker, date, close, adjusted_close, volume, source, availability_quality
      FROM market.historical_prices
     WHERE source LIKE 'brapi%'
""")

_COTAHIST = text("""
    SELECT ticker, trade_date, close_unitario, quantity
      FROM market.b3_security_history
     WHERE ticker = ANY(:tickers)
    UNION ALL
    SELECT coalesce(ticker_equivalente_inferido, ticker), trade_date,
           close_unitario_brl, quantity
      FROM market.b3_security_history_pre2010
     WHERE coalesce(ticker_equivalente_inferido, ticker) = ANY(:tickers)
    UNION ALL
    -- FII: cotado por cota, sem fator de cotacao na tabela.
    SELECT ticker, trade_date, close, quantity
      FROM market.fii_b3_security_history
     WHERE ticker = ANY(:tickers)
""")

_INVENTARIO = text("""
    SELECT 'b3_security_history' AS tabela, count(*) AS linhas,
           count(DISTINCT ticker) AS tickers, count(DISTINCT trade_date) AS pregoes,
           min(trade_date)::text AS de, max(trade_date)::text AS ate,
           min(collected_at)::text AS coletado_de, max(collected_at)::text AS coletado_ate,
           count(DISTINCT archive_sha256) AS arquivos,
           pg_size_pretty(pg_total_relation_size('market.b3_security_history')) AS tamanho
      FROM market.b3_security_history
    UNION ALL
    SELECT 'b3_security_history_pre2010', count(*), count(DISTINCT ticker),
           count(DISTINCT trade_date), min(trade_date)::text, max(trade_date)::text,
           min(collected_at)::text, max(collected_at)::text,
           count(DISTINCT archive_sha256),
           pg_size_pretty(pg_total_relation_size('market.b3_security_history_pre2010'))
      FROM market.b3_security_history_pre2010
    UNION ALL
    SELECT 'fii_b3_security_history', count(*), count(DISTINCT ticker),
           count(DISTINCT trade_date), min(trade_date)::text, max(trade_date)::text,
           min(collected_at)::text, max(collected_at)::text,
           count(DISTINCT archive_sha256),
           pg_size_pretty(pg_total_relation_size('market.fii_b3_security_history'))
      FROM market.fii_b3_security_history
""")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida", type=Path, default=None,
                        help="grava o relatorio JSON neste arquivo")
    args = parser.parse_args()

    engine = create_engine(warehouse_url(), pool_pre_ping=True)
    with engine.connect() as conn:
        inventario = [dict(r) for r in conn.execute(_INVENTARIO).mappings()]
        brapi = pd.read_sql(_BRAPI, conn)
        tickers = sorted(brapi["ticker"].dropna().unique().tolist())
        cotahist = pd.read_sql(_COTAHIST, conn, params={"tickers": tickers})

    relatorio = {
        "medido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "cotahist_no_armazem": inventario,
        **comparar(brapi, cotahist),
    }
    saida = json.dumps(relatorio, ensure_ascii=False, indent=2, default=str)
    if args.saida:
        args.saida.write_text(saida, encoding="utf-8")
    print(saida)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
