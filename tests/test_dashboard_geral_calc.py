from datetime import date

import core.dashboard_geral_calc as calc
import views.dashboard_geral as view

POSICOES = [
    {"ticker": "AAA3", "nome": "Empresa A", "classe": "Ações", "moeda": "BRL",
     "valor_mercado": 600.0, "pct_carteira": 60.0},
    {"ticker": "BBB11", "nome": "Fundo B", "classe": "FIIs", "moeda": "BRL",
     "valor_mercado": 200.0, "pct_carteira": 20.0},
    {"ticker": "VOO", "nome": "ETF C", "classe": "ETF Exterior", "moeda": "USD",
     "pais": "US", "valor_mercado": 200.0, "pct_carteira": 20.0},
]


def test_split_br_ext_separa_pelo_pais_ou_pela_moeda():
    assert calc.split_br_ext(POSICOES) == (800.0, 200.0)


def test_n_efetivo_e_o_inverso_do_hhi():
    # HHI = 0,36 + 0,04 + 0,04 = 0,44 -> 1/0,44 = 2,27 -> 2,3
    assert calc.n_efetivo(POSICOES) == 2.3
    assert calc.n_efetivo([]) == 0.0


def test_top5_e_maior_posicao_vem_do_pct_da_carteira():
    assert calc.top5_pct(POSICOES) == 100.0
    assert calc.maior_posicao(POSICOES)["ticker"] == "AAA3"
    assert calc.maior_posicao([]) is None


def test_maiores_posicoes_ordena_por_valor_e_corta():
    topo = calc.maiores_posicoes(POSICOES, n=2)
    assert [p["ticker"] for p in topo] == ["AAA3", "BBB11"]


def test_rotulo_do_periodo_segue_a_origem_dos_kpis():
    hoje = date(2026, 9, 1)
    assert calc.rotulo_do_periodo(True, {"mes_referencia": "Ago 2026"}, hoje) == "Set 2026"
    assert calc.rotulo_do_periodo(False, {"mes_referencia": "Ago 2026"}, hoje) == "Ago 2026"
    assert calc.rotulo_do_periodo(False, {}, hoje) == "Set 2026"


def test_mes_parcial_ate():
    hoje = date(2026, 12, 7)
    assert calc.mes_parcial_ate(True, hoje) == hoje
    assert calc.mes_parcial_ate(False, hoje) is None


def test_rotulos_de_ativo():
    assert calc.label_tesouro_codigo("TSELIC2029") == "Tesouro Selic 2029"
    assert calc.label_tesouro_codigo("XYZ") is None
    assert calc.portfolio_position_label({"ticker": "TIPCA2035", "classe": "Tesouro IPCA+"}) == "Tesouro IPCA+ 2035"
    assert calc.portfolio_position_label({"ticker": "AAA3", "nome": "Empresa A", "classe": "Ações"}) == "AAA3"
    assert calc.short_asset_label("x" * 40, 10) == "x" * 9 + "…"


def test_tons_dos_kpis():
    assert calc.tom_saldo("deficit") == "negativo"
    assert calc.tom_saldo("aportes_excedem_sobra") == "info"
    assert calc.tom_saldo("superavit") == "positivo"
    assert calc.tom_taxa(40.0, False) == "positivo"
    assert calc.tom_taxa(20.0, False) == "alerta"
    assert calc.tom_taxa(5.0, False) == "negativo"
    assert calc.tom_taxa(40.0, True) == "alerta"
    assert calc.rotulo_taxa(40.0, True) == "déficit no mês · aporte veio de caixa anterior"
    assert calc.rotulo_taxa(40.0, False) == "atingida"
    assert calc.rotulo_taxa(10.0, False) == "em acompanhamento"
    assert calc.tom_rentabilidade(0.0) == "positivo"
    assert calc.tom_rentabilidade(-0.1) == "negativo"


def test_rotulo_fonte():
    assert calc.rotulo_fonte("real") == ("Dados reais", "positivo")
    assert calc.rotulo_fonte("mock_fallback") == ("Fallback demonstrativo", "negativo")
    assert calc.rotulo_fonte("mock") == ("Dados de demonstração", "alerta")


def test_leitura_do_mes():
    assert "déficit" in calc.leitura_do_mes("deficit")
    assert "aporte" in calc.leitura_do_mes("aportes_excedem_sobra")
    assert "se anularam" in calc.leitura_do_mes("equilibrio")
    assert "sobrou caixa" in calc.leitura_do_mes("superavit")


def test_a_view_usa_as_mesmas_funcoes_do_modulo_compartilhado():
    """Guarda de gêmeos: a view não pode voltar a ter cópia própria da conta."""
    assert view._split_br_ext is calc.split_br_ext
    assert view._n_efetivo is calc.n_efetivo
    assert view._rotulo_do_periodo is calc.rotulo_do_periodo
    assert view.mes_parcial_ate is calc.mes_parcial_ate
    assert view._portfolio_position_label is calc.portfolio_position_label
    assert view._short_asset_label is calc.short_asset_label
    assert view._is_exterior_position is calc.is_exterior_position
    assert view._MESES_PT is calc.MESES_PT
    assert view._ROTULO_STATUS_CAIXA is calc.ROTULO_STATUS_CAIXA
    for nome in (
        "maior_posicao", "top5_pct", "maiores_posicoes", "rotulo_fonte", "rotulo_mes_curto",
        "leitura_do_mes", "rotulo_taxa", "tom_saldo", "tom_taxa", "tom_rentabilidade",
    ):
        assert getattr(view, nome) is getattr(calc, nome), nome


def test_rotulo_mes_curto():
    assert calc.rotulo_mes_curto(2026, 12) == "Dez/26"
    assert calc.rotulo_mes_curto("2025", 1) == "Jan/25"
