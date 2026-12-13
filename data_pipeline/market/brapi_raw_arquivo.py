"""Payload bruto da brapi em arquivo, para o coletor que roda longe do armazém.

Por que existe
--------------
``market.brapi_raw_payloads`` era a maior tabela do Supabase (77 MB de 500, em
12/12/2026), e quem a alimentava era só o job ``refresh-fiis`` do GitHub: ~640
``quote_fii_full`` por dia, que o app nunca lê. O payload bruto é procedência
-- mora no armazém local, onde as demonstrações e a Seleção de FIIs o usam.

Com ``BRAPI_RAW_ARQUIVO`` apontando para um caminho, ``repository.save_raw_payload``
não toca o banco: acrescenta o registro aqui, em JSON Lines comprimido, e devolve
``None`` (sem id, porque nenhuma linha foi criada). O workflow sobe o arquivo como
artefato do GitHub Actions, e ``scripts/importar_brapi_raw_actions.py`` o regrava
no armazém pela MESMA ``save_raw_payload`` -- deduplicação, ``supersedes_id`` e
hash de conteúdo saem da mesma regra, sem uma segunda cópia do INSERT.

O registro guarda ``fetched_at`` e ``collected_at`` da coleta. Sem isso a
importação carimbaria a hora da importação, e ``fii_ingest._latest_fii_payloads``,
que separa lotes por intervalos de 5 minutos em ``fetched_at``, juntaria a coleta
de ontem do GitHub com a de hoje da máquina local.

Formato: um objeto JSON por linha, gzip em modo de acréscimo. Cada chamada fecha
o arquivo; gzip aceita membros concatenados, e ``gzip.open`` lê todos em
sequência. Um processo que morre no meio da escrita deixa o último membro
truncado: a leitura recusa o arquivo inteiro em vez de importar parte dele.
"""
from __future__ import annotations

import gzip
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

#: Variável de ambiente que liga o desvio. Vazia ou ausente: grava no banco.
ENV = "BRAPI_RAW_ARQUIVO"

#: Versão do formato do registro. A importação recusa versão que não conhece.
FORMATO = "brapi_raw.v1"

#: Campos do registro, na ordem dos parâmetros de ``save_raw_payload``.
CAMPOS = (
    "formato", "ticker", "endpoint", "payload", "request_status", "error_message",
    "request_params", "response_headers", "http_status", "source",
    "source_published_at", "request_fingerprint", "fetched_at", "collected_at",
)


def destino() -> Path | None:
    """Caminho do arquivo, ou ``None`` quando o desvio está desligado."""
    valor = (os.getenv(ENV) or "").strip()
    return Path(valor) if valor else None


def _iso(valor) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=timezone.utc)
        return valor.isoformat()
    return str(valor)


def registro(*, ticker, endpoint, payload, status, error, request_params,
             response_headers, http_status, source, source_published_at,
             request_fingerprint, collected_at, agora: datetime | None = None) -> dict:
    """O registro de uma coleta, com a hora dela -- não a da importação."""
    quando = agora or datetime.now(timezone.utc)
    return {
        "formato": FORMATO,
        "ticker": ticker,
        "endpoint": endpoint,
        "payload": payload,
        "request_status": status,
        "error_message": (str(error)[:500] if error else None),
        "request_params": request_params,
        "response_headers": response_headers,
        "http_status": http_status,
        "source": source,
        "source_published_at": _iso(source_published_at),
        "request_fingerprint": request_fingerprint,
        "fetched_at": quando.isoformat(),
        "collected_at": _iso(collected_at) or quando.isoformat(),
    }


def acrescentar(caminho: Path, reg: dict) -> None:
    """Acrescenta um registro ao arquivo (cria a pasta, se faltar)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    linha = json.dumps(reg, ensure_ascii=False, default=str, separators=(",", ":"))
    with gzip.open(caminho, "at", encoding="utf-8") as fh:
        fh.write(linha + "\n")


def ler(caminho: Path) -> Iterator[dict]:
    """Registros do arquivo, na ordem em que foram gravados."""
    return ler_bytes(Path(caminho).read_bytes(), Path(caminho).name)


def ler_bytes(dados: bytes, nome: str = "brapi_raw.jsonl.gz") -> Iterator[dict]:
    """Registros de um ``.jsonl.gz`` já em memória (ex.: o conteúdo de um artefato).

    Linha ilegível ou de formato desconhecido levanta ``ValueError``: importar
    meio arquivo e registrá-lo como importado perderia o resto em silêncio.
    """
    try:
        texto = gzip.decompress(dados).decode("utf-8")
    except (EOFError, OSError, UnicodeDecodeError) as exc:  # truncado ou não-gzip
        raise ValueError(f"{nome}: arquivo truncado ou ilegível ({exc})") from exc
    for n, linha in enumerate(texto.splitlines(), start=1):
        if not linha.strip():
            continue
        try:
            reg = json.loads(linha)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{nome}: linha {n} ilegível ({exc})") from exc
        if not isinstance(reg, dict) or reg.get("formato") != FORMATO:
            raise ValueError(f"{nome}: linha {n} fora do formato {FORMATO}")
        yield reg
