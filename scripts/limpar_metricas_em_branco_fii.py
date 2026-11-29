# -*- coding: utf-8 -*-
"""Apaga as observações da CVM que o parser 1.8.3 corrige, antes do reprocessamento.

Até o parser 1.8.2, ``vacancia_fisica`` e ``delinquency`` do informe trimestral
tratavam o percentual em branco do imóvel como zero, e ``liquidity_ratio`` do
mensal virava zero quando os quatro campos de liquidez vinham em branco. O
1.8.3 deixa de emitir esses casos, mas o ingest não remove observação antiga:
sem esta limpeza, o fundo que agora não emite a métrica manteria o zero velho
(o mesmo cuidado do 1.8.1 com ``pct_imoveis_renda``).

Só toca o armazém local (``_warehouse_url()``), nunca o Supabase, e não
imprime senha nem URL. Sem ``--aplicar`` só relata. Com ``--aplicar`` apaga,
numa transação, as três métricas nas duas fontes da CVM, só nos anos que o
reprocessamento volta a ler (de ``max(2016, ano atual - anos + 1)`` em
diante), as arestas de linhagem dessas linhas e o checkpoint do parser atual
nesses anos, para o reprocessamento não pular arquivo.

Ordem de uso (no computador que roda o Docker ``dfu_warehouse``)::

    python scripts/limpar_metricas_em_branco_fii.py
    python scripts/limpar_metricas_em_branco_fii.py --aplicar
    python scripts/ingest_fii_cvm_local.py --kinds quarterly,monthly --years 11
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# (fonte, métrica) que o 1.8.3 mudou
ALVOS = (
    ("cvm_informe_trimestral", "vacancia_fisica"),
    ("cvm_informe_trimestral", "delinquency"),
    ("cvm_informe_mensal", "liquidity_ratio"),
)
VERSAO_MINIMA = (1, 8, 3)
PRIMEIRO_ANO_CVM = 2016  # o mesmo piso de ingest_cvm_structured
_LOTE = 1000


def primeiro_ano(anos: int, hoje: date | None = None) -> int:
    """Primeiro ano que ``ingest_cvm_structured(years=anos)`` reprocessa."""
    atual = (hoje or datetime.now(timezone.utc).date()).year
    return max(PRIMEIRO_ANO_CVM, atual - max(int(anos), 1) + 1)


def _versao_da_vintage(vintage: str | None) -> int:
    achado = re.search(r":v(\d+)$", str(vintage or ""))
    return int(achado.group(1)) if achado else 1


def parser_atual_basta(versao: str) -> bool:
    partes = tuple(int(p) for p in re.findall(r"\d+", versao)[:3])
    return partes >= VERSAO_MINIMA


def ler_alvos(conn, desde: int) -> list[dict]:
    """Linhas das três métricas-alvo com referência a partir de ``desde``."""
    from sqlalchemy import text

    linhas: list[dict] = []
    for fonte, metrica in ALVOS:
        res = conn.execute(text("""
            SELECT id, ticker, metric_name, source, reference_date, vintage,
                   value_numeric
            FROM market.fii_metric_observations
            WHERE source = :fonte AND metric_name = :metrica
              AND reference_date >= :desde
        """), {"fonte": fonte, "metrica": metrica, "desde": date(desde, 1, 1)})
        linhas.extend(dict(r._mapping) for r in res)
    return linhas


def resumo(linhas: list[dict]) -> dict:
    """Contagem por (fonte, métrica, ano): total, zeros e versões antigas.

    Versão antiga é a vintage com ``Versao`` menor que a maior gravada para o
    mesmo fundo-data: o reprocessamento só reemite a maior, então ela some de
    vez com a limpeza.
    """
    maior: dict[tuple, int] = {}
    for li in linhas:
        chave = (li["ticker"], li["metric_name"], li["source"], str(li["reference_date"]))
        maior[chave] = max(maior.get(chave, 0), _versao_da_vintage(li["vintage"]))
    total, zeros, antigas = Counter(), Counter(), Counter()
    for li in linhas:
        ano = int(str(li["reference_date"])[:4])
        grupo = (li["source"], li["metric_name"], ano)
        total[grupo] += 1
        if li["value_numeric"] is not None and float(li["value_numeric"]) == 0:
            zeros[grupo] += 1
        chave = (li["ticker"], li["metric_name"], li["source"], str(li["reference_date"]))
        if _versao_da_vintage(li["vintage"]) < maior[chave]:
            antigas[grupo] += 1
    return {g: {"linhas": total[g], "zero": zeros[g], "versao_antiga": antigas[g]}
            for g in sorted(total)}


def apagar(conn, ids: list[int], *, desde: int, parser_name: str,
           parser_version: str) -> dict:
    """Apaga as observações, as arestas de linhagem delas e o checkpoint.

    O checkpoint (``fii_cvm_archive_loads``) do parser atual nos anos limpos
    também sai: se o 1.8.3 já tivesse rodado antes da limpeza, o
    reprocessamento pularia o arquivo e deixaria o buraco.
    """
    from sqlalchemy import bindparam, inspect, text

    tabelas = set(inspect(conn).get_table_names(schema="market"))
    checkpoints = 0
    if "fii_cvm_archive_loads" in tabelas:
        checkpoints = conn.execute(text("""
            DELETE FROM market.fii_cvm_archive_loads
            WHERE archive_kind IN ('monthly', 'quarterly') AND archive_year >= :desde
              AND parser_name = :nome AND parser_version = :versao
        """), {"desde": desde, "nome": parser_name, "versao": parser_version}).rowcount or 0
    tem_linhagem = "fii_lineage_edges" in tabelas
    apagadas = arestas = 0
    for i in range(0, len(ids), _LOTE):
        lote = ids[i:i + _LOTE]
        if tem_linhagem:
            arestas += conn.execute(text("""
                DELETE FROM market.fii_lineage_edges
                WHERE child_type = 'fii_metric_observation' AND child_id IN :ids
            """).bindparams(bindparam("ids", expanding=True)),
                {"ids": [str(x) for x in lote]}).rowcount or 0
        apagadas += conn.execute(text(
            "DELETE FROM market.fii_metric_observations WHERE id IN :ids"
        ).bindparams(bindparam("ids", expanding=True)), {"ids": lote}).rowcount or 0
    return {"observacoes": apagadas, "arestas_linhagem": arestas,
            "checkpoints": checkpoints}


def imprimir(tab: dict, desde: int) -> None:
    print(f"Observações-alvo com referência a partir de {desde}:")
    print(f"{'fonte':>24} {'métrica':>16} {'ano':>5} {'linhas':>7} {'zero':>6} {'v.antiga':>8}")
    soma = Counter()
    for (fonte, metrica, ano), c in tab.items():
        print(f"{fonte:>24} {metrica:>16} {ano:>5} {c['linhas']:>7} {c['zero']:>6} "
              f"{c['versao_antiga']:>8}")
        soma.update(c)
    print(f"{'total':>47} {soma['linhas']:>7} {soma['zero']:>6} {soma['versao_antiga']:>8}")
    print("\nzero = valor gravado igual a 0 (parte é o branco virado zero);"
          " v.antiga = vintage que o reprocessamento não reemite.")


def main() -> int:
    from scripts._saida_utf8 import saida_utf8

    saida_utf8()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--anos", type=int, default=11,
                    help="o mesmo --years que o reprocessamento vai usar (padrão 11)")
    ap.add_argument("--aplicar", action="store_true",
                    help="apaga de fato (armazém local, numa transação)")
    args = ap.parse_args()

    from sqlalchemy import create_engine

    from data_pipeline.market.fii_cvm_structured import PARSER_NAME, PARSER_VERSION
    from scripts.publish_fii_selection_from_local import _warehouse_url

    desde = primeiro_ano(args.anos)
    engine = create_engine(_warehouse_url())
    with engine.connect() as conn:
        linhas = ler_alvos(conn, desde)
    imprimir(resumo(linhas), desde)

    if not args.aplicar:
        print("\n[somente relato] use --aplicar para apagar.")
        return 0
    if not parser_atual_basta(PARSER_VERSION):
        print(f"\nparser {PARSER_VERSION} não corrige o branco; atualize o código antes.")
        return 1
    with engine.begin() as conn:
        feito = apagar(conn, [int(li["id"]) for li in linhas], desde=desde,
                       parser_name=PARSER_NAME, parser_version=PARSER_VERSION)
    print(f"\napagadas {feito['observacoes']} observação(ões), "
          f"{feito['arestas_linhagem']} aresta(s) de linhagem e "
          f"{feito['checkpoints']} checkpoint(s) do parser {PARSER_VERSION}.")
    print("Agora reprocesse:\n  python scripts/ingest_fii_cvm_local.py "
          f"--kinds quarterly,monthly --years {args.anos}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
