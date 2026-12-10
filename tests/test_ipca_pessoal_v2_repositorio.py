"""Contratos de persistência do IPCA Pessoal v2.

Os dados de teste são sintéticos por projeto: a única validação que pode usar
folhas SIDRA reais mora em ``test_ipca_pessoal_v2_identidade_real.py``.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from cryptography.fernet import Fernet

from core.ipca_pessoal_v2.repositorio import (
    ArmazemLocalCriptografado,
    RepositorioSnapshotsIpca,
    SnapshotNaoEncontrado,
)
from core.ipca_pessoal_v2.snapshot import SnapshotPessoal

USUARIO_A = UUID("11111111-1111-1111-1111-111111111111")
USUARIO_B = UUID("22222222-2222-2222-2222-222222222222")


def _snapshot(*, peso_b: int = 1) -> SnapshotPessoal:
    return SnapshotPessoal(
        base=date(2021, 12, 1),
        created_at=datetime(2021, 12, 31, 12, tzinfo=timezone.utc),
        valid_from=date(2022, 1, 1),
        catalogo_sha256="a" * 64,
        pesos={"1001001": 3, "1001002": peso_b},
    )


class _RemotoIndisponivel:
    def salvar(self, _user_id, _snapshot):
        raise ConnectionError("rede indisponível")

    def obter(self, _user_id, _snapshot_hash):
        raise ConnectionError("rede indisponível")

    def listar(self, _user_id):
        raise ConnectionError("rede indisponível")


class _RemotoMemoriaComRls:
    """Dublê de contrato: não substitui o teste integrado de RLS.

    Ele permite provar o comportamento do adaptador sem banco; a migration é
    inspecionada separadamente e o teste integrado só roda com credenciais de
    homologação, sempre por chave anônima/JWT de usuário.
    """

    def __init__(self):
        self._por_usuario: dict[UUID, dict[str, SnapshotPessoal]] = {}

    def salvar(self, user_id, snapshot):
        registros = self._por_usuario.setdefault(user_id, {})
        existed = snapshot.sha256 in registros
        registros.setdefault(snapshot.sha256, snapshot)
        return not existed

    def obter(self, user_id, snapshot_hash):
        try:
            return self._por_usuario[user_id][snapshot_hash]
        except KeyError as exc:
            raise SnapshotNaoEncontrado(snapshot_hash) from exc

    def listar(self, user_id):
        return tuple(self._por_usuario.get(user_id, {}).values())


def _armazem(tmp_path: Path) -> ArmazemLocalCriptografado:
    return ArmazemLocalCriptografado(tmp_path, chave=Fernet.generate_key())


def test_contingencia_local_criptografa_idempotente_e_isola_usuario(tmp_path):
    snapshot = _snapshot()
    armazem = _armazem(tmp_path)
    repositorio = RepositorioSnapshotsIpca(_RemotoIndisponivel(), armazem)

    primeiro = repositorio.salvar(USUARIO_A, snapshot)
    segundo = repositorio.salvar(USUARIO_A, snapshot)

    arquivo = tmp_path / str(USUARIO_A) / f"{snapshot.sha256}.fernet"
    assert primeiro.destino == "local"
    assert primeiro.criado is True
    assert segundo.criado is False
    assert arquivo.exists()
    assert snapshot.sha256.encode("ascii") not in arquivo.read_bytes()
    assert repositorio.obter(USUARIO_A, snapshot.sha256) == snapshot
    assert repositorio.listar(USUARIO_A) == (snapshot,)
    with pytest.raises(SnapshotNaoEncontrado):
        repositorio.obter(USUARIO_B, snapshot.sha256)


def test_reenvio_concorrente_cria_um_unico_arquivo_local(tmp_path):
    snapshot = _snapshot()
    armazem = _armazem(tmp_path)
    repositorio = RepositorioSnapshotsIpca(_RemotoIndisponivel(), armazem)

    with ThreadPoolExecutor(max_workers=8) as executor:
        resultados = list(executor.map(lambda _: repositorio.salvar(USUARIO_A, snapshot), range(16)))

    assert sum(resultado.criado for resultado in resultados) == 1
    assert len(repositorio.listar(USUARIO_A)) == 1


def test_reconciliacao_envia_uma_vez_quando_rede_volta(tmp_path):
    snapshot = _snapshot()
    armazem = _armazem(tmp_path)
    indisponivel = RepositorioSnapshotsIpca(_RemotoIndisponivel(), armazem)
    indisponivel.salvar(USUARIO_A, snapshot)
    remoto = _RemotoMemoriaComRls()
    repositorio = RepositorioSnapshotsIpca(remoto, armazem)

    assert repositorio.reconciliar(USUARIO_A) == 1
    assert repositorio.reconciliar(USUARIO_A) == 0
    assert remoto.obter(USUARIO_A, snapshot.sha256) == snapshot


def test_isolamento_de_duas_identidades_e_anonimo_no_contrato(tmp_path):
    remoto = _RemotoMemoriaComRls()
    repositorio = RepositorioSnapshotsIpca(remoto, _armazem(tmp_path))
    snapshot_a = _snapshot()
    snapshot_b = _snapshot(peso_b=2)

    repositorio.salvar(USUARIO_A, snapshot_a)
    repositorio.salvar(USUARIO_B, snapshot_b)

    assert repositorio.listar(USUARIO_A) == (snapshot_a,)
    assert repositorio.listar(USUARIO_B) == (snapshot_b,)
    with pytest.raises((TypeError, ValueError)):
        repositorio.listar(None)


def test_migration_tem_rls_default_deny_e_politicas_por_dono():
    sql = (Path(__file__).parents[1] / "supabase_unificado/schema/090_ipca_pessoal_v2_snapshots.sql").read_text(
        encoding="utf-8"
    ).lower()

    assert "enable row level security" in sql
    assert "force row level security" in sql
    assert "to authenticated" in sql
    assert "(select auth.uid()) = user_id" in sql
    assert "to anon" not in sql
    assert "service_role" not in sql
    assert "snapshot_hash char(64) not null unique" in sql
    assert "ipca_pessoal_v2_snapshots_user_hash_idx" in sql


def test_rls_real_exige_duas_sessoes_e_chave_anonima():
    """Guardião de homologação: não usa service key e falha fechado sem setup.

    A execução requer URL do projeto de homologação, publishable/anon key e
    dois JWTs de usuários diferentes. O repositório não fornece esses segredos
    e a suíte local deve registrar o teste como pendente, não simulá-lo como
    aprovação de infraestrutura.
    """
    import os

    variaveis = (
        "IPCA_PESSOAL_V2_RLS_TEST_URL",
        "IPCA_PESSOAL_V2_RLS_TEST_ANON_KEY",
        "IPCA_PESSOAL_V2_RLS_TEST_USER_A_JWT",
        "IPCA_PESSOAL_V2_RLS_TEST_USER_B_JWT",
    )
    if not all(os.getenv(nome) for nome in variaveis):
        pytest.skip("RLS remoto pendente: homologação com duas identidades e chave anônima não configurada")
    pytest.fail("Configure o executor integrado de RLS antes de habilitar esta marca")


def test_listar_funciona_so_com_remoto():
    """Sem a chave Fernet o cofre local não existe; o remoto basta."""
    from types import SimpleNamespace

    from core.ipca_pessoal_v2.repositorio import RepositorioSnapshotsIpca

    cesta = SimpleNamespace(created_at=1, sha256="abc")

    class Remoto:
        def listar(self, user):
            return (cesta,)

    repo = RepositorioSnapshotsIpca(Remoto(), None)
    assert repo.listar("00000000-0000-0000-0000-000000000001") == (cesta,)


def test_erro_do_banco_cai_para_o_cofre_local():
    """Violação de chave/integridade no remoto não pode perder a cesta."""
    from types import SimpleNamespace

    from sqlalchemy.exc import IntegrityError

    from core.ipca_pessoal_v2.repositorio import RepositorioSnapshotsIpca

    class Remoto:
        def salvar(self, user, snapshot):
            raise IntegrityError("insert", {}, Exception("fk"))

    class Local:
        def salvar(self, user, snapshot):
            return True

    cesta = SimpleNamespace(sha256="abc")
    res = RepositorioSnapshotsIpca(Remoto(), Local()).salvar(
        "00000000-0000-0000-0000-000000000001", cesta)
    assert res.destino == "local" and res.criado


def test_listar_cai_para_o_local_em_erro_do_banco_e_em_ordem_cronologica():
    from types import SimpleNamespace

    from sqlalchemy.exc import OperationalError

    from core.ipca_pessoal_v2.repositorio import RepositorioSnapshotsIpca

    velha = SimpleNamespace(created_at=1, sha256="zzz")
    nova = SimpleNamespace(created_at=2, sha256="aaa")

    class Remoto:
        def listar(self, user):
            raise OperationalError("select", {}, Exception("fora"))

    class Local:
        def listar(self, user):
            return (nova, velha)

    repo = RepositorioSnapshotsIpca(Remoto(), Local())
    assert repo.listar("00000000-0000-0000-0000-000000000001") == (velha, nova)


def test_listar_estrito_nao_cai_para_o_cofre_local_quando_o_banco_falha(tmp_path):
    """Leitura só para mostrar: banco fora sobe como erro, mesmo com o cofre local configurado."""
    from sqlalchemy.exc import OperationalError

    class Remoto:
        def listar(self, user):
            raise OperationalError("select", {}, Exception("fora"))

    local = _armazem(tmp_path)
    local.salvar(USUARIO_A, _snapshot())
    repo = RepositorioSnapshotsIpca(Remoto(), local)
    assert repo.listar(USUARIO_A) == (_snapshot(),)  # o modo tolerante segue igual
    with pytest.raises(OperationalError):
        repo.listar(USUARIO_A, estrito=True)


def test_listar_estrito_une_remoto_e_local_quando_o_banco_responde(tmp_path):
    remoto = _RemotoMemoriaComRls()
    remoto.salvar(USUARIO_A, _snapshot(peso_b=1))
    local = _armazem(tmp_path)
    local.salvar(USUARIO_A, _snapshot(peso_b=2))
    repo = RepositorioSnapshotsIpca(remoto, local)
    assert repo.listar(USUARIO_A, estrito=True) == repo.listar(USUARIO_A)
    assert {s.sha256 for s in repo.listar(USUARIO_A, estrito=True)} == {
        _snapshot(peso_b=1).sha256, _snapshot(peso_b=2).sha256}
