"""Contrato do coletor; os registros simulados não são evidência de identidade."""
from __future__ import annotations

import gzip
import hashlib
import json
from datetime import date
from pathlib import Path

from core.ipca_pessoal_v2.identidade import carregar_fixture_real
from scripts.coletar_fixture_sidra_real import coletar_fixture


def _linha(mes: str, codigo: str, nome: str, variavel: str, valor: str) -> dict[str, str]:
    return {
        "D1C": "1", "D2C": variavel, "D3C": mes.replace("-", ""),
        "D4C": codigo, "D4N": nome, "V": valor,
    }


def _resposta(mes: str) -> list[dict[str, str]]:
    cabecalho = {"D1C": "Brasil (Código)", "D2C": "Variável (Código)"}
    return [
        cabecalho,
        _linha(mes, "0", "Índice geral", "63", "0,50"),
        _linha(mes, "0", "Índice geral", "66", "100,00"),
        # Hierarquia completa: grupo -> subgrupo -> item -> subitem
        _linha(mes, "100", "Grupo 1", "66", "100,00"),
        _linha(mes, "1.1", "Subgrupo 1.1", "66", "100,00"),
        _linha(mes, "1.1.1", "Item 1.1.1", "66", "100,00"),
        _linha(mes, "1.1.1.1", "1.1.1.1. Folha A", "63", "0,40"),
        _linha(mes, "1.1.1.1", "1.1.1.1. Folha A", "66", "60,00"),
        _linha(mes, "1.1.1.2", "1.1.1.2. Folha B", "63", "0,65"),
        _linha(mes, "1.1.1.2", "1.1.1.2. Folha B", "66", "40,00"),
    ]


def test_coletor_grava_gzip_canonico_com_hash_da_fonte_e_proveniencia(tmp_path: Path):
    destino = tmp_path / "sidra.json.gz"
    chamadas: list[str] = []

    def obter(url: str, _timeout: float):
        chamadas.append(url)
        return _resposta("2021-12" if "202112" in url else "2022-01")

    coletar_fixture(
        date(2021, 12, 1),
        date(2022, 1, 1),
        destino,
        obter=obter,
        coletado_em="2026-12-03T00:00:00Z",
    )

    bruto = gzip.decompress(destino.read_bytes())
    documento = json.loads(bruto)
    fixture = carregar_fixture_real(destino)
    assert destino.read_bytes()[4:8] == bytes(4)
    assert bruto == json.dumps(documento, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert documento["metadados"]["hash_sidra"] == hashlib.sha256(
        json.dumps(documento["sidra_bruto"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert fixture.metadados["competencias"] == ["2021-12", "2022-01"]
    assert len(chamadas) == 2
