"""Enxuga o Supabase: leva o que o app publicado não lê para o armazém local.

Pedido do usuário de 08/12/2026 (Supabase em 540,8 MB, acima dos 500 MB do
plano free): "coloque tudo dentro do armazém local", menos Controle Financeiro
e Investimentos. Este script faz só o que NÃO muda o que o app mostra:

1. ``market.troca_codigo_backup`` (6,7 MB): trilha de reversão de uma migração
   de códigos de ticker. Só ETL e script leem. Vai inteira para o armazém como
   ``market.troca_codigo_backup_nuvem`` (uma cópia nova a cada rodada, nunca
   sobrescreve; conferida linha a linha por assinatura
   md5, não por contagem) e só então sai da nuvem.
2. Índices que o banco nunca usou (``idx_scan = 0``, estatística nunca zerada)
   e um dos dois índices únicos idênticos de ``docs_corporativos``. Dois
   índices quase sem uso (medidos em 12/12/2026) caem se o uso não tiver
   passado do medido: ver ``INDICES_POUCO_USADOS``. Com a estatística do banco
   zerada, nenhum índice cai: ``idx_scan = 0`` deixaria de significar "nunca".
3. ``VACUUM FULL`` das tabelas inchadas. O cache bruto da brapi tinha 108 MB de
   TOAST para ~57 MB de dado vivo: a poda diária faz DELETE, e DELETE não
   devolve disco. Medido em 12/12/2026: 77,2 MB no disco para 60,1 MB de dado
   vivo; o VACUUM FULL devolve ~17 MB. Ele trava a tabela (ACCESS EXCLUSIVE)
   e precisa de ~60 MB livres para a cópia: rode fora das 19:30 (rotina
   noturna) e das ~23:00 de Brasília (coleta de FIIs do GitHub Actions).

Sem ``--apply`` é simulação: só lê e mostra o que faria. Com ``--apply`` grava
na nuvem, então só rode com autorização. O VACUUM FULL roda por conexão direta
em AUTOCOMMIT (o editor SQL do Supabase corta em ~2 min) e recusa começar com
sessão ``idle in transaction`` aberta, que o deixaria parado em ``Lock``.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.publish_b3_tickers_from_local import _remote_url  # noqa: E402
from scripts.publish_fii_selection_from_local import _warehouse_url  # noqa: E402

BACKUP_NUVEM = "market.troca_codigo_backup"
BACKUP_LOCAL = "market.troca_codigo_backup_nuvem"

#: Índices candidatos. Só caem se, NA HORA, ainda tiverem idx_scan = 0 e não
#: forem PK nem único (exceto a cópia idêntica de docs_corporativos abaixo).
INDICES_SEM_USO = (
    "market.idx_dqlog_table",
    "public.idx_dul_job_name",
    "public.idx_asset_quotes_ts",
)
#: Dois índices únicos idênticos sobre doc_hash: fica um, cai o outro.
#: Índices QUASE sem uso, com o uso medido em 12/12/2026 (``idx_scan`` desde a
#: criação; estatística nunca zerada). Caem só se, na hora, o uso não tiver
#: passado do medido: uso novo quer dizer que uma consulta nova precisa deles.
INDICES_POUCO_USADOS = {
    # 2,9 MB. confidence_score só aparece como filtro ao lado de ticker e ano
    # (core/market_read.py), que têm índice próprio. 1 leitura, em 16/08/2026.
    "market.idx_calcmetric_conf": 1,
    # 2,9 MB. available_at só aparece no ORDER BY depois de ticker e ano, o
    # que idx_metric_vintages_lookup já cobre. 15 leituras, a última em 13/11.
    "market.idx_metric_vintages_available": 15,
}
INDICE_UNICO_DUPLICADO = ("public", "docs_corporativos_doc_hash_uq",
                          "docs_corporativos_uq_hash")

#: Tabelas a compactar. VACUUM FULL trava a tabela para leitura enquanto
#: reescreve, então só entram as que valem a pena: o cache da brapi (o app
#: publicado não o lê) e prices_monthly dos EUA (15% de linhas mortas, ~1 min).
#: calculated_metrics e historical_prices da B3 têm pouco a devolver (<4 MB) e
#: o app lê as duas o tempo todo: ficam de fora.
VACUUM_FULL = ("market.brapi_raw_payloads", "market_us.prices_monthly")


def _engine(url: str, *, remote: bool):
    parsed = make_url(url)
    if parsed.drivername in {"postgresql", "postgres"}:
        parsed = parsed.set(drivername="postgresql+psycopg2")
    kwargs: dict = {"future": True}
    if remote:
        parsed = parsed.update_query_dict({"sslmode": "require"})
        kwargs["connect_args"] = {"connect_timeout": 60,
                                  "options": "-c statement_timeout=0 -c TimeZone=UTC"}
        kwargs["poolclass"] = NullPool
        kwargs["isolation_level"] = "AUTOCOMMIT"
    else:
        kwargs["connect_args"] = {"options": "-c TimeZone=UTC"}
    return create_engine(parsed, **kwargs)


_ASSINATURA = ("SELECT count(*) AS n, md5(coalesce(string_agg(t::text, '|' "
              "ORDER BY id), '')) AS sig FROM {tabela} t")


def _assinatura(conn, tabela: str) -> tuple[int, str]:
    r = conn.execute(text(_ASSINATURA.format(tabela=tabela))).one()
    return int(r.n), str(r.sig)


def _mb(conn, nome: str) -> float:
    return float(conn.execute(text(
        "SELECT round(pg_total_relation_size(CAST(:t AS regclass))/1048576.0, 1)"),
        {"t": nome}).scalar() or 0)


def _tamanho_banco(conn) -> float:
    return float(conn.execute(text(
        "SELECT round(pg_database_size(current_database())/1048576.0, 1)")).scalar())


def _sessoes_travadas(conn) -> list[tuple]:
    return [tuple(r) for r in conn.execute(text("""
        SELECT pid, state, now() - xact_start AS idade
        FROM pg_stat_activity
        WHERE datname = current_database() AND pid <> pg_backend_pid()
          AND state IN ('idle in transaction', 'idle in transaction (aborted)')
    """)).all()]


def _indice_ainda_sem_uso(conn, qualificado: str, teto: int = 0) -> bool:
    """O índice existe, não é PK nem único, e foi lido no máximo ``teto`` vezes."""
    schema, nome = qualificado.split(".", 1)
    r = conn.execute(text("""
        SELECT s.idx_scan, i.indisunique, i.indisprimary
        FROM pg_stat_user_indexes s JOIN pg_index i ON i.indexrelid = s.indexrelid
        WHERE s.schemaname = :s AND s.indexrelname = :n
    """), {"s": schema, "n": nome}).first()
    return (bool(r) and r.idx_scan <= teto
            and not r.indisunique and not r.indisprimary)


def _estatistica_zerada(conn) -> bool:
    """Alguém zerou a contagem de uso: ``idx_scan`` baixo deixa de provar desuso."""
    return conn.execute(text(
        "SELECT stats_reset IS NOT NULL FROM pg_stat_database "
        "WHERE datname = current_database()")).scalar() is True


def _unicos_identicos(conn) -> bool:
    schema, cai, fica = INDICE_UNICO_DUPLICADO
    defs = {r[0]: r[1] for r in conn.execute(text(
        "SELECT indexname, indexdef FROM pg_indexes "
        "WHERE schemaname = :s AND indexname = ANY(:n)"),
        {"s": schema, "n": [cai, fica]}).all()}
    if len(defs) != 2:
        return False
    norm = [d.split(" ON ", 1)[1] for d in defs.values()]
    return norm[0] == norm[1]


class _CopiaDiverge(Exception):
    """A cópia não fechou com a origem: a transação da nuvem é desfeita."""


def _destino_novo(local) -> str:
    """Nome livre para a cópia no armazém. NUNCA reaproveita nem apaga uma antiga.

    O ETL recria ``market.troca_codigo_backup`` na nuvem quando uma nova
    migração de códigos acontece, então a tabela nova só tem os lotes novos e
    reinicia os ids. Sobrescrever o arquivo antigo perderia a trilha de
    reversão dos lotes que já saíram da nuvem. Cada rodada guarda a sua cópia.
    """
    with local.connect() as c:
        if not c.execute(text("SELECT to_regclass(:t) IS NOT NULL"),
                         {"t": BACKUP_LOCAL}).scalar():
            return BACKUP_LOCAL
    return f"{BACKUP_LOCAL}_{datetime.now(timezone.utc):%Y%m%d_%H%M%S}"


def _arquivar_e_remover_backup(nuvem, local) -> dict:
    """Copia a tabela para o armazém, confere por assinatura e só então a apaga.

    Tudo na MESMA transação da nuvem, com a tabela travada: uma migração que
    gravasse um lote novo entre a leitura e o DROP perderia a trilha sem que a
    assinatura percebesse. Com a trava, quem tentar escrever espera; se a trava
    não vier em 30 s (migração em andamento), nada é apagado. Se a cópia
    divergir, a transação é desfeita e a tabela da nuvem fica intacta.
    """
    try:
        with nuvem.execution_options(isolation_level="READ COMMITTED").begin() as c:
            if not c.execute(text("SELECT to_regclass(:t) IS NOT NULL"),
                             {"t": BACKUP_NUVEM}).scalar():
                return {"estado": "ja_removida_da_nuvem"}
            c.execute(text("SET LOCAL lock_timeout = '30s'"))
            c.execute(text(f"LOCK TABLE {BACKUP_NUVEM} IN ACCESS EXCLUSIVE MODE"))
            n_origem, sig_origem = _assinatura(c, BACKUP_NUVEM)
            colunas = [r[0] for r in c.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'market' AND table_name = 'troca_codigo_backup' "
                "ORDER BY ordinal_position"))]
            # `linha` sobe como TEXTO: o driver parseia jsonb para float e
            # "21.340000" voltaria como "21.34" -- mesmo valor, outra escrita, e a
            # conferência por assinatura exata (corretamente) não fecharia.
            seleciona = ", ".join("linha::text AS linha" if k == "linha" else k
                                  for k in colunas)
            linhas = [dict(r) for r in c.execute(text(
                f"SELECT {seleciona} FROM {BACKUP_NUVEM} ORDER BY id")).mappings()]

            destino = _destino_novo(local)
            with local.begin() as d:
                d.execute(text(f"CREATE TABLE {destino} "
                               f"(LIKE market.troca_codigo_backup INCLUDING DEFAULTS)"))
                if linhas:
                    lista = ", ".join(colunas)
                    marcas = ", ".join("CAST(:linha AS jsonb)" if k == "linha"
                                       else f":{k}" for k in colunas)
                    d.execute(text(f"INSERT INTO {destino} ({lista}) VALUES ({marcas})"),
                              linhas)
                n_destino, sig_destino = _assinatura(d, destino)
            rel = {"destino": destino, "linhas": n_origem,
                   "assinatura_origem": sig_origem,
                   "assinatura_destino": sig_destino}
            if (n_origem, sig_origem) != (n_destino, sig_destino):
                raise _CopiaDiverge(rel)
            c.execute(text(f"DROP TABLE {BACKUP_NUVEM}"))
            return {"estado": "copiada_e_conferida", **rel}
    except _CopiaDiverge as e:
        return {"estado": "DIVERGE", **e.args[0]}


def executar(aplicar: bool) -> dict:
    nuvem = _engine(_remote_url(), remote=True)
    local = _engine(_warehouse_url(), remote=False)
    rel: dict = {"aplicar": aplicar}
    with nuvem.connect() as c:
        rel["banco_mb_antes"] = _tamanho_banco(c)
        rel["tabelas_mb_antes"] = {t: _mb(c, t) for t in VACUUM_FULL}
        rel["sessoes_travadas"] = [str(s) for s in _sessoes_travadas(c)]
        rel["estatistica_zerada"] = _estatistica_zerada(c)
        rel["indices_sem_uso_hoje"] = [] if rel["estatistica_zerada"] else (
            [i for i in INDICES_SEM_USO if _indice_ainda_sem_uso(c, i)]
            + [i for i, teto in INDICES_POUCO_USADOS.items()
               if _indice_ainda_sem_uso(c, i, teto)])
        rel["unicos_identicos"] = _unicos_identicos(c)
        existe = c.execute(text("SELECT to_regclass(:t) IS NOT NULL"),
                           {"t": BACKUP_NUVEM}).scalar()
        rel["backup_mb"] = _mb(c, BACKUP_NUVEM) if existe else 0.0
    if not aplicar:
        return rel

    if rel["sessoes_travadas"]:
        rel["abortado"] = "sessão idle in transaction aberta: VACUUM FULL ficaria parado"
        return rel

    copia = _arquivar_e_remover_backup(nuvem, local)
    rel["copia_backup"] = copia
    if copia["estado"] == "DIVERGE":
        rel["abortado"] = "cópia do backup não fechou: nada foi apagado"
        return rel
    with nuvem.connect() as c:
        # CONCURRENTLY: calculated_metrics é lida pelo app o tempo todo, e o
        # DROP comum a travaria. Roda fora de transação (a conexão é AUTOCOMMIT).
        for ind in rel["indices_sem_uso_hoje"]:
            c.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS {ind}"))
        if rel["unicos_identicos"]:
            schema, cai, _ = INDICE_UNICO_DUPLICADO
            c.execute(text(f"DROP INDEX IF EXISTS {schema}.{cai}"))
        for t in VACUUM_FULL:
            c.execute(text(f"VACUUM (FULL, ANALYZE) {t}"))
        rel["tabelas_mb_depois"] = {t: _mb(c, t) for t in VACUUM_FULL}
        rel["banco_mb_depois"] = _tamanho_banco(c)
    return rel


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true",
                    help="grava na nuvem (sem isso, só simula)")
    args = ap.parse_args()
    rel = executar(args.apply)
    print(json.dumps(rel, indent=2, ensure_ascii=False, default=str))
    return 1 if rel.get("abortado") or \
        rel.get("copia_backup", {}).get("estado") == "DIVERGE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
