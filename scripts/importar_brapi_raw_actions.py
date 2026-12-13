"""Importa no armazém local o payload bruto que os jobs do GitHub guardaram em artefato.

Desde 12/12/2026 os jobs que consultam a brapi no GitHub Actions (``refresh-fiis``
todo dia; ``refresh-b3``, ``bootstrap`` e ``validate`` à mão) não gravam mais
``market.brapi_raw_payloads`` no Supabase: com ``BRAPI_RAW_ARQUIVO`` definido,
``repository.save_raw_payload`` acrescenta cada resposta a um ``.jsonl.gz``, e o
workflow sobe o arquivo como artefato ``brapi-raw-<run_id>-<job>`` (30 dias).

Este script fecha o caminho: lista os artefatos pelo ``gh``, baixa os que ainda
não foram importados e regrava cada registro no armazém pela MESMA
``save_raw_payload`` -- deduplicação por hash, ``supersedes_id`` e impressão
digital da requisição saem da regra única, sem um INSERT paralelo. ``fetched_at``
e ``collected_at`` vêm da coleta, não da importação.

Cada artefato é uma transação, registrada em ``market.brapi_actions_importados``
(no armazém) junto com os registros lidos e os inseridos. Artefato já registrado
não é baixado de novo; artefato que falha não é registrado e volta na próxima
rodada. Artefato que expirou sem ter sido importado é relatado como perdido.

Uso::

    python scripts/importar_brapi_raw_actions.py            # simula: lista o que importaria
    python scripts/importar_brapi_raw_actions.py --apply    # importa no armazém
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from data_pipeline.market import brapi_raw_arquivo as arquivo  # noqa: E402

#: Prefixo dos artefatos que os workflows sobem (ver ``.github/workflows``).
PREFIXO = "brapi-raw-"

#: Livro-razão das importações, no armazém.
LIVRO = "market.brapi_actions_importados"

DDL_LIVRO = f"""
CREATE TABLE IF NOT EXISTS {LIVRO} (
    artifact_id  BIGINT PRIMARY KEY,
    run_id       BIGINT,
    nome         TEXT NOT NULL,
    criado_em    TIMESTAMPTZ,
    registros    INTEGER NOT NULL,
    inseridos    INTEGER NOT NULL,
    importado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

#: ``gh api`` devolve cada artefato numa linha (``@json`` sai cru, sem aspas).
JQ = (f'.artifacts[] | select(.name | startswith("{PREFIXO}")) | '
      '{id, name, expired, created_at, size_in_bytes, '
      'run_id: .workflow_run.id} | @json')

Executor = Callable[[list[str]], bytes]


def _executar(args: list[str]) -> bytes:
    """Roda o ``gh`` e devolve o stdout. Falha levanta ``RuntimeError`` legível."""
    try:
        feito = subprocess.run(args, capture_output=True, check=False, timeout=600)
    except FileNotFoundError as exc:
        raise RuntimeError("gh (GitHub CLI) não encontrado no PATH") from exc
    if feito.returncode != 0:
        erro = feito.stderr.decode("utf-8", "replace").strip()[:500]
        raise RuntimeError(f"{' '.join(args[:3])} saiu com {feito.returncode}: {erro}")
    return feito.stdout


def listar_artefatos(executar: Executor = _executar, *, repo: str = "{owner}/{repo}") -> list[dict]:
    """Artefatos ``brapi-raw-*`` do repositório, do mais antigo ao mais novo.

    A ordem importa: ``save_raw_payload`` escolhe o ``supersedes_id`` pela coleta
    mais recente já gravada, então importar em ordem cronológica mantém a cadeia.
    """
    saida = executar(["gh", "api", "--paginate",
                      f"repos/{repo}/actions/artifacts?per_page=100", "--jq", JQ])
    artefatos = [json.loads(linha) for linha in saida.decode("utf-8").splitlines()
                 if linha.strip()]
    return sorted(artefatos, key=lambda a: (a.get("created_at") or "", a["id"]))


def baixar(artefato: dict, executar: Executor = _executar, *,
           repo: str = "{owner}/{repo}") -> list[dict]:
    """Registros de um artefato. ``gh run download`` já descompacta o ZIP."""
    with tempfile.TemporaryDirectory(prefix="brapi_raw_") as pasta:
        args = ["gh", "run", "download", str(artefato["run_id"]),
                "--name", artefato["name"], "--dir", pasta]
        if repo != "{owner}/{repo}":
            args += ["--repo", repo]
        executar(args)
        registros: list[dict] = []
        for gz in sorted(Path(pasta).rglob("*.jsonl.gz")):
            registros.extend(arquivo.ler(gz))
        return registros


def _quando(valor):
    if not valor:
        return None
    return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))


def gravar_registro(conn, reg: dict) -> int | None:
    """Repete a chamada original de ``save_raw_payload``, agora no armazém."""
    from data_pipeline.market import repository as repo

    return repo.save_raw_payload(
        conn, reg.get("ticker"), reg["endpoint"], reg.get("payload"),
        status=reg.get("request_status") or "success",
        error=reg.get("error_message"),
        request_params=reg.get("request_params"),
        response_headers=reg.get("response_headers"),
        http_status=reg.get("http_status"),
        collected_at=_quando(reg.get("collected_at")),
        source_published_at=_quando(reg.get("source_published_at")),
        request_fingerprint=reg.get("request_fingerprint"),
        source=reg.get("source") or "brapi.dev",
        fetched_at=_quando(reg.get("fetched_at")),
    )


def _livro_existe(conn) -> bool:
    from sqlalchemy import inspect

    schema, nome = LIVRO.split(".")
    return inspect(conn).has_table(nome, schema=schema)


def _ja_importados(conn) -> set[int]:
    return {int(v) for v in conn.execute(text(f"SELECT artifact_id FROM {LIVRO}")).scalars()}


def importar_artefato(engine, artefato: dict, registros: list[dict]) -> dict:
    """Uma transação: os registros e a linha do livro entram juntos ou nada entra."""
    with engine.begin() as conn:
        antes = conn.execute(text(
            "SELECT coalesce(max(id), 0) FROM market.brapi_raw_payloads")).scalar()
        novos: set[int] = set()
        for reg in registros:
            pid = gravar_registro(conn, reg)
            if pid is not None and pid > antes:
                novos.add(pid)
        conn.execute(text(f"""
            INSERT INTO {LIVRO} (artifact_id, run_id, nome, criado_em, registros, inseridos)
            VALUES (:id, :run, :nome, :criado, :registros, :inseridos)
        """), {"id": artefato["id"], "run": artefato.get("run_id"),
               "nome": artefato["name"], "criado": _quando(artefato.get("created_at")),
               "registros": len(registros), "inseridos": len(novos)})
    return {"artefato": artefato["name"], "registros": len(registros),
            "inseridos": len(novos)}


def executar_importacao(engine, *, aplicar: bool, executar: Executor = _executar,
                        repo: str = "{owner}/{repo}") -> dict:
    """Simula por omissão; com ``aplicar`` grava no armazém."""
    from core.destino_local import exigir_local

    exigir_local(engine, o_que="payload bruto da brapi")
    if arquivo.destino() is not None:
        # Com o desvio ligado, save_raw_payload gravaria de volta num arquivo e
        # o artefato seria registrado como importado sem ter entrado no banco.
        raise RuntimeError(f"{arquivo.ENV} definido: desligue-o antes de importar")

    artefatos = listar_artefatos(executar, repo=repo)
    if aplicar:
        with engine.begin() as conn:
            conn.execute(text(DDL_LIVRO))
    with engine.connect() as conn:
        feitos = _ja_importados(conn) if _livro_existe(conn) else set()

    pendentes = [a for a in artefatos if a["id"] not in feitos and not a.get("expired")]
    perdidos = [a["name"] for a in artefatos if a["id"] not in feitos and a.get("expired")]
    relatorio: dict = {
        "dry_run": not aplicar,
        "artefatos": len(artefatos),
        "ja_importados": len([a for a in artefatos if a["id"] in feitos]),
        "pendentes": [a["name"] for a in pendentes],
        "perdidos_por_expirar": perdidos,
        "importados": [],
        "falhas": [],
    }
    if not aplicar:
        return relatorio
    for artefato in pendentes:
        try:
            registros = baixar(artefato, executar, repo=repo)
            relatorio["importados"].append(importar_artefato(engine, artefato, registros))
        except Exception as exc:  # noqa: BLE001 - um artefato ruim não trava os outros
            relatorio["falhas"].append({"artefato": artefato["name"], "erro": str(exc)[:300]})
    return relatorio


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true",
                        help="importa no armazém (sem ele, só lista o que faria)")
    parser.add_argument("--repo", default="{owner}/{repo}",
                        help="dono/repositório; padrão: o do checkout corrente")
    args = parser.parse_args(argv)

    from sqlalchemy import create_engine

    from scripts.publish_fii_selection_from_local import _warehouse_url

    os.environ.pop(arquivo.ENV, None)
    engine = create_engine(_warehouse_url(), future=True, pool_pre_ping=True)
    relatorio = executar_importacao(engine, aplicar=args.apply, repo=args.repo)
    print(json.dumps(relatorio, ensure_ascii=False, sort_keys=True, default=str))
    # Falha em algum artefato sai com erro: a rotina marca o alvo como falho e
    # tenta de novo no dia seguinte, antes de o artefato expirar. Artefato já
    # expirado não volta mais; sair com erro todo dia por ele só esconderia a
    # próxima falha de verdade, então ele fica no relatório.
    return 1 if relatorio["falhas"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
