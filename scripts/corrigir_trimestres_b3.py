"""Corrige trimestres e anos errados da B3 no armazém local, com cópia e volta.

A medição (o que está errado e qual é o número oficial da CVM) vem pronta num
arquivo JSON fora do repositório: uma lista de itens no formato de
``data_pipeline.market.correcao_trimestral.aplicar``. Este script não decide
número nenhum; confere o plano, guarda a linha original e grava. Item com
``quarter`` 0 é o ano; ``tabela`` (opcional) escolhe a demonstração.

Mexer em histórico exige confirmação humana: nunca entra na rotina agendada.

    python scripts/corrigir_trimestres_b3.py --plano plano.json          # ensaio
    python scripts/corrigir_trimestres_b3.py --plano plano.json --apply
    python scripts/corrigir_trimestres_b3.py --lotes
    python scripts/corrigir_trimestres_b3.py --reverter LOTE [--apply]

O ensaio executa tudo numa transação e desfaz no fim.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_pipeline.market import correcao_trimestral as correcao  # noqa: E402

_CHAVES = {"id", "ticker", "year", "quarter", "errado", "motivo", "escopo", "novo"}


def ler_plano(caminho: str) -> list[dict]:
    linhas = json.loads(Path(caminho).read_text(encoding="utf-8"))
    if not linhas:
        raise ValueError("plano vazio")
    for x in linhas:
        if set(x) - {"tabela"} != _CHAVES:
            raise ValueError(f"item fora do formato: {sorted(set(x) ^ _CHAVES)}")
        if x.get("tabela", "income_statements") not in correcao.CAMPOS:
            raise ValueError(f"demonstração desconhecida: {x['tabela']}")
        if x["motivo"] not in (correcao.MOTIVO_LUCRO, correcao.MOTIVO_ALHEIA):
            raise ValueError(f"motivo desconhecido: {x['motivo']}")
    if len({(x.get("tabela", "income_statements"), x["id"]) for x in linhas}) != len(linhas):
        raise ValueError("a mesma linha aparece duas vezes no plano")
    return linhas


def _engine():
    from sqlalchemy import create_engine

    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(_warehouse_url().replace("postgresql://", "postgresql+psycopg2://", 1))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    modo = ap.add_mutually_exclusive_group(required=True)
    modo.add_argument("--plano")
    modo.add_argument("--lotes", action="store_true")
    modo.add_argument("--reverter", metavar="LOTE")
    ap.add_argument("--apply", action="store_true", help="grava; sem isto, só ensaia")
    a = ap.parse_args(argv)
    linhas = ler_plano(a.plano) if a.plano else []
    engine = _engine()

    if a.lotes:
        with engine.connect() as conn:
            for lote, motivo, n, criado, volta in correcao.lotes(conn):
                print(f"{lote}  {motivo}  {n} linhas  {criado:%Y-%m-%d %H:%M}"
                      + (f"  revertido {volta:%Y-%m-%d %H:%M}" if volta else ""))
        return 0

    with engine.connect() as conn:
        tr = conn.begin()
        try:
            if a.reverter:
                print(f"reversão de {a.reverter}: {correcao.reverter(conn, a.reverter)}")
            else:
                correcao.criar_tabela(conn)
                lote = (f"trimestres-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-"
                        f"{uuid.uuid4().hex[:6]}")
                n = correcao.aplicar(conn, lote, linhas)
                print(f"lote {lote}: {n} linhas {dict(Counter(x['motivo'] for x in linhas))}")
            if a.apply:
                tr.commit()
                print("GRAVADO")
            else:
                tr.rollback()
                print("ensaio: nada foi gravado (use --apply)")
        except BaseException:
            if tr.is_active:
                tr.rollback()
            raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
