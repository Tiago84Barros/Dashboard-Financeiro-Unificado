"""Pesos gravados na série da régua (dados sintéticos)."""
from scripts.comparar_estrategias_b3 import pesos_da_serie


def test_pesos_da_serie_usa_as_fracoes_da_simulacao():
    alvo = {"AAAA3": 0.5, "BBBB3": 0.5}
    t = {"safra": 2020, "fracoes": {"AAAA3": 0.606, "BBBB3": 0.394}}
    assert pesos_da_serie(t, alvo) == {"AAAA3": 0.606, "BBBB3": 0.394}


def test_pesos_da_serie_sem_fracoes_usa_o_alvo_e_caixa_fica_vazio():
    alvo = {"AAAA3": 0.5, "BBBB3": 0.5}
    assert pesos_da_serie({"safra": 2020}, alvo) == alvo
    assert pesos_da_serie({"safra": 2020, "caixa": True,
                           "fracoes": {"AAAA3": 1.0}}, alvo) == {}
