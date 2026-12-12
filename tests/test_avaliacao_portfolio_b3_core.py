"""Regra da aba 🧠 Avaliação de Portfólio B3 sem Streamlit (etapa 6d).

Os valores esperados foram tirados da view antiga (antes de a regra sair dela)
com as mesmas entradas sintéticas: a tela do Streamlit e a API web têm de
mostrar exatamente os mesmos textos e cores.
"""
from __future__ import annotations

import inspect
import math

import core.avaliacao_portfolio_b3 as apb3


def _cards(cenario):
    return [(c["rotulo"], c["valor"], c["delta"], c["cor"]) for c in cenario["cards"]]


# ── Cenário macro ────────────────────────────────────────────────────────────

def test_macro_em_decimal_e_pib_em_milhoes():
    hist = {2024: {"selic": 0.1075, "ipca": 4.83, "cambio": 5.39, "pib": 11_700_000.0},
            2025: {"selic": 0.15, "ipca": 4.5, "cambio": 5.6, "pib": 12_300_000.0}}
    cen = apb3.cenario_macro(hist)
    assert cen["titulo"] == "🌐 Cenário Macroeconômico — 2025"
    assert _cards(cen) == [
        ("Selic a.a.", "15.00%", "▲ 4.25pp vs 2024", False),
        ("IPCA", "4.50%", "▼ 0.33pp vs 2024", True),
        ("USD / BRL", "R$ 5.60", "▲ R$ 0.21 vs 2024", False),
        ("PIB", "R$ 12.3T", "▲ 5.1% vs 2024", True),
    ]


def test_macro_estavel_e_pib_em_taxa_legada():
    hist = {2024: {"selic": 12.25, "ipca": 0.045, "cambio": 6.1, "pib": 3.4},
            2025: {"selic": 12.25, "ipca": 0.039, "cambio": 5.5, "pib": 2.1}}
    assert _cards(apb3.cenario_macro(hist)) == [
        ("Selic a.a.", "12.25%", "= 0.00pp vs 2024", True),
        ("IPCA", "3.90%", "▼ 0.60pp vs 2024", True),
        ("USD / BRL", "R$ 5.50", "▼ R$ 0.60 vs 2024", True),
        ("PIB", "2.10%", "▼ 1.30pp vs 2024", False),
    ]


def test_macro_de_um_ano_so_fica_sem_delta():
    hist = {2025: {"selic": 0.15, "ipca": None, "cambio": None, "pib": None}}
    assert _cards(apb3.cenario_macro(hist)) == [
        ("Selic a.a.", "15.00%", "—", None),
        ("IPCA", "—", "—", None),
        ("USD / BRL", "—", "—", None),
        ("PIB", "—", "—", None),
    ]


def test_pib_do_ano_incompleto_nao_mostra_queda():
    hist = {2024: {"selic": 0.10, "pib": 12_000_000.0},
            2025: {"selic": 0.12, "pib": 5_000_000.0}}
    cards = _cards(apb3.cenario_macro(hist))
    assert cards[0] == ("Selic a.a.", "12.00%", "▲ 2.00pp vs 2024", False)
    assert cards[3] == ("PIB", "R$ 5.0T", "ano em curso", None)


def test_pib_pequeno_em_reais_cheios():
    hist = {2024: {"pib": 500.0}, 2025: {"pib": 900.0, "cambio": 5.0}}
    cards = _cards(apb3.cenario_macro(hist))
    assert cards[2] == ("USD / BRL", "R$ 5.00", "—", None)
    assert cards[3] == ("PIB", "R$ 900,000,000", "▲ 80.0% vs 2024", True)


def test_macro_nan_vira_traco_e_nao_texto_nan():
    hist = {2025: {"selic": math.nan, "ipca": math.nan, "cambio": math.nan, "pib": math.nan}}
    assert [c[1] for c in _cards(apb3.cenario_macro(hist))] == ["—", "—", "—", "—"]


def test_macro_vazio_devolve_none():
    assert apb3.cenario_macro({}) is None
    assert apb3.cenario_macro(None) is None


# ── Carteira salva ───────────────────────────────────────────────────────────

def _itens():
    return [{"ticker": "AAAA3", "alpha_selic": 1.0, "score": 60, "weight": 0.4},
            {"ticker": "BBBB4", "alpha_selic": -4.0, "score": 80, "weight": 0.6}]


def _cards_carteira(model):
    return [(c["rotulo"], c["valor"], c["sub"], c["mod"]) for c in apb3.cards_carteira(model)]


def test_cards_usam_o_resumo_gravado_mesmo_em_texto():
    model = {"name": "X", "ano_compra": 2025, "items": _itens(),
             "metrics_json": '{"alpha_selic_medio": 3.21, "score_medio": 71.234}'}
    assert _cards_carteira(model) == [
        ("Empresas", "2", "na carteira", "neu"),
        ("Ano-base", "2025", "ciclo de referência", "neu"),
        ("Alpha vs Selic", "+3.2%", "média histórica do portfólio", "pos"),
        ("Score médio", "71.2", "scoring quantitativo", "neu"),
    ]


def test_cards_sem_resumo_calculam_pelos_itens():
    assert _cards_carteira({"items": _itens()}) == [
        ("Empresas", "2", "na carteira", "neu"),
        ("Ano-base", "—", "ciclo de referência", "neu"),
        ("Alpha vs Selic", "-1.5%", "média histórica do portfólio", "neg"),
        ("Score médio", "70.0", "scoring quantitativo", "neu"),
    ]


def test_resumo_zerado_cai_na_media_dos_itens():
    model = {"metrics_json": {"alpha_selic_medio": 0, "score_medio": 0},
             "items": [{"ticker": "AAAA3", "alpha_selic": 0.0, "score": 0, "weight": 1}]}
    assert _cards_carteira(model)[2:] == [
        ("Alpha vs Selic", "+0.0%", "média histórica do portfólio", "neu"),
        ("Score médio", "0.0", "scoring quantitativo", "neu"),
    ]


def test_nome_padrao_ordem_por_peso_e_texto_do_peso():
    assert apb3.nome_da_carteira({}) == "Portfólio B3 Modelo"
    assert apb3.nome_da_carteira({"name": "Minha"}) == "Minha"
    assert [it["ticker"] for it in apb3.itens_por_peso(_itens())] == ["BBBB4", "AAAA3"]
    assert apb3.texto_peso(0.125) == "12.5%"


def test_cobertura_rag():
    assert apb3.texto_cobertura_rag({"AAAA3": 1200, "BBBB4": 0}, 2) == (
        "1/2 empresas com documentos CVM (1,200 chunks) — RAG ativo")
    assert apb3.texto_cobertura_rag({"AAAA3": 0}, 1) == (
        "Sem documentos CVM — análise somente com dados quantitativos")


# ── A view chama o núcleo (gêmeo único) ──────────────────────────────────────

def test_view_usa_o_nucleo():
    import views.analise_portfolio_b3 as view
    salvo = inspect.getsource(view._render_portfolio_salvo)
    macro = inspect.getsource(view._render_macro)
    render = inspect.getsource(view.render)
    assert "_apb3.cards_carteira(model)" in salvo
    assert "_apb3.itens_por_peso(items)" in salvo
    assert "_apb3.cenario_macro(macro_hist)" in macro
    assert "_apb3.TEXTO_SEM_CARTEIRA" in render
    assert "_apb3.texto_cobertura_rag(" in render
    assert "np.mean" not in salvo and "np.isfinite" not in macro


def test_intro_do_nucleo_e_a_mesma_da_view():
    import re

    import views.analise_portfolio_b3 as view
    fonte = inspect.getsource(view.render)
    trecho = "'Julga a carteira" + fonte.split("'Julga a carteira", 1)[1].split("'</p>'", 1)[0]
    texto_view = re.sub(r"<[^>]+>", "", "".join(re.findall(r"'([^']*)'", trecho)))
    texto_core = re.sub(r"\*+", "", apb3.TEXTO_INTRO)
    assert texto_view == texto_core
