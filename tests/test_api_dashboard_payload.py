import json
from datetime import date

import pytest

import api.dashboard_payload as dp
from core.controle_indicadores import indicadores_caixa
from core.financeiro import patrimonio_investido_confiavel

HOJE = date(2026, 12, 7)
AREAS = frozenset({"controle_financeiro", "investimentos"})

VISAO = {
    "mes_referencia": "Dez 2026",
    "data_source": "real",
    "patrimonio": {"total": 5000.0, "investido": 1000.0, "saldo_bancario": 4000.0,
                   "fora_do_total": ["Conta X (sem câmbio)"]},
    "fluxo_mes": {"receitas": 10000.0, "despesas": 6000.0},
    "portfolio": {"dividendos_mes": 12.5, "dividendos_ano": 300.0},
    "classes_ativo": [
        {"nome": "Ações", "valor": 600.0, "pct_carteira": 60.0, "cor": "#4C9BE8"},
        {"nome": "FIIs", "valor": 200.0, "pct_carteira": 20.0, "cor": "#E84C9B"},
        {"nome": "ETF Exterior", "valor": 200.0, "pct_carteira": 20.0, "cor": "#F5A623"},
    ],
}
CARTEIRA = {
    "total_mercado": 1000.0, "total_investido": 900.0, "rentabilidade_total_pct": 8.5,
    "num_ativos": 3, "cotacoes_disponiveis": 3,
    "posicoes": [
        {"ticker": "AAA3", "nome": "Empresa A", "classe": "Ações", "moeda": "BRL",
         "valor_mercado": 600.0, "pct_carteira": 60.0, "cor": "#4C9BE8"},
        {"ticker": "BBB11", "nome": "Fundo B", "classe": "FIIs", "moeda": "BRL",
         "valor_mercado": 200.0, "pct_carteira": 20.0, "cor": "#E84C9B"},
        {"ticker": "VOO", "nome": "ETF C", "classe": "ETF Exterior", "moeda": "USD", "pais": "US",
         "valor_mercado": 200.0, "pct_carteira": 20.0, "cor": "#F5A623"},
    ],
}
CASHFLOW = [
    {"label": f"{m:02d}", "ano": 2026, "mes": m, "receitas": 1000.0 * m,
     "despesas": 400.0 * m, "saldo": 600.0 * m, "investimentos": 100.0 * m}
    for m in range(6, 13)          # jun..dez = 7 meses; a tela mostra só os 6 últimos
]
CASHFLOW[-1].update(receitas=10000.0, despesas=6000.0, investimentos=1500.0)   # dezembro
HIST_ANUAL = {
    "anos": [2025, 2026],
    "por_ano": {
        2025: {"receitas": 90000.0, "despesas": 50000.0, "investimentos": 10000.0, "saldo": 40000.0},
        2026: {"receitas": 100000.0, "despesas": 60000.0, "investimentos": 12000.0, "saldo": 40000.0},
    },
}
EVOLUCAO = {"snapshots": [
    {"label": "Jan/26", "valor_mercado": 900.0, "valor_investido": 800.0},
    {"label": "Fev/26", "valor_mercado": 950.0, "valor_investido": 850.0},
]}
CATS = [{"nome": "Moradia", "gasto": 300.0}, {"nome": "Mercado", "gasto": 100.0}]


@pytest.fixture
def fontes(monkeypatch):
    monkeypatch.setattr(dp, "get_visao_geral", lambda: VISAO)
    monkeypatch.setattr(dp, "get_alertas_open_finance", lambda: [])
    monkeypatch.setattr(dp, "get_carteira", lambda: CARTEIRA)
    monkeypatch.setattr(dp, "get_cashflow_mensal_estrito", lambda: CASHFLOW)
    monkeypatch.setattr(dp, "get_historico_anual", lambda: HIST_ANUAL)
    monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: EVOLUCAO)
    monkeypatch.setattr(dp, "get_gastos_categoria_anual_estrito", lambda ano: CATS)


def test_o_json_e_serializavel_e_tem_as_chaves_do_contrato(fontes):
    out = dp.montar_dashboard(HOJE, AREAS)
    json.dumps(out)
    assert set(out) == {"meta", "kpis", "leitura_mes", "historico_6m", "categorias_ano",
                        "ano_a_ano", "raio_x", "alertas_open_finance", "avisos"}


def test_meta_traz_periodo_fonte_e_parcial(fontes):
    meta = dp.montar_dashboard(HOJE, AREAS)["meta"]
    assert meta["periodo"] == "Dez 2026"
    assert meta["data_source"] == "real"
    assert (meta["fonte_rotulo"], meta["fonte_tom"]) == ("Dados reais", "positivo")
    assert meta["parcial_ate"] == "2026-12-07"
    assert meta["tem_caixa"] is True and meta["tem_carteira"] is True


def test_kpis_batem_com_as_funcoes_do_core(fontes):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    ind = indicadores_caixa(10000.0, 6000.0, 1500.0)
    assert k["saldo_mes"]["valor"] == ind["saldo"] == 4000.0
    assert k["saldo_mes"]["status"] == ind["status"]
    assert k["taxa_poupanca"]["valor"] == (ind["poupanca_alocada_pct"] or 0.0)
    assert k["taxa_poupanca"]["aportes"] == 1500.0
    assert k["patrimonio_investido"]["valor"] == patrimonio_investido_confiavel(CARTEIRA, VISAO["patrimonio"])
    assert k["patrimonio_investido"]["num_ativos"] == 3
    assert k["rentabilidade"] == {"valor": 8.5, "tom": "positivo"}
    assert k["proventos"] == {"mes": 12.5, "ano": 300.0}


def test_proventos_indisponiveis_viram_null_nao_zero(fontes, monkeypatch):
    visao = {**VISAO, "portfolio": {"dividendos_mes": None, "dividendos_ano": None}}
    monkeypatch.setattr(dp, "get_visao_geral", lambda: visao)
    assert dp.montar_dashboard(HOJE, AREAS)["kpis"]["proventos"] == {"mes": None, "ano": None}


def test_historico_pega_os_6_ultimos_meses_em_ordem(fontes):
    h = dp.montar_dashboard(HOJE, AREAS)["historico_6m"]
    assert [x["mes"] for x in h] == [7, 8, 9, 10, 11, 12]
    assert h[0]["rotulo"] == "Jul/26"
    assert h[-1] == {"rotulo": "Dez/26", "ano": 2026, "mes": 12,
                     "receitas": 10000.0, "despesas": 6000.0, "investimentos": 1500.0}


def test_categorias_trazem_percentual_do_total(fontes):
    c = dp.montar_dashboard(HOJE, AREAS)["categorias_ano"]
    assert c["ano"] == 2026
    assert c["itens"][0] == {"nome": "Moradia", "gasto": 300.0, "pct": 75.0}


def test_ano_a_ano_segue_a_ordem_dos_anos(fontes):
    a = dp.montar_dashboard(HOJE, AREAS)["ano_a_ano"]
    assert [x["ano"] for x in a] == [2025, 2026]
    assert a[1]["investimentos"] == 12000.0


def test_raio_x_usa_as_contas_compartilhadas(fontes):
    r = dp.montar_dashboard(HOJE, AREAS)["raio_x"]
    assert r["br_ext"] == {"brasil": 800.0, "exterior": 200.0}
    m = r["metricas"]
    assert (m["pct_exterior"], m["valor_exterior"], m["n_efetivo"], m["top5_pct"]) == (20.0, 200.0, 2.3, 100.0)
    assert m["maior_posicao"] == {"rotulo": "AAA3", "pct": 60.0}
    assert [p["rotulo"] for p in r["top_posicoes"]] == ["AAA3", "BBB11", "VOO"]
    assert r["classes"][0] == {"nome": "Ações", "valor": 600.0, "pct": 60.0, "cor": "#4C9BE8"}
    assert r["evolucao"][0] == {"rotulo": "Jan/26", "mercado": 900.0, "investido": 800.0}


def test_fora_do_total_vira_aviso(fontes):
    avisos = dp.montar_dashboard(HOJE, AREAS)["avisos"]
    assert any("Conta X (sem câmbio)" in a and "falta de câmbio" in a for a in avisos)


def test_fonte_que_falha_e_nomeada_em_avisos_e_a_tela_segue(fontes, monkeypatch):
    def quebra(_ano):
        raise RuntimeError("banco fora")
    monkeypatch.setattr(dp, "get_gastos_categoria_anual_estrito", quebra)
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["categorias_ano"]["itens"] == []
    assert any("categorias de despesa" in a for a in out["avisos"])
    assert out["kpis"]["saldo_mes"]["valor"] == 4000.0


def test_alerta_do_open_finance_vai_separado_e_a_falha_dele_nao_derruba_a_tela(fontes, monkeypatch):
    monkeypatch.setattr(dp, "get_alertas_open_finance", lambda: ["Open Finance (Rico): reconecte."])
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["alertas_open_finance"] == ["Open Finance (Rico): reconecte."]
    assert not any("Open Finance" in a for a in out["avisos"])

    def quebra():
        raise RuntimeError("banco fora")
    monkeypatch.setattr(dp, "get_alertas_open_finance", quebra)
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["alertas_open_finance"] == []
    assert any("situação do Open Finance" in a for a in out["avisos"])


def test_evolucao_sem_snapshots_gera_aviso(fontes, monkeypatch):
    monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: {"snapshots": []})
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["raio_x"]["evolucao"] == []
    assert any("Evolução patrimonial" in a for a in out["avisos"])


def test_sem_lancamento_no_mes_corrente_usa_o_ultimo_mes_fechado(fontes, monkeypatch):
    monkeypatch.setattr(dp, "get_cashflow_mensal_estrito", lambda: [c for c in CASHFLOW if c["mes"] != 12])
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["meta"]["parcial_ate"] is None
    assert out["meta"]["periodo"] == "Dez 2026"          # vem de VISAO["mes_referencia"]
    assert out["kpis"]["saldo_mes"]["valor"] == 4000.0    # vem de fluxo_mes


def test_sem_carteira_no_menu_nao_le_nem_mostra_a_carteira(fontes, monkeypatch):
    def nao_deveria(*a, **k):
        raise AssertionError("carteira lida sem estar no menu")
    monkeypatch.setattr(dp, "get_carteira", nao_deveria)
    out = dp.montar_dashboard(HOJE, frozenset({"controle_financeiro"}))
    assert out["meta"]["tem_carteira"] is False
    assert out["raio_x"]["top_posicoes"] == []
    assert out["kpis"]["patrimonio_investido"]["valor"] is None


def test_visao_geral_fora_do_ar_levanta_dashboard_indisponivel(monkeypatch):
    def quebra():
        raise NotImplementedError("sem banco")
    monkeypatch.setattr(dp, "get_visao_geral", quebra)
    with pytest.raises(dp.DashboardIndisponivel):
        dp.montar_dashboard(HOJE, AREAS)


def test_falha_temporaria_nao_guarda_demonstracao(monkeypatch):
    from unittest.mock import Mock

    from core import financeiro

    monkeypatch.setattr(financeiro.settings, "MOCK_MODE", False)
    monkeypatch.setattr(financeiro.settings, "OWNER_USER_ID", "teste-reconexao")
    leitura = Mock(side_effect=[ConnectionError("sem rede"), dict(VISAO)])
    monkeypatch.setattr(financeiro, "_visao_geral_real", leitura)
    dp.get_visao_geral.clear()
    try:
        with pytest.raises(dp.DashboardIndisponivel):
            dp.montar_dashboard(HOJE, AREAS)
        assert dp.get_visao_geral()["data_source"] == "real"
        assert leitura.call_count == 2
    finally:
        dp.get_visao_geral.clear()


def test_mock_mode_monta_sem_erro(monkeypatch):
    """Com MOCK_MODE as funções reais do core devolvem dado sintético."""
    from core.config import settings
    monkeypatch.setattr(settings, "MOCK_MODE", True, raising=False)
    out = dp.montar_dashboard(HOJE, AREAS)
    json.dumps(out)
    assert out["meta"]["data_source"] == "mock"


def test_leitor_que_devolve_erro_sem_levantar_vira_aviso_e_nao_zero(fontes, monkeypatch):
    """O core captura a exceção e devolve data_source "error"/"real_error" com zeros de enfeite."""
    monkeypatch.setattr(dp, "get_carteira", lambda: {
        "data_source": "error", "error_message": "Não foi possível carregar a carteira real.",
        "rentabilidade_total_pct": 0.0, "posicoes": [], "total_mercado": 0.0,
        "avisos_dados": ["Carteira indisponível; nenhum dado sintético foi substituído."],
    })
    monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: {
        "data_source": "error", "error_message": "Evolução fora.", "snapshots": [],
    })
    monkeypatch.setattr(dp, "get_historico_anual", lambda: {
        "anos": [], "por_ano": {}, "data_source": "real_error", "error": "banco fora",
    })
    out = dp.montar_dashboard(HOJE, AREAS)
    avisos = " | ".join(out["avisos"])
    assert "carteira" in avisos and "Não foi possível carregar a carteira real" in avisos
    assert "Carteira indisponível; nenhum dado sintético" in avisos
    assert "evolução patrimonial" in avisos and "histórico anual" in avisos and "banco fora" in avisos
    assert out["kpis"]["rentabilidade"] == {"valor": None, "tom": "info"}
    assert out["raio_x"]["metricas"]["rentabilidade"] is None
    assert out["ano_a_ano"] == []
    assert out["kpis"]["saldo_mes"]["valor"] == 4000.0     # o caixa segue


def test_rentabilidade_marcada_como_indisponivel_pelo_core_fica_ausente(fontes, monkeypatch):
    monkeypatch.setattr(dp, "get_carteira", lambda: {
        **CARTEIRA, "rentabilidade_total_pct": 0.0, "rentabilidade_total_disponivel": False,
    })
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["kpis"]["rentabilidade"] == {"valor": None, "tom": "info"}


def test_aviso_de_dados_de_leitura_bem_sucedida_sobe_para_o_painel(fontes, monkeypatch):
    """Cotação velha / câmbio ausente: a carteira vem, com ressalva que não pode sumir."""
    ressalva = "Posição VOO sem câmbio válido: fora do total."
    monkeypatch.setattr(dp, "get_carteira", lambda: {**CARTEIRA, "avisos_dados": [ressalva]})
    out = dp.montar_dashboard(HOJE, AREAS)
    assert ressalva in out["avisos"]
    assert out["avisos"].count(ressalva) == 1
    assert out["kpis"]["rentabilidade"]["valor"] == 8.5      # a leitura segue valendo


def test_lacunas_da_serie_historica_sobem_para_o_painel(fontes, monkeypatch):
    """Totais parciais do passado ao lado do total de hoje parecem crescimento: avisar."""
    evolucao = {
        "procedencia": "negociacoes",
        "exterior_historico_ok": False,
        "tesouro_historico_ok": False,
        "snapshots": [
            {"label": "jun/26", "valor_mercado": 100.0, "valor_investido": 90.0,
             "exterior_sem_preco": ["VOO"], "sem_preco": ["PETR4"], "a_custo": ["LCI"]},
            {"label": "jul/26", "valor_mercado": 110.0, "valor_investido": None,
             "sem_preco": ["PETR4"], "a_custo": ["LCI"]},
        ],
    }
    monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: evolucao)
    avisos = dp.montar_dashboard(HOJE, AREAS)["avisos"]
    texto = " | ".join(avisos)
    assert "recompor o exterior (Nomad)" in texto
    assert "Exterior sem cotação na data, fora da soma: jun/26 (VOO)." in avisos
    assert "remontar o Tesouro Direto" in texto
    assert "Sem fechamento da B3 no mês, avaliado pelo custo: PETR4 (jun/26 a jul/26, 2 meses)." in avisos
    assert "LCI (jun/26 a jul/26, 2 meses)" in texto
    assert "Valor Investido sem linha em 1 foto(s) (jul/26 a jul/26)" in texto


def test_serie_historica_completa_nao_gera_aviso_de_cobertura(fontes, monkeypatch):
    evolucao = {
        "procedencia": "negociacoes", "exterior_historico_ok": True, "tesouro_historico_ok": True,
        "snapshots": [{"label": "jun/26", "valor_mercado": 100.0, "valor_investido": 90.0,
                       "sem_preco": [], "a_custo": []}],
    }
    monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: evolucao)
    avisos = dp.montar_dashboard(HOJE, AREAS)["avisos"]
    assert not any("Exterior" in a or "Tesouro" in a or "Valor Investido" in a for a in avisos)


def test_fluxo_de_caixa_que_falha_nao_vira_aporte_zero(fontes, monkeypatch):
    """Consulta de aportes falhou: a taxa de poupança fica ausente, nunca recalculada com zero."""
    def quebra():
        raise RuntimeError("banco fora")

    monkeypatch.setattr(dp, "get_cashflow_mensal_estrito", quebra)
    out = dp.montar_dashboard(HOJE, AREAS)
    assert any("fluxo de caixa mensal" in a for a in out["avisos"])
    taxa = out["kpis"]["taxa_poupanca"]
    assert taxa["valor"] is None and taxa["aportes"] is None and taxa["tom"] == "info"
    assert taxa["no_teto"] is False
    assert out["historico_6m"] == []
    assert out["kpis"]["saldo_mes"]["status"] in (None, "deficit")


def test_mes_sem_lancamento_com_leitura_ok_segue_como_aporte_zero(fontes, monkeypatch):
    """Histórico lido, mês corrente ausente: zero é dado conhecido (igual à tela Streamlit)."""
    monkeypatch.setattr(dp, "get_cashflow_mensal_estrito", lambda: [c for c in CASHFLOW if c["mes"] != 12])
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["kpis"]["taxa_poupanca"]["valor"] is not None
    assert out["kpis"]["taxa_poupanca"]["aportes"] == 0.0


def test_categorias_que_falham_sobem_como_aviso_nao_como_lista_vazia_silenciosa(fontes, monkeypatch):
    def quebra(ano):
        raise RuntimeError("banco fora")

    monkeypatch.setattr(dp, "get_gastos_categoria_anual_estrito", quebra)
    out = dp.montar_dashboard(HOJE, AREAS)
    assert any("categorias de despesa" in a for a in out["avisos"])
    assert out["categorias_ano"]["itens"] == []


def test_leitores_estritos_do_core_levantam_e_os_comuns_seguem_devolvendo_lista_vazia(monkeypatch):
    """O leitor comum mantém o contrato das telas Streamlit; o estrito deixa a falha subir."""
    import core.controle as controle
    import core.investimentos as inv

    def quebra(*_a, **_k):
        raise RuntimeError("banco fora")

    monkeypatch.setattr(inv.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(inv, "_cashflow_real", quebra)
    monkeypatch.setattr("core.database.get_engine", quebra)
    with pytest.raises(RuntimeError):
        inv.get_cashflow_mensal_estrito()
    with pytest.raises(RuntimeError):
        controle.get_gastos_categoria_anual_estrito(2026)
    assert inv.get_cashflow_mensal() == []
    assert controle.get_gastos_categoria_anual(2026) == []
