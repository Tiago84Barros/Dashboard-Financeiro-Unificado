"""Regras do Dashboard do Controle Financeiro (dados sintéticos)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from core import controle_financeiro_painel as painel
from core.controle_financeiro_painel import (
    ANO_TODOS,
    LIMITE_TABELA,
    LIMITE_ULTIMOS,
    TIPOS_CONSULTA,
    agrupar_categorias_pequenas,
    aporte_do_mes,
    descricao_poupanca,
    descricao_saldo,
    despesa_media_dia,
    dias_disponiveis,
    editavel_no_painel,
    filtrar_extratos,
    fluxo_do_tipo,
    indice_periodo_com_dados,
    lancamentos_do_caixa,
    maior_categoria,
    normalizar_consulta,
    opcoes_consulta,
    opcoes_extratos,
    opcoes_mes,
    patrimonio_investido,
    pct_da_renda,
    resumo_consulta,
    rotulo_categoria_extrato,
    rotulo_fonte,
    rotulo_origem,
    rotulo_tipo,
    serie_cartao_mensal,
    texto_periodo_sem_lancamentos,
    tom_comprometido,
    tom_lancamento,
    tom_poupanca,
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


def test_ultimos_meses_e_media_simples():
    from core.controle_financeiro_painel import media_simples, ultimos_meses
    historico = [{"mes": m} for m in range(1, 15)]
    assert ultimos_meses(historico, 12) == historico[-12:]
    assert ultimos_meses(historico[:3], 12) == historico[:3]
    assert ultimos_meses(historico, 0) == []
    assert media_simples([1.0, None, 3.0]) == 2.0
    assert media_simples([None]) is None and media_simples([]) is None


def test_lancamentos_do_caixa_sao_os_que_os_cartoes_somam():
    txs = [
        {"id": 1, "source": "manual", "account_type": "checking"},
        {"id": 2, "source": "open_banking", "account_type": "checking", "eh_receita": True},
        {"id": 3, "source": "open_banking", "account_type": "credit_card"},
        {"id": 4, "source": "csv", "account_type": "credit_card", "eh_receita": True},
        {"id": 5, "source": "import"},
    ]
    # A compra no cartão (3) fica na aba do cartão; a receita entra de qualquer conta (4).
    assert [t["id"] for t in lancamentos_do_caixa(txs)] == [1, 2, 4, 5]


def test_rotulo_origem_e_so_o_cartao_nao_se_edita():
    assert rotulo_origem({"source": "open_banking"}) == "Banco"
    assert rotulo_origem({"source": "import"}) == "Extrato"
    assert rotulo_origem({"source": "csv"}) == "Fatura"
    assert rotulo_origem({}) == "Manual"
    assert rotulo_origem({"source": "outra_fonte"}) == "Outra fonte"
    assert editavel_no_painel({}) and editavel_no_painel({"source": None})
    assert editavel_no_painel({"source": "manual"})
    for source in ("open_banking", "import", "csv", "outra_fonte"):
        assert editavel_no_painel({"source": source, "account_type": "checking"})
    # A conta do cartão tem editor próprio, venha a linha de onde vier.
    for source in ("manual", "open_banking", "csv"):
        assert not editavel_no_painel({"source": source, "account_type": "credit_card"})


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


# ── Aba Análises: regras que saíram da view (comportamento congelado) ────────

@pytest.mark.parametrize(
    "taxa, caixa_anterior, esperado",
    [
        (None, False, "info"),
        (None, True, "info"),        # sem renda não há taxa: o aviso de caixa não se aplica
        (30, False, "positivo"),
        (29.9, False, "alerta"),
        (15, False, "alerta"),
        (14.9, False, "negativo"),
        (0, False, "negativo"),
        (80, True, "alerta"),        # aporte de caixa anterior pede atenção, mesmo com taxa alta
        (5, True, "alerta"),
    ],
)
def test_tom_poupanca(taxa, caixa_anterior, esperado):
    assert tom_poupanca(taxa, caixa_anterior) == esperado


def test_descricao_poupanca_sem_renda():
    assert descricao_poupanca(None, 0.0, 0.0, False, False) == (
        "Sem renda positiva para calcular a taxa.")


def test_descricao_poupanca_base():
    assert descricao_poupanca(25.0, 1500.0, 500.0, False, False) == (
        "(Sobra do mês R$ 1.500,00 + aportes R$ 500,00) / renda, com teto na renda"
        " · meta de referência: 30%.")


def test_descricao_poupanca_no_teto_e_caixa_anterior():
    assert descricao_poupanca(100.0, -200.0, 900.0, True, True) == (
        "(Sobra do mês -R$ 200,00 + aportes R$ 900,00) / renda, com teto na renda"
        " · no teto · meta de referência: 30%."
        " Mês em déficit: o aporte veio de caixa anterior.")


def test_maior_categoria_sem_categorias():
    r = maior_categoria([])
    assert r["nome"] == "—"
    assert r["descricao"] == "Sem dados."
    assert r["tom"] == "info"
    assert r["gasto"] is None and r["pct_usado"] is None


def test_maior_categoria_sem_orcamento():
    r = maior_categoria([{"nome": "Moradia", "gasto": 1200.0, "pct_usado": None},
                         {"nome": "Lazer", "gasto": 100.0, "pct_usado": 50}])
    assert r["nome"] == "Moradia"
    assert r["gasto"] == 1200.0
    assert r["pct_usado"] is None
    assert r["descricao"] == "R$ 1.200,00 · sem orçamento cadastrado"
    assert r["tom"] == "info"


def test_maior_categoria_sem_chave_pct_usado_e_sem_orcamento():
    # O ``.get`` da view trata a chave ausente como "sem orçamento".
    assert maior_categoria([{"nome": "A", "gasto": 10.0}])["tom"] == "info"


@pytest.mark.parametrize(
    "pct, tom",
    [(0, "positivo"), (69.9, "positivo"), (70, "alerta"), (89.9, "alerta"),
     (90, "negativo"), (140, "negativo")],
)
def test_maior_categoria_com_orcamento(pct, tom):
    r = maior_categoria([{"nome": "Mercado", "gasto": 800.0, "pct_usado": pct}])
    assert r["tom"] == tom
    assert r["pct_usado"] == pct
    assert r["descricao"] == f"R$ 800,00 ({pct:.0f}% do orçamento)"


def test_despesa_media_dia_usa_base_de_30_dias():
    assert despesa_media_dia(3000.0) == 100.0
    assert despesa_media_dia(0.0) == 0.0


def _cats(pares):
    return [{"nome": n, "gasto": g} for n, g in pares]


def test_agrupar_pequenas_viram_um_so_outros_e_soma_se_mantem():
    cats = _cats([("A", 50), ("B", 30), ("Outros", 8), ("C", 7), ("D", 2), ("E", 1), ("F", 2)])
    r = agrupar_categorias_pequenas(cats)
    assert [c["nome"] for c in r] == ["A", "B", "C", "Outros"]
    assert sum(c["gasto"] for c in r) == 100
    assert r[-1] == {"nome": "Outros", "gasto": 13, "orcamento": 0.0, "pct_usado": 0.0,
                     "tipo_badge": ""}


def test_agrupar_limiar_de_3_por_cento_e_inclusivo():
    # 3 de 100 = 3,0%: fica; 2,9 vai para o resto.
    r = agrupar_categorias_pequenas(_cats([("A", 60), ("B", 34), ("C", 3), ("D", 3)]))
    assert [c["nome"] for c in r] == ["A", "B", "C", "D"]
    r = agrupar_categorias_pequenas(_cats([("A", 60), ("B", 34.2), ("C", 2.9), ("D", 2.9)]))
    assert [c["nome"] for c in r] == ["A", "B", "Outros"]


def test_agrupar_no_maximo_sete_e_o_resto_vira_outros():
    cats = _cats([(f"C{i}", 10) for i in range(9)] + [("C9", 10)])  # 10 categorias de 10%
    r = agrupar_categorias_pequenas(cats)
    assert len(r) == 8
    assert r[-1]["nome"] == "Outros" and r[-1]["gasto"] == 30


def test_agrupar_uma_unica_pequena_mantem_o_nome():
    r = agrupar_categorias_pequenas(_cats([("A", 97), ("B", 2)]))
    assert [c["nome"] for c in r] == ["A", "B"]


def test_agrupar_sem_categoria_pequena_nao_cria_outros():
    r = agrupar_categorias_pequenas(_cats([("A", 60), ("B", 40)]))
    assert [c["nome"] for c in r] == ["A", "B"]


def test_agrupar_total_zero_devolve_como_veio():
    cats = _cats([("A", 0)])
    assert agrupar_categorias_pequenas(cats) == cats
    assert agrupar_categorias_pequenas([]) == []


def test_agrupar_nao_muda_a_entrada():
    cats = _cats([("A", 80), ("B", 1), ("C", 1)])
    copia = [dict(c) for c in cats]
    agrupar_categorias_pequenas(cats)
    assert cats == copia


def test_view_nao_guarda_apelido_morto_do_agrupador():
    import views.controle_financeiro as view

    assert not hasattr(view, "_agrupar_categorias_pequenas")


def test_serie_cartao_ano_corrente_vai_de_janeiro_ao_mes_atual():
    dados = [{"mes": 2, "total": 100.0}, {"mes": 4, "total": 50.554}]
    r = serie_cartao_mensal(dados, 2026, date(2026, 6, 10))
    assert [i["mes"] for i in r] == [1, 2, 3, 4, 5, 6]
    assert [i["rotulo"] for i in r][:2] == ["01/2026", "02/2026"]
    assert [i["total"] for i in r] == [0.0, 100.0, 0.0, 50.55, 0.0, 0.0]


def test_serie_cartao_ano_passado_vai_ate_dezembro():
    r = serie_cartao_mensal([{"mes": 3, "total": 10.0}], 2025, date(2026, 6, 10))
    assert [i["mes"] for i in r] == list(range(1, 13))
    assert r[2] == {"mes": 3, "rotulo": "03/2025", "total": 10.0}


def test_serie_cartao_nunca_termina_antes_do_ultimo_mes_com_dado():
    # Ano corrente em março, mas há dado de maio (lançamento futuro): vai até maio.
    r = serie_cartao_mensal([{"mes": 5, "total": 7.0}], 2026, date(2026, 3, 1))
    assert [i["mes"] for i in r] == [1, 2, 3, 4, 5]


def test_serie_cartao_aceita_mes_e_total_em_texto_ou_decimal():
    from decimal import Decimal

    r = serie_cartao_mensal([{"mes": "1", "total": Decimal("12.30")}], 2025, date(2026, 6, 10))
    assert r[0]["total"] == 12.3 and isinstance(r[0]["total"], float)


def test_serie_cartao_sem_dados_nao_inventa_zeros():
    assert serie_cartao_mensal([], 2026, date(2026, 6, 10)) == []


def test_patrimonio_investido_usa_investimentos_e_acumula():
    por_ano = {2024: {"investimentos": 1000.0, "saldo": 5000.0},
               2025: {"investimentos": 500.5, "saldo": 0.0}}
    assert patrimonio_investido(por_ano, [2024, 2025]) == [
        {"ano": 2024, "investido": 1000.0, "acumulado": 1000.0},
        {"ano": 2025, "investido": 500.5, "acumulado": 1500.5},
    ]


def test_patrimonio_investido_zero_cai_no_saldo_positivo():
    por_ano = {2023: {"investimentos": 0.0, "saldo": 800.0},
               2024: {"investimentos": None, "saldo": -300.0},
               2025: {"saldo": 200.0}}
    r = patrimonio_investido(por_ano, [2023, 2024, 2025])
    assert [i["investido"] for i in r] == [800.0, 0.0, 200.0]
    assert [i["acumulado"] for i in r] == [800.0, 800.0, 1000.0]


def test_patrimonio_investido_saldo_none_conta_zero():
    # Sem investimento e sem saldo (None): nada a somar, como a view tratava.
    por_ano = {2024: {"investimentos": None, "saldo": None},
               2025: {"investimentos": 0, "saldo": 300.0}}
    r = patrimonio_investido(por_ano, [2024, 2025])
    assert [(i["investido"], i["acumulado"]) for i in r] == [(0.0, 0.0), (300.0, 300.0)]


def test_patrimonio_investido_saldo_ausente_conta_zero():
    r = patrimonio_investido({2024: {}}, [2024])
    assert r == [{"ano": 2024, "investido": 0.0, "acumulado": 0.0}]


def test_patrimonio_investido_sem_anos():
    assert patrimonio_investido({}, []) == []


def test_aporte_do_mes_presente_e_ausente():
    hist = [{"ano": 2026, "mes": 11, "investimentos": 700.0},
            {"ano": 2026, "mes": 12, "investimentos": None}]
    assert aporte_do_mes(hist, 2026, 11) == 700.0
    assert aporte_do_mes(hist, 2026, 12) == 0.0   # investimentos nulo conta como zero
    assert aporte_do_mes(hist, 2026, 10) == 0.0   # mês fora do histórico
    assert aporte_do_mes([], 2026, 11) == 0.0


def test_texto_periodo_sem_lancamentos():
    assert texto_periodo_sem_lancamentos("Dez/2026") == (
        "Não há lançamentos liquidados em Dez/2026. Os indicadores permanecem zerados "
        "até existirem movimentações nesse período.")


@pytest.mark.parametrize(
    "fonte, esperado",
    [("real", ("Dados reais", "positivo")),
     ("mock_fallback", ("Fallback (mock)", "negativo")),
     ("mock", ("Modo mock", "alerta")),
     ("qualquer_outra", ("Modo mock", "alerta"))],
)
def test_rotulo_fonte(fonte, esperado):
    assert rotulo_fonte(fonte) == esperado


def test_grafico_de_patrimonio_do_chat_usa_a_mesma_regra(monkeypatch):
    """Gêmeo: o gráfico do chat acumula igual à regra do core (entrada em texto/ausente)."""
    from core import financeiro_chat_charts as charts

    capturadas = []
    monkeypatch.setattr(charts, "_emit", capturadas.append)
    meta = {"anos": [2023, 2024, 2025],
            "por_ano": {"2023": {"investimentos": 0, "saldo": 800.0},
                        "2024": {"investimentos": None, "saldo": -300.0},
                        "2025": {"investimentos": 250.5}}}
    assert charts._r_evolucao_patrimonio({}, meta) is True
    fig = capturadas[0]
    esperado = patrimonio_investido(
        {2023: {"investimentos": 0, "saldo": 800.0},
         2024: {"investimentos": None, "saldo": -300.0},
         2025: {"investimentos": 250.5, "saldo": 0.0}}, [2023, 2024, 2025])
    assert list(fig.data[0].y) == [i["acumulado"] for i in esperado] == [800.0, 800.0, 1050.5]
    assert list(fig.data[0].x) == ["2023", "2024", "2025"]


# ── uma régua só para a taxa de poupança (Controle Financeiro e Dashboard Geral) ──

@pytest.mark.parametrize("taxa", [-5.0, 0.0, 14.99, 15.0, 29.99, 30.0, 60.0])
@pytest.mark.parametrize("caixa_anterior", [False, True])
def test_tom_poupanca_e_tom_taxa_dao_o_mesmo_tom(taxa, caixa_anterior):
    from core.dashboard_geral_calc import tom_taxa

    assert tom_poupanca(taxa, caixa_anterior) == tom_taxa(taxa, caixa_anterior)


@pytest.mark.parametrize("taxa,esperado", [
    (-5.0, "negativo"), (14.99, "negativo"), (15.0, "alerta"),
    (29.99, "alerta"), (30.0, "positivo"), (60.0, "positivo"),
])
def test_tabela_de_tons_da_taxa_nos_dois_caminhos(taxa, esperado):
    from core.dashboard_geral_calc import tom_taxa

    assert tom_poupanca(taxa, False) == tom_taxa(taxa, False) == esperado


def test_limiares_da_taxa_moram_num_lugar_so():
    import core.dashboard_geral_calc as calc

    assert (calc.POUPANCA_META, calc.POUPANCA_ATENCAO) == (30, 15)
    # nenhuma outra cópia dos limiares em core/controle_financeiro_painel.py
    assert not hasattr(painel, "_POUPANCA_META") and not hasattr(painel, "_POUPANCA_ATENCAO")


# ── Aba Tabelas: consulta de lançamentos (lançamentos sintéticos) ─────────────

def _tx(valor, fluxo, categoria="Mercado", ano=2026, mes=5, dia=10, **extra):
    return {"valor": valor, "tipo_fluxo": fluxo, "categoria": categoria,
            "ano": ano, "mes": mes, "dia": dia, **extra}


TODOS = [
    _tx(5000.0, "income", "Salário", 2026, 5, 5),
    _tx(-300.5, "expense", "Mercado", 2026, 5, 10),
    _tx(-120.0, "expense", "Transporte", 2026, 5, 10),
    _tx(-800.0, "investment", "Aporte", 2026, 4, 2),
    _tx(-50.0, "expense", "Mercado", 2025, 12, 31),
    _tx(10.0, "income", "Bônus", None, None, None),
]


def test_constantes_da_consulta():
    assert TIPOS_CONSULTA == ("Todos", "Receitas", "Despesas", "Investimentos")
    assert LIMITE_TABELA == 200
    assert ANO_TODOS == "todos"


@pytest.mark.parametrize("tipo, esperado", [
    ("Todos", None), ("Receitas", "income"), ("Despesas", "expense"),
    ("Investimentos", "investment"),
])
def test_fluxo_do_tipo(tipo, esperado):
    assert fluxo_do_tipo(tipo) == esperado


def test_fluxo_do_tipo_desconhecido_nao_filtra():
    assert fluxo_do_tipo("Qualquer") is None


def test_opcoes_de_consulta_ordenadas_e_anos_decrescentes():
    assert opcoes_consulta(TODOS) == {
        "categorias": ["Aporte", "Bônus", "Mercado", "Salário", "Transporte"],
        "anos": [2026, 2025],
    }


def test_opcoes_de_consulta_sem_lancamentos():
    assert opcoes_consulta([]) == {"categorias": [], "anos": []}


def test_dias_disponiveis_so_com_ano_e_mes():
    assert dias_disponiveis(TODOS, 2026, 5) == [5, 10]
    assert dias_disponiveis(TODOS, 2026, None) == []
    assert dias_disponiveis(TODOS, None, 5) == []
    assert dias_disponiveis(TODOS, 2026, 9) == []


def test_normalizar_consulta_valores_validos_passam():
    assert normalizar_consulta(TODOS, "Mercado", 2025, 12, 31) == {
        "categoria": "Mercado", "ano": 2025, "mes": 12, "dia": 31}


def test_normalizar_consulta_categoria_fora_das_opcoes_vira_todas():
    assert normalizar_consulta(TODOS, "Inexistente", 2026, 5, 10)["categoria"] == "Todas"
    assert normalizar_consulta(TODOS, "Todas", 2026, 5, 10)["categoria"] == "Todas"
    assert normalizar_consulta(TODOS, "", 2026, 5, 10)["categoria"] == "Todas"


def test_normalizar_consulta_ano_padrao_e_o_mais_recente():
    assert normalizar_consulta(TODOS, "Todas", None, None, None)["ano"] == 2026
    assert normalizar_consulta(TODOS, "Todas", 1999, None, None)["ano"] == 2026


def test_normalizar_consulta_ano_todos_vira_none():
    assert normalizar_consulta(TODOS, "Todas", ANO_TODOS, 5, 10)["ano"] is None


def test_normalizar_consulta_sem_nenhum_ano_vira_none():
    sem_ano = [_tx(1.0, "income", ano=None, mes=None, dia=None)]
    assert normalizar_consulta(sem_ano, "Todas", None, None, None)["ano"] is None
    assert normalizar_consulta([], "Todas", 2026, None, None)["ano"] is None


@pytest.mark.parametrize("mes", [0, 13, -1])
def test_normalizar_consulta_mes_fora_de_1_a_12_vira_none(mes):
    assert normalizar_consulta(TODOS, "Todas", 2026, mes, None)["mes"] is None


def test_normalizar_consulta_dia_fora_das_opcoes_vira_none():
    assert normalizar_consulta(TODOS, "Todas", 2026, 5, 11)["dia"] is None
    # dia só existe com ano e mês
    assert normalizar_consulta(TODOS, "Todas", ANO_TODOS, 5, 10)["dia"] is None
    assert normalizar_consulta(TODOS, "Todas", 2026, None, 10)["dia"] is None
    assert normalizar_consulta(TODOS, "Todas", 2026, 5, 10)["dia"] == 10


def test_resumo_consulta_todos():
    r = resumo_consulta(TODOS[:5], "Todos")
    assert r["linhas"] == TODOS[:5]
    assert r["total_filtrado"] == pytest.approx(5000.0 + 300.5 + 120.0 + 800.0 + 50.0)
    assert r["entradas"] == 5000.0
    assert r["saidas"] == pytest.approx(470.5)
    assert r["investimentos"] == 800.0


def test_resumo_consulta_radio_recorta_linhas_mas_nao_os_kpis():
    r = resumo_consulta(TODOS[:5], "Despesas")
    assert [t["valor"] for t in r["linhas"]] == [-300.5, -120.0, -50.0]
    assert r["total_filtrado"] == pytest.approx(470.5)
    # Entradas, Saídas e Investimentos independem do tipo marcado
    assert r["entradas"] == 5000.0
    assert r["saidas"] == pytest.approx(470.5)
    assert r["investimentos"] == 800.0


def test_resumo_consulta_valores_negativos_entram_por_modulo():
    r = resumo_consulta([_tx(-10.0, "income"), _tx(10.0, "income")], "Receitas")
    assert r["total_filtrado"] == 20.0 and r["entradas"] == 20.0


def test_resumo_consulta_vazio():
    assert resumo_consulta([], "Todos") == {
        "linhas": [], "total_filtrado": 0, "entradas": 0, "saidas": 0, "investimentos": 0}


def test_rotulo_categoria_extrato_quatro_precedencias():
    row = {"categoria_confirmada_nome": "Confirmada", "categoria_nome": "Nome",
           "categoria_sugerida_texto": "Sugerida"}
    assert rotulo_categoria_extrato(row) == "Confirmada"
    del row["categoria_confirmada_nome"]
    assert rotulo_categoria_extrato(row) == "Nome"
    del row["categoria_nome"]
    assert rotulo_categoria_extrato(row) == "Sugerida"
    assert rotulo_categoria_extrato({"categoria_confirmada_nome": None,
                                     "categoria_nome": "", "categoria_sugerida_texto": None}) == "Pendente"
    assert rotulo_categoria_extrato({}) == "Pendente"


EXTRATOS = [
    {"banco": "Banco B", "direcao": "saida", "categoria_confirmada_nome": "Mercado"},
    {"banco": "Banco A", "direcao": "entrada", "categoria_sugerida_texto": "Salário"},
    {"banco": "Banco A", "direcao": "saida"},
    {"banco": None, "direcao": None},
]


def test_opcoes_extratos_ordenadas_e_so_do_que_existe():
    assert opcoes_extratos(EXTRATOS) == {
        "bancos": ["Banco A", "Banco B"],
        "direcoes": ["entrada", "saida"],
        "categorias": ["Mercado", "Pendente", "Salário"],
    }
    assert opcoes_extratos([]) == {"bancos": [], "direcoes": [], "categorias": []}


def test_filtrar_extratos_todos_nao_filtra():
    assert filtrar_extratos(EXTRATOS, "Todos", "Todos", "Todas") == EXTRATOS


def test_filtrar_extratos_por_cada_campo_e_combinados():
    assert filtrar_extratos(EXTRATOS, "Banco A", "Todos", "Todas") == EXTRATOS[1:3]
    assert filtrar_extratos(EXTRATOS, "Todos", "saida", "Todas") == [EXTRATOS[0], EXTRATOS[2]]
    assert filtrar_extratos(EXTRATOS, "Todos", "Todos", "Pendente") == EXTRATOS[2:]
    assert filtrar_extratos(EXTRATOS, "Banco A", "saida", "Pendente") == [EXTRATOS[2]]
    assert filtrar_extratos(EXTRATOS, "Banco X", "Todos", "Todas") == []


def test_leitor_estrito_de_lancamentos_levanta_e_o_comum_devolve_lista_vazia(monkeypatch):
    """Argumentos exclusivos por teste: o leitor comum tem cache por argumento."""
    import core.controle as controle

    def quebra(*_a, **_k):
        raise RuntimeError("banco fora")

    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle, "_transacoes_real_filtradas", quebra)
    with pytest.raises(RuntimeError):
        controle.get_transacoes_filtradas_estrito(texto="falha-sintetica-1")
    assert controle.get_transacoes_filtradas(texto="falha-sintetica-1") == []


def test_leitor_estrito_de_lancamentos_igual_ao_comum_quando_funciona(monkeypatch):
    import core.controle as controle

    dados = [_tx(-1.0, "expense")]
    chamadas = []

    def real(*args):
        chamadas.append(args)
        return dados

    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle, "_transacoes_real_filtradas", real)
    estrito = controle.get_transacoes_filtradas_estrito(
        tipo="Despesas", categoria="Mercado", ano=2026, mes=5, dia=10,
        texto="ok-sintetico-2", incluir_fatura_cartao=True)
    comum = controle.get_transacoes_filtradas(
        tipo="Despesas", categoria="Mercado", ano=2026, mes=5, dia=10,
        texto="ok-sintetico-2", incluir_fatura_cartao=True)
    assert estrito == comum == dados
    assert chamadas[0] == ("Despesas", "Mercado", 2026, 5, 10, "ok-sintetico-2", True)


def test_leitor_estrito_de_lancamentos_em_modo_mock_devolve_o_mock(monkeypatch):
    import core.controle as controle

    monkeypatch.setattr(controle.settings, "MOCK_MODE", True)
    monkeypatch.setattr(controle, "_transacoes_mock_filtradas", lambda *a: ["mock"])
    assert controle.get_transacoes_filtradas_estrito(texto="mock-sintetico-3") == ["mock"]
