"""Carrega no armazem LOCAL o preco diario de FII de anos antigos (COTAHIST, BDI 12).

Fonte: COTAHIST anual da B3 (oficial, aberto, sem login). Grava so em
`market.fii_b3_security_history` do armazem local (Docker `dfu_warehouse`),
com fonte, URL, data de coleta e hash do ZIP em cada linha. Nada vai ao Supabase.

Simula por omissao (le o ZIP e conta, sem gravar). `--apply` grava.

    python scripts/carregar_fii_historico_antigo.py --de 2002 --ate 2009
    python scripts/carregar_fii_historico_antigo.py --de 2002 --ate 2009 --apply
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


log = logging.getLogger("carregar_fii_historico_antigo")


def _apontar_para_armazem_local() -> str:
    """Aponta o banco do processo para o armazem local, nunca para o Supabase.

    O ``ingest_b3_history`` grava no ``get_engine()``, que na producao e o
    Supabase. Esta carga e so local: o ambiente e redefinido antes de importar
    ``core.config`` e o script recusa qualquer destino que nao seja localhost.
    """
    url = os.getenv("WAREHOUSE_DB_URL", "").strip()
    if not url:
        from scripts.publish_fii_selection_from_local import _warehouse_url

        url = _warehouse_url()
    host = (urlparse(url).hostname or "").lower()
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit(f"recusado: destino {host!r} nao e o armazem local")
    for chave in ("SUPABASE_UNIFICADO_URL", "DATABASE_URL", "SUPABASE_DB_URL"):
        os.environ[chave] = url
    return url


def simular(hist, de: int, ate: int) -> None:
    for ano in range(de, ate + 1):
        conteudo, url, _ = hist.fetch_year(ano)
        linhas = hist.parse_cotahist(conteudo)
        validas = [r for r in linhas if r.get("close") and r["close"] > 0]
        print(f"{ano}: {len(linhas)} linhas, {len(validas)} com fechamento, "
              f"{len({r['ticker'] for r in linhas})} codigos ({url})")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--de", type=int, required=True)
    ap.add_argument("--ate", type=int, required=True)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.de < 2002 or args.ate < args.de:
        ap.error("faixa invalida: antes de 2002 nao ha FII sob BDI 12")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    _apontar_para_armazem_local()
    from data_pipeline.market import fii_b3_history as hist

    if not args.apply:
        simular(hist, args.de, args.ate)
        print("Simulacao: nada gravado. Use --apply para gravar no armazem local.")
        return 0
    rep = hist.ingest_b3_history(first_year=args.de, last_year=args.ate)
    print(rep)
    return 0 if rep.get("status") != "failed" and not rep.get("errors") else 1


if __name__ == "__main__":
    raise SystemExit(main())
