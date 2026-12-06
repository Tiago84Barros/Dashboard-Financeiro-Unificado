"""IPCA Pessoal v2 — cesta manual de subitens (Laspeyres puro).

Módulos:
- catalogo: catálogo oficial versionado da tabela SIDRA 7060
- snapshot: snapshot pessoal imutável e versionado
- motor: cálculo Laspeyres puro com duas formulações equivalentes
- identidade: validação de identidade com fixture SIDRA real congelada
"""
from __future__ import annotations

from core.ipca_pessoal_v2.catalogo import (
    CatalogoIpca,
    ItemCatalogo,
    desserializar_catalogo,
    parse_sidra,
    serializar_catalogo,
)
from core.ipca_pessoal_v2.identidade import (
    COMPETENCIAS_TESTE,
    PREREGISTRO_IDENTIDADE,
    FixtureSIDRAReal,
    RelatórioIdentidade,
    carregar_fixture_real,
    coletar_e_congelar_fixture,
    validar_identidade_real,
)
from core.ipca_pessoal_v2.motor import (
    PontoLaspeyres,
    ResultadoLaspeyres,
    calcular_laspeyres,
)
from core.ipca_pessoal_v2.snapshot import (
    SnapshotPessoal,
    desserializar_snapshot,
    serializar_snapshot,
)

__all__ = [
    "CatalogoIpca",
    "ItemCatalogo",
    "parse_sidra",
    "serializar_catalogo",
    "desserializar_catalogo",
    "SnapshotPessoal",
    "serializar_snapshot",
    "desserializar_snapshot",
    "ResultadoLaspeyres",
    "PontoLaspeyres",
    "calcular_laspeyres",
    "PREREGISTRO_IDENTIDADE",
    "COMPETENCIAS_TESTE",
    "FixtureSIDRAReal",
    "RelatórioIdentidade",
    "coletar_e_congelar_fixture",
    "carregar_fixture_real",
    "validar_identidade_real",
]