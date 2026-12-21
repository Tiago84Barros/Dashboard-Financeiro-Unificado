"""O app web mostra os mesmos números e tons do Streamlit no Dashboard do Controle Financeiro.

Mesma entrada sintética; de um lado o montador da API, do outro as funções de
``core`` e da view chamadas direto, do jeito que a tela as chama.
"""
# ruff: noqa: F811  (a fixture `fontes` importada é usada como argumento)
from __future__ import annotations

import pytest

import api.controle_financeiro_payload as cf
import views.controle_financeiro as view
from core.controle_financeiro_painel import (
    LIMITE_ULTIMOS,
    descricao_saldo,
    lancamentos_do_caixa,
    pct_da_renda,
    tom_comprometido,
    ultimos_meses,
)
from core.controle_indicadores import indicadores_caixa
from tests.test_api_controle_financeiro_payload import (  # dados sintéticos compartilhados
    _controle,
    _tx,
    fontes,  # noqa: F401  (fixture)
)

# Mapa do tom da API para a cor da view (o mesmo da Task 1).
_COR_POR_TOM = {"positivo": view._COR_RECEITA, "info": view._COR_INVEST,
                "negativo": view._COR_DESPESA}


@pytest.mark.parametrize("receitas,despesas,aporte", [
    (5000.0, 3000.0, 1000.0),   # superávit, 60% (alerta)
    (5000.0, 3000.0, 3000.0),   # aportes excedem a sobra
    (1000.0, 3000.0, 0.0),      # déficit, 300% (negativo)
    (5000.0, 1000.0, 0.0),      # 20% (positivo)
    (5000.0, 4000.0, 0.0),      # 80% (negativo)
    (0.0, 0.0, 0.0),            # sem renda (info), equilíbrio
])
def test_kpis_da_api_batem_com_as_funcoes_que_a_view_chama(fontes, receitas, despesas, aporte):
    fontes["controle"] = _controle(receitas=receitas, despesas=despesas)
    fontes["hist"] = [{"label": "Dez/26", "ano": 2026, "mes": 12, "receitas": receitas,
                       "despesas": despesas, "saldo": receitas - despesas, "investimentos": aporte}]
    kpis = cf.montar_dashboard(2026, 12)["kpis"]
    ind = indicadores_caixa(receitas, despesas, aporte)
    assert kpis["saldo"]["valor"] == ind["saldo"]
    assert kpis["saldo"]["status"] == ind["status"]
    assert kpis["saldo"]["descricao"] == descricao_saldo(ind["status"], aporte)
    assert kpis["saldo"]["tom"] in _COR_POR_TOM
    # O tom do saldo na API e a cor que a view usa são a mesma decisão.
    assert _COR_POR_TOM[kpis["saldo"]["tom"]] == view._cor_saldo_caixa(ind["status"])
    assert kpis["comprometido"]["valor"] == ind["comprometido_pct"]
    assert kpis["comprometido"]["tom"] == tom_comprometido(ind["comprometido_pct"])


def test_lancamentos_da_api_sao_os_mesmos_que_a_view_exibe(fontes):
    txs = [_tx(i) for i in range(40)] + [_tx(100 + i, source="csv") for i in range(5)]
    fontes["controle"] = _controle(transacoes=txs)
    lanc = cf.montar_dashboard(2026, 12)["lancamentos"]
    esperado = lancamentos_do_caixa(txs)
    assert [x["id"] for x in lanc["linhas"]] == [t["id"] for t in esperado[:LIMITE_ULTIMOS]]
    assert lanc["total"] == len(esperado)
    for linha, tx in zip(lanc["linhas"], esperado):
        assert linha["tipo"] == view._tipo_tx_label(tx)


def test_categorias_e_historico_da_api_batem_com_as_regras_da_tela(fontes):
    r = cf.montar_dashboard(2026, 12)
    ctl = fontes["controle"]
    assert [i["pct_renda"] for i in r["categorias"]["itens"]] == [
        pct_da_renda(c["gasto"], ctl["receitas"]) for c in ctl["categorias"]]
    assert [(h["ano"], h["mes"]) for h in r["historico_12m"]] == [
        (h["ano"], h["mes"]) for h in ultimos_meses(fontes["hist"], 12)]
