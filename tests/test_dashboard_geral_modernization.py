import contextlib
import inspect
import re
from datetime import date, datetime
from pathlib import Path

import views.dashboard_geral as dashboard


def _capture_markdown(monkeypatch):
    rendered: list[str] = []

    def fake_markdown(body, **_kwargs):
        rendered.append(body)

    monkeypatch.setattr(dashboard.st, "markdown", fake_markdown)
    return rendered


def test_dashboard_header_is_responsive_and_escapes_context(monkeypatch):
    rendered = _capture_markdown(monkeypatch)

    dashboard._render_dashboard_header(
        "Jul <script>alert(1)</script>",
        "Dados <b>externos</b>",
        "#00C896",
        date(2026, 7, 31),
    )

    html = "\n".join(rendered)
    assert "@media (max-width: 720px)" in html
    assert "31/07/2026" in html
    assert "Jul &lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "Dados &lt;b&gt;externos&lt;/b&gt;" in html
    assert "<script>alert(1)</script>" not in html


def test_cabecalho_sem_mes_parcial_nao_vira_bloco_de_codigo(monkeypatch):
    """Sem o chip parcial, a linha `{chip_parcial}` ficava em branco: o Markdown
    encerrava o HTML ali e o resto do card saía como bloco de código."""
    rendered = _capture_markdown(monkeypatch)
    dashboard._render_dashboard_header("Set/2026", "Supabase", "#00C896", date(2026, 10, 12))
    hero = next(b for b in rendered if "dg-hero" in b and "<style" not in b)
    assert "\n" not in hero
    assert "Atualizado&nbsp;·&nbsp;12/10/2026</span></div></section></div>" in hero

    rendered.clear()
    dashboard._render_dashboard_header("Out/2026", "Supabase", "#00C896", date(2026, 10, 12),
                                       parcial_ate=date(2026, 10, 12))
    hero = next(b for b in rendered if "dg-hero" in b and "<style" not in b)
    assert "\n" not in hero and "Mês parcial" in hero


def test_cards_da_carteira_de_fiis_saem_numa_linha_so(monkeypatch):
    """Mesmo defeito do cabeçalho: `{tickers}` e `{rows_html}` sozinhos numa
    linha do HTML recuado viravam bloco de código se ficassem vazios."""
    rendered = _capture_markdown(monkeypatch)
    monkeypatch.setattr(dashboard, "_titulo_secao", lambda *a, **k: None)
    monkeypatch.setattr(
        dashboard.st, "columns",
        lambda spec, **k: [contextlib.nullcontext()] * (
            spec if isinstance(spec, int) else len(spec)),
    )
    port = [{"ticker": "HGLG11", "peso": 0.6, "tipo": "tijolo", "segmento": "Log<í>stica",
             "dy_12m": 0.09, "pvp": 0.95},
            {"ticker": "KNCR11", "peso": 0.4, "tipo": "papel", "dy_12m": 0.12, "pvp": 1.01}]
    dashboard._secao_fiis_sugeridos(port, salvo=False)

    lista = next(b for b in rendered if "FIIs selecionados" in b)
    pesos = next(b for b in rendered if "Pesos sugeridos" in b)
    for bloco in (lista, pesos):
        assert "\n" not in bloco and bloco.endswith("</div>")
    assert "HGLG11, KNCR11" in lista
    assert "Log&lt;í&gt;stica" in pesos and "60.0%" in pesos


def test_kpi_grid_uses_deterministic_financial_inputs(monkeypatch):
    rendered = _capture_markdown(monkeypatch)

    dashboard._render_kpi_grid(
        {"total": 688_080.92, "investido": 342_924.59, "delta_mes_pct": 2.5},
        receitas=10_000,
        despesas=5_000,
        investimentos=2_000,
        carteira={
            "total_mercado": 342_924.59,
            "num_ativos": 33,
            "rentabilidade_total_pct": 7.25,
        },
    )

    html = "\n".join(rendered)
    assert 'aria-label="Indicadores financeiros principais"' in html
    assert "Patrimônio investido" in html
    assert "R$ 342.924,59" in html
    assert "R$ 688.080,92" not in html
    assert "Valor de mercado consolidado · 33 ativos" in html
    # Saldo = receitas - despesas; o aporte de 2.000 é alocação da sobra e não
    # entra como saída (por isso 5.000). A taxa de poupança exibida soma o aporte
    # à sobra: (5.000 + 2.000) / 10.000 = 70%, abaixo do teto da renda.
    assert "R$ 5.000,00" in html
    assert "70,00%" in html
    assert "Sobra do mês R$ 5.000,00 + aportes R$ 2.000,00" in html
    assert "no teto da renda" not in html
    assert "+7.25%" in html
    assert "atingida" in html


def test_kpi_grid_marca_aporte_acima_da_sobra_sem_pintar_deficit(monkeypatch):
    """Despesas abaixo da renda + aporte alto: saldo positivo, cor de alocação."""
    rendered = _capture_markdown(monkeypatch)

    dashboard._render_kpi_grid(
        {"total": 0, "delta_mes_pct": None},
        receitas=27_636.02,
        despesas=25_577.70,
        investimentos=10_000.0,
        carteira={},
    )

    html = "\n".join(rendered)
    assert "R$ 2.058,32" in html
    assert "-R$" not in html
    assert dashboard._COR_PATRIMONIO in html
    assert "aportes acima da sobra" in html


def test_kpi_grid_handles_zero_revenue_without_division_error(monkeypatch):
    rendered = _capture_markdown(monkeypatch)

    dashboard._render_kpi_grid(
        {"total": 0, "delta_mes_pct": None},
        receitas=0,
        despesas=0,
        investimentos=0,
        carteira={"total_mercado": None, "rentabilidade_total_pct": None},
    )

    html = "\n".join(rendered)
    assert "0,00%" in html
    assert "em acompanhamento" in html
    assert "N/D" in html


def test_mock_mode_does_not_load_persisted_decision_models(monkeypatch):
    monkeypatch.setattr(dashboard.settings, "MOCK_MODE", True)

    def unexpected_call():
        raise AssertionError("persisted model must not be read in mock mode")

    monkeypatch.setattr(dashboard, "load_active_b3_portfolio_model", unexpected_call)
    monkeypatch.setattr(dashboard, "load_active_us_portfolio_model", unexpected_call)
    monkeypatch.setattr(dashboard, "_fiis_carteira_modelo", unexpected_call)

    assert dashboard._load_decision_models() == ({}, {}, [], False)


def test_allocation_decisions_heading_is_gone():
    """A seção "Decisões de alocação" foi removida do Dashboard Geral."""
    fonte = Path(dashboard.__file__).read_text(encoding="utf-8")
    assert "Decisões de alocação" not in fonte


def test_portfolio_suggestions_render_after_every_other_section():
    """Sugestões de carteira fecham o dashboard — nada é renderizado depois."""
    corpo = inspect.getsource(dashboard.render)
    posicao_sugestoes = corpo.index("_secao_sugestoes_carteira(")
    for anterior in ("_render_kpi_grid(", "_secao_resumo_modulos(",
                     "_secao_raio_x_portfolio(", "Evolução financeira",
                     "Comparativo Ano a Ano"):
        assert corpo.index(anterior) < posicao_sugestoes, anterior
    assert corpo.rstrip().endswith("_secao_sugestoes_carteira(modelo_b3, modelo_us, "
                                   "fiis_port, fiis_salvo)")


def test_us_portfolio_has_its_own_dashboard_section():
    """Empresas Americanas entra no dashboard pelo mesmo caminho da B3."""
    corpo = inspect.getsource(dashboard._secao_sugestoes_carteira)
    assert "_secao_portfolio_modelo_b3(modelo_b3)" in corpo
    assert "_secao_portfolio_modelo_us(modelo_us)" in corpo
    # Ambas as seções passam pelo mesmo renderizador: divergir é o defeito.
    for funcao in (dashboard._secao_portfolio_modelo_b3,
                   dashboard._secao_portfolio_modelo_us):
        assert "_secao_carteira_modelo(" in inspect.getsource(funcao)


def test_model_company_list_is_not_silently_truncated(monkeypatch):
    """Carteira maior que o teto declara quantas ficaram de fora."""
    rendered = _capture_markdown(monkeypatch)
    monkeypatch.setattr(dashboard.st, "caption", lambda *a, **k: None)
    monkeypatch.setattr(dashboard.st, "button", lambda *a, **k: False)
    monkeypatch.setattr(
        dashboard.st, "columns",
        lambda spec, **k: [contextlib.nullcontext()] * (
            spec if isinstance(spec, int) else len(spec)),
    )

    total = dashboard._MAX_TICKERS_VISIVEIS + 4
    modelo = {
        "items": [
            {"ticker": f"TK{i:02d}", "nome": f"Empresa {i}", "weight": 1 / total,
             "setor": "Setor"}
            for i in range(total)
        ],
        "metrics_json": {"score_medio": 1.0},
        "ano_compra": 2026,
        "created_at": datetime(2026, 7, 1),
    }
    dashboard._secao_portfolio_modelo_b3(modelo)

    html = "\n".join(rendered)
    assert "TK00" in html and f"TK{dashboard._MAX_TICKERS_VISIVEIS - 1:02d}" in html
    assert "+4 outras" in html
    assert f"{dashboard._MAX_PESOS_VISIVEIS} maiores pesos de {total} empresas." in html


def _render_modelo_us(monkeypatch, modelo) -> str:
    rendered = _capture_markdown(monkeypatch)
    monkeypatch.setattr(dashboard.st, "button", lambda *a, **k: False)
    monkeypatch.setattr(
        dashboard.st, "columns",
        lambda spec, **k: [contextlib.nullcontext()] * (
            spec if isinstance(spec, int) else len(spec)),
    )
    dashboard._secao_portfolio_modelo_us(modelo)
    return "\n".join(rendered)


def test_carteira_do_estudo_aparece_como_fundos_e_nao_como_empresas(monkeypatch):
    """Fundo de índice não é empresa: sem nota de entrada nem 'líderes de indústria'."""
    from core import us_lista_estudo

    p = us_lista_estudo.payload()
    html = _render_modelo_us(monkeypatch, {
        "items": [{**i, "nome": i["name"], "setor": i["sector_group"]} for i in p["items"]],
        "params_json": p["params"], "metrics_json": p["metrics"],
        "ano_compra": 2026, "created_at": datetime(2026, 7, 1)})
    assert "SPY" in html and "Fundos selecionados" in html
    assert us_lista_estudo.NOTA_CARTAO in html
    assert "do estudo" not in html and "provada" not in html
    for proibido in ("Empresas selecionadas", "Score de entrada", "líderes de indústria"):
        assert proibido not in html


def test_carteira_de_empresas_dos_eua_continua_igual(monkeypatch):
    html = _render_modelo_us(monkeypatch, {
        "items": [{"symbol": "AAA", "nome": "Empresa", "setor": "Tecnologia", "weight": 1.0}],
        "params_json": {}, "metrics_json": {"entry_score": 71.0},
        "ano_compra": 2026, "created_at": datetime(2026, 7, 1)})
    for esperado in ("Empresas selecionadas", "Score de entrada", "71.0", "líderes de indústria"):
        assert esperado in html


def test_executive_summary_cards_are_gone():
    """Os quadros da "Visão executiva" repetiam o grid de KPIs e os cards de
    Controle Financeiro/Investimentos do "Resumo por área"; foram removidos."""
    fonte = Path(dashboard.__file__).read_text(encoding="utf-8")
    assert "Visão executiva" not in fonte
    for morto in ("_card_fluxo", "_card_investimentos", "dg_executive_card",
                  "dg_investment_card"):
        assert morto not in fonte, morto
    # A ressalva do mês continua: era o único conteúdo não redundante do bloco.
    assert "Leitura do mês." in inspect.getsource(dashboard.render)


def test_cash_history_renders_before_portfolio_xray():
    """Controle financeiro primeiro, carteira depois — a ordem que o usuário pediu."""
    corpo = inspect.getsource(dashboard.render)
    assert (corpo.index("Evolução financeira")
            < corpo.index("_secao_raio_x_portfolio("))


def test_cash_cluster_keeps_categories_and_yoy_under_the_history_chart():
    """Despesas por categoria e Comparativo Ano a Ano saem do mesmo caixa que o
    histórico: ficam no cluster dele, logo abaixo do gráfico, e não depois do
    Raio X (que fala de carteira investida, outro assunto)."""
    corpo = inspect.getsource(dashboard.render)
    grafico = corpo.index('key="dg_history_plot"')
    raio_x = corpo.index("_secao_raio_x_portfolio(")
    for rotulo in ("Despesas por categoria", "Comparativo Ano a Ano",
                   'key="dg_categories_chart"', 'key="dg_yoy_chart"'):
        posicao = corpo.index(rotulo)
        assert grafico < posicao < raio_x, rotulo


def test_recommended_portfolio_modules_carry_the_badge():
    """B3, EUA e FIIs produzem sugestão do app, não fato da vida financeira;
    sem o selo o usuário lê os três como se fossem posição real."""
    corpo = inspect.getsource(dashboard._secao_resumo_modulos)
    assert corpo.count("selo=SELO_CARTEIRA_RECOMENDADA") == 3
    for modulo in ("Empresas B3", "Empresas Americanas", "Seleção de FIIs"):
        trecho = corpo[corpo.index(f'"{modulo}"'):]
        assert "selo=SELO_CARTEIRA_RECOMENDADA" in trecho[:trecho.index("),")], modulo
    html = dashboard._modulo_card(
        "3", "Empresas B3", "resumo", "Ativa", dashboard._COR_FLUXO,
        [("Empresas", "10", dashboard._COR_FLUXO)], dashboard._COR_PATRIMONIO,
        selo=dashboard.SELO_CARTEIRA_RECOMENDADA,
    )
    assert dashboard.SELO_CARTEIRA_RECOMENDADA in html
    assert dashboard.SELO_CARTEIRA_RECOMENDADA not in dashboard._modulo_card(
        "1", "Controle Financeiro", "resumo", "Mensal", dashboard._COR_FLUXO,
        [("Receitas", "R$ 1", dashboard._COR_FLUXO)], dashboard._COR_FLUXO,
    )


def test_recommended_portfolio_detail_has_a_heading(monkeypatch):
    """O último bloco abre com destaque próprio: os pesos ali são referência
    analítica, não a posição investida mostrada acima."""
    corpo = inspect.getsource(dashboard._secao_sugestoes_carteira)
    for secao in ("_secao_portfolio_modelo_b3(", "_secao_portfolio_modelo_us(",
                  "_secao_fiis_sugeridos("):
        # A chamada leva as origens visíveis desde 31/10/2026 (seções do menu):
        # o que importa aqui é a ordem, não os argumentos.
        assert corpo.index("_destaque_carteira_recomendada(") < corpo.index(secao), secao

    rendered = _capture_markdown(monkeypatch)
    dashboard._destaque_carteira_recomendada()
    html = "\n".join(rendered)
    assert "Detalhes da carteira recomendada" in html
    assert "não a sua posição investida" in html.replace("\n", "")


def test_os_blocos_de_conclusao_abrem_na_mesma_faixa():
    """Mapa, caixa, posição investida e carteira recomendada abrem igual.

    A faixa não é enfeite: ela carrega o rótulo que diz se o número abaixo
    é fato do dinheiro do usuário ou sugestão do app. Um dos blocos voltando
    para o título simples reabre a leitura de "peso sugerido = posição real".
    """
    blocos = (
        (dashboard._secao_resumo_modulos, "◆ Mapa do aplicativo",
         "Resumo por área"),
        (dashboard.render, "◆ Controle financeiro", "Evolução financeira"),
        (dashboard._secao_raio_x_portfolio, "◆ Sua posição investida",
         "Raio X do portfólio investido"),
        (dashboard._destaque_carteira_recomendada,
         "★ Recomendação do aplicativo", "Detalhes da carteira recomendada"),
    )
    for funcao, rotulo, titulo in blocos:
        fonte = inspect.getsource(funcao)
        chamada = fonte[fonte.index("_faixa_destaque("):]
        assert rotulo in chamada, rotulo
        assert titulo in chamada, titulo
        # E nenhum deles volta ao título simples: a faixa é a única abertura.
        assert f'"{titulo}"' not in fonte.replace(chamada, ""), titulo


def test_faixa_de_destaque_escapa_o_conteudo_e_segue_o_tema(monkeypatch):
    rendered = _capture_markdown(monkeypatch)
    dashboard._faixa_destaque(
        "◆ Rótulo", "<b>Título</b>", "Descrição & cia", dashboard._COR_FLUXO)
    html = "\n".join(rendered)
    assert "&lt;b&gt;Título&lt;/b&gt;" in html
    assert "<b>Título</b>" not in html
    assert "Descrição &amp; cia" in html
    # Fundo e texto saem de token: é o que acompanha o tema claro.
    assert "var(--app-surface)" in html
    assert "var(--app-text)" in html
    assert "var(--app-primary)" in html


def test_kpi_grid_mostra_proventos_do_mes_e_do_ano(monkeypatch):
    rendered = _capture_markdown(monkeypatch)

    dashboard._render_kpi_grid(
        {"total": 0, "delta_mes_pct": None},
        receitas=0, despesas=0, investimentos=0, carteira={},
        portfolio={"dividendos_mes": 312.5, "dividendos_ano": 4_180.75},
        hoje=date(2026, 10, 3),
    )

    html = "\n".join(rendered)
    assert "Proventos recebidos" in html
    assert "R$ 312,50" in html
    assert "Pagos em Out/2026" in html
    assert "R$ 4.180,75" in html


def test_kpi_grid_proventos_indisponiveis_nao_viram_zero(monkeypatch):
    """Fonte de proventos fora do ar não pode aparecer como R$ 0,00 recebido."""
    rendered = _capture_markdown(monkeypatch)

    dashboard._render_kpi_grid(
        {"total": 0, "delta_mes_pct": None},
        receitas=0, despesas=0, investimentos=0,
        carteira={"total_mercado": 1_000.0, "num_ativos": 1},
        portfolio={"dividendos_mes": None, "dividendos_ano": None},
    )

    html = "\n".join(rendered)
    assert "Proventos da carteira indisponíveis" in html
    assert html.count("N/D") == 1


def test_render_entrega_o_portfolio_da_visao_geral_ao_grid():
    corpo = inspect.getsource(dashboard.render)
    assert 'd.get("portfolio")' in corpo


def _bloco_css(seletor: str) -> str:
    """Devolve o corpo da regra CSS de ``seletor`` nos estilos do dashboard."""
    estilos = re.sub(r"/\*.*?\*/", "", dashboard._DASHBOARD_STYLES, flags=re.S)
    inicio = estilos.index(seletor + " {")
    return estilos[inicio:estilos.index("}", inicio)]


def test_o_valor_do_kpi_nunca_parte_no_meio_dos_digitos():
    """Meio número lido como número inteiro é pior que número em duas linhas.

    ``overflow-wrap: anywhere`` partia "R$ 407.444,96" entre os dígitos: a
    primeira linha sozinha ("R$ 407.44") é um valor plausível e errado. A
    quebra só pode cair no espaço, e por isso ``word-break: keep-all``.
    """
    regra = _bloco_css(".dg-kpi-value")
    assert "anywhere" not in regra
    assert "word-break: keep-all" in regra
    assert "overflow-wrap: normal" in regra


def test_o_rotulo_do_kpi_reserva_as_duas_linhas():
    """Sem a reserva, cada card começava o valor numa altura diferente.

    Os rótulos têm 1 ou 2 linhas ("Taxa de poupança" x "Rentabilidade da
    carteira"); sem altura mínima, a linha dos cinco números saía torta.
    """
    regra = _bloco_css(".dg-kpi-label")
    assert "min-height:" in regra


def test_resumo_controle_mostra_aporte_que_explica_taxa_com_saldo_negativo(monkeypatch):
    """Despesa acima da renda + aporte de caixa anterior: saldo negativo e taxa
    positiva. Sem a linha de aportes no card, o par parece erro de cálculo."""
    rendered = _capture_markdown(monkeypatch)
    monkeypatch.setattr(dashboard, "_faixa_destaque", lambda *a, **k: None)
    monkeypatch.setattr(
        dashboard.st, "columns",
        lambda *a, **k: [contextlib.nullcontext(), contextlib.nullcontext()],
    )

    dashboard._secao_resumo_modulos(
        25_619.56, 26_077.65, 9_998.81, {"investido": 0.0, "total": 0.0}, [], 0.0,
        {}, {}, {}, [], False,
    )

    card = next(b for b in rendered if "Controle Financeiro" in b)
    assert "-R$ 458,09" in card
    assert "Aportes no mês" in card and "R$ 9.998,81" in card
    assert card.index("Aportes no mês") < card.index("Taxa de poupança")
    assert "37,24%" in card


def test_kpi_taxa_em_mes_deficitario_nao_declara_meta_atingida(monkeypatch):
    """37% com saldo negativo: a meta não foi atingida, o aporte saiu de caixa
    de meses anteriores — a tela precisa dizer isso em vez de 'atingida'."""
    rendered = _capture_markdown(monkeypatch)

    dashboard._render_kpi_grid(
        {"total": 0, "delta_mes_pct": None},
        receitas=25_619.56,
        despesas=26_077.65,
        investimentos=9_998.81,
        carteira={},
    )

    html = "\n".join(rendered)
    assert "37,24%" in html
    assert "atingida" not in html
    assert "déficit no mês · aporte veio de caixa anterior" in html
