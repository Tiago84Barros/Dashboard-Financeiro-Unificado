"""Confere se o armazém restaurado tem tudo o que o de origem tinha.

Só lê. Tira um retrato (linhas por tabela, índices, sequências e extensões) em
cada máquina e compara os dois. ``pg_restore`` pode terminar com avisos e
deixar tabela vazia; contar é o que prova que não deixou.

Uso:
    python scripts/conferir_migracao_armazem.py retratar origem.json
    python scripts/conferir_migracao_armazem.py retratar destino.json
    python scripts/conferir_migracao_armazem.py comparar origem.json destino.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BANCOS = ("postgres", "noticias", "macro_staging")

_TABELAS = """
SELECT schemaname, tablename FROM pg_tables
 WHERE schemaname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1, 2
"""
_INDICES = """
SELECT schemaname || '.' || indexname FROM pg_indexes
 WHERE schemaname NOT IN ('pg_catalog', 'information_schema') ORDER BY 1
"""
_SEQUENCIAS = "SELECT schemaname || '.' || sequencename, last_value FROM pg_sequences"
_EXTENSOES = "SELECT extname FROM pg_extension ORDER BY 1"


def retratar(url: str) -> dict:
    """Retrato de um banco: contagens exatas, sem nenhum valor de linha."""
    engine = create_engine(url)
    citar = engine.dialect.identifier_preparer.quote
    try:
        with engine.connect() as con:
            con.execute(text("SET TRANSACTION READ ONLY"))
            linhas = {}
            for esquema, tabela in con.execute(text(_TABELAS)).all():
                alvo = f"{citar(esquema)}.{citar(tabela)}"
                linhas[f"{esquema}.{tabela}"] = con.execute(
                    text(f"SELECT count(*) FROM {alvo}")).scalar_one()
            return {
                "linhas": linhas,
                "indices": [r[0] for r in con.execute(text(_INDICES))],
                "sequencias": {r[0]: r[1] for r in con.execute(text(_SEQUENCIAS))},
                "extensoes": [r[0] for r in con.execute(text(_EXTENSOES))],
            }
    finally:
        engine.dispose()


def comparar(origem: dict, destino: dict) -> list[str]:
    """Diferenças, em texto. Lista vazia = cópia fiel."""
    achados = []
    for banco, antes in origem.items():
        depois = destino.get(banco)
        if depois is None:
            achados.append(f"{banco}: banco ausente no destino")
            continue
        for campo in ("linhas", "sequencias"):
            for nome in sorted(antes[campo].keys() | depois[campo].keys()):
                a = antes[campo].get(nome, "ausente")
                d = depois[campo].get(nome, "ausente")
                if a != d:
                    achados.append(f"{banco}: {campo} de {nome}: {a} -> {d}")
        for campo in ("indices", "extensoes"):
            for nome in sorted(set(antes[campo]) - set(depois[campo])):
                achados.append(f"{banco}: {campo}: falta {nome}")
    return achados


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="acao", required=True)
    r = sub.add_parser("retratar")
    r.add_argument("saida", type=Path)
    c = sub.add_parser("comparar")
    c.add_argument("origem", type=Path)
    c.add_argument("destino", type=Path)
    args = p.parse_args(argv)

    if args.acao == "retratar":
        from scripts.publish_fii_selection_from_local import _warehouse_url

        base = make_url(_warehouse_url())
        retrato = {
            banco: retratar(base.set(database=banco).render_as_string(hide_password=False))
            for banco in BANCOS
        }
        args.saida.write_text(json.dumps(retrato, indent=1), encoding="utf-8")
        for banco, r_ in retrato.items():
            print(f"{banco}: {len(r_['linhas'])} tabelas, "
                  f"{sum(r_['linhas'].values())} linhas, {len(r_['indices'])} indices")
        return 0

    achados = comparar(json.loads(args.origem.read_text(encoding="utf-8")),
                       json.loads(args.destino.read_text(encoding="utf-8")))
    print("\n".join(achados) or "OK: origem e destino iguais")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
