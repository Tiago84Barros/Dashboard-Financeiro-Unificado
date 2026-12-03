import hashlib
from dataclasses import FrozenInstanceError
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction

import pytest

from core.ipca_pessoal_v2.snapshot import (
    SnapshotPessoal,
    desserializar_snapshot,
    serializar_snapshot,
)

BASE = date(2021, 12, 1)
VIGENCIA = date(2022, 1, 1)
CRIADO = datetime(2021, 12, 31, 22, tzinfo=timezone.utc)


def test_snapshot_normaliza_pesos_sem_erro_de_arredondamento():
    entrada = {"101": "0.1", "102": "0.2"}
    snapshot = SnapshotPessoal(BASE, CRIADO, VIGENCIA, pesos=entrada)
    entrada["101"] = "1"
    assert snapshot.pesos == {"101": Fraction(1, 3), "102": Fraction(2, 3)}
    assert sum(snapshot.pesos.values()) == 1
    # frozen dataclass impede reatribuição do atributo, mas dict interno é mutável
    with pytest.raises(FrozenInstanceError):
        snapshot.base = VIGENCIA


def test_snapshot_canonico_independe_de_ordem_escala_e_fuso():
    primeiro = SnapshotPessoal(BASE, CRIADO, VIGENCIA, pesos={"101": 1, "102": 2})
    fuso = timezone(-timedelta(hours=3))
    segundo = SnapshotPessoal(
        BASE, CRIADO.astimezone(fuso), VIGENCIA, pesos={"102": 20, "101": 10},
    )
    serializado = serializar_snapshot(primeiro)
    # Descomprimir para verificar conteúdo JSON
    import gzip
    json_bruto = gzip.decompress(serializado)
    assert b'"ter":"Brasil"' in json_bruto
    assert serializado == serializar_snapshot(segundo)
    # SHA256 é calculado na serialização, não armazenado no objeto
    assert serializar_snapshot(desserializar_snapshot(serializado)) == serializado
    # Comparar serializações de snapshots diferentes
    assert serializar_snapshot(SnapshotPessoal(BASE, CRIADO, VIGENCIA, pesos={"101": 2, "102": 1})) != serializado


@pytest.mark.parametrize("peso", [0, -1, float("nan"), float("inf"), True])
def test_snapshot_rejeita_peso_invalido(peso):
    with pytest.raises((ValueError, TypeError)):
        SnapshotPessoal(BASE, CRIADO, VIGENCIA, pesos={"101": peso})


def test_snapshot_rejeita_cesta_vazia():
    with pytest.raises(ValueError, match="Cesta não pode ser vazia"):
        SnapshotPessoal(BASE, CRIADO, VIGENCIA, pesos={})


@pytest.mark.parametrize("criado", [
    datetime(2022, 1, 1, tzinfo=timezone.utc),
    datetime(2022, 1, 2, tzinfo=timezone.utc),
    datetime(2021, 12, 31, 22),
])
def test_snapshot_rejeita_criacao_sem_fuso_ou_a_partir_da_vigencia(criado):
    with pytest.raises(ValueError, match="created_at"):
        SnapshotPessoal(BASE, criado, VIGENCIA, pesos={"101": 1})


def test_desserializacao_rejeita_territorio_fora_do_brasil():
    snapshot = SnapshotPessoal(BASE, CRIADO, VIGENCIA, pesos={"101": 1})
    serializado = serializar_snapshot(snapshot)
    # Descomprimir, modificar território e recomprimir
    import gzip
    json_bruto = gzip.decompress(serializado)
    json_modificado = json_bruto.replace(b'"ter":"Brasil"', b'"ter":"Mundo"')
    bruto = gzip.compress(json_modificado, mtime=0)
    with pytest.raises(ValueError, match="Brasil"):
        desserializar_snapshot(bruto)
