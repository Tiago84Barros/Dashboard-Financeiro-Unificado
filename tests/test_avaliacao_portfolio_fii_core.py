"""Cartões e estado da Carteira-modelo de FIIs salva. Dado sintético."""
from __future__ import annotations

import json

import pytest

import core.avaliacao_portfolio_fii as apfii


def _modelo(**extra) -> dict:
    return {"name": "Carteira Sintética", "integrity": {"ok": True},
            "metrics_json": {"trailing_yield_12m": 0.085},
            "items": [{"ticker": "TEST11", "weight": 0.5, "pvp": 0.5, "score": 60.0},
                      {"ticker": "SINT11", "weight": 0.5, "pvp": 1.5, "score": 71.0}],
            **extra}


def test_nome_salvo_ou_padrao():
    assert apfii.nome_da_carteira(_modelo()) == "Carteira Sintética"
    assert apfii.nome_da_carteira({}) == apfii.NOME_PADRAO


@pytest.mark.parametrize(("model", "ok"), [
    ({"integrity": {"ok": True}}, True), ({"integrity": {"ok": False}}, False),
    ({"integrity": None}, False), ({}, False)])
def test_so_e_integra_quando_a_leitura_confirma(model, ok):
    assert apfii.integra(model) is ok


def test_dy_aceita_metricas_em_texto_e_ausente():
    assert apfii.dy_12m(_modelo(metrics_json=json.dumps({"trailing_yield_12m": 0.09}))) == 0.09
    assert apfii.dy_12m(_modelo(metrics_json={})) is None


def test_quatro_cards():
    cards = apfii.cards_carteira(_modelo())
    assert [(c["rotulo"], c["valor"]) for c in cards] == [
        # P/VP: média harmônica, 1 / (0,5/0,5 + 0,5/1,5) = 0,75.
        ("Fundos", "2"), ("DY 12 meses", "8,5%"), ("P/VP", "0,75"), ("Score médio", "65,5")]


def test_carteira_por_liquidez_nao_vira_score_zero():
    itens = [{"ticker": "TEST11", "weight": 1.0, "score": None, "pvp": None}]
    model = _modelo(items=itens, metrics_json={})
    assert apfii.score_medio(model) is None
    cards = {c["rotulo"]: c for c in apfii.cards_carteira(model)}
    assert [cards[r]["valor"] for r in ("DY 12 meses", "P/VP", "Score médio")] == ["—"] * 3
    assert cards["Score médio"]["sub"] == "esta carteira não dá nota aos fundos"


def _cards(itens) -> dict:
    return {c["rotulo"]: c for c in apfii.cards_carteira(_modelo(items=itens))}


def test_pvp_parcial_diz_a_cobertura_e_nao_fala_da_carteira_inteira():
    itens = [{"ticker": "TEST11", "weight": 0.01, "pvp": 0.5, "score": 60.0, "dy_12m": 0.1},
             {"ticker": "SINT11", "weight": 0.99, "pvp": None, "score": None, "dy_12m": None}]
    cards = _cards(itens)
    assert cards["P/VP"]["valor"] == "0,50"
    assert cards["P/VP"]["sub"] == "medido em 1% do peso; o resto não tem P/VP"
    assert cards["Score médio"]["sub"].endswith("1 de 2 fundos pontuados")
    assert "1 sem DY informado" in cards["DY 12 meses"]["sub"]


def test_pvp_completo_segue_sendo_da_carteira_inteira():
    assert _cards(_modelo()["items"])["P/VP"]["sub"] == "da carteira inteira"


@pytest.mark.parametrize(("posicoes", "texto"), [
    ([(0.9, 0.4), (1.1, 0.6)], ""),
    ([(0.9, 0.996), (None, 0.004)], "medido em 99% do peso; o resto não tem P/VP"),
    ([(0.9, 0.004), (float("nan"), 0.996)], "medido em menos de 1% do peso; o resto não tem P/VP"),
    ([(None, 1.0)], "nenhum fundo com P/VP informado"), ([], "nenhum fundo com P/VP informado")])
def test_ressalva_pvp(posicoes, texto):
    from core.fii_presentation import ressalva_pvp
    assert ressalva_pvp(posicoes) == texto
