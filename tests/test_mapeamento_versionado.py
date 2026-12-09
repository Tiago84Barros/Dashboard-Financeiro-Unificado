from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from core.ipca_pessoal_v2.mapeamento import (
    carregar_mapeamento,
    validar_snapshot_contra_mapeamento,
)
from core.ipca_pessoal_v2.snapshot import (
    criar_snapshot,
    desserializar_snapshot,
    serializar_snapshot,
)


def test_snapshot_antigo_mantem_a_versao_e_hash_apos_mudanca_do_yaml(tmp_path):
    arquivo_antigo = tmp_path / "mapeamento-2026-12-07.1.yaml"
    arquivo_atual = tmp_path / "mapeamento-2027-01-01.1.yaml"
    arquivo_antigo.write_text(
        "versao: 2026-12-07.1\ncategorias:\n  Mercado: Alimentação e bebidas\n",
        encoding="utf-8",
    )
    arquivo_atual.write_text(
        "versao: 2027-01-01.1\ncategorias:\n  Mercado: Transportes\n",
        encoding="utf-8",
    )
    antigo = carregar_mapeamento(arquivo_antigo)
    atual = carregar_mapeamento(arquivo_atual)
    snapshot = criar_snapshot(
        base=date(2026, 12, 1),
        created_at=datetime(2026, 12, 31, tzinfo=timezone.utc),
        valid_from=date(2027, 1, 1),
        pesos_entrada={"subitem": 1},
        catalogo_sha256="d" * 64,
        mapping_version_id=antigo.versao,
        mapping_yaml_hash=antigo.sha256,
        cobertura_declarada="0.9",
        orcamento_periodo="media_3_meses",
        origem_peso={"subitem": "user_group"},
    )

    recuperado = desserializar_snapshot(serializar_snapshot(snapshot))
    assert recuperado.mapping_version_id == "2026-12-07.1"
    assert recuperado.mapping_yaml_hash == antigo.sha256
    validar_snapshot_contra_mapeamento(recuperado, antigo)
    with pytest.raises(ValueError, match="mapeamento"):
        validar_snapshot_contra_mapeamento(recuperado, atual)
