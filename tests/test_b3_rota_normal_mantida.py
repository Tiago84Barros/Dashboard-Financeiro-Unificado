"""Regras de core para a carteira que não fecha nos limites (B3).

Decisão do usuário de 16/11/2026: com poucos ativos para o cap, ou com tetos
de setor e ciclo que não cabem juntos, os pesos usam a mesma conta da medição
OOS (`montar_carteira`). A tela do Streamlit deixou de montar a carteira da
líder em 30/12/2026; a web e a medição seguem usando as regras.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[1]


def _itens_da_tela(grupos):
    """Pesos como a tela monta: orçamento igual por segmento × peso local."""
    orc = 1.0 / len(grupos)
    itens = []
    for setor, locais in grupos:
        total = sum(locais.values())
        for tk, w in locais.items():
            itens.append({"tk": tk, "setor": setor, "peso": orc * w / total})
    return itens


def test_poucos_ativos_para_o_cap_pesa_como_a_medicao_oos():
    from core.b3_lider_selecao import normalizar_pesos_relaxados
    from core.b3_oos_carteira import montar_carteira

    grupos = [("Bens Industriais", {"WEGE3": 1.0}),
              ("Financeiro", {"ITUB4": 0.6, "BBAS3": 0.4})]
    oos = montar_carteira([(s, list(p), p) for s, p in grupos],
                          cap=0.25, teto_setor=1.0, teto_ciclico=1.0)
    assert oos["inviavel"] and oos["exige_revisao"]

    itens = _itens_da_tela(grupos)
    normalizar_pesos_relaxados(itens)
    tela = {it["tk"]: it["peso"] for it in itens}
    assert tela == pytest.approx(oos["pesos"])
    assert sum(tela.values()) == pytest.approx(1.0)


def test_normalizacao_ignora_peso_invalido_e_preserva_soma():
    from core.b3_lider_selecao import normalizar_pesos_relaxados

    itens = [{"tk": "A", "peso": 0.2}, {"tk": "B", "peso": None},
             {"tk": "C", "peso": float("nan")}, {"tk": "D", "peso": 0.6}]
    normalizar_pesos_relaxados(itens)
    assert [it["peso"] for it in itens] == pytest.approx([0.25, 0.0, 0.0, 0.75])


def test_carteira_relaxada_avisa_e_nao_salva():
    # A regra do botão mora em core.b3_carteira_gravacao e o texto do aviso em
    # core.b3_lider_selecao; a tela do Streamlit já não monta essa carteira.
    from core.b3_carteira_gravacao import pode_salvar
    assert pode_salvar(True, False) and not pode_salvar(False, False)
    assert not pode_salvar(True, True)
    nucleo = (RAIZ / "core" / "b3_lider_selecao.py").read_text(encoding="utf-8")
    assert "A carteira segue a regra normal, mas não fecha nos limites" in nucleo


def test_itens_da_revisao_usa_o_segmento_de_onde_saiu_o_ticker():
    from core.b3_paineis import itens_da_revisao

    origem = {"setor": "S1", "subsetor": "A", "segmento": "A",
              "score_proximo": {"DUPL3": 90}}
    maior = {"setor": "S2", "subsetor": "B", "segmento": "B",
             "score_proximo": {"DUPL3": 95}}
    proposta = {"items": [{"ticker": "DUPL3", "weight": .5, "quality": 3.0,
                           "score_segmento": 90, "setor": "S1", "subsetor": "A",
                           "segmento": "A"}]}
    itens = itens_da_revisao(proposta, [], [origem, maior], pd.DataFrame())
    assert itens[0]["segmento"] == "A" and itens[0]["score"] == 90
