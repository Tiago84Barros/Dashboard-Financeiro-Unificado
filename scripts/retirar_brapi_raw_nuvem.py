"""Retira o payload bruto da brapi do Supabase, depois de conferir que o armazém o tem.

``market.brapi_raw_payloads`` era a maior tabela do Supabase: 77,3 MB de
500,4 MB medidos em 12/12/2026 (1.562 ``quote`` com 49,9 MB e 1.991
``quote_fii_full`` com 13,9 MB de JSON). O app publicado não a lê. Quem a
alimentava eram os jobs do GitHub Actions, que agora gravam o bruto em arquivo
(``data_pipeline/market/brapi_raw_arquivo.py``) e o armazém o importa
(``scripts/importar_brapi_raw_actions.py``).

Este script esvazia a tabela na nuvem. A tabela FICA, vazia: DROP/CREATE
reiniciaria o BIGSERIAL, e os ``raw_payload_id`` das demonstrações que já estão
no Supabase passariam a apontar para payloads novos que não são a origem deles
(o incidente de 01/09/2026, ``chave_de_payload`` em
``scripts/archive_remote_brapi_raw.py``). Tabela vazia conta como ausente para
``core.b3_validation.payloads_brutos_presentes``: a Validação B3 cai na contagem
publicada do armazém e o reprocesso de proventos, na regra de ``market.dividends``.

Sem ``--apply`` é simulação: só lê, com a sessão da nuvem em modo somente
leitura, e mostra o que faria e o que bloqueia. Bloqueia quando:

- algum payload da nuvem não está no manifesto do armazém, ou algum conteúdo
  de sucesso não tem cópia no armazém (rode antes
  ``scripts/archive_remote_brapi_raw.py``);
- a nuvem recebeu payload nas últimas ``--quieto-horas`` (26 h): o coletor
  ainda grava lá, e a retirada seria refeita amanhã;
- a contagem publicada da linhagem (``data/public/b3_linhagem.json``) falta ou
  está velha: é ela que a Validação B3 mostra com a tabela vazia;
- há sessão ``idle in transaction`` na nuvem: o VACUUM FULL ficaria parado.

Com ``--apply``, só se nada bloqueia:

1. grava no ARMAZÉM o mapa ``market.brapi_remote_retirada`` (id remoto →
   identidade do payload → id local), para os ponteiros das demonstrações da
   nuvem continuarem resolvíveis depois da retirada;
2. apaga na nuvem, em lotes, SÓ os ids conferidos (``DELETE ... WHERE id =
   ANY(:ids)``). Não há FK de outra tabela para esta na nuvem (medido em
   12/12/2026: só a ``supersedes_id`` da própria tabela, ON DELETE SET NULL);
3. ``VACUUM (FULL, ANALYZE)`` em AUTOCOMMIT, que devolve o disco.

Nunca DROP, CREATE ou TRUNCATE na nuvem. Rode fora das 19:30 (rotina noturna)
e das ~23:00 de Brasília (jobs do GitHub Actions).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import b3_validation as bv  # noqa: E402
from core.destino_local import exigir_local  # noqa: E402
from scripts.archive_remote_brapi_raw import (  # noqa: E402
    chave_de_payload,
    chaves_sem_manifesto,
)
from scripts.enxugar_supabase_nuvem import (  # noqa: E402
    _engine,
    _sessoes_travadas,
    _tamanho_banco,
)

TABELA = "market.brapi_raw_payloads"
MAPA = "market.brapi_remote_retirada"
QUIETO_HORAS = 26
LOTE_DELETE = 500
#: O que sobra de uma tabela vazia depois do VACUUM FULL: uma página por índice
#: e a do TOAST. Medido em 12/12/2026: 4 índices.
RESIDUO_BYTES = 8192 * 6

DDL_MAPA = f"""
CREATE TABLE IF NOT EXISTS {MAPA} (
    lote TEXT NOT NULL,
    remote_id BIGINT NOT NULL,
    endpoint TEXT NOT NULL,
    ticker TEXT,
    fetched_at TIMESTAMP WITH TIME ZONE NOT NULL,
    request_status TEXT NOT NULL,
    content_sha256 TEXT,
    local_payload_id BIGINT,
    casamento TEXT,
    retirada_em TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (lote, remote_id)
)
"""

_METADADOS = text(f"""
    SELECT id, endpoint, ticker, fetched_at, request_status, content_sha256
    FROM {TABELA} ORDER BY id
""")


# ── leitura ─────────────────────────────────────────────────────────────────

def ler_nuvem(conn) -> dict[str, Any]:
    """Tudo o que a decisão precisa da nuvem. Só leitura; sem o JSON do payload."""
    tamanho = conn.execute(text(
        f"SELECT pg_total_relation_size('{TABELA}')")).scalar()
    por_endpoint = [dict(r) for r in conn.execute(text(f"""
        SELECT endpoint, count(*) AS n,
               coalesce(sum(pg_column_size(payload_json)), 0) AS bytes,
               max(fetched_at) AS ultimo
        FROM {TABELA} GROUP BY endpoint ORDER BY 3 DESC""")).mappings()]
    fks = [dict(r) for r in conn.execute(text(f"""
        SELECT n.nspname || '.' || cl.relname AS tabela, con.conname AS nome,
               con.confdeltype AS ao_apagar
        FROM pg_constraint con
        JOIN pg_class cl ON cl.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = cl.relnamespace
        WHERE con.contype = 'f' AND con.confrelid = '{TABELA}'::regclass
          AND con.conrelid <> '{TABELA}'::regclass""")).mappings()]
    return {
        "linhas": [dict(r) for r in conn.execute(_METADADOS).mappings()],
        "tabela_bytes": int(tamanho or 0),
        "banco_mb": _tamanho_banco(conn),
        "por_endpoint": por_endpoint,
        "fks_externas": fks,
        "sessoes_travadas": [str(s) for s in _sessoes_travadas(conn)],
    }


def ler_armazem(conn, linhas: list[dict]) -> dict[str, Any]:
    """Manifesto e payloads do armazém que podem cobrir as linhas da nuvem."""
    if not linhas:
        return {"manifesto": set(), "por_chave": {}, "por_hash": {}}
    desde = min(r["fetched_at"] for r in linhas)
    manifesto = {chave_de_payload(dict(r)) for r in conn.execute(text("""
        SELECT endpoint, fetched_at, request_status, ticker, content_sha256
        FROM market.brapi_remote_archive_manifest WHERE fetched_at >= :d"""),
        {"d": desde}).mappings()}
    por_chave: dict[tuple, int] = {}
    for r in conn.execute(text(f"""
            SELECT id, endpoint, fetched_at, request_status, ticker, content_sha256
            FROM {TABELA} WHERE fetched_at >= :d ORDER BY id"""),
            {"d": desde}).mappings():
        por_chave.setdefault(chave_de_payload(dict(r)), int(r["id"]))
    hashes = sorted({str(r["content_sha256"]) for r in linhas
                     if r.get("content_sha256") and r["request_status"] == "success"})
    por_hash: dict[str, int] = {}
    for i in range(0, len(hashes), 1000):
        for h, pid in conn.execute(text(f"""
                SELECT content_sha256, min(id) FROM {TABELA}
                WHERE content_sha256 IN :hs GROUP BY content_sha256""").bindparams(
                    _expanding("hs")), {"hs": hashes[i:i + 1000]}):
            por_hash[str(h)] = int(pid)
    return {"manifesto": manifesto, "por_chave": por_chave, "por_hash": por_hash}


def _pg(conn) -> bool:
    return conn.dialect.name == "postgresql"


def _expanding(nome: str):
    from sqlalchemy import bindparam
    return bindparam(nome, expanding=True)


# ── decisão (pura) ──────────────────────────────────────────────────────────

def _dt(valor) -> datetime | None:
    """``fetched_at`` como datetime com fuso (drivers sem tipo devolvem texto)."""
    if valor is None or isinstance(valor, datetime):
        dt = valor
    else:
        dt = datetime.fromisoformat(str(valor))
    if dt is not None and dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def casar(linha: dict, armazem: dict) -> tuple[int | None, str | None]:
    """Payload local que guarda esta linha da nuvem: pela identidade, senão pelo hash.

    O arquivamento copia UM payload por conteúdo (``first_id_by_missing_hash``):
    a mesma resposta coletada em dias diferentes vira uma linha local só. Por
    isso o hash é a segunda chave, e não um erro de casamento.
    """
    pid = armazem["por_chave"].get(chave_de_payload(linha))
    if pid is not None:
        return pid, "chave"
    h = linha.get("content_sha256")
    if h and str(h) in armazem["por_hash"]:
        return armazem["por_hash"][str(h)], "hash"
    return None, None


def avaliar(nuvem: dict, armazem: dict, *, agora: datetime,
            linhagem: dict | None, quieto_horas: int = QUIETO_HORAS) -> dict[str, Any]:
    linhas = nuvem["linhas"]
    sem_manifesto = chaves_sem_manifesto(linhas, armazem["manifesto"])
    # Todo payload de sucesso precisa de cópia local, com ou sem hash. A
    # migration 024 criou ``content_sha256`` sem preencher o passado, e o
    # arquivamento põe a linha sem hash no manifesto mas só copia o corpo de
    # quem tem hash: o manifesto sozinho não prova que o corpo existe no armazém.
    sem_copia = sorted(
        r["id"] for r in linhas
        if r["request_status"] == "success" and casar(r, armazem)[0] is None)
    sem_copia_sem_hash = sum(
        1 for r in linhas
        if r["id"] in set(sem_copia) and not r.get("content_sha256"))
    ultimo = _dt(max((r["fetched_at"] for r in linhas), default=None))
    bloqueios: list[str] = []
    if sem_manifesto:
        bloqueios.append(f"{len(sem_manifesto)} payload(s) da nuvem fora do manifesto "
                         "do armazém: rode scripts/archive_remote_brapi_raw.py")
    if sem_copia:
        extra = (f" ({sem_copia_sem_hash} sem content_sha256: o arquivamento não copia "
                 "o corpo deles; copie-os para o armazém antes, pela mesma identidade "
                 "do manifesto)" if sem_copia_sem_hash else "")
        bloqueios.append(f"{len(sem_copia)} payload(s) de sucesso sem cópia no armazém: "
                         f"rode scripts/archive_remote_brapi_raw.py{extra}")
    if ultimo is not None and agora - ultimo < timedelta(hours=quieto_horas):
        bloqueios.append(f"a nuvem recebeu payload em {ultimo.isoformat()}, há menos de "
                         f"{quieto_horas} h: o coletor ainda grava lá")
    if linhagem is None:
        bloqueios.append("data/public/b3_linhagem.json ausente ou inválido: rode "
                         "scripts/publish_b3_linhagem.py (a Validação B3 lê ele com a "
                         "tabela vazia)")
    elif linhagem.get("velho"):
        bloqueios.append(f"data/public/b3_linhagem.json velho ({linhagem.get('idade_dias')} "
                         "dias): rode scripts/publish_b3_linhagem.py")
    if nuvem["sessoes_travadas"]:
        bloqueios.append("sessão idle in transaction na nuvem: o VACUUM FULL ficaria parado")
    if nuvem["fks_externas"]:
        bloqueios.append("há FK de outra tabela para a de payloads: o DELETE alteraria "
                         f"as linhas dela ({nuvem['fks_externas']})")
    casados = [casar(r, armazem)[1] for r in linhas]
    ganho = max(0, nuvem["tabela_bytes"] - RESIDUO_BYTES) / 1048576.0
    return {
        "linhas_na_nuvem": len(linhas),
        "por_endpoint": nuvem["por_endpoint"],
        "ultimo_payload_na_nuvem": ultimo.isoformat() if ultimo else None,
        "tabela_mb": round(nuvem["tabela_bytes"] / 1048576.0, 1),
        "banco_mb_antes": nuvem["banco_mb"],
        "ganho_estimado_mb": round(ganho, 1),
        "banco_mb_estimado_depois": round(nuvem["banco_mb"] - ganho, 1),
        "fora_do_manifesto": len(sem_manifesto),
        "sucesso_sem_copia": len(sem_copia),
        "sucesso_sem_copia_sem_hash": sem_copia_sem_hash,
        "casamento": {"chave": casados.count("chave"), "hash": casados.count("hash"),
                      "sem_copia_local": casados.count(None)},
        "linhagem_publicada": None if linhagem is None else {
            "gerado_em": linhagem.get("gerado_em"),
            "idade_dias": linhagem.get("idade_dias"), "velho": linhagem.get("velho")},
        "fks_externas": nuvem["fks_externas"],
        "sessoes_travadas": nuvem["sessoes_travadas"],
        "bloqueios": bloqueios,
    }


# ── escrita ─────────────────────────────────────────────────────────────────

def gravar_mapa(local, linhas: list[dict], armazem: dict, lote: str) -> int:
    """Grava no armazém a relação id remoto → payload local. Idempotente por lote."""
    exigir_local(local, o_que="mapa da retirada do payload bruto")
    registros = []
    for r in linhas:
        pid, como = casar(r, armazem)
        registros.append({
            "lote": lote, "remote_id": int(r["id"]), "endpoint": r["endpoint"],
            "ticker": r.get("ticker"), "fetched_at": r["fetched_at"],
            "request_status": r["request_status"],
            "content_sha256": r.get("content_sha256"),
            "local_payload_id": pid, "casamento": como})
    with local.begin() as conn:
        conn.execute(text(DDL_MAPA))
        conn.execute(text(f"DELETE FROM {MAPA} WHERE lote = :l"), {"l": lote})
        if registros:
            conn.execute(text(f"""
                INSERT INTO {MAPA} (lote, remote_id, endpoint, ticker, fetched_at,
                    request_status, content_sha256, local_payload_id, casamento)
                VALUES (:lote, :remote_id, :endpoint, :ticker, :fetched_at,
                    :request_status, :content_sha256, :local_payload_id, :casamento)
            """), registros)
    return len(registros)


def apagar_na_nuvem(nuvem, ids: list[int]) -> int:
    """DELETE só dos ids conferidos, em lotes. Linha que chegou depois fica."""
    apagadas = 0
    # Na nuvem a engine é AUTOCOMMIT: cada lote é um DELETE atômico e já gravado.
    for i in range(0, len(ids), LOTE_DELETE):
        with nuvem.begin() as c:
            if _pg(c):
                c.execute(text("SET lock_timeout = '30s'"))
            r = c.execute(text(f"DELETE FROM {TABELA} WHERE id IN :ids").bindparams(
                _expanding("ids")), {"ids": ids[i:i + LOTE_DELETE]})
            apagadas += max(0, int(r.rowcount or 0))
    return apagadas


def compactar_na_nuvem(nuvem) -> dict[str, Any]:
    with nuvem.connect() as c:  # AUTOCOMMIT: VACUUM não roda em transação
        c.execute(text("SET lock_timeout = '30s'"))
        c.execute(text(f"VACUUM (FULL, ANALYZE) {TABELA}"))
        return {
            "restantes": int(c.execute(text(f"SELECT count(*) FROM {TABELA}")).scalar()),
            "tabela_mb_depois": round(int(c.execute(text(
                f"SELECT pg_total_relation_size('{TABELA}')")).scalar()) / 1048576.0, 1),
            "banco_mb_depois": _tamanho_banco(c),
        }


# ── orquestração ────────────────────────────────────────────────────────────

def executar(nuvem, local, *, aplicar: bool, agora: datetime | None = None,
             artefato: Path | None = None, quieto_horas: int = QUIETO_HORAS) -> dict:
    agora = agora or datetime.now(timezone.utc)
    with nuvem.connect() as c:
        if _pg(c):  # a leitura não tem como escrever: a nuvem recusa
            c.execute(text("SET default_transaction_read_only = on"))
        dados_nuvem = ler_nuvem(c)
        if _pg(c):
            c.execute(text("SET default_transaction_read_only = off"))
    with local.connect() as c:
        armazem = ler_armazem(c, dados_nuvem["linhas"])
    rel = {"aplicar": aplicar, **avaliar(
        dados_nuvem, armazem, agora=agora,
        linhagem=bv.ler_artefato_linhagem(artefato, agora=agora),
        quieto_horas=quieto_horas)}
    if not aplicar:
        return rel
    if rel["bloqueios"]:
        rel["abortado"] = "há bloqueios: nada foi gravado nem apagado"
        return rel
    lote = agora.strftime("%Y%m%dT%H%M%SZ")
    rel["lote"] = lote
    rel["mapa_gravado"] = gravar_mapa(local, dados_nuvem["linhas"], armazem, lote)
    ids = [int(r["id"]) for r in dados_nuvem["linhas"]]
    rel["apagadas"] = apagar_na_nuvem(nuvem, ids)
    rel.update(compactar_na_nuvem(nuvem))
    return rel


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true",
                    help="grava o mapa no armazém e apaga na nuvem (sem isso, só simula)")
    ap.add_argument("--quieto-horas", type=int, default=QUIETO_HORAS,
                    help="horas sem payload novo na nuvem exigidas antes de apagar")
    args = ap.parse_args(argv)
    from scripts.publish_b3_tickers_from_local import _remote_url
    from scripts.publish_fii_selection_from_local import _warehouse_url
    url = _remote_url()
    if not url:
        print("URL do Supabase ausente (SUPABASE_UNIFICADO_URL / DATABASE_URL)",
              file=sys.stderr)
        return 2
    rel = executar(_engine(url, remote=True), _engine(_warehouse_url(), remote=False),
                   aplicar=args.apply, quieto_horas=args.quieto_horas)
    print(json.dumps(rel, indent=2, ensure_ascii=False, default=str))
    return 1 if rel.get("abortado") else 0


if __name__ == "__main__":
    raise SystemExit(main())
