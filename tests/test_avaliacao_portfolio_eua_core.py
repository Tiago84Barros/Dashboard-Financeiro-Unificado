"""Núcleo da Avaliação de Portfólio (EUA): o que a tela Streamlit e a API web
mostram sai das mesmas funções de ``core.avaliacao_portfolio_eua``.

Dados sintéticos (USAA, USBB, USCC); nenhuma carteira real.
"""
from __future__ import annotations

import datetime as dt
import json
import math

import pandas as pd
import pytest

import core.avaliacao_portfolio_eua as apf
from core.us_macro import FONTE_OBSERVADO, FONTE_PREMISSA, USMacroSnapshot


def _modelo(**extra):
    base = {
        "name": "Carteira Sintética",
        "ano_compra": 2025,
        "items": [
            {"ticker": "USAA", "weight": 0.2, "setor": "Tecnologia", "entry_score": 70},
            {"ticker": "USBB", "weight": 0.5, "setor": "Saúde", "entry_score": 50},
            {"symbol": "USCC", "weight": 0.3, "setor": "Tecnologia", "entry_score": 60},
        ],
    }
    base.update(extra)
    return base


# ── Carteira salva ───────────────────────────────────────────────────────────

def test_cards_da_carteira_usam_a_nota_gravada_quando_existe():
    cards = apf.cards_carteira(_modelo(metrics_json=json.dumps({"entry_score": 65.0})))
    assert [c["rotulo"] for c in cards] == ["Empresas", "Ano-base", "Score de entrada", "Setores"]
    assert cards[0]["valor"] == "3"
    assert cards[1]["valor"] == "2025"
    assert cards[2] == {"rotulo": "Score de entrada", "valor": "65.0",
                        "sub": "média das selecionadas", "mod": "pos"}
    assert cards[3]["valor"] == "2"


def test_cards_da_carteira_caem_na_media_quando_nao_ha_nota_gravada():
    from core.b3_methodology import media_scores_comparaveis
    m = _modelo(metrics_json="{json quebrado")
    media = media_scores_comparaveis(m["items"], "entry_score")
    cards = apf.cards_carteira(m)
    assert cards[2]["valor"] == f"{float(media):.1f}"
    assert apf.cards_carteira({"items": []})[2]["valor"] == "—"
    assert apf.cards_carteira({"items": []})[1]["valor"] == "—"


def test_itens_por_peso_e_ticker():
    ordem = [apf.ticker_do_item(it) for it in apf.itens_por_peso(_modelo()["items"])]
    assert ordem == ["USBB", "USCC", "USAA"]
    assert apf.texto_peso(0.125) == "12.5%"
    assert apf.nome_da_carteira({}) == apf.NOME_PADRAO


def test_faixa_segue_o_score_mod_da_b3():
    from views.analise_portfolio_b3 import _score_mod
    for v in (None, "x", 39.9, 40, 59.9, 60, 80):
        assert apf.faixa(v, 60, 40) == _score_mod(v, 60, 40)


# ── Procedência e câmbio ─────────────────────────────────────────────────────

def test_texto_base_nos_tres_modos():
    assert apf.texto_base({"mode": "warehouse", "last_update": "2026-01-02 03:04:05.123",
                           "companies": 100}) == (
        "Base: warehouse local completo; última ingestão 2026-01-02 03:04:05; "
        "universo 100 empresas")
    assert apf.texto_base({"mode": "snapshot"}) == (
        "Base: vitrine publicada; data de ingestão não informada")
    assert apf.texto_base({}).startswith("Base: origem não identificada")


def test_referencia_do_cambio_marca_a_taxa_velha():
    hoje = dt.date(2026, 1, 31)
    assert apf.referencia_cambio(None, None) == "."
    assert "sem data do fechamento" in apf.referencia_cambio(5.0, None, hoje=hoje)
    recente = apf.referencia_cambio(5.0, dt.date(2026, 1, 30), hoje=hoje)
    assert recente == " (referência na base: R$ 5.00, fechamento de 30/01/2026)."
    velha = apf.referencia_cambio(5.0, dt.date(2025, 12, 1), hoje=hoje)
    assert "não é a taxa de hoje" in velha


def test_a_tela_delega_o_cambio_ao_nucleo():
    from views.analise_portfolio_us import _referencia_cambio
    assert _referencia_cambio(None, None) == apf.referencia_cambio(None, None)


# ── Cenário macro ────────────────────────────────────────────────────────────

_OBSERVADO = {"fed_funds": 4.0, "cpi_yoy": 3.0, "real_gdp_yoy": 2.0,
              "unemployment": 4.0, "yield_curve_10y_2y": 0.5,
              "high_yield_spread": 4.0, "as_of": "2026-01-15"}


def test_controles_partem_da_serie_observada_ou_da_premissa():
    ctrl = apf.controles_macro(_OBSERVADO)
    assert [c["chave"] for c in ctrl] == [k for k, *_ in apf.CAMPOS_MACRO]
    assert ctrl[0] == {"chave": "fed_funds", "rotulo": "Fed funds (%)", "minimo": 0.0,
                       "maximo": 12.0, "passo": 0.25, "valor": 4.0}
    padrao = USMacroSnapshot()
    assert apf.controles_macro({})[0]["valor"] == float(padrao.fed_funds)


def test_validar_escolha_recusa_chave_numero_e_faixa():
    assert apf.validar_escolha({"fed_funds": "5.5"}) == {"fed_funds": 5.5}
    with pytest.raises(ValueError):
        apf.validar_escolha({"selic": "10"})
    with pytest.raises(ValueError):
        apf.validar_escolha({"fed_funds": "abc"})
    with pytest.raises(ValueError):
        apf.validar_escolha({"fed_funds": "13"})
    with pytest.raises(ValueError):
        apf.validar_escolha({"fed_funds": "nan"})


def test_macro_intacto_e_observado_mexido_vira_premissa():
    intacto = apf.avaliar_macro(_OBSERVADO)
    assert intacto["fonte"] == FONTE_OBSERVADO and intacto["observado"]
    assert intacto["as_of"] == "2026-01-15"
    assert apf.selo_macro(intacto) == {"observado": True, "texto": "📡 observado · 2026-01-15"}

    mexido = apf.avaliar_macro(_OBSERVADO, {"fed_funds": 6.0})
    assert mexido["fonte"] == FONTE_PREMISSA and not mexido["observado"]
    assert mexido["as_of"] is None
    assert mexido["inputs"]["fed_funds"] == 6.0
    assert apf.selo_macro(mexido)["texto"] == "📐 premissa de simulação"

    sem_serie = apf.avaliar_macro({})
    assert sem_serie["fonte"] == FONTE_PREMISSA


def test_cards_e_impulsos_do_macro():
    macro = apf.avaliar_macro(_OBSERVADO)
    cards = apf.cards_macro(macro)
    assert [c["rotulo"] for c in cards] == [
        "Fed funds", "CPI a/a", "PIB real a/a", "Desemprego", "Curva 10a-2a", "Regime"]
    assert cards[0]["valor"] == "4.00%"
    assert cards[4]["valor"] == "+0.50 p.p."
    assert cards[5]["cor"] in (True, False, None)
    impulsos = apf.impulsos_por_setor(
        {"sector_impacts": {"Technology": 2.0, "Utilities": -1.5, "Energy": 3.25}})
    assert [i["valor"] for i in impulsos] == [3.25, 2.0, -1.5]
    assert impulsos[0]["texto"].endswith("+3.2") or impulsos[0]["texto"].endswith("+3.3")
    assert apf.impulsos_por_setor({}) == []


# ── Avaliação quantitativa ───────────────────────────────────────────────────

def _avaliacao():
    return {"ok": True, "adjusted_score": 62.34, "macro_adjustment": -1.25,
            "classification": "boa", "diversification_score": 55.0,
            "effective_assets": 4.56, "max_sector_weight": 40.0,
            "coverage_weight": 95.0, "alerts": ["alerta sintético"],
            "missing": ["USCC"]}


def test_cards_e_avisos_da_avaliacao():
    cards = apf.cards_avaliacao(_avaliacao())
    assert cards[0] == {"rotulo": "Pontuação consolidada", "valor": "62.3/100",
                        "sub": "macro -1.2 · boa", "mod": "pos"}
    assert cards[1]["sub"] == "4.6 ativos efetivos"
    assert cards[2]["mod"] == "neg"
    assert cards[3]["mod"] == "pos"
    assert apf.alertas_avaliacao(_avaliacao()) == ["alerta sintético"]
    assert apf.texto_sem_pontuacao(_avaliacao()) == (
        "Sem pontuação no universo: USCC — é lacuna de cobertura do warehouse, "
        "não qualidade ruim.")
    for vazio in ({}, {"ok": False, "alerts": ["x"], "missing": ["y"]}):
        assert apf.cards_avaliacao(vazio) == []
        assert apf.alertas_avaliacao(vazio) == []
        assert apf.texto_sem_pontuacao(vazio) is None


def test_avaliacao_quantitativa_sem_universo_devolve_vazio():
    assert apf.avaliacao_quantitativa([], pd.DataFrame({"x": [1]}), {}) == {}
    assert apf.avaliacao_quantitativa(_modelo()["items"], None, {}) == {}
    assert apf.avaliacao_quantitativa(_modelo()["items"], pd.DataFrame(), {}) == {}


def test_avaliacao_quantitativa_passa_pesos_em_pontos_percentuais(monkeypatch):
    visto = {}

    def _falso(holdings, scored, macro):
        visto["h"] = holdings
        return {"ok": True}

    import core.us_portfolio_analysis as ana
    monkeypatch.setattr(ana, "evaluate_portfolio", _falso)
    out = apf.avaliacao_quantitativa(_modelo()["items"], pd.DataFrame({"x": [1]}), {})
    assert out == {"ok": True}
    assert list(visto["h"]["symbol"]) == ["USAA", "USBB", "USCC"]
    assert all(math.isclose(a, b) for a, b in zip(visto["h"]["weight"], [20.0, 50.0, 30.0]))


def test_a_tela_streamlit_usa_o_mesmo_nucleo():
    from pathlib import Path
    fonte = (Path(__file__).resolve().parents[1] / "views" / "analise_portfolio_us.py"
             ).read_text(encoding="utf-8")
    for chamada in ("apf.cards_carteira(", "apf.avaliar_macro(", "apf.cards_macro(",
                    "apf.cards_avaliacao(", "apf.texto_base(", "apf.usd_brl_da_base()",
                    "apf.referencia_cambio("):
        assert chamada in fonte, chamada
