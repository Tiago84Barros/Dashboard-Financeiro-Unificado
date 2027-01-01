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


def test_renda_da_serie_sai_dos_pesos_simulados():
    import core.b3_comparacao_estrategias as ce
    rend = {"AAAA3": {"fator": 0.10, "caixa": 0.10, "preco": 0.0},
            "BBBB3": {"fator": 0.0, "caixa": 0.0, "preco": 0.0}}
    t = {"fracoes": {"AAAA3": 0.606, "BBBB3": 0.394}}
    alvo = {"AAAA3": 0.5, "BBBB3": 0.5}
    linha = ce.linha_de_renda(2020, pesos_da_serie(t, alvo), rend, liquido=0.0)
    assert abs(linha["renda_caixa"] - 0.0606) < 1e-12
