# -*- coding: utf-8 -*-
"""Liga ao ranking so as empresas americanas VIVAS que `--alvo ativos` carregou.

Contexto: `ingerir_fundamentos_deslistadas_por_cik_us.py --alvo ativos` grava
empresa e demonstracoes de ativos vivos que estavam `unresolved` com erro
`cik_sem_empresa`, mas NAO liga o ativo nem o reclassifica: entrar no universo
do ranking muda o resultado e e decisao a parte. Este script e esse passo, com
tres garantias:

  1. ESCOPO FECHADO. A coorte e a das empresas criadas por UMA rodada
     (`--run-key`, o `ingestion_runs.run_key` da ingestao). Nenhum outro ativo e
     tocado; `enrich_warehouse` nao e chamado. Ao fim, o script compara a foto de
     `market_us.assets` antes e depois e conta quantos ativos fora da coorte
     mudaram (tem de ser zero).
  2. REVERSIVEL. Antes de gravar, o estado anterior de cada ativo vai para
     `market_us.ligacao_vivas_backup` (com a rodada, a data e o CIK). `--desfazer`
     devolve o ativo ao que era, zera o simbolo nas demonstracoes da coorte,
     apaga o valor de mercado derivado que este passo criou e reabre os erros.
  3. SO O ARMAZEM LOCAL. A conexao e a do armazem; nada vai ao Supabase.

O que grava, para os ativos da coorte:

  - `assets.company_id` (vinculo pelo CIK) e a classificacao (mesma regra de
    `enrichment.classify_assets`, restrita aos `ids` da coorte);
  - `symbol` nas demonstracoes da coorte (hoje nulo: a ingestao por CIK nao
    carrega o ticker), porque o valor de mercado derivado casa balanco e preco
    pelo simbolo. Com varios tickers do mesmo CIK, vale o de maior giro entre os que a
    classificacao nao exclui como classe adicional;
  - `market_cap_history` derivado (preco do mes x acoes do balanco vigente), com a
    mesma SQL de `enrichment.derive_market_cap_history`, restrita aos simbolos
    da coorte e SEM a limpeza de fosseis (que e global);
  - fecha o erro `cik_sem_empresa` dos ativos ligados.

    python scripts/ligar_ativos_vivos_ao_ranking_us.py --run-key us_ativos_cik_AAAAMMDD
    python scripts/ligar_ativos_vivos_ao_ranking_us.py --run-key ... --aplicar
    python scripts/ligar_ativos_vivos_ao_ranking_us.py --run-key ... --desfazer
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402

from core.us_instrumento import (  # noqa: E402
    classe_adicional_da_mesma_companhia,
    ticker_principal_da_emissora,
)
from data_pipeline.us import enrichment  # noqa: E402

TABELA_BACKUP = "market_us.ligacao_vivas_backup"
TABELAS_DEMONSTRACAO = ("income_statements", "balance_sheets", "cash_flow_statements")
FONTE_MCAP = "derived_price_x_pit_shares"

DDL_BACKUP = f"""
    CREATE TABLE IF NOT EXISTS {TABELA_BACKUP} (
        run_key               TEXT        NOT NULL,
        asset_id              INTEGER     NOT NULL,
        symbol                TEXT        NOT NULL,
        company_id            INTEGER     NOT NULL,
        cik                   TEXT,
        status_antes          TEXT,
        motivo_antes          TEXT,
        classified_at_antes   TIMESTAMPTZ,
        updated_at_antes      TIMESTAMPTZ,
        aplicado_em           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        desfeito_em           TIMESTAMPTZ,
        erros_fechados        BIGINT[],
        PRIMARY KEY (run_key, asset_id)
    )
"""

# Tabela criada antes de `erros_fechados` existir: a coluna entra sem perder linha.
DDL_BACKUP_COLUNA = f"ALTER TABLE {TABELA_BACKUP} ADD COLUMN IF NOT EXISTS erros_fechados BIGINT[]"

# Empresas criadas pela rodada: ativas, da SEC, nascidas entre o inicio e o fim
# de CADA execucao registrada em `ingestion_runs` cujo run_key e o informado ou
# comeca por ele + `_` (a ingestao grava um run_key por execucao: `..._AAAAMMDD_HHMMSS`).
SQL_COORTE = """
    SELECT DISTINCT c.id AS company_id, c.cik
    FROM market_us.companies c
    JOIN market_us.ingestion_runs r
      ON r.run_key = :run OR r.run_key LIKE replace(:run, '_', '\\_') || '\\_%'
    WHERE c.source = 'sec_edgar' AND c.is_active
      AND c.cik IS NOT NULL
      AND r.finished_at IS NOT NULL
      AND c.created_at BETWEEN r.started_at AND r.finished_at
"""

# Execucao que nao chegou ao `finish_run` (processo interrompido): sem limite
# superior, a janela dela engoliria as execucoes seguintes. So coorte fechada vale.
SQL_NAO_FINALIZADAS = """
    SELECT r.run_key FROM market_us.ingestion_runs r
    WHERE (r.run_key = :run OR r.run_key LIKE replace(:run, '_', '\\_') || '\\_%')
      AND r.finished_at IS NULL
"""

# Ativo VIVO (ativo e nao deslistado) sem vinculo cujo erro aberto
# `cik_sem_empresa` aponta para o CIK de uma empresa da coorte. O erro sozinho nao
# prova que o ativo vive: `log_unlinked_assets` registra todo ativo sem vinculo.
SQL_CANDIDATOS = """
    SELECT a.id AS asset_id, a.symbol, co.company_id, co.cik,
           a.analysis_status, a.status_reason, a.classified_at, a.updated_at
    FROM market_us.assets a
    JOIN market_us.ingestion_errors e
      ON e.symbol = a.symbol AND e.error_type = 'cik_sem_empresa' AND e.resolved = FALSE
    JOIN ({coorte}) co
      ON co.cik = lpad(substring(e.message from 'CIK ([0-9]+)'), 10, '0')
    WHERE a.company_id IS NULL AND a.analysis_status = 'unresolved'
      AND a.is_active AND NOT a.is_delisted
"""


def _engine():
    from scripts.publish_fii_selection_from_local import _warehouse_url
    return create_engine(_warehouse_url())


def escolher_simbolos(candidatos: list[dict], giro: dict[str, float | None]) -> dict[int, str]:
    """Simbolo que representa cada empresa nas demonstracoes.

    Um CIK com mais de um ticker fica com o de maior giro (a mesma regra de
    `ticker_principal_da_emissora`, a que a classificacao usa para eleger o
    ticker da emissora). Empresa com um ticker so fica com ele.
    """
    por_empresa: dict[int, dict[str, float | None]] = {}
    for c in candidatos:
        por_empresa.setdefault(int(c["company_id"]), {})[str(c["symbol"]).upper()] = \
            giro.get(c["symbol"])
    escolhidos: dict[int, str] = {}
    for cid, sims in por_empresa.items():
        if len(sims) == 1:
            escolhidos[cid] = next(iter(sims))
            continue
        # A classificacao exclui a classe adicional (ABCP de ABC) qualquer que seja
        # o giro; o simbolo das demonstracoes tem de ser de quem sobrevive.
        vivos = {s: g for s, g in sims.items()
                 if classe_adicional_da_mesma_companhia(s, tuple(sims)) is None}
        escolhidos[cid] = ticker_principal_da_emissora(vivos or sims)
    return escolhidos


def foto_assets(conn) -> dict[int, tuple]:
    return {int(r[0]): (r[1], r[2], r[3]) for r in conn.execute(text(
        "SELECT id, company_id, analysis_status, status_reason FROM market_us.assets"))}


def ler_candidatos(conn, run_key: str) -> list[dict]:
    sql = SQL_CANDIDATOS.format(coorte=SQL_COORTE)
    return [dict(r) for r in conn.execute(text(sql), {"run": run_key}).mappings()]


def _giro(conn, simbolos: list[str]) -> dict[str, float | None]:
    return {r[0]: r[1] for r in conn.execute(text("""
        SELECT symbol, AVG(close * volume) FROM market_us.prices_daily
        WHERE symbol = ANY(:s) AND close IS NOT NULL AND volume IS NOT NULL
          AND date >= (SELECT MAX(date) - 60 FROM market_us.prices_daily
                       WHERE close IS NOT NULL)
        GROUP BY symbol"""), {"s": simbolos})}


def sql_mcap_restrito() -> str:
    """A SQL de `derive_market_cap_history`, so para os simbolos da coorte."""
    base = enrichment._SQL_MARKET_CAP_UPSERT
    ancora = "WHERE p.adjusted_close > 0"
    assert base.count(ancora) == 1, "a SQL do valor de mercado mudou; revisar"
    return base.replace(ancora, ancora + " AND p.symbol = ANY(:simbolos)")


def refazer_mcap_restrito(conn, simbolos: list[str]) -> dict:
    """Upsert do valor de mercado dos `simbolos` + saida do que a regra nao produz mais.

    Espelha `derive_market_cap_history` (upsert, depois remocao das linhas derivadas
    que ficaram para tras, com o mesmo piso de cardinalidade), mas so para a coorte e
    na transacao de quem chama. `NOW()` e o inicio da transacao, igual ao
    `ingested_at` que o upsert grava; linha derivada mais velha e fossil.
    """
    if not simbolos:
        return {"upsert": 0, "antes": 0, "mantidas": 0, "fosseis_removidos": 0}
    antes = int(conn.execute(text(
        "SELECT COUNT(*) FROM market_us.market_cap_history "
        "WHERE symbol = ANY(:s) AND source = :f"), {"s": simbolos, "f": FONTE_MCAP}).scalar() or 0)
    mudou = conn.execute(text(sql_mcap_restrito()), {"simbolos": simbolos}).rowcount
    mantidas = int(conn.execute(text(
        "SELECT COUNT(*) FROM market_us.market_cap_history "
        "WHERE symbol = ANY(:s) AND source = :f AND ingested_at >= NOW()"),
        {"s": simbolos, "f": FONTE_MCAP}).scalar() or 0)
    removidas = 0
    if enrichment.pode_remover_fosseis(antes, mantidas):
        removidas = int(conn.execute(text(
            "DELETE FROM market_us.market_cap_history "
            "WHERE symbol = ANY(:s) AND source = :f AND ingested_at < NOW()"),
            {"s": simbolos, "f": FONTE_MCAP}).rowcount or 0)
    return {"upsert": int(mudou or 0), "antes": antes, "mantidas": mantidas,
            "fosseis_removidos": removidas}


def planejar(conn, run_key: str) -> dict:
    abertas = [str(r[0]) for r in conn.execute(text(SQL_NAO_FINALIZADAS), {"run": run_key})]
    if abertas:
        return {"coorte": [], "candidatos": [], "simbolos": [], "mcap_ja_existente": 0,
                "nao_finalizadas": abertas}
    cands = ler_candidatos(conn, run_key)
    coorte = [dict(r) for r in conn.execute(text(SQL_COORTE), {"run": run_key}).mappings()]
    simbolos = sorted({str(c["symbol"]) for c in cands})
    ja_mcap = int(conn.execute(text(
        "SELECT COUNT(*) FROM market_us.market_cap_history WHERE symbol = ANY(:s)"),
        {"s": simbolos}).scalar() or 0) if simbolos else 0
    return {"coorte": coorte, "candidatos": cands, "simbolos": simbolos,
            "mcap_ja_existente": ja_mcap, "nao_finalizadas": []}


def _ligados_sem_classificar(conn, run_key: str) -> set[int]:
    """Ativos do backup desta rodada ja ligados, mas ainda `unresolved`.

    Sobram quando a rodada caiu entre o vinculo (uma transacao) e a classificacao
    (outra): o candidato some (ja tem empresa), e so falta classificar.
    """
    if not conn.execute(text("SELECT to_regclass(:t)"), {"t": TABELA_BACKUP}).scalar():
        return set()
    return {int(r[0]) for r in conn.execute(text(f"""
        SELECT b.asset_id FROM {TABELA_BACKUP} b
        JOIN market_us.assets a ON a.id = b.asset_id
        WHERE b.run_key = :r AND b.desfeito_em IS NULL
          AND a.company_id IS NOT NULL AND a.analysis_status = 'unresolved'"""),
        {"r": run_key})}


def _classificar_e_conferir(engine, ids: set[int], antes: dict) -> tuple[dict, list[int]]:
    classe = enrichment.classify_assets(engine, ids=ids)
    with engine.connect() as conn:
        depois = foto_assets(conn)
    fora = sorted({i for i in depois if depois[i] != antes.get(i)} - ids)
    return classe, fora


def aplicar(engine, run_key: str) -> dict:
    with engine.begin() as conn:
        plano = planejar(conn, run_key)
        if plano["nao_finalizadas"]:
            return {"aplicado": False, "motivo": "execucao nao finalizada",
                    "execucoes": plano["nao_finalizadas"]}
        cands = plano["candidatos"]
        if not cands:
            pend = _ligados_sem_classificar(conn, run_key)
            if not pend:
                return {"aplicado": False, "motivo": "nenhum candidato",
                        "coorte": len(plano["coorte"])}
            antes_retomada = foto_assets(conn)
    if not cands:
        classe, fora = _classificar_e_conferir(engine, pend, antes_retomada)
        return {"aplicado": True, "retomada": True, "run_key": run_key,
                "ativos_classificados": len(pend),
                "ativos_alterados_fora_do_escopo": len(fora), "ids_fora_do_escopo": fora[:20],
                "statuses": classe["statuses"]}
    with engine.begin() as conn:
        if plano["mcap_ja_existente"]:
            # O desfazer apaga o valor de mercado "derivado" desses simbolos; se ja
            # havia linha, ele apagaria dado que nao e deste passo.
            return {"aplicado": False, "motivo": "ja ha valor de mercado desses simbolos",
                    "mcap_ja_existente": plano["mcap_ja_existente"]}
        conn.execute(text(DDL_BACKUP))
        conn.execute(text(DDL_BACKUP_COLUNA))
        antes = foto_assets(conn)
        giro = _giro(conn, plano["simbolos"])
        principal = escolher_simbolos(cands, giro)
        conn.execute(text(f"""
            INSERT INTO {TABELA_BACKUP}
              (run_key, asset_id, symbol, company_id, cik, status_antes, motivo_antes,
               classified_at_antes, updated_at_antes)
            VALUES (:run, :asset_id, :symbol, :company_id, :cik, :analysis_status,
                    :status_reason, :classified_at, :updated_at)
            ON CONFLICT (run_key, asset_id) DO UPDATE SET
              symbol = EXCLUDED.symbol, company_id = EXCLUDED.company_id, cik = EXCLUDED.cik,
              status_antes = EXCLUDED.status_antes, motivo_antes = EXCLUDED.motivo_antes,
              classified_at_antes = EXCLUDED.classified_at_antes,
              updated_at_antes = EXCLUDED.updated_at_antes,
              aplicado_em = NOW(), desfeito_em = NULL"""),
            [{**c, "run": run_key} for c in cands])
        conn.execute(text("""
            UPDATE market_us.assets a SET company_id = :cid, updated_at = NOW()
            WHERE a.id = :aid AND a.company_id IS NULL"""),
            [{"cid": c["company_id"], "aid": c["asset_id"]} for c in cands])
        simbolos_dem = 0
        for tabela in TABELAS_DEMONSTRACAO:
            for cid, simbolo in principal.items():
                simbolos_dem += conn.execute(text(f"""
                    UPDATE market_us.{tabela} SET symbol = :s
                    WHERE company_id = :cid AND symbol IS NULL"""),
                    {"s": simbolo, "cid": cid}).rowcount or 0
        mcap = conn.execute(text(sql_mcap_restrito()),
                            {"simbolos": plano["simbolos"]}).rowcount
        # Guarda os ids que ESTE passo fechou: o desfazer reabre so esses, e nao o
        # historico de erros antigos ja resolvidos do mesmo simbolo.
        fechados_ids: dict[str, list[int]] = {}
        for rid, sim in conn.execute(text("""
            UPDATE market_us.ingestion_errors SET resolved = TRUE
            WHERE error_type = 'cik_sem_empresa' AND resolved = FALSE
              AND symbol = ANY(:s)
            RETURNING id, symbol"""), {"s": plano["simbolos"]}):
            fechados_ids.setdefault(str(sim), []).append(int(rid))
        for sim, ids_erro in fechados_ids.items():
            conn.execute(text(f"""
                UPDATE {TABELA_BACKUP} SET erros_fechados = :ids
                WHERE run_key = :r AND symbol = :s"""),
                {"ids": ids_erro, "r": run_key, "s": sim})
        fechados = sum(len(v) for v in fechados_ids.values())
    ids = {int(c["asset_id"]) for c in cands}
    classe, fora = _classificar_e_conferir(engine, ids, antes)
    return {"aplicado": True, "run_key": run_key, "coorte": len(plano["coorte"]),
            "ativos_ligados": len(ids), "empresas": len({c["company_id"] for c in cands}),
            "linhas_de_demonstracao_com_simbolo": int(simbolos_dem),
            "linhas_de_valor_de_mercado": int(mcap or 0), "erros_fechados": int(fechados or 0),
            "ativos_alterados_fora_do_escopo": len(fora), "ids_fora_do_escopo": fora[:20],
            "statuses": classe["statuses"]}


def desfazer(engine, run_key: str) -> dict:
    with engine.begin() as conn:
        linhas = [dict(r) for r in conn.execute(text(
            f"SELECT * FROM {TABELA_BACKUP} WHERE run_key = :r AND desfeito_em IS NULL"),
            {"r": run_key}).mappings()]
        if not linhas:
            return {"desfeito": False, "motivo": "nada a desfazer"}
        simbolos = sorted({r["symbol"] for r in linhas})
        empresas = sorted({int(r["company_id"]) for r in linhas})
        conn.execute(text("""
            UPDATE market_us.assets SET company_id = NULL, analysis_status = :st,
              status_reason = :mo, classified_at = :ca, updated_at = :ua
            WHERE id = :aid"""),
            [{"aid": r["asset_id"], "st": r["status_antes"], "mo": r["motivo_antes"],
              "ca": r["classified_at_antes"], "ua": r["updated_at_antes"]} for r in linhas])
        for tabela in TABELAS_DEMONSTRACAO:
            conn.execute(text(f"""
                UPDATE market_us.{tabela} SET symbol = NULL
                WHERE company_id = ANY(:c) AND symbol = ANY(:s)"""),
                {"c": empresas, "s": simbolos})
        mcap = conn.execute(text(
            "DELETE FROM market_us.market_cap_history WHERE symbol = ANY(:s) AND source = :f"),
            {"s": simbolos, "f": FONTE_MCAP}).rowcount
        # So os erros que o `aplicar` fechou (ids guardados). Linha sem registro
        # (backup de antes da coluna) nao reabre nada: melhor deixar fechado do que
        # reabrir erro antigo que ja estava resolvido.
        ids_erro = sorted({int(i) for r in linhas for i in (r.get("erros_fechados") or [])})
        reabertos = conn.execute(text("""
            UPDATE market_us.ingestion_errors SET resolved = FALSE
            WHERE error_type = 'cik_sem_empresa' AND resolved = TRUE AND id = ANY(:i)"""),
            {"i": ids_erro}).rowcount if ids_erro else 0
        sem_registro = sum(1 for r in linhas if r.get("erros_fechados") is None)
        conn.execute(text(f"""
            UPDATE {TABELA_BACKUP} SET desfeito_em = NOW()
            WHERE run_key = :r AND desfeito_em IS NULL"""), {"r": run_key})
    return {"desfeito": True, "ativos": len(linhas), "valor_de_mercado_apagado": int(mcap or 0),
            "erros_reabertos": int(reabertos or 0), "ativos_sem_registro_de_erros": sem_registro}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run-key", required=True,
                    help="run_key da ingestao --alvo ativos (define a coorte)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--aplicar", action="store_true", help="grava (padrao: simulacao)")
    g.add_argument("--desfazer", action="store_true", help="devolve a coorte ao estado anterior")
    a = ap.parse_args(argv)
    eng = _engine()
    if a.desfazer:
        r = desfazer(eng, a.run_key)
    elif a.aplicar:
        r = aplicar(eng, a.run_key)
    else:
        with eng.connect() as conn:
            p = planejar(conn, a.run_key)
        if p["nao_finalizadas"]:
            print(json.dumps({"simulacao": True, "motivo": "execucao nao finalizada",
                              "execucoes": p["nao_finalizadas"]}, ensure_ascii=False))
            return 1
        r = {"simulacao": True, "coorte": len(p["coorte"]), "ativos_candidatos": len(p["candidatos"]),
             "empresas": len({c["company_id"] for c in p["candidatos"]}),
             "valor_de_mercado_ja_existente": p["mcap_ja_existente"]}
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
    return 2 if r.get("ativos_alterados_fora_do_escopo") else 0


if __name__ == "__main__":
    raise SystemExit(main())
