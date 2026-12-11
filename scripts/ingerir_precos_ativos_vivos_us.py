# -*- coding: utf-8 -*-
"""Traz o historico de preco (Yahoo) das empresas vivas ligadas por `ligar_ativos_vivos_ao_ranking_us.py`.

Contexto: as 626 empresas vivas que `--alvo ativos` carregou tem balanco desde
2008 a 2020, mas 614 dos 627 tickers so tinham preco diario a partir de agosto de
2026. O portao "ja negociava" (`first_trade_date`) as tira das safras de 2010 a
2025, e o backtest nao as testa. Este script fecha essa lacuna de preco.

Regras (as mesmas das outras cargas de preco do projeto):

  * SO O ARMAZEM LOCAL, nada vai ao Supabase. A fonte e o Yahoo, gratis, sem
    login nem cadastro; a mesma `YFinanceProvider` da rotina diaria (serie BRUTA
    `close` e ajustada `adjusted_close`, dividendos, splits, e a correcao de
    quebra de ajuste do #772).
  * PROCEDENCIA: `source = 'yfinance'` e `ingested_at` (data da coleta) em cada
    linha; a data da barra e a data em que o dado passou a existir.
  * ESCOPO FECHADO: so os simbolos do backup de `ligar_ativos_vivos_ao_ranking_us.py`
    (`--run-key`). `enrich_warehouse` nao e chamado.
  * REVERSIVEL: antes de escrever em um simbolo, o estado dele (barras diarias,
    ids de dividendos e splits, `first_trade_date`) vai para as tabelas
    `precos_vivas_*` (inclusive as LINHAS de splits, que o upsert atualiza no
    mesmo id). `--desfazer` devolve tudo e refaz o mensal e o valor de mercado
    desses simbolos a partir do diario restaurado, e so marca o simbolo como
    desfeito no fim: se for interrompido, rodar de novo retoma.
  * DISCO: mede o espaco livre antes de cada lote e para abaixo do piso.

    python scripts/ingerir_precos_ativos_vivos_us.py --run-key us_ativos_cik_AAAAMMDD
    python scripts/ingerir_precos_ativos_vivos_us.py --run-key ... --aplicar
    python scripts/ingerir_precos_ativos_vivos_us.py --run-key ... --derivar
    python scripts/ingerir_precos_ativos_vivos_us.py --run-key ... --desfazer

Sem flag, simula: baixa so `--limite` simbolos (padrao 5) e nao grava nada.
`--derivar` corrige `first_trade_date` (so para mais cedo, com o piso observado)
e refaz `prices_monthly` e `market_cap_history` dos simbolos da coorte.
"""
from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402

from data_pipeline.us import repository as repo  # noqa: E402
from data_pipeline.us.prices_yf import YFinanceProvider  # noqa: E402
from data_pipeline.us.scoring_history import derive_prices_monthly  # noqa: E402
from scripts import ligar_ativos_vivos_ao_ranking_us as ligacao  # noqa: E402

logger = logging.getLogger("precos_vivas")

PISO_DISCO_GB = 4.0
TAB_SIMBOLOS = "market_us.precos_vivas_backup"
TAB_LINHAS = "market_us.precos_vivas_linhas_antes"
TAB_SPLITS = "market_us.precos_vivas_splits_antes"
TAB_ASSETS = "market_us.precos_vivas_assets_antes"

DDL = [
    f"""CREATE TABLE IF NOT EXISTS {TAB_SIMBOLOS} (
        run_key             TEXT        NOT NULL,
        symbol              TEXT        NOT NULL,
        barras_antes        INTEGER     NOT NULL,
        data_min_antes      DATE,
        first_trade_antes   DATE,
        dividendos_antes    BIGINT[]    NOT NULL DEFAULT '{{}}',
        splits_antes        BIGINT[]    NOT NULL DEFAULT '{{}}',
        iniciado_em         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        concluido_em        TIMESTAMPTZ,
        barras_baixadas     INTEGER,
        data_min_baixada    DATE,
        desfeito_em         TIMESTAMPTZ,
        PRIMARY KEY (run_key, symbol)
    )""",
    f"""CREATE TABLE IF NOT EXISTS {TAB_LINHAS} (
        run_key        TEXT NOT NULL,
        symbol         TEXT NOT NULL,
        date           DATE NOT NULL,
        open           NUMERIC, high NUMERIC, low NUMERIC, close NUMERIC,
        adjusted_close NUMERIC, volume BIGINT,
        source         TEXT, ingested_at TIMESTAMPTZ,
        PRIMARY KEY (run_key, symbol, date)
    )""",
    # O upsert de splits ATUALIZA a linha no mesmo id; guardar so o id nao devolve
    # o fator antigo. Dividendos usam DO NOTHING, entao os ids bastam.
    f"""CREATE TABLE IF NOT EXISTS {TAB_SPLITS} (
        run_key     TEXT NOT NULL,
        symbol      TEXT NOT NULL,
        split_date  DATE NOT NULL,
        numerator   NUMERIC(20,6) NOT NULL,
        denominator NUMERIC(20,6) NOT NULL,
        source      TEXT,
        ingested_at TIMESTAMPTZ,
        PRIMARY KEY (run_key, symbol, split_date)
    )""",
    # `assets` e unico por (symbol, exchange): o first_trade_date volta por asset_id,
    # nao por simbolo (um valor so seria espalhado por todas as bolsas).
    f"""CREATE TABLE IF NOT EXISTS {TAB_ASSETS} (
        run_key          TEXT    NOT NULL,
        asset_id         INTEGER NOT NULL,
        symbol           TEXT    NOT NULL,
        first_trade_date DATE,
        PRIMARY KEY (run_key, asset_id)
    )""",
]


def _engine():
    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(_warehouse_url())


def livre_gb() -> float:
    return shutil.disk_usage(Path.home().anchor or "C:\\").free / 1e9


def simbolos_da_coorte(conn, run_key: str) -> list[str]:
    """Simbolos distintos da coorte: `assets` e unico por (symbol, exchange), entao o
    mesmo simbolo pode vir de duas bolsas e seria baixado duas vezes."""
    if not conn.execute(text("SELECT to_regclass(:t)"), {"t": ligacao.TABELA_BACKUP}).scalar():
        return []
    return [r[0] for r in conn.execute(text(f"""
        SELECT DISTINCT symbol FROM {ligacao.TABELA_BACKUP}
        WHERE run_key = :r AND desfeito_em IS NULL ORDER BY symbol"""), {"r": run_key})]


def simbolos_com_preco_gravado(conn, run_key: str) -> list[str]:
    """So quem recebeu preco nesta execucao (tem backup concluido e nao desfeito).

    E o que o `--derivar` toca: so o que o `--desfazer` consegue devolver. Simbolo da
    coorte sem preco na Yahoo fica de fora (o first_trade_date e o mensal dele nao
    mudam, porque nao ha estado anterior guardado para restaurar).
    """
    if not conn.execute(text("SELECT to_regclass(:t)"), {"t": TAB_SIMBOLOS}).scalar():
        return []
    return [r[0] for r in conn.execute(text(f"""
        SELECT symbol FROM {TAB_SIMBOLOS}
        WHERE run_key = :r AND concluido_em IS NOT NULL AND desfeito_em IS NULL
        ORDER BY symbol"""), {"r": run_key})]


def _salvar_antes(conn, run_key: str, sym: str) -> None:
    """Guarda o estado do simbolo antes da primeira escrita (idempotente).

    Backup que ja existe nunca ganha linhas: copiar de novo pegaria o que o
    download anterior acabou de gravar, e o `--desfazer` restauraria isso em vez de
    remover (achado do Codex no #881).
    """
    if conn.execute(text(f"SELECT 1 FROM {TAB_SIMBOLOS} WHERE run_key = :r AND symbol = :s"),
                    {"r": run_key, "s": sym}).scalar():
        return
    conn.execute(text(f"""
        INSERT INTO {TAB_LINHAS} (run_key, symbol, date, open, high, low, close,
                                  adjusted_close, volume, source, ingested_at)
        SELECT :r, symbol, date, open, high, low, close, adjusted_close, volume,
               source, ingested_at
        FROM market_us.prices_daily WHERE symbol = :s
        ON CONFLICT DO NOTHING"""), {"r": run_key, "s": sym})
    conn.execute(text(f"""
        INSERT INTO {TAB_ASSETS} (run_key, asset_id, symbol, first_trade_date)
        SELECT :r, a.id, a.symbol, a.first_trade_date
        FROM market_us.assets a
        WHERE a.symbol = :s AND a.id IN (SELECT asset_id FROM {ligacao.TABELA_BACKUP}
                                         WHERE run_key = :r AND symbol = :s)
        ON CONFLICT DO NOTHING"""), {"r": run_key, "s": sym})
    conn.execute(text(f"""
        INSERT INTO {TAB_SPLITS} (run_key, symbol, split_date, numerator, denominator,
                                  source, ingested_at)
        SELECT :r, symbol, split_date, numerator, denominator, source, ingested_at
        FROM market_us.splits WHERE symbol = :s
        ON CONFLICT DO NOTHING"""), {"r": run_key, "s": sym})
    conn.execute(text(f"""
        INSERT INTO {TAB_SIMBOLOS}
            (run_key, symbol, barras_antes, data_min_antes, first_trade_antes,
             dividendos_antes, splits_antes)
        SELECT :r, :s,
               (SELECT count(*) FROM market_us.prices_daily WHERE symbol = :s),
               (SELECT min(date) FROM market_us.prices_daily WHERE symbol = :s),
               (SELECT first_trade_date FROM market_us.assets WHERE symbol = :s LIMIT 1),
               COALESCE((SELECT array_agg(id) FROM market_us.dividends WHERE symbol = :s), '{{}}'),
               COALESCE((SELECT array_agg(id) FROM market_us.splits WHERE symbol = :s), '{{}}')
        ON CONFLICT (run_key, symbol) DO NOTHING"""), {"r": run_key, "s": sym})


def baixar_simbolo(engine, provider, run_key: str, sym: str) -> dict:
    """Historico inteiro de um simbolo; barras, dividendos e splits na mesma transacao."""
    precos = provider.get_prices_daily(sym, None, None)
    if not precos:
        return {"symbol": sym, "barras": 0, "data_min": None}
    fonte = provider.source_name
    with engine.begin() as conn:
        _salvar_antes(conn, run_key, sym)
        n = repo.upsert_prices_daily(conn, sym, precos, source=fonte)
        repo.upsert_dividends(conn, sym, provider.get_dividends(sym, None, None), source=fonte)
        repo.upsert_splits(conn, sym, provider.get_splits(sym, None, None), source=fonte)
        dmin = conn.execute(text(
            "SELECT min(date) FROM market_us.prices_daily WHERE symbol = :s"), {"s": sym}).scalar()
        conn.execute(text(f"""
            UPDATE {TAB_SIMBOLOS} SET concluido_em = NOW(), barras_baixadas = :n,
                   data_min_baixada = :d, desfeito_em = NULL
            WHERE run_key = :r AND symbol = :s"""), {"n": n, "d": dmin, "r": run_key, "s": sym})
    return {"symbol": sym, "barras": n, "data_min": str(dmin)}


def simular(engine, run_key: str, limite: int) -> dict:
    with engine.connect() as conn:
        simbolos = simbolos_da_coorte(conn, run_key)
    amostra = simbolos[:limite]
    prov = YFinanceProvider()
    saida = []
    for s in amostra:
        p = prov.get_prices_daily(s, None, None)
        saida.append({"symbol": s, "barras": len(p),
                      "data_min": p[0]["date"] if p else None})
        time.sleep(0.3)
    return {"modo": "simulacao", "coorte": len(simbolos), "amostra": saida,
            "livre_gb": round(livre_gb(), 1)}


def aplicar(engine, run_key: str, *, lote: int, pausa: float, limite: int | None) -> dict:
    with engine.begin() as conn:
        for ddl in DDL:
            conn.execute(text(ddl))
        simbolos = simbolos_da_coorte(conn, run_key)
        prontos = {r[0] for r in conn.execute(text(f"""
            SELECT symbol FROM {TAB_SIMBOLOS}
            WHERE run_key = :r AND concluido_em IS NOT NULL AND desfeito_em IS NULL"""),
            {"r": run_key})}
    if not simbolos:
        return {"erro": "coorte vazia: rode ligar_ativos_vivos_ao_ranking_us.py antes"}
    fila = [s for s in simbolos if s not in prontos]
    if limite:
        fila = fila[:limite]
    prov = YFinanceProvider()
    feitos = vazios = falhas = barras = 0
    sem_preco: list[str] = []
    for i, sym in enumerate(fila):
        if i % lote == 0:
            livre = livre_gb()
            print(f"[disco] livre {livre:.1f} GB | {i}/{len(fila)}", flush=True)
            if livre < PISO_DISCO_GB:
                return {"parou": "disco abaixo do piso", "livre_gb": round(livre, 1),
                        "feitos": feitos, "restam": len(fila) - i}
        try:
            r = baixar_simbolo(engine, prov, run_key, sym)
        except Exception as exc:  # noqa: BLE001
            falhas += 1
            logger.warning("%s falhou: %s", sym, exc)
            continue
        if r["barras"]:
            feitos += 1
            barras += r["barras"]
        else:
            vazios += 1
            sem_preco.append(sym)
        prov._cache.clear()
        time.sleep(pausa)
    return {"coorte": len(simbolos), "ja_prontos": len(prontos), "tentados": len(fila),
            "feitos": feitos, "sem_preco_no_yahoo": vazios, "falhas": falhas,
            "barras_gravadas": barras, "sem_preco": sem_preco[:50],
            "livre_gb": round(livre_gb(), 1)}


def refazer_derivados(engine, simbolos: list[str], *, marcar_run_key: str | None = None) -> dict:
    """Refaz `prices_monthly` e `market_cap_history` SO desses simbolos.

    Lista vazia nao faz nada: `derive_prices_monthly` le lista vazia como "sem
    filtro" e rederivaria o armazem inteiro (achado do Codex no #881). O valor de
    mercado e reconciliado na mesma transacao (linha derivada que a regra deixou
    de produzir sai), so para a coorte. Com `marcar_run_key`, o simbolo so vira
    "desfeito" nessa mesma transacao, depois de tudo refeito.
    """
    if not simbolos:
        return {"mensal": None, "valor_de_mercado": None, "aviso": "nenhum simbolo; nada refeito"}
    mensal = derive_prices_monthly(engine, simbolos=simbolos)
    with engine.begin() as conn:
        mcap = ligacao.refazer_mcap_restrito(conn, simbolos)
        if marcar_run_key:
            conn.execute(text(f"""
                UPDATE {TAB_SIMBOLOS} SET desfeito_em = NOW()
                WHERE run_key = :r AND symbol = ANY(:s) AND desfeito_em IS NULL"""),
                {"r": marcar_run_key, "s": simbolos})
    return {"mensal": mensal, "valor_de_mercado": mcap}


def derivar(engine, run_key: str) -> dict:
    with engine.begin() as conn:
        simbolos = simbolos_com_preco_gravado(conn, run_key)
        if not simbolos:
            return {"simbolos": 0, "aviso": "nenhum simbolo com preco gravado nesta run_key; "
                    "nada foi alterado"}
        n_ftd = conn.execute(text(f"""
            UPDATE market_us.assets a SET first_trade_date = m.dmin, updated_at = NOW()
            FROM (SELECT symbol, min(date) AS dmin FROM market_us.prices_daily
                  WHERE symbol = ANY(:s) AND close IS NOT NULL GROUP BY symbol) m
            WHERE a.symbol = m.symbol AND a.symbol = ANY(:s)
              AND a.id IN (SELECT asset_id FROM {ligacao.TABELA_BACKUP}
                           WHERE run_key = :r AND desfeito_em IS NULL)
              AND (a.first_trade_date IS NULL OR m.dmin < a.first_trade_date)"""),
            {"s": simbolos, "r": run_key}).rowcount
    r = refazer_derivados(engine, simbolos)
    return {"simbolos": len(simbolos), "first_trade_date_alterados": int(n_ftd or 0),
            "mensal": r["mensal"], "valor_de_mercado": r["valor_de_mercado"]}


def desfazer(engine, run_key: str) -> dict:
    """Devolve o estado anterior. Retomavel: so marca `desfeito_em` no fim.

    Cada passo e idempotente (apagar e reinserir o diario, restaurar splits e
    first_trade_date, apagar o derivado), entao uma queda no meio deixa o simbolo
    como pendente e rodar de novo termina o servico.
    """
    with engine.begin() as conn:
        if not conn.execute(text("SELECT to_regclass(:t)"), {"t": TAB_SIMBOLOS}).scalar():
            return {"desfeito": False, "motivo": "sem backup"}
        simbolos = [r[0] for r in conn.execute(text(f"""
            SELECT symbol FROM {TAB_SIMBOLOS}
            WHERE run_key = :r AND desfeito_em IS NULL ORDER BY symbol"""), {"r": run_key})]
        if not simbolos:
            return {"desfeito": False, "motivo": "nada a desfazer"}
        conn.execute(text("DELETE FROM market_us.prices_daily WHERE symbol = ANY(:s)"),
                     {"s": simbolos})
        conn.execute(text(f"""
            INSERT INTO market_us.prices_daily (symbol, date, open, high, low, close,
                   adjusted_close, volume, source, ingested_at)
            SELECT symbol, date, open, high, low, close, adjusted_close, volume,
                   source, ingested_at
            FROM {TAB_LINHAS} WHERE run_key = :r AND symbol = ANY(:s)"""),
            {"r": run_key, "s": simbolos})
        conn.execute(text(f"""
            DELETE FROM market_us.dividends d USING {TAB_SIMBOLOS} b
            WHERE b.run_key = :r AND b.symbol = d.symbol AND b.desfeito_em IS NULL
              AND NOT (d.id = ANY(b.dividendos_antes))"""), {"r": run_key})
        conn.execute(text(f"""
            DELETE FROM market_us.splits d USING {TAB_SIMBOLOS} b
            WHERE b.run_key = :r AND b.symbol = d.symbol AND b.desfeito_em IS NULL
              AND NOT (d.id = ANY(b.splits_antes))"""), {"r": run_key})
        # Split que ja existia e foi ATUALIZADO no mesmo id: devolve a linha original.
        # Runs feitas antes desta tabela existir nao tem as linhas guardadas.
        if conn.execute(text("SELECT to_regclass(:t)"), {"t": TAB_SPLITS}).scalar():
            conn.execute(text(f"""
                INSERT INTO market_us.splits (symbol, split_date, numerator, denominator,
                                              source, ingested_at)
                SELECT symbol, split_date, numerator, denominator, source, ingested_at
                FROM {TAB_SPLITS} WHERE run_key = :r AND symbol = ANY(:s)
                ON CONFLICT (symbol, split_date) DO UPDATE SET
                    numerator = EXCLUDED.numerator, denominator = EXCLUDED.denominator,
                    source = EXCLUDED.source, ingested_at = EXCLUDED.ingested_at"""),
                {"r": run_key, "s": simbolos})
        # first_trade_date volta por asset_id. Runs anteriores a TAB_ASSETS nao tem essa
        # tabela: ficam com o valor unico por simbolo (`first_trade_antes`).
        tem_assets = conn.execute(text("SELECT to_regclass(:t)"), {"t": TAB_ASSETS}).scalar()
        if tem_assets:
            conn.execute(text(f"""
                UPDATE market_us.assets a SET first_trade_date = x.first_trade_date,
                       updated_at = NOW()
                FROM {TAB_ASSETS} x
                WHERE x.run_key = :r AND x.asset_id = a.id AND x.symbol = ANY(:s)"""),
                {"r": run_key, "s": simbolos})
        conn.execute(text(f"""
            UPDATE market_us.assets a SET first_trade_date = b.first_trade_antes,
                   updated_at = NOW()
            FROM {TAB_SIMBOLOS} b
            WHERE b.run_key = :r AND b.symbol = a.symbol AND b.desfeito_em IS NULL
              AND a.id IN (SELECT asset_id FROM {ligacao.TABELA_BACKUP} WHERE run_key = :r)
              {"AND NOT EXISTS (SELECT 1 FROM " + TAB_ASSETS + " x WHERE x.run_key = b.run_key AND x.symbol = b.symbol)" if tem_assets else ""}"""),
            {"r": run_key})
        conn.execute(text(
            "DELETE FROM market_us.prices_monthly WHERE symbol = ANY(:s) AND source = 'derived'"),
            {"s": simbolos})
        conn.execute(text(
            "DELETE FROM market_us.market_cap_history WHERE symbol = ANY(:s) AND source = :f"),
            {"s": simbolos, "f": ligacao.FONTE_MCAP})
    refazer_derivados(engine, simbolos, marcar_run_key=run_key)
    return {"desfeito": True, "simbolos": len(simbolos)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run-key", required=True)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--aplicar", action="store_true", help="baixa e grava os precos")
    g.add_argument("--derivar", action="store_true",
                   help="first_trade_date, prices_monthly e valor de mercado da coorte")
    g.add_argument("--desfazer", action="store_true")
    ap.add_argument("--lote", type=int, default=25, help="simbolos entre medidas de disco")
    ap.add_argument("--pausa", type=float, default=0.4, help="segundos entre simbolos")
    ap.add_argument("--limite", type=int, default=None)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    eng = _engine()
    if a.aplicar:
        r = aplicar(eng, a.run_key, lote=a.lote, pausa=a.pausa, limite=a.limite)
    elif a.derivar:
        r = derivar(eng, a.run_key)
    elif a.desfazer:
        r = desfazer(eng, a.run_key)
    else:
        r = simular(eng, a.run_key, a.limite or 5)
    print(json.dumps(r, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
