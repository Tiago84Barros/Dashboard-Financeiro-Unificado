"""Prerregistro e verificação de identidade com folha SIDRA pública congelada.

Não há fallback sintético neste arquivo: sem o artefato público verificável, a
identidade fica pendente e a interface não pode alegá-la como validada.
"""
from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from core.ipca_pessoal_v2.identidade import (
    COMPETENCIAS_TESTE,
    PREREGISTRO_IDENTIDADE,
    carregar_fixture_real,
    validar_identidade_real,
)


FIXTURE = Path(__file__).parents[1] / "data/fixtures/sidra_7060_folhas_real.json.gz"


def test_preregistro_congelado_da_identidade():
    assert PREREGISTRO_IDENTIDADE == {
        "mes_base": "2021-12",
        "area": "Brasil",
        "convencoes_candidatas": ("peso_mes_t", "peso_mes_t_1", "deriva"),
        "janela_calibracao": ("2022-01", "2022-12"),
        "janela_teste": ("2023-01", "2024-12"),
        "tolerancia_pp": "0.01",
    }
    assert len(COMPETENCIAS_TESTE) == 24


def test_fixture_real_tem_proveniencia_congelada_e_hash_sidra():
    if not FIXTURE.exists():
        pytest.skip("fixture SIDRA real pendente: a rede de coleta não estava disponível")

    fixture = carregar_fixture_real(FIXTURE)
    assert fixture.metadados["tabela"] == 7060
    assert fixture.metadados["variaveis"] == ["63", "66"]
    assert fixture.metadados["data_coleta"]
    assert len(fixture.metadados["hash_sidra"]) == 64
    assert fixture.metadados["competencias"] == ["2021-12", *[c.strftime("%Y-%m") for c in COMPETENCIAS_TESTE]]
    assert all(valor is not None for valor in fixture.metadados["contagem_folhas"].values())


def test_identidade_real_tem_24_de_24_residuos_ate_um_centisimo_de_pp():
    if not FIXTURE.exists():
        pytest.skip("sem fixture SIDRA real não há teste de identidade")

    relatorio = validar_identidade_real(carregar_fixture_real(FIXTURE))

    assert relatorio.nivel_peso_derivado_var66 is True
    assert relatorio.nivel_agregacao_hierarquica is True
    assert len(relatorio.residuos_teste_pp) == 24
    assert max(abs(residuo) for residuo in relatorio.residuos_teste_pp.values()) <= 0.01
    assert relatorio.aprovado is True
    assert relatorio.diagnostico_vies["media_pp"] is not None
    assert relatorio.diagnostico_vies["proporcao_positivos"] is not None
