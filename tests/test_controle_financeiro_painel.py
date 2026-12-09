"""Regras do Dashboard do Controle Financeiro (dados sintéticos)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from core import controle_financeiro_painel as painel
from core.controle_financeiro_painel import (
    LIMITE_ULTIMOS,
    descricao_saldo,
    indice_periodo_com_dados,
    lancamentos_manuais,
    opcoes_mes,
    pct_da_renda,
    rotulo_tipo,
    tom_comprometido,
    tom_lancamento,
    ultimos_seis,
)
from core.dashboard_geral_calc import tom_saldo
from core.utils import fmt_moeda


def test_limite_de_ultimos_lancamentos():
    assert LIMITE_ULTIMOS == 30


@pytest.mark.parametrize(
    "pct, esperado",
    [(None, "info"), (59.9, "positivo"), (60, "alerta"), (79.9, "alerta"), (80, "negativo")],
)
def test_tom_comprometido(pct, esperado):
    assert tom_comprometido(pct) == esperado


def test_descricao_saldo_base():
    assert descricao_saldo("superavit", 0) == "Receitas − despesas; aportes não são despesas."


def test_descricao_saldo_aportes_excedem_sobra():
    assert descricao_saldo("aportes_excedem_sobra", 0) == (
        "Receitas − despesas; aportes não são despesas."
        " Despesas + aportes superam a renda, sem déficit de consumo."
    )


def test_descricao_saldo_com_investido():
    assert descricao_saldo("superavit", 1500.0) == (
        "Receitas − despesas; aportes não são despesas."
        f" Investido no mês: {fmt_moeda(1500.0)}"
    )


def test_descricao_saldo_investido_ausente():
    assert descricao_saldo("superavit", None) == "Receitas − despesas; aportes não são despesas."


def test_pct_da_renda():
    assert pct_da_renda(50, 200) == 25.0
    assert pct_da_renda(1, 0) is None
    assert pct_da_renda(1, -10) is None


def test_ultimos_seis():
    historico = [{"ano": 2026, "mes": m} for m in range(1, 9)]
    assert ultimos_seis(historico) == historico[-6:]
    assert len(ultimos_seis(historico)) == 6
    assert ultimos_seis(historico[:3]) == historico[:3]
    assert ultimos_seis([]) == []


def test_lancamentos_manuais():
    txs = [
        {"id": 1, "source": "manual"},
        {"id": 2},
        {"id": 3, "source": None},
        {"id": 4, "source": "csv"},
        {"id": 5, "source": "import"},
    ]
    assert [t["id"] for t in lancamentos_manuais(txs)] == [1, 2, 3]


def test_rotulo_tipo():
    assert rotulo_tipo({"tipo_label": "investimento"}) == "investimento"
    assert rotulo_tipo({"eh_receita": True}) == "entrada"
    assert rotulo_tipo({"eh_receita": False}) == "saída"
    assert rotulo_tipo({}) == "saída"


@pytest.mark.parametrize(
    "tipo_fluxo, esperado",
    [
        ("income", "positivo"),
        ("investment", "info"),
        ("transfer", "neutro"),
        ("expense", "negativo"),
        (None, "negativo"),
    ],
)
def test_tom_lancamento(tipo_fluxo, esperado):
    assert tom_lancamento({"tipo_fluxo": tipo_fluxo}) == esperado


def test_opcoes_mes_vira_o_ano():
    assert opcoes_mes(3, date(2026, 1, 15)) == [
        {"label": "Jan/2026", "ano": 2026, "mes": 1},
        {"label": "Dez/2025", "ano": 2025, "mes": 12},
        {"label": "Nov/2025", "ano": 2025, "mes": 11},
    ]


def test_opcoes_mes_doze_itens():
    opcoes = opcoes_mes(12, date(2026, 12, 9))
    assert len(opcoes) == 12
    assert opcoes[0]["label"] == "Dez/2026"
    assert opcoes[-1]["label"] == "Jan/2026"


def test_indice_periodo_com_dados():
    opcoes = opcoes_mes(3, date(2026, 8, 10))
    assert indice_periodo_com_dados(opcoes, [{"ano": 2026, "mes": 7}, {"ano": 2026, "mes": 6}]) == 1
    assert indice_periodo_com_dados(opcoes, [{"ano": "x", "mes": None}, {"ano": 2020, "mes": 1}]) == 0
    assert indice_periodo_com_dados(opcoes, []) == 0


def test_modulo_nao_importa_streamlit():
    codigo = Path(painel.__file__).read_text(encoding="utf-8")
    assert "import streamlit" not in codigo and "from streamlit" not in codigo


def test_mesmos_meses_da_view():
    from views import controle_financeiro as view

    assert view._MESES_PT == painel._MESES_PT


@pytest.mark.parametrize("status", ["superavit", "deficit", "aportes_excedem_sobra", "sem_renda"])
def test_tom_saldo_concorda_com_a_cor_da_view(status):
    from views import controle_financeiro as view

    cor_por_tom = {
        "positivo": view._COR_RECEITA,
        "info": view._COR_INVEST,
        "negativo": view._COR_DESPESA,
    }
    assert cor_por_tom[tom_saldo(status)] == view._cor_saldo_caixa(status)


def test_cor_dos_lancamentos_segue_o_tom():
    from views import controle_financeiro as view

    esperado = {
        "income": view._COR_RECEITA,
        "investment": view._COR_INVEST,
        "transfer": view._COR_NEUTRO,
        "expense": view._COR_DESPESA,
    }
    for tipo, cor in esperado.items():
        assert view._cor_tx({"tipo_fluxo": tipo}) == cor
    assert view._tipo_tx_label({"eh_receita": True}) == "entrada"
