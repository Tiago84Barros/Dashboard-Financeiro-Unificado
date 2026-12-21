"""Retrospectiva: Laspeyres por grupo, com peso real, nos últimos 12 meses do catálogo."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from core.ipca_pessoal_v2 import criacao, retrospectiva
from core.ipca_pessoal_v2.catalogo import CatalogoIpca, ItemCatalogo
from core.ipca_pessoal_v2.cesta_por_grupos import PesosReais

M1, M2 = date(2026, 1, 1), date(2026, 2, 1)


def _d(x):
    return None if x is None else Decimal(x)


def _cat(var_a, var_b, geral=("1", "1")):
    itens = {}
    for comp, a, b, g in zip((M1, M2), var_a, var_b, geral):
        itens[(comp, "7169")] = ItemCatalogo("7169", "Índice geral", None, "indice_geral", Decimal(100), _d(g), comp)
        for cod, nome, v in (("1", "A", a), ("2", "B", b)):
            itens[(comp, cod)] = ItemCatalogo(cod, nome, "7169", "grupo", Decimal(50), _d(v), comp)
    return CatalogoIpca(itens=itens)


def _pesos(a, b):
    return PesosReais(inicio=date(2025, 1, 1), fim=date(2026, 1, 1), gasto_por_grupo={"A": a, "B": b})


def test_laspeyres_com_peso_real():
    r = retrospectiva.calcular_retrospectiva(_cat(("1", "1"), ("3", "3")), _pesos(300, 100), meses=2)
    # Laspeyres: peso fixo sobre o preço acumulado de cada grupo (A +1%,+1%; B +3%,+3%)
    assert r.pessoal == Fraction(3, 4) * Fraction(101, 100) ** 2 + Fraction(1, 4) * Fraction(103, 100) ** 2 - 1
    for g in r.grupos:  # a tabela por grupo bate com o índice
        assert g.variacao == Fraction(101 if g.nome == "A" else 103, 100) ** 2 - 1
    assert r.pessoal == sum(g.peso * (1 + g.variacao) for g in r.grupos) - 1
    assert r.oficial == Fraction(101, 100) ** 2 - 1
    assert r.diferenca == r.pessoal - r.oficial
    assert [g.nome for g in r.grupos] == ["A", "B"]  # do maior peso para o menor
    assert sum(g.peso for g in r.grupos) == 1
    assert (r.inicio, r.fim) == (M1, M2)


def test_grupo_sem_gasto_nao_entra():
    r = retrospectiva.calcular_retrospectiva(_cat(("1", "1"), ("9", "9")), _pesos(100, 0), meses=2)
    assert [g.nome for g in r.grupos] == ["A"]
    assert r.pessoal == Fraction(101, 100) ** 2 - 1


def test_mes_sem_variacao_anula_o_acumulado_nunca_vira_zero():
    r = retrospectiva.calcular_retrospectiva(_cat(("1", None), ("1", "1")), _pesos(100, 100), meses=2)
    assert r.pessoal is None and r.diferenca is None
    assert r.serie[0][1] is not None and r.serie[1][1] is None
    assert next(g for g in r.grupos if g.nome == "A").variacao is None


def test_sem_gasto_recusa():
    with pytest.raises(criacao.CestaInvalida):
        retrospectiva.calcular_retrospectiva(_cat(("1", "1"), ("1", "1")), _pesos(0, 0), meses=2)


def test_grupo_com_gasto_que_o_catalogo_nao_tem_recusa():
    pesos = PesosReais(inicio=date(2025, 1, 1), fim=date(2026, 1, 1), gasto_por_grupo={"Z": 10})
    with pytest.raises(criacao.CestaInvalida):
        retrospectiva.calcular_retrospectiva(_cat(("1", "1"), ("1", "1")), pesos)


def test_janela_curta_ou_com_furo_nao_vira_12_meses():
    cat = _cat(("1", "1"), ("1", "1"))  # só 2 meses publicados
    r = retrospectiva.calcular_retrospectiva(cat, _pesos(100, 100))  # pede 12
    assert r.pessoal is None and r.oficial is None and r.diferenca is None
    assert r.inicio == date(2025, 3, 1) and r.fim == M2
    # mês do meio ausente: janela de 3 meses termina em M2 e começa em dez/2025
    r3 = retrospectiva.calcular_retrospectiva(cat, _pesos(100, 100), meses=3)
    assert r3.pessoal is None and r3.oficial is None
