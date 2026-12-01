# -*- coding: utf-8 -*-
"""Etapa 0 do estudo de carteiras de FII: o que existe no armazém, por safra.

Só lê. Não grava nada, não busca em API externa e não imprime senha nem URL do
banco. A conta vive em ``core/fii_inventario_safras.py``; aqui é só a borda.

Por safra N (decisão em 31/03/N, vigência abril/N a março/N+1) conta quantos
FIIs tinham, com o que era público na data: preço diário e mensal, 24 meses de
histórico, provento com data com nos 12 meses antes, VP por cota, vacância,
alavancagem e segmento cadastral; quantos saíram da bolsa ou foram cancelados
na CVM durante a vigência; quantos tinham VP que salta e volta; e se o IFIX
oficial e a Selic cobrem cada mês da vigência.

Uso (no computador que roda o Docker ``dfu_warehouse``)::

    python scripts/inventario_safras_fii.py
    python scripts/inventario_safras_fii.py --json        # saída completa em JSON
    python scripts/inventario_safras_fii.py --desde 2012
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import fii_inventario_safras as inv  # noqa: E402

# Universo FII: o cadastro corrente mais quem já apareceu na fita da B3. O
# cadastro sozinho é foto de hoje e perderia os fundos que saíram.
_FII = """
WITH fii AS (
    SELECT ticker FROM market.fiis
    UNION
    SELECT DISTINCT ticker FROM market.fii_b3_security_history
)
"""

SQL = {
    # um ponto por (fundo, mês): a última negociação do mês basta para frescor,
    # contagem de meses e data de saída
    "fita_diaria": """
        SELECT ticker, max(trade_date) AS date
        FROM market.fii_b3_security_history
        GROUP BY ticker, date_trunc('month', trade_date)
    """,
    "precos_mensais": _FII + """
        SELECT p.ticker, p.date FROM market.historical_prices p
        JOIN fii USING (ticker)
        WHERE p.close IS NOT NULL AND p.ticker NOT IN ('IFIX','XFIX11')
    """,
    "proventos": _FII + """
        SELECT d.ticker, d.ex_date FROM market.dividends d
        JOIN fii USING (ticker)
        WHERE d.amount > 0 AND d.ex_date IS NOT NULL
    """,
    # mesmos filtros de qualidade de data_pipeline.market.fii_pit._load_frames
    "metricas": """
        SELECT ticker, metric_name, reference_date, knowledge_at,
               CASE WHEN metric_name = 'nav_per_share' THEN value_numeric END AS value_numeric
        FROM market.fii_metric_observations
        WHERE metric_name IN ('nav_per_share','vacancia_fisica','leverage')
          AND quality_status IN ('observed','accepted')
          AND availability_quality <> 'migration_baseline'
    """,
    "segmentos": """
        SELECT ticker, reference_date, knowledge_at
        FROM market.fii_exposures
        WHERE exposure_type = 'segment'
          AND availability_quality <> 'migration_baseline'
    """,
    "ifix_oficial": """
        SELECT date FROM market.historical_prices
        WHERE ticker = 'IFIX' AND source = 'b3_official_ifix'
          AND coalesce(adjusted_close, close) IS NOT NULL
    """,
    "selic": 'SELECT data AS date FROM public.info_economica_mensal '
             'WHERE "Selic_Final" IS NOT NULL',
    "cancelamentos": """
        SELECT ticker, cancellation_date FROM market.fii_registry_observations
        WHERE cancellation_date IS NOT NULL AND ticker IS NOT NULL
    """,
    "versoes_pit": """
        SELECT DISTINCT reference_date, methodology_version
        FROM market.fii_pit_score_snapshots
    """,
}


def _ler(conn, nome: str, problemas: list[str]) -> pd.DataFrame:
    """Tabela que não existe ou falha é nomeada, nunca vira zero calado."""
    from sqlalchemy import text

    try:
        with conn.begin_nested():
            return pd.read_sql(text(SQL[nome]), conn)
    except Exception as exc:  # noqa: BLE001 -- o inventário relata, não aborta
        problemas.append(f"{nome}: não lido ({type(exc).__name__})")
        return pd.DataFrame()


def coletar(conn) -> tuple[inv.Frames, list[str]]:
    problemas: list[str] = []
    df = {nome: _ler(conn, nome, problemas) for nome in SQL}
    try:
        from core.fii_saidas import fotos_do_banco
        with conn.begin_nested():
            fotos = fotos_do_banco(conn)
    except Exception as exc:  # noqa: BLE001
        problemas.append(f"fii_universe_history: não lido ({type(exc).__name__})")
        fotos = {}

    def col(nome, c):
        return df[nome][c] if c in df[nome] else pd.Series(dtype=object)

    frames = inv.Frames(
        fita_diaria=df["fita_diaria"], precos_mensais=df["precos_mensais"],
        proventos=df["proventos"], metricas=df["metricas"],
        segmentos=df["segmentos"], ifix_oficial=col("ifix_oficial", "date"),
        selic=col("selic", "date"), cancelamentos=df["cancelamentos"],
        fotos_universo=fotos, versoes_pit=df["versoes_pit"])
    for nome in ("fita_diaria", "precos_mensais", "proventos", "metricas",
                 "segmentos", "ifix_oficial", "selic"):
        if nome in df and df[nome].empty and not any(p.startswith(nome) for p in problemas):
            problemas.append(f"{nome}: lido, mas vazio")
    return frames, problemas


def _cob(c: dict) -> str:
    return f"{c['cobertos']}/{c['meses']}" + ("" if c["completa"] else " !")


def imprimir(rel: dict, problemas: list[str]) -> None:
    print(f"Inventário {rel['versao']} -- fim observável {rel['ate']}")
    if problemas:
        print("\nFontes com problema:")
        for p in problemas:
            print(f"  - {p}")
    cab = ("safra", "meses", "diar", "mens", "24m", "prov", "VP", "vac", "alav",
           "seg", "P+D+VP", "saúde", "saiu", "canc", "VPsalto", "IFIX", "Selic", "fotos")
    print("\n" + " ".join(f"{c:>7}" for c in cab))
    for li in rel["safras"]:
        f = li["fotos_universo"]
        fotos = f"{f['completas']}/{f['fotos']}" if f else "0"
        vals = (li["safra"], li["vigencia_meses"], li["preco_diario_na_decisao"],
                li["preco_mensal_na_decisao"], li["preco_24m"], li["provento_12m"],
                li["vp_cota"], li["vacancia"], li["alavancagem"], li["segmento"],
                li["preco_provento_vp"], li["com_saude_completa"],
                li["saidas_na_vigencia"], li["cancelados_cvm_na_vigencia"],
                li["vpa_salto_e_volta_12m"], _cob(li["ifix_oficial"]),
                _cob(li["selic"]), fotos)
        print(" ".join(f"{v!s:>7}" for v in vals))
    print("\nLegenda: diar/mens = com preço na decisão (fita diária B3 / mensal);"
          " 24m = preço com 24 meses de histórico; prov = provento nos 12 meses"
          " antes; P+D+VP = os três juntos; saúde = P+D+VP com vacância e"
          " alavancagem; saiu = última negociação dentro da vigência; canc ="
          " cancelado na CVM na vigência; IFIX/Selic = meses com retorno"
          " calculável ('!' = lacuna); fotos = fotos completas/total do"
          " fii_universe_history no ano.")
    print(f"\nPrimeira safra com dado suficiente (e todas as seguintes): "
          f"{rel['primeira_safra_suficiente']}")
    for li in rel["safras"]:
        motivos = inv.safra_suficiente(li)
        if motivos:
            print(f"  {li['safra']}: " + "; ".join(motivos))
    if rel["versoes_pit"]:
        print("\nVersões de metodologia nos snapshots PIT (ordem numérica):")
        for ano, vs in sorted(rel["versoes_pit"].items()):
            print(f"  {ano}: {', '.join(vs)}")


def main() -> int:
    from scripts._saida_utf8 import saida_utf8

    saida_utf8()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--desde", type=int, default=2010)
    ap.add_argument("--json", action="store_true", help="imprime o relatório em JSON")
    args = ap.parse_args()

    from sqlalchemy import create_engine

    from scripts.publish_fii_selection_from_local import _warehouse_url

    engine = create_engine(_warehouse_url())
    with engine.connect() as conn:
        frames, problemas = coletar(conn)
    ate = inv.ultimo_mes_fechado(date.today())
    rel = inv.inventariar(frames, args.desde, ate.year, ate)
    rel["problemas"] = problemas
    if args.json:
        print(json.dumps(rel, ensure_ascii=False, indent=2, default=str))
    else:
        imprimir(rel, problemas)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
