"""O app web mostra os mesmos números e textos do Streamlit na aba Análises.

Mesma entrada sintética; de um lado o montador da API, do outro as funções de
``core`` que ``views.controle_financeiro._tab_analises`` chama, usadas do jeito
que a tela as usa. Não roda Streamlit.
"""
# ruff: noqa: F811  (a fixture `fontes` importada é usada como argumento)
from __future__ import annotations

import pytest

import api.controle_financeiro_payload as cf
import core.controle_financeiro_painel as painel
import views.controle_financeiro as view
from core.controle_indicadores import indicadores_caixa
from tests.test_api_controle_financeiro_analises_payload import (  # dados sintéticos compartilhados
    CATS_ANO,
    HOJE,
    _ano,
    _cartao,
    _hist_anual,
    fontes,  # noqa: F401  (fixture)
)
from tests.test_api_controle_financeiro_payload import _controle, _hist

_COR_POR_TOM = {"positivo": view._COR_RECEITA, "info": view._COR_INVEST,
                "negativo": view._COR_DESPESA}


def test_a_view_usa_as_mesmas_funcoes_de_core_que_a_api():
    """Nenhuma cópia local: o nome importado na view é a função de core."""
    for nome in ("agrupar_categorias_pequenas", "aporte_do_mes", "descricao_despesa_dia",
                 "descricao_poupanca", "despesa_media_dia", "maior_categoria",
                 "patrimonio_investido", "serie_cartao_mensal", "tom_poupanca"):
        assert getattr(view, nome) is getattr(painel, nome), nome
        assert getattr(cf, nome, getattr(painel, nome)) is getattr(painel, nome), nome
    assert view.DESCRICAO_SALDO_ANALISES is painel.DESCRICAO_SALDO_ANALISES


@pytest.mark.parametrize("receitas,despesas,aporte", [
    (5000.0, 3000.0, 1000.0),   # 60%, positivo
    (5000.0, 4000.0, 0.0),      # 20%, alerta
    (5000.0, 4800.0, 0.0),      # 4%, negativo
    (5000.0, 3000.0, 9000.0),   # teto na renda, aportes excedem a sobra
    (1000.0, 3000.0, 500.0),    # déficit com aporte: caixa anterior
    (0.0, 400.0, 0.0),          # sem renda
])
def test_kpis_da_api_batem_com_o_que_a_view_calcula(fontes, receitas, despesas, aporte):
    cats = [{"nome": "Moradia", "gasto": 1500.0, "pct_usado": 75.0}]
    fontes["controle"] = _controle(receitas=receitas, despesas=despesas, categorias=cats)
    fontes["controle"]["num_transacoes"] = 7
    fontes["hist"] = [{"label": "Dez/26", "ano": 2026, "mes": 12, "receitas": receitas,
                       "despesas": despesas, "saldo": receitas - despesas, "investimentos": aporte}]
    kpis = cf.montar_analises(2026, 12, hoje=HOJE)["kpis"]

    # O que _tab_analises faz, passo a passo.
    investido_mes = painel.aporte_do_mes(fontes["hist"], 2026, 12)
    ind = indicadores_caixa(receitas, despesas, investido_mes)
    taxa = ind["poupanca_alocada_pct"]
    maior = painel.maior_categoria(cats)

    assert kpis["poupanca"]["valor"] == taxa
    assert kpis["poupanca"]["descricao"] == painel.descricao_poupanca(
        taxa, ind["saldo"], investido_mes, ind["poupanca_no_teto"], ind["poupanca_de_caixa_anterior"])
    assert kpis["poupanca"]["tom"] == painel.tom_poupanca(taxa, ind["poupanca_de_caixa_anterior"])
    assert kpis["despesa_dia"]["valor"] == painel.despesa_media_dia(despesas)
    assert kpis["despesa_dia"]["descricao"] == painel.descricao_despesa_dia(7)
    assert kpis["maior_categoria"] == {"nome": maior["nome"], "valor": maior["gasto"],
                                       "descricao": maior["descricao"], "tom": maior["tom"]}
    assert kpis["saldo"]["valor"] == ind["saldo"]
    assert kpis["saldo"]["status"] == ind["status"]
    assert kpis["saldo"]["descricao"] == painel.DESCRICAO_SALDO_ANALISES
    # O tom do saldo na API e a cor que a view usa são a mesma decisão.
    assert _COR_POR_TOM[kpis["saldo"]["tom"]] == view._cor_saldo_caixa(ind["status"])


def test_aporte_do_kpi_e_o_mesmo_do_dashboard(fontes):
    """Gêmeo: as duas abas leem o aporte do mês da mesma função e do mesmo histórico."""
    fontes["hist"] = _hist()
    dash = cf.montar_dashboard(2026, 12)["kpis"]["saldo"]["descricao"]
    assert "Investido no mês: R$ 1.000,00" in dash
    k = cf.montar_analises(2026, 12, hoje=HOJE)["kpis"]["poupanca"]["descricao"]
    assert "aportes R$ 1.000,00" in k


def test_categorias_do_ano_batem_com_a_tela(fontes):
    c = cf.montar_analises(2026, 12, hoje=HOJE)["categorias_ano"]
    total = sum(x["gasto"] for x in CATS_ANO)
    # Tabela: todas as categorias, com o % do total que a tela calcula.
    assert [(i["nome"], i["gasto"]) for i in c["itens"]] == [(x["nome"], x["gasto"]) for x in CATS_ANO]
    assert [i["pct_total"] for i in c["itens"]] == [x["gasto"] / total * 100 for x in CATS_ANO]
    # Gráficos: as categorias agrupadas, como a tela passa à rosca e às barras.
    esperado = painel.agrupar_categorias_pequenas(CATS_ANO)
    assert c["grafico"] == [{"nome": x["nome"], "gasto": x["gasto"]} for x in esperado]
    # Seletor: anos do histórico anual, do mais novo ao mais velho.
    assert c["anos_disponiveis"] == sorted(_hist_anual()["anos"], reverse=True)


def test_comparativo_e_patrimonio_batem_com_a_tela(fontes):
    r = cf.montar_analises(2026, 12, hoje=HOJE)
    anual = _hist_anual()
    anos, por_ano = anual["anos"], anual["por_ano"]
    assert [(a["ano"], a["receitas"], a["investimentos"], a["despesas"])
            for a in r["comparativo"]["anos"]] == [
        (a, por_ano[a]["receitas"], por_ano[a].get("investimentos", 0.0), por_ano[a]["despesas"])
        for a in anos]
    assert r["patrimonio"] == painel.patrimonio_investido(por_ano, anos)


def test_patrimonio_com_investimento_zero_bate_com_a_regra_da_tela(fontes):
    por_ano = {2025: _ano(1000.0, 400.0, 0.0), 2026: _ano(2000.0, 500.0, 300.0)}
    fontes["anual"] = {"anos": [2025, 2026], "data_source": "real", "por_ano": por_ano}
    assert cf.montar_analises(2026, 12, hoje=HOJE)["patrimonio"] == painel.patrimonio_investido(
        por_ano, [2025, 2026])


@pytest.mark.parametrize("ano", [2026, 2025, 2024])
def test_serie_do_cartao_bate_com_a_tela(fontes, ano):
    r = cf.montar_analises(2026, 12, ano_cartao=ano, hoje=HOJE)["cartao"]
    assert r["meses"] == painel.serie_cartao_mensal(_cartao(ano), ano, HOJE)


def test_anos_do_seletor_de_cartao_seguem_a_expressao_da_view(fontes):
    """A view monta ``_anos_cartao`` a partir dos anos do histórico e do que o leitor devolveu."""
    anos = _hist_anual()["anos"]
    gastos_cartao = {str(a): _cartao(a) for a in anos}
    esperado = sorted({str(a) for a in anos if gastos_cartao.get(str(a))}, reverse=True) or [
        str(a) for a in sorted(anos, reverse=True)]
    r = cf.montar_analises(2026, 12, hoje=HOJE)["cartao"]
    assert [str(a) for a in r["anos_disponiveis"]] == esperado
    assert str(r["ano"]) == esperado[0]
