"""Ingere o COTAHIST de 1986 a 2009 NO ARMAZEM LOCAL, em tabela propria.

Motivo, moedas e limites: `data_pipeline/market/b3_precos_historico.py`.

Uso
---
    python scripts/ingerir_precos_b3_historico.py                  # simula
    python scripts/ingerir_precos_b3_historico.py --apply          # grava
    python scripts/ingerir_precos_b3_historico.py --apply --anos 1994-1999

Sem `--cache-apenas` o ZIP que faltar no cache e baixado da B3 (arquivo
publico, sem login). Nada vai para o Supabase: o destino e recusado se nao for
o armazem local.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_pipeline.market import b3_cotahist  # noqa: E402
from data_pipeline.market import b3_precos_historico as historico
from data_pipeline.market.fii_b3_history import CACHE_ROOT  # noqa: E402
from scripts.construir_memoria_mercado import warehouse_url  # noqa: E402

logger = logging.getLogger("b3.precos.historico")


def _anos(bruto: str | None) -> range:
    if not bruto:
        return range(historico.PRIMEIRO_ANO, historico.ULTIMO_ANO + 1)
    if "-" in bruto:
        inicio, fim = bruto.split("-", 1)
        return range(int(inicio), int(fim) + 1)
    return range(int(bruto), int(bruto) + 1)


def simular(anos: range) -> dict:
    relatorio = {"anos": [], "linhas": 0, "ausentes": []}
    for ano in anos:
        caminho = CACHE_ROOT / f"COTAHIST_A{ano}.ZIP"
        if not caminho.exists():
            relatorio["ausentes"].append(ano)
            continue
        linhas = historico.preparar(b3_cotahist.ler_linhas(caminho.read_bytes()))
        relatorio["anos"].append({
            "ano": ano, "linhas": len(linhas),
            "tickers": len({linha["ticker"] for linha in linhas}),
            "pregoes": len({linha["trade_date"] for linha in linhas}),
            "moedas": sorted({linha["moeda"] for linha in linhas}),
            "repetidos": len(historico.duplicados(linhas)),
            "sem_equivalente": sum(1 for linha in linhas
                                   if linha["ticker_equivalente_inferido"] is None
                                   and " " in linha["ticker"].strip()),
        })
        relatorio["linhas"] += len(linhas)
    return relatorio


def main() -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="grava de fato; sem isso apenas simula")
    parser.add_argument("--anos", default=None,
                        help="ano unico (1994) ou intervalo (1986-2009)")
    parser.add_argument("--cache-apenas", action="store_true",
                        help="usa so os ZIPs ja baixados, sem tocar a rede")
    args = parser.parse_args()
    anos = _anos(args.anos)
    if not args.apply:
        logger.info("SIMULACAO (nada gravado): %s",
                    json.dumps(simular(anos), ensure_ascii=False, sort_keys=True))
        return 0

    engine = create_engine(warehouse_url(), pool_pre_ping=True)
    historico.exigir_local(engine)
    relatorio = historico.ingerir(engine, anos=anos, cache_apenas=args.cache_apenas)
    with engine.connect() as conn:
        relatorio["no_armazem"] = dict(conn.execute(text("""
            SELECT count(*) AS linhas, count(DISTINCT trade_date) AS pregoes,
                   count(DISTINCT ticker) AS tickers,
                   min(trade_date)::text AS de, max(trade_date)::text AS ate
              FROM market.b3_security_history_pre2010
        """)).mappings().one())
    logger.info("%s", json.dumps(relatorio, ensure_ascii=False,
                                 sort_keys=True, default=str))
    return 0 if relatorio["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
