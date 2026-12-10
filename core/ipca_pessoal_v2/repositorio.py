"""Persistência privada e contingência local para snapshots do IPCA v2.

O módulo não cria conexões nem lê credenciais. O adaptador SQL recebe uma
engine SQLAlchemy já roteada pelo ``core.database``; o armazenamento local só
é habilitado com uma chave Fernet informada explicitamente ou em variável de
ambiente. Isso evita que uma falha de rede transforme um snapshot pessoal em
arquivo em claro.
"""
from __future__ import annotations

import gzip
import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from core.ipca_pessoal_v2.snapshot import (
    SnapshotPessoal,
    desserializar_snapshot,
    serializar_snapshot,
)

ENV_CHAVE_FERNET = "IPCA_PESSOAL_V2_FERNET_KEY"
PASTA_LOCAL_PADRAO = Path("data/local/ipca_pessoal_v2_snapshots")


class SnapshotNaoEncontrado(LookupError):
    """O hash não existe para a identidade solicitante."""


class RepositorioRemoto(Protocol):
    def salvar(self, user_id: UUID, snapshot: SnapshotPessoal) -> bool: ...

    def obter(self, user_id: UUID, snapshot_hash: str) -> SnapshotPessoal: ...

    def listar(self, user_id: UUID) -> tuple[SnapshotPessoal, ...]: ...


@dataclass(frozen=True)
class ResultadoPersistencia:
    destino: str
    criado: bool
    snapshot_hash: str


def _uuid_usuario(user_id: UUID | str) -> UUID:
    if isinstance(user_id, UUID):
        return user_id
    if not isinstance(user_id, str):
        raise TypeError("user_id deve ser UUID")
    try:
        return UUID(user_id)
    except (ValueError, AttributeError) as exc:
        raise ValueError("user_id deve ser UUID") from exc


def _documento_snapshot(snapshot: SnapshotPessoal) -> dict[str, Any]:
    """Retorna o JSON canônico que acompanha o hash, sem bytes gzip no banco."""
    return json.loads(gzip.decompress(serializar_snapshot(snapshot)).decode("utf-8"))


def _snapshot_do_documento(documento: Any) -> SnapshotPessoal:
    if isinstance(documento, str):
        documento = json.loads(documento)
    if not isinstance(documento, Mapping):
        raise ValueError("snapshot_jsonb inválido")
    bruto = json.dumps(documento, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return desserializar_snapshot(gzip.compress(bruto, mtime=0))


_SQL_INSERIR = text(
    """
    INSERT INTO public.ipca_pessoal_v2_snapshots (
        user_id, snapshot_hash, snapshot_jsonb, catalogo_hash, created_at,
        valid_from, valid_to, territorio
    ) VALUES (
        :user_id, :snapshot_hash, CAST(:snapshot_jsonb AS jsonb), :catalogo_hash,
        :created_at, :valid_from, :valid_to, :territorio
    )
    ON CONFLICT DO NOTHING
    RETURNING snapshot_hash
    """
)
_SQL_OBTER = text(
    """
    SELECT snapshot_jsonb FROM public.ipca_pessoal_v2_snapshots
    WHERE user_id = :user_id AND snapshot_hash = :snapshot_hash
    """
)
_SQL_LISTAR = text(
    """
    SELECT snapshot_jsonb FROM public.ipca_pessoal_v2_snapshots
    WHERE user_id = :user_id
    ORDER BY created_at, snapshot_hash
    """
)


class RepositorioSnapshotsSqlAlchemy:
    """Adaptador remoto transacional; RLS continua a decidir a autorização."""

    def __init__(self, engine: Engine):
        self._engine = engine

    @staticmethod
    def _parametros(user_id: UUID, snapshot: SnapshotPessoal) -> dict[str, Any]:
        documento = _documento_snapshot(snapshot)
        return {
            "user_id": str(user_id),
            "snapshot_hash": snapshot.sha256,
            "snapshot_jsonb": json.dumps(documento, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            "catalogo_hash": snapshot.catalogo_sha256,
            "created_at": snapshot.created_at,
            "valid_from": snapshot.valid_from,
            "valid_to": snapshot.valid_to,
            "territorio": snapshot.territorio,
        }

    def salvar(self, user_id: UUID, snapshot: SnapshotPessoal) -> bool:
        user = _uuid_usuario(user_id)
        with self._engine.begin() as conexao:
            resultado = conexao.execute(_SQL_INSERIR, self._parametros(user, snapshot))
            return resultado.scalar_one_or_none() is not None

    def obter(self, user_id: UUID, snapshot_hash: str) -> SnapshotPessoal:
        user = _uuid_usuario(user_id)
        with self._engine.connect() as conexao:
            documento = conexao.execute(
                _SQL_OBTER, {"user_id": str(user), "snapshot_hash": snapshot_hash}
            ).scalar_one_or_none()
        if documento is None:
            raise SnapshotNaoEncontrado(snapshot_hash)
        snapshot = _snapshot_do_documento(documento)
        if snapshot.sha256 != snapshot_hash:
            raise ValueError("hash remoto não confere com o conteúdo do snapshot")
        return snapshot

    def listar(self, user_id: UUID) -> tuple[SnapshotPessoal, ...]:
        user = _uuid_usuario(user_id)
        with self._engine.connect() as conexao:
            documentos = conexao.execute(_SQL_LISTAR, {"user_id": str(user)}).scalars().all()
        return tuple(_snapshot_do_documento(documento) for documento in documentos)


class ArmazemLocalCriptografado:
    """Contingência local: um blob Fernet por ``user_id`` e hash de snapshot."""

    _locks: dict[Path, threading.Lock] = {}
    _locks_guard = threading.Lock()

    def __init__(self, raiz: Path | str = PASTA_LOCAL_PADRAO, *, chave: bytes | str | None = None):
        chave_efetiva = chave if chave is not None else os.getenv(ENV_CHAVE_FERNET)
        if not chave_efetiva:
            raise RuntimeError(f"contingência local requer {ENV_CHAVE_FERNET}")
        self._fernet = Fernet(chave_efetiva)
        self._raiz = Path(raiz)

    def _caminho(self, user_id: UUID, snapshot_hash: str) -> Path:
        if len(snapshot_hash) != 64 or any(c not in "0123456789abcdef" for c in snapshot_hash):
            raise ValueError("snapshot_hash deve ser SHA-256 hexadecimal")
        return self._raiz / str(_uuid_usuario(user_id)) / f"{snapshot_hash}.fernet"

    @classmethod
    def _lock_para(cls, caminho: Path) -> threading.Lock:
        with cls._locks_guard:
            return cls._locks.setdefault(caminho, threading.Lock())

    def salvar(self, user_id: UUID, snapshot: SnapshotPessoal) -> bool:
        caminho = self._caminho(user_id, snapshot.sha256)
        # A cifra é calculada antes de abrir o arquivo; nenhum conteúdo pessoal
        # é escrito em claro, inclusive em temporários.
        cifra = self._fernet.encrypt(serializar_snapshot(snapshot))
        with self._lock_para(caminho):
            if caminho.exists():
                return False
            caminho.parent.mkdir(parents=True, exist_ok=True)
            temporario = caminho.with_suffix(".tmp")
            try:
                with temporario.open("xb") as arquivo:
                    arquivo.write(cifra)
                os.replace(temporario, caminho)
            finally:
                if temporario.exists():
                    temporario.unlink()
        return True

    def obter(self, user_id: UUID, snapshot_hash: str) -> SnapshotPessoal:
        caminho = self._caminho(user_id, snapshot_hash)
        try:
            cifra = caminho.read_bytes()
        except FileNotFoundError as exc:
            raise SnapshotNaoEncontrado(snapshot_hash) from exc
        try:
            snapshot = desserializar_snapshot(self._fernet.decrypt(cifra))
        except InvalidToken as exc:
            raise ValueError("snapshot local ilegível ou chave de cifra incorreta") from exc
        if snapshot.sha256 != snapshot_hash:
            raise ValueError("hash local não confere com o conteúdo do snapshot")
        return snapshot

    def listar(self, user_id: UUID) -> tuple[SnapshotPessoal, ...]:
        pasta = self._raiz / str(_uuid_usuario(user_id))
        if not pasta.exists():
            return ()
        return tuple(self.obter(user_id, caminho.stem) for caminho in sorted(pasta.glob("*.fernet")))


class RepositorioSnapshotsIpca:
    """Prioriza a origem remota e cai para o cofre local em falha de rede."""

    def __init__(self, remoto: RepositorioRemoto, local: ArmazemLocalCriptografado | None):
        self._remoto = remoto
        self._local = local

    def salvar(self, user_id: UUID | str, snapshot: SnapshotPessoal) -> ResultadoPersistencia:
        user = _uuid_usuario(user_id)
        try:
            criado = self._remoto.salvar(user, snapshot)
            return ResultadoPersistencia("remoto", criado, snapshot.sha256)
        except (ConnectionError, TimeoutError, OSError, SQLAlchemyError):
            if self._local is None:
                raise
            criado = self._local.salvar(user, snapshot)
            return ResultadoPersistencia("local", criado, snapshot.sha256)

    def obter(self, user_id: UUID | str, snapshot_hash: str) -> SnapshotPessoal:
        user = _uuid_usuario(user_id)
        try:
            return self._remoto.obter(user, snapshot_hash)
        except (ConnectionError, TimeoutError, OSError, SQLAlchemyError, SnapshotNaoEncontrado):
            if self._local is None:
                raise
            return self._local.obter(user, snapshot_hash)

    def listar(self, user_id: UUID | str, *, estrito: bool = False) -> tuple[SnapshotPessoal, ...]:
        """Cestas do dono: remoto unido ao cofre local.

        Com ``estrito=True`` a falha do remoto sobe em vez de cair para o cofre local: quem
        lê só para mostrar não pode confundir "banco fora" com "sem cesta".
        """
        user = _uuid_usuario(user_id)
        try:
            remotos = self._remoto.listar(user)
        except (ConnectionError, TimeoutError, OSError, SQLAlchemyError):
            if estrito or self._local is None:
                raise
            return tuple(sorted(self._local.listar(user), key=lambda item: (item.created_at, item.sha256)))
        locais = self._local.listar(user) if self._local is not None else ()
        por_hash = {snapshot.sha256: snapshot for snapshot in remotos}
        por_hash.update({snapshot.sha256: snapshot for snapshot in locais})
        return tuple(sorted(por_hash.values(), key=lambda item: (item.created_at, item.sha256)))

    def reconciliar(self, user_id: UUID | str) -> int:
        """Reenvia ao remoto apenas hashes que ainda não foram aceitos."""
        user = _uuid_usuario(user_id)
        enviados = 0
        if self._local is None:
            return enviados
        for snapshot in self._local.listar(user):
            if self._remoto.salvar(user, snapshot):
                enviados += 1
        return enviados
