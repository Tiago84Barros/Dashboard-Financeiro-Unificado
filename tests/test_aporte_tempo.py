"""Conta de aporte e tempo: aritmética, nunca previsão."""
from __future__ import annotations

import pytest

from core.estrategia import aporte_tempo as at


def _mes_a_mes(inicial, aporte, anos, taxa_pct):
    i = (1 + taxa_pct / 100) ** (1 / 12) - 1
    total = inicial
    for _ in range(anos * 12):
        total = total * (1 + i) + aporte
    return total


@pytest.mark.parametrize("inicial,aporte,anos,taxa", [
    (0, 1000, 20, 4), (50_000, 0, 10, 6), (10_000, 500, 30, 2), (10_000, 500, 15, 0)])
def test_projecao_bate_com_a_conta_mes_a_mes(inicial, aporte, anos, taxa):
    p = at.projetar(inicial, aporte, anos, taxa)
    assert p.final == pytest.approx(_mes_a_mes(inicial, aporte, anos, taxa))
    assert p.colocado == inicial + aporte * 12 * anos
    assert p.rendimento == pytest.approx(p.final - p.colocado)


def test_zero_ano_devolve_o_que_ja_existe():
    p = at.projetar(1000, 500, 0, 4)
    assert (p.final, p.colocado, p.rendimento) == (1000, 1000, 0)


def test_cenarios_sao_dois_quatro_e_seis_por_cento():
    assert [p.taxa_pct for p in at.cenarios(0, 1000, 20)] == [2.0, 4.0, 6.0]


def test_ano_da_virada_e_o_primeiro_em_que_o_rendimento_passa_do_colocado():
    ano = at.ano_da_virada(0, 1000, 6)
    antes, depois = at.projetar(0, 1000, ano - 1, 6), at.projetar(0, 1000, ano, 6)
    assert antes.rendimento <= antes.colocado and depois.rendimento > depois.colocado


def test_virada_que_nao_chega_no_prazo_maximo_e_none():
    assert at.ano_da_virada(0, 1000, 0) is None
    assert at.ano_da_virada(0, 0, 4) is None


def test_imposto_incide_so_no_ganho_nominal():
    # 1 ano, sem aporte, 4% reais e 4% de inflação: ganho nominal de 8,16%.
    p = at.projetar(1000, 0, 1, 4)
    assert at.depois_do_imposto(p, 1000, 0, 1) == pytest.approx((1081.6 - 0.15 * 81.6) / 1.04)


def test_imposto_com_aporte_bate_com_a_conta_mes_a_mes():
    anos, q, i = 10, 1.04 ** (1 / 12), 1.04 ** (1 / 12) * 1.04 ** (1 / 12) - 1
    saldo = custo = 5000.0
    for mes in range(1, anos * 12 + 1):
        saldo = saldo * (1 + i) + 300 * q ** mes
        custo += 300 * q ** mes
    esperado = (saldo - 0.15 * (saldo - custo)) / 1.04 ** anos
    p = at.projetar(5000, 300, anos, 4)
    assert at.depois_do_imposto(p, 5000, 300, anos) == pytest.approx(esperado)


def test_alavancas_separam_o_que_a_pessoa_controla():
    alavancas = {a.chave: a for a in at.alavancas(10_000, 1000, 20)}
    assert [c for c, a in alavancas.items() if a.controla] == ["aporte", "tempo", "custo", "imposto"]
    assert [c for c, a in alavancas.items() if not a.controla] == ["rende_mais", "rende_menos"]
    base = at.projetar(10_000, 1000, 20, 4).final
    assert alavancas["aporte"].final == pytest.approx(at.projetar(10_000, 1200, 20, 4).final)
    assert alavancas["tempo"].final == pytest.approx(at.projetar(10_000, 1000, 25, 4).final)
    assert alavancas["custo"].final == pytest.approx(at.projetar(10_000, 1000, 20, 3).final)
    assert alavancas["custo"].diferenca < 0 and alavancas["imposto"].diferenca < 0
    assert alavancas["aporte"].diferenca_pct == pytest.approx(
        100 * (alavancas["aporte"].final - base) / base)


def test_sem_aporte_a_alavanca_do_aporte_e_comecar_a_aportar():
    a = at.alavancas(10_000, 0, 20)[0]
    assert a.chave == "aporte" and "100" in a.texto
    assert a.final == pytest.approx(at.projetar(10_000, 100, 20, 4).final)


def test_nao_soma_anos_alem_do_limite():
    assert "tempo" not in {a.chave for a in at.alavancas(1000, 100, at.ANOS_MAX)}


def test_nada_a_projetar_nao_tem_alavanca_de_percentual_infinito():
    assert at.alavancas(0, 0, 20)[0].diferenca_pct is None


def test_o_que_falta_e_nomeado_e_zero_nao_e_falta():
    assert at.faltando(None, None, None) == ["inicial", "aporte", "anos"]
    assert at.faltando(0.0, 0.0, 10) == []


@pytest.mark.parametrize("args", [(-1, 0, 1), (0, -1, 1), (0, 0, -1), (0, 0, 81),
                                  (float("nan"), 0, 1), (0, float("inf"), 1)])
def test_entrada_invalida_e_recusada(args):
    with pytest.raises(ValueError):
        at.projetar(*args, 4)
