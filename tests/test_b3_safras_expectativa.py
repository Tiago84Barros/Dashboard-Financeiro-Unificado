"""Bloco 3 das safras ("🎯 O que esperar da safra vigente") no core.

A tela legada e a API leem `expectativa_para_tela`; aqui se confere que o
que ela devolve é o mesmo que `_expectativa` mede, sem recontar nada.
Dados sintéticos (fixtures de `tests/test_portfolio_b3_safras.py`).
"""
from __future__ import annotations

import math

import core.b3_safras_expectativa as be
from core.glossario import explicacao_rank_ic, leitura_rank_ic
from tests.test_portfolio_b3_safras import _res_ic, _tabela_medida


def _medido():
    return [_res_ic([0.30, 0.32, 0.28, 0.31, 0.29, 0.33])], _tabela_medida()


def test_cartoes_na_ordem_da_tela_e_com_os_textos_da_medicao():
    resultados, tabela = _medido()
    exp = be._expectativa(resultados, tabela, None)
    cartoes = be.cartoes_expectativa(exp)
    titulos = [c["titulo"] for c in cartoes]
    assert titulos[0] == "Ordena?" and titulos[2] == "Fragilidade"
    assert titulos[1].startswith("Supera? (excesso ")
    assert titulos[3].startswith("Supera o mercado? (")
    assert cartoes[1]["valor"] == exp["texto_banda"]
    assert cartoes[2]["valor"] == exp["texto_fragilidade"]
    assert cartoes[3]["valor"] == exp["texto_banda_ew"]
    medio = be.ic_medio(exp)
    assert medio is not None and math.isclose(medio, 0.305, abs_tol=1e-3)
    assert cartoes[0]["delta"] == f"Rank-IC médio {medio:+.3f}"


def test_sem_ic_o_cartao_ordena_fica_sem_delta():
    exp = be._expectativa([], _tabela_medida(), None)
    assert be.ic_medio(exp) is None
    assert be.cartoes_expectativa(exp)[0]["delta"] is None


def test_detalhes_levam_avisos_e_notas_com_o_codigo_da_aba_restricoes():
    exp = {"avisos": ["aviso 1", ""], "nota_independencia": "nota A",
           "nota_fragilidade": "", "limitacao_evidencia": "lim E",
           "limitacao_banda": None}
    assert be.detalhes_expectativa(exp) == [
        {"codigo": "portfolio_b3.safras_expectativa_aviso", "texto": "aviso 1"},
        {"codigo": "portfolio_b3.safras_nota_independencia", "texto": "nota A"},
        {"codigo": "portfolio_b3.safras_limitacao_evidencia", "texto": "lim E"},
    ]


def test_expectativa_para_tela_junta_tudo_sem_recontar():
    resultados, tabela = _medido()
    tela = be.expectativa_para_tela(resultados, tabela)
    exp = be._expectativa(resultados, tabela, None)
    medio = be.ic_medio(exp)
    assert tela["titulo"] == be.TITULO_EXPECTATIVA
    assert tela["cartoes"] == be.cartoes_expectativa(exp)
    assert tela["detalhes"] == be.detalhes_expectativa(exp)
    assert tela["legenda"] == be.LEGENDA_ORDENA_SUPERA
    assert tela["fonte"] == exp["fonte"]
    assert tela["ic_medio"] == medio
    assert tela["leitura"] == (leitura_rank_ic(medio, periodo=be.PERIODO_RANK_IC)
                               or None)
    assert tela["explicacao"] == explicacao_rank_ic(medio,
                                                    periodo=be.PERIODO_RANK_IC)
