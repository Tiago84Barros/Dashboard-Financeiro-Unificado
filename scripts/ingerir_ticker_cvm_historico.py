"""Grava no ARMAZEM LOCAL o mapa ticker -> codigo_cvm de cada ano do FCA.

Motivo, colunas e limites: `data_pipeline/market/ticker_cvm_historico.py`.

Uso
---
    python scripts/ingerir_ticker_cvm_historico.py                 # simula 2018-2026
    python scripts/ingerir_ticker_cvm_historico.py --apply         # grava
    python scripts/ingerir_ticker_cvm_historico.py --apply --anos 2020-2022

Le o FCA e o cadastro do cache (`data/cache/cvm`, no checkout ou acima dele) e
baixa da CVM o que faltar (dados abertos, sem login). Antes de gravar mede o
espaco livre em C: e para se houver menos de 4 GB. Nada vai para o Supabase: o
destino e recusado se nao for o armazem local. `market.ticker_cvm` nao e tocada.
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

from core import cvm_cadastro as cad  # noqa: E402
from data_pipeline.market import ticker_cvm_historico as th  # noqa: E402
from scripts.construir_memoria_mercado import warehouse_url  # noqa: E402

logger = logging.getLogger("cvm.ticker.historico")

PISO_DISCO_GB = 4.0


def _anos(bruto: str | None) -> range:
    if not bruto:
        return range(th.ANO_MIN, datetime.now().year + 1)
    if "-" in bruto:
        a, b = bruto.split("-", 1)
        return range(int(a), int(b) + 1)
    return range(int(bruto), int(bruto) + 1)


def pastas_de_cache() -> list[Path]:
    """`data/cache/cvm` neste checkout e em cada pasta acima (worktree)."""
    aqui = Path(__file__).resolve()
    return [p / "data" / "cache" / "cvm" for p in aqui.parents]


def achar(nome: str, pastas: list[Path]) -> Path | None:
    for p in pastas:
        f = p / nome
        if f.is_file():
            return f
    return None


def guardar(conteudo: bytes, nome: str, pastas: list[Path]) -> None:
    """Grava a copia baixada na primeira pasta de cache que ja existe."""
    destino = next((p for p in pastas if p.exists()), pastas[0])
    alvo = destino / nome
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_bytes(conteudo)


def livre_gb(caminho: Path) -> float:
    return shutil.disk_usage(caminho).free / 1e9


def resumo_do_armazem(engine) -> dict | None:
    """Contagens da tabela; ``None`` se ela ainda não existe (armazém novo, cache vazio)."""
    with engine.connect() as conn:
        if conn.execute(text("SELECT to_regclass(:t)"), {"t": th.TABELA}).scalar() is None:
            return None
        return dict(conn.execute(text(f"""
            SELECT count(*) AS linhas, count(DISTINCT ticker) AS tickers,
                   count(DISTINCT codigo_cvm) AS empresas,
                   min(ano_fca) AS de, max(ano_fca) AS ate,
                   pg_size_pretty(pg_total_relation_size('{th.TABELA}')) AS tamanho
              FROM {th.TABELA}
        """)).mappings().one())


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true", help="grava; sem isso apenas simula")
    ap.add_argument("--anos", default=None, help="ano (2020) ou intervalo (2018-2026)")
    ap.add_argument("--cache-apenas", action="store_true", help="nao baixa nada")
    args = ap.parse_args()

    raiz_disco = Path(sys.executable).anchor or "."
    livre = livre_gb(Path(raiz_disco))
    logger.info("espaco livre no disco: %.1f GB", livre)
    if args.apply and livre < PISO_DISCO_GB:
        logger.error("menos de %.0f GB livres: carga interrompida (nada apagado)", PISO_DISCO_GB)
        return 2

    engine = create_engine(warehouse_url(), pool_pre_ping=True) if args.apply else None
    if engine is not None:
        from data_pipeline.market.b3_precos import exigir_local
        exigir_local(engine)

    pastas = pastas_de_cache()
    f_cad = achar("cad_cia_aberta.csv", pastas)
    cad_bytes = f_cad.read_bytes() if f_cad else None
    if cad_bytes is None and not args.cache_apenas:
        cad_bytes = cad.fetch_cad()
        if cad_bytes:
            guardar(cad_bytes, "cad_cia_aberta.csv", pastas)
    if not cad_bytes:
        logger.error("cadastro da CVM indisponivel (cache vazio%s)",
                     "" if args.cache_apenas else " e download falhou")
        return 2
    cadastro = cad.parse_cad(cad_bytes)
    cad_sha = th.sha256(cad_bytes)

    total = {"anos": [], "linhas": 0, "ausentes": []}
    for ano in _anos(args.anos):
        if ano < th.ANO_MIN:
            logger.warning("%s: o FCA anterior a %s nao traz Codigo_Negociacao; ignorado",
                           ano, th.ANO_MIN)
            continue
        f = achar(f"fca/fca_valmob_{ano}.csv", pastas)
        conteudo = f.read_bytes() if f else None
        if conteudo is None:
            if args.cache_apenas:
                total["ausentes"].append(ano)
                continue
            if livre_gb(Path(raiz_disco)) < PISO_DISCO_GB:
                logger.error("pouco espaco livre antes de baixar %s: parando (nada apagado)", ano)
                return 2
            conteudo = cad.fetch_fca_valmob(ano)
            if not conteudo:
                total["ausentes"].append(ano)
                continue
            guardar(conteudo, f"fca/fca_valmob_{ano}.csv", pastas)
        if engine is not None and livre_gb(Path(raiz_disco)) < PISO_DISCO_GB:
            logger.error("pouco espaco livre antes de gravar %s: parando (nada apagado)", ano)
            return 2
        if engine is None:
            linhas, sobras = th.linhas_do_ano(
                conteudo, cadastro, ano, url=cad.FCA_ZIP.format(year=ano),
                cad_sha=cad_sha, coletado=datetime.now(timezone.utc))
            rel = {"ano": ano, "linhas": len(linhas), **sobras}
        else:
            rel = th.ingerir_ano(engine, ano, conteudo, cadastro, cad_sha=cad_sha)
        total["anos"].append(rel)
        total["linhas"] += rel["linhas"]
        logger.info("%s", json.dumps(rel, ensure_ascii=False, sort_keys=True))
    if engine is not None:
        total["no_armazem"] = resumo_do_armazem(engine)
    logger.info("%s", json.dumps(total, ensure_ascii=False, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
