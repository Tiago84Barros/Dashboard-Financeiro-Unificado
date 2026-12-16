import pandas as pd
import pytest

from core.b3_paineis import diagnosticos, distribuicao
from core.b3_qualidade_painel import indicadores


def test_distribuicao_preserva_sobra_e_distingue_quantidade_de_peso():
    carteira = [{"tk": "AAAA3", "setor": "A", "peso": .25},
                {"tk": "BBBB4", "setor": "A", "peso": .125},
                {"tk": "CCCC3", "setor": "B", "peso": .5}]
    p = diagnosticos(carteira, [], False)
    assert p["pizza"] == [{"nome": "B", "valor": 50}, {"nome": "A", "valor": 37.5},
                          {"nome": "Não alocado", "valor": 12.5}]
    assert p["setores"][0] == {"nome": "A", "valor": 2}
    assert p["segmentos"] == []
    assert distribuicao(carteira + [carteira[0]]) == []


@pytest.mark.parametrize("peso", [None, -1, float("nan"), 1.5])
def test_sem_pizza_quando_peso_invalido(peso):
    assert distribuicao([{"tk": "AAAA3", "peso": peso}]) == []


def test_dominancia_e_regua_da_lider_so_usam_selecionadas():
    itens = [{"tk": "AAAA3"}, {"tk": "BBBB4"}]
    resultados = [{"lideres_rows": [{"ticker": "AAAA3", "Ano": ano} for ano in [2024, 2025, 2025]],
                   "score_rows": [{"ticker": tk, "Ano": ano, "Score_Ajustado": nota}
                                  for tk, ano, nota in [("AAAA3", 2024, 99), ("AAAA3", 2025, 1),
                                                        ("BBBB4", 2025, 3), ("CCCC3", 2025, 70)]]}]
    dados = diagnosticos(itens, resultados, False)
    assert dados["dominancia"][0]["anos"] == [2024, 2025]
    assert dados["conviccao"] == [{"nome": "BBBB4", "valor": pytest.approx(100)},
                                 {"nome": "AAAA3", "valor": 0}]


def test_qualidade_unidades_e_ausencias():
    datas = pd.to_datetime(["2023-12-31", "2024-12-31", "2025-12-31"])
    hist = pd.DataFrame({"Data": datas, "ROIC": [10, 12, 14], "DY": [.04, .05, .06]})
    dre = pd.DataFrame({"Data": datas, "Receita_Liquida": [100, 110, 121],
                        "Divida_Liquida": [10, 20, 30], "EBITDA": [2, 5, 15]})
    m = indicadores("AAAA3", hist, dre, pd.DataFrame())
    assert m["roic"] == pytest.approx(.12)
    assert m["dy"] == pytest.approx(.05)
    assert m["rec_growth"] == pytest.approx(.10)
    assert m["debt_ratio"] == 2
    assert pd.isna(m["lucro_growth"]) and pd.isna(m["ret_12m"])
