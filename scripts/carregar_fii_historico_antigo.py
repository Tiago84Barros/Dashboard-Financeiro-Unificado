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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


log = logging.getLogger("carregar_fii_historico_antigo")


def _engine_do_armazem_local():
    """Engine criada direto da URL do armazem local, nunca do Supabase.

    Nao passa por ``core.config`` nem por ``get_engine()``: ``_get_secret`` da
    prioridade ao ``st.secrets`` (``.streamlit/secrets.toml``) sobre o ambiente,
    entao redefinir variaveis de ambiente nao garante o destino. O host e
    conferido na engine ja criada (o destino efetivo), antes de qualquer escrita.
    """
    from sqlalchemy import create_engine

    from core.destino_local import DestinoRemotoRecusado, exigir_local

    url = os.getenv("WAREHOUSE_DB_URL", "").strip()
    if not url:
        from scripts.publish_fii_selection_from_local import _warehouse_url

        url = _warehouse_url()
    engine = create_engine(url.replace("postgresql://", "postgresql+psycopg2://", 1))
    try:
        # Guarda unica do projeto: confere host, ?host= e ?hostaddr= da URL.
        exigir_local(engine, o_que="a carga do COTAHIST de FII")
    except DestinoRemotoRecusado as exc:
        engine.dispose()
        raise SystemExit(f"recusado: {exc}") from exc
    return engine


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
    from data_pipeline.market import fii_b3_history as hist

    if not args.apply:
        simular(hist, args.de, args.ate)
        print("Simulacao: nada gravado. Use --apply para gravar no armazem local.")
        return 0
    rep = hist.ingest_b3_history(first_year=args.de, last_year=args.ate,
                                 engine=_engine_do_armazem_local())
    print(rep)
    return 0 if rep.get("status") != "failed" and not rep.get("errors") else 1


if __name__ == "__main__":
    raise SystemExit(main())
