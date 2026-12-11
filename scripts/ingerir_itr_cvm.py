"""Ingere o ITR (trimestral) da CVM NO ARMAZEM LOCAL, em tabela propria.

Motivo, colunas e limites: `data_pipeline/market/cvm_itr_trimestral.py`.

Uso
---
    python scripts/ingerir_itr_cvm.py                      # simula 2011-2025
    python scripts/ingerir_itr_cvm.py --apply              # grava
    python scripts/ingerir_itr_cvm.py --apply --anos 2015-2020

Le o ZIP do cache (`data/cache/cvm/itr`, no checkout ou acima dele) e baixa da
CVM o que faltar (dados abertos, sem login). Antes de gravar mede o espaco livre
em C: e para se houver menos de 4 GB. Nada vai para o Supabase: o destino e
recusado se nao for o armazem local.
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_pipeline.market import cvm_itr_trimestral as itr  # noqa: E402
from scripts.construir_memoria_mercado import warehouse_url  # noqa: E402

logger = logging.getLogger("cvm.itr.anual")

PISO_DISCO_GB = 4.0


def _anos(bruto: str | None) -> range:
    if not bruto:
        return range(itr.ANO_MIN, 2027)
    if "-" in bruto:
        a, b = bruto.split("-", 1)
        return range(int(a), int(b) + 1)
    return range(int(bruto), int(bruto) + 1)


def pastas_de_cache() -> list[Path]:
    """`data/cache/cvm/itr` neste checkout e em cada pasta acima (worktree)."""
    aqui = Path(__file__).resolve()
    return [p / "data" / "cache" / "cvm" / "itr" for p in aqui.parents]


def livre_gb(caminho: Path) -> float:
    return shutil.disk_usage(caminho).free / 1e9


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="grava; sem isso apenas simula")
    ap.add_argument("--anos", default=None, help="ano (2015) ou intervalo (2011-2025)")
    ap.add_argument("--cache-apenas", action="store_true", help="nao baixa nada")
    ap.add_argument("--atualizar", action="store_true",
                    help="baixa de novo o ZIP de cada ano, mesmo com copia em cache "
                         "(o ano corrente ganha trimestres novos; a CVM tambem reapresenta)")
    args = ap.parse_args()
    if args.atualizar and args.cache_apenas:
        ap.error("--atualizar baixa da CVM; nao combina com --cache-apenas")

    livre = livre_gb(Path(sys.executable).anchor or ".")
    logger.info("espaco livre no disco: %.1f GB", livre)
    if args.apply and livre < PISO_DISCO_GB:
        logger.error("menos de %.0f GB livres: carga interrompida (nada apagado)", PISO_DISCO_GB)
        return 2

    engine = create_engine(warehouse_url(), pool_pre_ping=True) if args.apply else None
    if engine is not None:
        from data_pipeline.market.b3_precos import exigir_local
        exigir_local(engine)
    pastas = pastas_de_cache()
    total = {"anos": [], "linhas": 0, "ausentes": []}
    for ano in _anos(args.anos):
        zb = None if args.atualizar else itr.achar_zip(ano, pastas)
        if zb is None:
            if args.cache_apenas:
                total["ausentes"].append(ano)
                continue
            livre = livre_gb(Path(sys.executable).anchor or ".")
            if livre < PISO_DISCO_GB:
                logger.error("%.1f GB livres antes de baixar %s: parando (nada apagado)", livre, ano)
                return 2
            zb = itr.baixar_zip(ano)
            destino = pastas[0]
            # onde a copia antiga ja mora (assim ela e substituida, nao sombreada);
            # senao, a primeira pasta de cache que ja existe
            for p in pastas:
                if (p / f"itr_cia_aberta_{ano}.zip").exists():
                    destino = p
                    break
            else:
                for p in pastas:
                    if p.parent.exists():
                        destino = p
                        break
            destino.mkdir(parents=True, exist_ok=True)
            (destino / f"itr_cia_aberta_{ano}.zip").write_bytes(zb)
        if engine is not None:
            livre = livre_gb(Path(sys.executable).anchor or ".")
            if livre < PISO_DISCO_GB:   # vale tambem para ZIP em cache e apos cada carga
                logger.error("%.1f GB livres antes de gravar %s: parando (nada apagado)", livre, ano)
                return 2
        if engine is None:
            rel = {"ano": ano, "linhas": len(itr.linhas_do_ano(
                zb, ano, url=itr.ITR_URL.format(ano=ano),
                coletado=datetime.now(timezone.utc)))}
        else:
            rel = itr.ingerir_ano(engine, ano, zb)
        total["anos"].append(rel)
        total["linhas"] += rel["linhas"]
        logger.info("%s", json.dumps(rel, ensure_ascii=False, sort_keys=True))
    if engine is not None:
        with engine.connect() as conn:
            total["no_armazem"] = dict(conn.execute(text(f"""
                SELECT count(*) AS linhas, count(DISTINCT cd_cvm) AS empresas,
                       min(year) AS de, max(year) AS ate,
                       pg_size_pretty(pg_total_relation_size('{itr.TABELA}')) AS tamanho
                  FROM {itr.TABELA}
            """)).mappings().one())
    logger.info("%s", json.dumps(total, ensure_ascii=False, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
