"""Secao Portfolio Global: roteamento, estado vazio e montagem."""
import pandas as pd
import pytest
from sqlalchemy.exc import OperationalError, ProgrammingError

from core.global_portfolio.aggregate import montar_posicoes
from views import portfolio_global


def test_a_rota_esta_registrada_no_app():
    from pathlib import Path
    fonte = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
    assert '"portfolio_global"' in fonte, "modulo nao registrado em _ROTAS"
    assert "Portfólio Global" in fonte, "rotulo ausente na sidebar"


def test_o_modulo_expoe_render_sem_argumentos_obrigatorios():
    import inspect
    assinatura = inspect.signature(portfolio_global.render)
    obrigatorios = [p for p in assinatura.parameters.values()
                    if p.default is inspect.Parameter.empty]
    assert obrigatorios == []


def test_estado_vazio_sem_snapshot_orienta_o_backfill():
    msg = portfolio_global.estado_vazio({}, {})
    assert "049" in msg and "backfill_portfolio_snapshots" in msg


def test_estado_vazio_sem_alocacao_pede_o_alvo():
    snaps = {"b3": {"PETR4": {"identity": {"symbol": "PETR4"}}}}
    msg = portfolio_global.estado_vazio(snaps, {})
    assert "alocação-alvo" in msg


def test_sem_estado_vazio_quando_ha_snapshot_e_alvo():
    snaps = {"b3": {"PETR4": {"identity": {"symbol": "PETR4"}}}}
    assert portfolio_global.estado_vazio(snaps, {"b3": 1.0}) is None


def test_classe_com_dicionario_vazio_conta_como_sem_snapshot():
    assert portfolio_global.estado_vazio({"b3": {}, "us": {}}, {"b3": 1.0}) is not None


def test_detalhe_cobertura_avisa_quando_abaixo_do_minimo():
    from core.global_portfolio.metrics import MetricaAgregada
    baixa = MetricaAgregada(valor=10.0, cobertura=0.30, n_ativos=1)
    texto = portfolio_global.detalhe_cobertura(baixa)
    assert "⚠️" in texto and "30%" in texto


def test_detalhe_cobertura_sem_valor_diz_que_nao_ha_dado():
    from core.global_portfolio.metrics import MetricaAgregada
    vazia = MetricaAgregada(valor=None, cobertura=0.0, n_ativos=0)
    assert "sem dado" in portfolio_global.detalhe_cobertura(vazia)


def test_a_view_nao_reimplementa_o_card_do_projeto():
    """Regressao: card_metrica ja existe em design/componentes.py.

    _kpi_html ja esta duplicado entre dashboard_geral.py e fiis.py com
    assinaturas divergentes; uma terceira copia pioraria o problema.
    """
    import inspect
    fonte = inspect.getsource(portfolio_global)
    assert "_kpi_html" not in fonte
    assert "card_metrica" in fonte


def test_valor_inicial_do_total_usa_o_total_salvo_em_vez_de_zero():
    """Regressao: o total salvo nao pode sumir a cada reabertura do formulario.

    _editor_de_alocacao so recebia `alvos`, nunca `alocacao["total_brl"]`, e o
    campo do formulario vinha hardcoded em `value=0.0`. Resultado: reabrir o
    formulario para ajustar uma classe e salvar apagava o total ja persistido
    (`total or None` mandava None). O valor inicial do widget precisa ser o
    total carregado, nao zero.
    """
    assert portfolio_global._valor_inicial_total(15000.0) == 15000.0
    assert portfolio_global._valor_inicial_total(None) == 0.0


def test_carregar_snapshots_usa_o_modelo_ativo_de_cada_classe(monkeypatch):
    chamadas = []

    def fake(classe, *, engine=None, owner_id=None):
        chamadas.append(classe)
        return {"X": {"identity": {"symbol": "X"}}} if classe == "b3" else {}

    monkeypatch.setattr(portfolio_global, "load_active_snapshots", fake)
    saida = portfolio_global.carregar_snapshots()
    assert sorted(chamadas) == ["b3", "fii", "us"]
    assert set(saida) == {"b3", "fii", "us"}
    assert set(saida["b3"]) == {"X"}


class _OrigFake(Exception):
    """Substituto do erro do driver DBAPI (psycopg2), com pgcode como o real.

    psycopg2.errors.UndefinedTable so tem pgcode preenchido quando o erro vem
    de uma conexao de verdade (o atributo e escrito pela extensao C); nos
    testes o substituto precisa carregar o mesmo dado — SQLSTATE — do jeito
    que o codigo de producao vai le-lo: `exc.orig.pgcode`.
    """

    def __init__(self, msg: str, pgcode: str | None = None):
        super().__init__(msg)
        self.pgcode = pgcode


def test_erro_de_tabela_ausente_no_postgres_por_pgcode_vira_orientacao():
    """Regressao: schema 049 nao aplicado nao pode aparecer como erro cru.

    load_allocation_targets consulta portfolio_allocation_targets; se o
    schema 049 nao foi rodado no Supabase, a tabela nao existe e o Postgres
    levanta ProgrammingError com pgcode 42P01 (undefined_table). Isso e o
    primeiro-uso esperado, nao uma falha de verdade: o usuario deve ver a
    orientacao do backfill.
    """
    exc = ProgrammingError(
        "SELECT 1", {},
        _OrigFake('relation "portfolio_allocation_targets" does not exist', "42P01"),
    )
    msg = portfolio_global.mensagem_de_erro_ao_carregar(exc)
    assert msg == portfolio_global.MSG_SEM_SNAPSHOT


def test_erro_de_tabela_ausente_no_sqlite_vira_orientacao_de_backfill():
    """SQLite nao tem pgcode; o sinal e so a mensagem 'no such table'."""
    exc = OperationalError(
        "SELECT 1", {}, Exception("no such table: portfolio_allocation_targets"),
    )
    msg = portfolio_global.mensagem_de_erro_ao_carregar(exc)
    assert msg == portfolio_global.MSG_SEM_SNAPSHOT


def test_operational_error_de_conexao_recusada_vira_mensagem_amigavel():
    """Regressao do achado A-013: uma falha de CONEXAO real (Supabase fora do
    ar, porta errada) nao pode expor na tela o texto cru da excecao do driver
    (host, porta, protocolo, link do SQLAlchemy) — a pessoa usuaria final ve
    uma mensagem amigavel; o detalhe tecnico completo vai para o log via
    `logging.exception` em `render()`, nao para a tela.
    """
    exc = OperationalError(
        "SELECT 1", {},
        Exception(
            'connection to server at "db.supabase.co" (1.2.3.4), port 5432 '
            "failed: Connection refused"
        ),
    )
    msg = portfolio_global.mensagem_de_erro_ao_carregar(exc)
    assert msg != portfolio_global.MSG_SEM_SNAPSHOT
    assert msg == portfolio_global.MSG_FALHA_AO_CARREGAR
    assert "Connection refused" not in msg
    assert "db.supabase.co" not in msg


def test_operational_error_de_autenticacao_vira_mensagem_amigavel():
    """Mesma regressao do A-013, para credencial invalida."""
    exc = OperationalError(
        "SELECT 1", {},
        Exception('FATAL: password authentication failed for user "postgres"'),
    )
    msg = portfolio_global.mensagem_de_erro_ao_carregar(exc)
    assert msg != portfolio_global.MSG_SEM_SNAPSHOT
    assert msg == portfolio_global.MSG_FALHA_AO_CARREGAR
    assert "password authentication failed" not in msg


def test_erro_generico_vira_mensagem_amigavel():
    """Uma excecao qualquer, sem relacao com o banco, tambem vira amigavel."""
    exc = RuntimeError("algo inesperado")
    msg = portfolio_global.mensagem_de_erro_ao_carregar(exc)
    assert msg != portfolio_global.MSG_SEM_SNAPSHOT
    assert msg == portfolio_global.MSG_FALHA_AO_CARREGAR
    assert "algo inesperado" not in msg


def test_render_loga_a_excecao_tecnica_completa_sem_mostra_la(monkeypatch, caplog):
    """O detalhe tecnico (driver, host, porta) precisa continuar rastreavel
    para quem opera o app — via log — mesmo que a tela mostre so a mensagem
    amigavel. Ver achado A-013.
    """
    import logging as _logging

    def _quebra(*_a, **_k):
        raise OperationalError(
            "SELECT 1", {},
            Exception(
                'connection to server at "localhost" (::1), port 15433 '
                "failed: Connection refused"
            ),
        )

    monkeypatch.setattr(portfolio_global, "carregar_snapshots", _quebra)
    monkeypatch.setattr(portfolio_global.st, "error", lambda *_a, **_k: None)
    monkeypatch.setattr(portfolio_global.st, "info", lambda *_a, **_k: None)
    monkeypatch.setattr(portfolio_global.st, "markdown", lambda *_a, **_k: None)
    monkeypatch.setattr(portfolio_global.st, "caption", lambda *_a, **_k: None)

    with caplog.at_level(_logging.ERROR, logger="views.portfolio_global"):
        portfolio_global.render()

    assert "Connection refused" in caplog.text
    assert "port 15433" in caplog.text


def test_fracao_para_percentual_converte_dy_para_pontos_percentuais():
    """Regressao: dy_consolidado devolve fracao (contrato de MetricaAgregada),
    e o cartao de DY exibia essa fracao direto com sufixo '%' — 0,1307 virava
    '0,13%' em vez de '13,07%'. A conversao precisa acontecer na borda de
    exibicao, sem tocar core/global_portfolio/metrics.py.
    """
    assert portfolio_global.fracao_para_percentual(0.1307) is not None
    valor = portfolio_global.fracao_para_percentual(0.1307)
    assert round(valor, 2) == 13.07
    assert portfolio_global._fmt(valor, "%", casas=2) == "13,07%"


def test_fracao_para_percentual_preserva_none():
    assert portfolio_global.fracao_para_percentual(None) is None


def test_cartao_de_dy_usa_fracao_para_percentual():
    """Regressao: garante que o call site do cartao de DY passou a converter
    a fracao antes de formatar, e nao voltou a exibir o valor cru.
    """
    import inspect
    fonte = inspect.getsource(portfolio_global._cards_de_metricas)
    assert "fracao_para_percentual(dy.valor)" in fonte


def test_rotulo_maior_traduz_setor_via_rotulos():
    assert portfolio_global.rotulo_maior("sector", "consumer") == "Consumo Cíclico"


def test_rotulo_maior_traduz_classe_via_registry():
    """Regressao: 'Classes efetivas' mostrava a chave crua ('b3'), nao o
    rotulo de exibicao ('Empresas B3') que o resto do app usa.
    """
    assert portfolio_global.rotulo_maior("asset_class", "b3") == "Empresas B3"
    assert portfolio_global.rotulo_maior("asset_class", "us") == "Empresas Americanas"
    assert portfolio_global.rotulo_maior("asset_class", "fii") == "FIIs"


def test_rotulo_maior_classe_desconhecida_nao_propaga_keyerror():
    """get_spec levanta KeyError para chave desconhecida; a exibicao nao pode quebrar."""
    assert portfolio_global.rotulo_maior("asset_class", "cripto") == "cripto"


def test_rotulo_maior_pais_e_moeda_ficam_como_estao():
    assert portfolio_global.rotulo_maior("country", "BR") == "BR"
    assert portfolio_global.rotulo_maior("currency", "USD") == "USD"


def test_rotulo_maior_com_chave_none_mostra_travessao():
    """maior_nome e None quando o frame de origem esta vazio."""
    assert portfolio_global.rotulo_maior("sector", None) == "—"
    assert portfolio_global.rotulo_maior("asset_class", None) == "—"


def test_rotulo_maior_setor_sem_mapa_mantem_a_chave_crua():
    assert portfolio_global.rotulo_maior("sector", "algo_nao_mapeado") == "algo_nao_mapeado"


def test_top_ns_a_exibir_carteira_de_um_ativo_mostra_so_top1():
    assert portfolio_global.top_ns_a_exibir(1) == [1]


def test_top_ns_a_exibir_carteira_de_quatro_ativos_omite_top5_e_top10():
    """Top 5 e Top 10 saturariam no mesmo valor (100%) que Top 4 posicoes
    inteiras somariam — mostrar os dois seria redundante.
    """
    assert portfolio_global.top_ns_a_exibir(4) == [1, 3]


def test_top_ns_a_exibir_carteira_de_trinta_ativos_mostra_os_quatro():
    assert portfolio_global.top_ns_a_exibir(30) == [1, 3, 5, 10]


def test_top_ns_a_exibir_carteira_vazia_nao_quebra():
    assert portfolio_global.top_ns_a_exibir(0) == [1]


def test_qualidade_gini_e_top_n_sao_de_fato_usados_na_view():
    """Regressao: concentration.top_n e concentration.gini existiam e eram
    testados no modulo de calculo mas nunca chamados pela tela.
    """
    import inspect
    fonte = inspect.getsource(portfolio_global)
    assert "concentration.top_n(" in fonte
    assert "concentration.gini(" in fonte


def test_texto_de_apoio_do_ativo_inclui_valor_quando_presente():
    texto = portfolio_global.texto_de_apoio_do_ativo(
        "Petrobras", "Empresas B3", "Energia", 12345.0,
    )
    assert texto == "Petrobras · Empresas B3 · Energia · R$ 12.345"


def test_texto_de_apoio_do_ativo_omite_valor_quando_none():
    """Regressao: valor_brl ausente e falta de patrimonio total informado, nao
    zero — o card nao pode mostrar travessao no lugar de um valor que nunca
    foi calculado.
    """
    texto = portfolio_global.texto_de_apoio_do_ativo(
        "Petrobras", "Empresas B3", "Energia", None,
    )
    assert texto == "Petrobras · Empresas B3 · Energia"
    assert "R$" not in texto


def test_texto_de_apoio_do_ativo_sem_nome_mostra_travessao():
    texto = portfolio_global.texto_de_apoio_do_ativo(None, "Empresas B3", "Energia", None)
    assert texto == "— · Empresas B3 · Energia"


def test_aba_por_ativo_usa_cartoes_em_vez_de_dataframe():
    """Regressao: informacao nunca solta em tabela — a regra do projeto e
    cartoes CSS (card_metrica). 'Por setor' e 'Por pais' continuam tabela
    porque sao agregados de verdade, nao uma lista de ativos individuais.
    """
    import inspect
    fonte_tabelas = inspect.getsource(portfolio_global._tabelas)
    assert "_cards_de_ativos_por_classe(df)" in fonte_tabelas
    assert "st.dataframe" not in inspect.getsource(portfolio_global._cards_de_ativos_por_classe)
    assert "st.dataframe" not in inspect.getsource(portfolio_global._cards_de_ativos)
    assert "card_metrica" in inspect.getsource(portfolio_global._card_ativo)


def test_logo_url_ativo_us_usa_provedor_americano():
    url = portfolio_global._logo_url_ativo("us", "AAPL")
    assert "AAPL" in url
    assert "companiesmarketcap.com" in url


def test_logo_url_ativo_b3_e_fii_usam_o_mesmo_cdn_b3():
    url_b3 = portfolio_global._logo_url_ativo("b3", "PETR4.SA")
    url_fii = portfolio_global._logo_url_ativo("fii", "KNHY11")
    assert url_b3 == "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/PETR4.png"
    assert url_fii == "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/KNHY11.png"


def test_setores_sem_mapa_fica_silencioso_quando_tudo_mapeia():
    """Regressao do defeito: nao_mapeados espera o setor BRUTO (contrato da
    funcao), mas a view chamava com `sector` — a coluna JA canonica que
    montar_posicoes produz. `setor_canonico("b3", "consumer")` nao acha
    "consumer" entre os rotulos de origem da B3 e devolve 'other': quase todo
    ativo virava "sem mapeamento", mesmo mapeado com sucesso. Construir a
    carteira via montar_posicoes (nao a mao) e o que expõe o bug: um dict
    manual com "sector" ja no formato certo mascara a confusao raw/canonico.
    """
    snaps = {
        "b3": {
            "PETR4": {"identity": {"symbol": "PETR4", "name": "Petrobras",
                                   "sector": "Petróleo, Gás e Biocombustíveis"},
                      "metrics": {"weight": 1.0}},
        },
        "us": {
            "AAPL": {"identity": {"symbol": "AAPL", "name": "Apple",
                                  "sector": "Tecnologia"},
                     "metrics": {"weight": 1.0}},
        },
    }
    df = montar_posicoes(snaps, {"b3": 0.5, "us": 0.5})
    assert portfolio_global._setores_sem_mapa(df) == []


def test_setores_sem_mapa_reporta_setor_genuinamente_desconhecido():
    """Um setor que nao existe em nenhum vocabulario de origem precisa
    continuar aparecendo — o aviso nao pode virar um silencio cego.
    """
    snaps = {
        "b3": {
            "XYZ3": {"identity": {"symbol": "XYZ3", "name": "Fantasia",
                                  "sector": "Setor Inexistente"},
                     "metrics": {"weight": 1.0}},
        },
    }
    df = montar_posicoes(snaps, {"b3": 1.0})
    assert portfolio_global._setores_sem_mapa(df) == [("b3", "Setor Inexistente")]


def test_setores_sem_mapa_nao_acusa_o_fallback_deliberado_do_modulo_eua():
    """'Outros setores' e o proprio modulo EUA dizendo que a fonte nao tinha
    setor determinavel (core/market_companies.py::translate_us_sector,
    linha 302) — nao e uma lacuna do nosso mapa, e sim ausencia de dado na
    origem. Listar sob "sem mapeamento canonico" seria enganoso: o mapeamento
    funcionou, so nao havia o que mapear.
    """
    snaps = {
        "us": {
            "ZZZZ": {"identity": {"symbol": "ZZZZ", "name": "Desconhecida",
                                  "sector": "Outros setores"},
                     "metrics": {"weight": 1.0}},
        },
    }
    df = montar_posicoes(snaps, {"us": 1.0})
    assert portfolio_global._setores_sem_mapa(df) == []


def test_aviso_de_cobertura_nomeia_os_ativos_de_fora():
    from core.global_portfolio.returns import Cobertura
    cob = Cobertura(("PETR4",), ("AAPL", "MSFT"), 0.615, 60)
    msg = portfolio_global.aviso_de_cobertura(cob)
    assert "AAPL" in msg and "MSFT" in msg
    assert "38" in msg or "38,5" in msg


def test_aviso_de_cobertura_silencia_quando_tudo_coberto():
    from core.global_portfolio.returns import Cobertura
    assert portfolio_global.aviso_de_cobertura(Cobertura(("PETR4",), (), 1.0, 60)) is None


def test_aviso_de_cobertura_com_cobertura_zero_orienta():
    from core.global_portfolio.returns import Cobertura
    msg = portfolio_global.aviso_de_cobertura(Cobertura((), ("AAPL",), 0.0, 0))
    assert msg is not None and "AAPL" in msg


def test_aviso_de_cobertura_distingue_fx_ausente_e_stale():
    from core.global_portfolio.returns import Cobertura
    cob = Cobertura(
        ("PETR4",), ("AAPL", "MSFT"), 0.4, 24,
        simbolos_sem_fx=("AAPL",), simbolos_fx_stale=("MSFT",),
    )
    msg = portfolio_global.aviso_de_cobertura(cob)
    assert "câmbio ausente: AAPL" in msg
    assert "câmbio defasado: MSFT" in msg


def test_detalhe_fx_exibe_moeda_fonte_timestamp_convenção_e_defasagem():
    from core.global_portfolio.returns import Cobertura, FxEvidence
    evidencia = FxEvidence(
        currency="USD", base_currency="BRL", convention="BRL_per_USD",
        source="asset_quotes:USDBRL", last_observed_at="2026-08-14T00:00:00+00:00",
        max_age_days=7, stale_months=2,
    )
    texto = portfolio_global.detalhe_fx(Cobertura(
        ("AAPL",), (), 1.0, 24, fx_evidence=(evidencia,),
    ))
    assert "USD→BRL" in texto
    assert "asset_quotes:USDBRL" in texto
    assert "2026-08-14" in texto
    assert "BRL_per_USD" in texto
    assert "2 mês(es)" in texto


def test_detalhe_fx_expoe_intersecao_sem_contradizer_cobertura_total():
    from core.global_portfolio.returns import Cobertura
    cob = Cobertura(
        ("AAPL", "PETR4"), (), 1.0, 22,
        simbolos_fx_stale=("AAPL",),
        meses_removidos_intersecao=("2023-11-30", "2023-12-31"),
        periodo_comum=("2023-02-28", "2025-01-31"),
    )

    aviso = portfolio_global.aviso_de_cobertura(cob)

    assert "100%" in aviso
    assert "0% de fora" in aviso
    assert "2 meses removidos" in aviso
    assert "2023-11-30" in aviso and "2023-12-31" in aviso
    assert "2023-02-28 a 2025-01-31" in aviso


def test_tabela_de_pares_redundantes_preserva_a_ordem_e_arredonda():
    """A ordenacao ja vem de correlation.pares_redundantes; a funcao de
    exibicao nao pode reordenar, so formatar.
    """
    pares = [("PETR4", "VALE3", 0.912345), ("ITUB4", "BBDC4", 0.856)]
    tabela = portfolio_global._tabela_de_pares_redundantes(pares)
    assert list(tabela["Ativo 1"]) == ["PETR4", "ITUB4"]
    assert list(tabela["Ativo 2"]) == ["VALE3", "BBDC4"]
    assert tabela["Correlação"].iloc[0] == 0.91


def test_tabela_de_exposicoes_marca_significancia_visivelmente():
    """Beta fraco (erro-padrao grande) precisa ficar marcado como 'Não', nao
    ficar indistinguivel de um beta significativo so pela cor.
    """
    from core.global_portfolio.factors import Exposicao

    sig = Exposicao(fator="mercado_br", beta=0.527, erro_padrao=0.05, r2=0.90, n_obs=31)
    fraco = Exposicao(fator="small_cap", beta=0.227, erro_padrao=0.117, r2=0.10, n_obs=31)
    tabela = portfolio_global._tabela_de_exposicoes([sig, fraco])

    assert tabela.loc[tabela["Fator"] == "Mercado brasileiro", "Significativo"].iloc[0] == "✅ Sim"
    assert tabela.loc[tabela["Fator"] == "Small caps", "Significativo"].iloc[0] == "⚠️ Não"


def test_tabela_de_exposicoes_traduz_o_rotulo_do_fator():
    from core.global_portfolio.factors import Exposicao

    exp = Exposicao(fator="juros_nominais", beta=0.1, erro_padrao=0.2, r2=0.05, n_obs=25)
    tabela = portfolio_global._tabela_de_exposicoes([exp])
    assert tabela["Fator"].iloc[0] == "Juros nominais"


def test_paineis_de_risco_correlacao_e_fatores_sao_chamados_no_render():
    """Regressao: garante que os tres paineis desta fase realmente entram no
    fluxo de render() em vez de ficarem so definidos e nunca chamados —
    mesmo risco que motivou 'Diagnostico precisa de porta de entrada'.
    """
    import inspect
    fonte = inspect.getsource(portfolio_global.render)
    assert "_painel_correlacao(" in fonte
    assert "_painel_fatores(" in fonte
    assert "_painel_risco(" in fonte
    assert "retornos_mensais(" in fonte
    assert "aviso_de_cobertura(" in fonte


def test_render_chama_retornos_mensais_uma_unica_vez():
    """Regra do plano: 'uma unica chamada a retornos_mensais por render'."""
    import inspect
    fonte = inspect.getsource(portfolio_global.render)
    assert fonte.count("retornos_mensais(") == 1


def test_load_allocation_targets_falhando_por_schema_ausente_aciona_a_orientacao(monkeypatch):
    """Ponta a ponta da decisao (sem Streamlit): a falha real que o primeiro
    acesso provoca — load_allocation_targets contra uma tabela que o schema
    049 ainda nao criou — precisa resultar na mensagem de backfill, nao na
    excecao crua.
    """
    def fake_load(*, engine=None, owner_id=None):
        raise ProgrammingError(
            "SELECT 1", {},
            _OrigFake('relation "portfolio_allocation_targets" does not exist', "42P01"),
        )

    monkeypatch.setattr(portfolio_global, "load_allocation_targets", fake_load)
    try:
        portfolio_global.load_allocation_targets()
        assert False, "deveria ter levantado ProgrammingError"
    except Exception as exc:  # noqa: BLE001 - espelha o except da render()
        msg = portfolio_global.mensagem_de_erro_ao_carregar(exc)
    assert msg == portfolio_global.MSG_SEM_SNAPSHOT


def test_o_painel_de_papeis_e_chamado_no_render():
    """Regressao: motor que ninguem consulta e decoracao — mesmo risco que
    'Diagnostico precisa de porta de entrada' ja registrou nesta base."""
    import ast
    import inspect
    import textwrap

    fonte = textwrap.dedent(inspect.getsource(portfolio_global.render))
    arvore = ast.parse(fonte)
    chamadas = {
        n.func.id for n in ast.walk(arvore)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    assert "_painel_papeis" in chamadas


def test_resumo_de_papeis_conta_os_sem_papel_algum():
    from core.global_portfolio.roles import PapelDoAtivo

    entradas = [
        PapelDoAtivo("A", ("renda",), (), (), "x"),
        PapelDoAtivo("B", (), (), (), "y"),
        PapelDoAtivo("C", (), (), (), "z"),
    ]
    resumo = portfolio_global._resumo_de_papeis(entradas)
    assert resumo["sem_papel"] == 2
    assert resumo["por_papel"]["renda"] == 1


def test_resumo_de_papeis_com_lista_vazia_nao_quebra():
    resumo = portfolio_global._resumo_de_papeis([])
    assert resumo["sem_papel"] == 0
    assert resumo["por_papel"] == {}


def test_resumo_de_papeis_inclui_papel_com_zero_ativos():
    """Um papel que nenhum ativo cumpre precisa aparecer com contagem 0 em vez
    de sumir do resumo — sumir esconderia justamente o caso mais informativo
    (na carteira real, 'renda' hoje nao e cumprido por nenhum ativo)."""
    from core.global_portfolio.roles import PapelDoAtivo

    entradas = [PapelDoAtivo("A", ("crescimento",), (), (), "x")]
    resumo = portfolio_global._resumo_de_papeis(entradas)
    assert resumo["por_papel"]["renda"] == 0
    assert resumo["por_papel"]["crescimento"] == 1


def test_card_de_papel_distingue_indeterminado_de_nao_cumpre():
    """Regra de honestidade do painel: 'indeterminado' (sem dado) e 'nao
    cumpre' (regra avaliada e negada) precisam continuar visivelmente
    diferentes — dizer 'nao cumpre' onde o certo e 'nao sabemos' afirmaria algo
    que o dado nao sustenta. A tabela virou card (o expander por ativo custava
    um clique cada), e a distincao tinha que atravessar a mudanca de formato.
    """
    from core.global_portfolio.roles import ROTULOS_PAPEL, Evidencia, PapelDoAtivo
    from design.portfolio_global_cards import card_papel_html

    ev = Evidencia("hedge_cambial", 1.0, 0.0, "Moeda de referencia USD, fora do BRL")
    entrada = PapelDoAtivo(
        symbol="AAPL",
        papeis=("hedge_cambial",),
        evidencias=(ev,),
        indeterminados=("baixa_volatilidade", "diversificacao"),
        justificativa="Hedge cambial — Moeda de referencia USD, fora do BRL",
    )
    html = card_papel_html(entrada)

    assert "AAPL" in html
    # A evidencia numerica acompanha o papel cumprido, nao some no resumo.
    assert "USD" in html
    # Os tres estados aparecem, cada um com seu proprio rotulo.
    assert "Indeterminado:" in html
    assert "Não cumpre:" in html
    assert ROTULOS_PAPEL["baixa_volatilidade"] in html   # indeterminado
    assert ROTULOS_PAPEL["renda"] in html                # nao cumpre
    assert "sem dado suficiente" in html
    # Card CSS sai num bloco so: div aberta num st.markdown e fechada em outro
    # ja produziu moldura vazia neste projeto.
    assert html.count("<div") == html.count("</div>")


def test_card_de_papel_marca_o_ativo_sem_papel_algum():
    """Sem papel identificado e o numero acionavel do painel: o card precisa
    dize-lo, nao apenas deixar de listar papeis."""
    from core.global_portfolio.roles import PapelDoAtivo
    from design.portfolio_global_cards import card_papel_html

    html = card_papel_html(PapelDoAtivo("XPTO3", (), (), (), ""))
    assert "Nenhum papel identificado" in html
    assert html.count("<div") == html.count("</div>")


def _acao(symbol="ADBE", acao="manter", peso_atual=0.05, peso_sugerido=0.03,
         score=-0.4, componentes=None, analisadores=frozenset(),
         custo_estimado=0.0, custo_calibrado=True):
    """Constroi uma `Acao` com defaults sensatos, so para nao repetir os
    nove campos posicionais em cada teste que precisa de uma."""
    from core.global_portfolio.advisor import Acao
    return Acao(
        symbol=symbol, acao=acao, peso_atual=peso_atual, peso_sugerido=peso_sugerido,
        score=score, componentes=componentes or {}, analisadores=analisadores,
        custo_estimado=custo_estimado, custo_calibrado=custo_calibrado,
    )


def test_texto_de_custo_nao_calibrado_nunca_mostra_nan_zero_ou_branco():
    """Task 3 faz calibrado=False sair NaN de proposito -- o painel nao pode
    deixar esse NaN vazar para a tela como 'nan', '0' ou um campo vazio, que
    leria como 'de graca'."""
    import math
    acao = _acao(acao="manter", custo_estimado=math.nan, custo_calibrado=False)
    texto = portfolio_global.texto_de_custo(acao)
    assert texto.strip() != ""
    assert "nan" not in texto.lower()
    assert "calibrado" in texto.lower()


def test_texto_de_custo_de_venda_traz_a_ressalva_de_ir_junto_do_numero():
    """Task 4: custo_venda sempre roda com lucro=0.0 (sem rastreio de base de
    custo) -- o numero mostrado e so friccao de negociacao, e a ressalva
    precisa estar na MESMA string do numero, nao numa nota a parte."""
    acao = _acao(acao="vender", peso_atual=0.05, peso_sugerido=0.0,
                custo_estimado=12.34, custo_calibrado=True)
    texto = portfolio_global.texto_de_custo(acao)
    assert "12,34" in texto
    assert "IR" in texto


def test_texto_de_custo_de_reducao_tambem_traz_a_ressalva_de_ir():
    """'reduzir' tambem e venda parcial -- o custo tambem veio de
    custo_venda com lucro=0.0, entao a mesma ressalva se aplica."""
    acao = _acao(acao="reduzir", peso_atual=0.08, peso_sugerido=0.05,
                custo_estimado=3.21, custo_calibrado=True)
    texto = portfolio_global.texto_de_custo(acao)
    assert "IR" in texto


def test_texto_de_custo_de_compra_nao_menciona_ir():
    """'aumentar' e compra -- custo_compra nunca calcula IR, entao a
    ressalva nao se aplica e nao deve aparecer."""
    acao = _acao(acao="aumentar", peso_atual=0.03, peso_sugerido=0.05,
                custo_estimado=5.0, custo_calibrado=True)
    texto = portfolio_global.texto_de_custo(acao)
    assert "IR" not in texto


def test_texto_de_custo_indeterminado_nao_mostra_zero_como_se_fosse_apurado():
    """Task 4: custo_estimado=0.0 para 'indeterminado' e um placeholder (o
    motor nunca tentou calcular), nao um custo de fato zero -- mostrar
    'R$ 0,00' mentiria por omissao."""
    acao = _acao(acao="indeterminado", score=None, componentes={},
                analisadores=frozenset(), custo_estimado=0.0, custo_calibrado=True)
    texto = portfolio_global.texto_de_custo(acao)
    assert "R$" not in texto


def test_resumo_de_acoes_inclui_toda_categoria_mesmo_com_zero():
    """Mesma razao de _resumo_de_papeis: uma acao que nenhuma recomendacao
    recebeu (ex.: nenhuma venda hoje) e informacao, nao ausencia dela."""
    acoes = [_acao(symbol="A", acao="aumentar")]
    resumo = portfolio_global._resumo_de_acoes(acoes)
    assert resumo["aumentar"] == 1
    assert resumo["vender"] == 0
    assert resumo["indeterminado"] == 0
    assert set(resumo) == {"aumentar", "reduzir", "vender", "manter", "indeterminado"}


def test_texto_de_limiares_do_motor_avisa_que_sao_escolhas_nao_fatos():
    """Mesma ressalva do painel de papel estrategico (_texto_de_limiares),
    copiada de tom e lugar para o motor de movimentacao."""
    texto = portfolio_global._texto_de_limiares_motor()
    baixo = texto.lower()
    assert "não fatos" in baixo or "nao fatos" in baixo
    assert "limite por ativo" in baixo


def test_gerar_recomendacoes_sem_serie_suficiente_devolve_vazio():
    """Sem retornos mensais (classe sem preco, ex.: EUA hoje) o motor nao
    tem como calcular risco/correlacao/fatores -- a view precisa degradar
    para lista vazia, nao propagar excecao nem inventar sinal."""
    df = pd.DataFrame([
        {"asset_class": "b3", "symbol": "A", "sector": "industrials", "country": "BR",
         "weight_global": 1.0, "payload": {}},
    ])
    assert portfolio_global._gerar_recomendacoes(df, pd.DataFrame(), {"A": 1.0}, {}, 0.0) == []


def test_gerar_recomendacoes_com_df_vazio_devolve_vazio():
    assert portfolio_global._gerar_recomendacoes(pd.DataFrame(), pd.DataFrame(), {}, {}, 0.0) == []


def test_gerar_recomendacoes_wiring_produz_analisadores_de_verdade():
    """Regressao do risco 'motor que ninguem consulta e decoracao'
    (mesma classe de defeito que Task 5 provou para core/, aqui provada
    para a COLA da view -- signals.gerar_sinais so recebe contribuicoes/
    pares/papeis/exposicoes se _gerar_recomendacoes de fato passar tudo).

    Carteira sintetica com a mesma estrutura economica de
    tests/test_global_advisor_procedencia.py: GRANDE concentrado (55%,
    acima do limite de 10%) e carregando parte real do fator; PILHA1/PILHA2
    correlacionadas entre si (~0,98) e carregando o mesmo fator dominante.
    """
    import numpy as np

    n = 60
    rng = np.random.default_rng(13)
    idx = pd.date_range("2019-01-31", periods=n, freq="ME")
    mercado_br = rng.normal(0, 0.04, n)
    grande = 0.8 * mercado_br + rng.normal(0, 0.05, n)
    pilha1 = 1.3 * mercado_br + rng.normal(0, 0.005, n)
    pilha2 = 1.1 * mercado_br + rng.normal(0, 0.005, n)
    filler1 = rng.normal(0, 0.09, n)
    filler2 = rng.normal(0, 0.09, n)

    ret = pd.DataFrame({
        "GRANDE": grande, "PILHA1": pilha1, "PILHA2": pilha2,
        "FILLER1": filler1, "FILLER2": filler2,
    }, index=idx)

    df = pd.DataFrame([
        {"asset_class": "b3", "symbol": "GRANDE", "sector": "industrials", "country": "BR",
         "weight_global": 0.55, "payload": {}},
        {"asset_class": "us", "symbol": "PILHA1", "sector": "tech", "country": "US",
         "weight_global": 0.10, "payload": {}},
        {"asset_class": "us", "symbol": "PILHA2", "sector": "tech", "country": "US",
         "weight_global": 0.08, "payload": {}},
        {"asset_class": "fii", "symbol": "FILLER1", "sector": "diversos", "country": "JP",
         "weight_global": 0.09, "payload": {}},
        {"asset_class": "fii", "symbol": "FILLER2", "sector": "saude", "country": "CA",
         "weight_global": 0.18, "payload": {}},
    ])
    pesos = dict(zip(df["symbol"], df["weight_global"]))

    precos_bova = pd.Series((1.0 + mercado_br), index=idx).cumprod() * 100.0

    def _loader_fake(tickers):
        return pd.DataFrame({"BOVA11": precos_bova})

    acoes = portfolio_global._gerar_recomendacoes(
        df, ret, pesos, {}, 1_000_000.0, loader=_loader_fake,
    )

    todos_analisadores: set = set()
    for acao in acoes:
        todos_analisadores |= acao.analisadores
    assert "concentration" in todos_analisadores
    assert "correlation" in todos_analisadores
    assert "factors" in todos_analisadores


def test_painel_de_recomendacoes_e_chamado_no_render():
    """Mesmo risco que 'Diagnostico precisa de porta de entrada' ja
    registrou nesta base: um motor que ninguem chama no render e decoracao."""
    import inspect
    fonte = inspect.getsource(portfolio_global.render)
    assert "_painel_recomendacoes(" in fonte


def test_painel_de_recomendacoes_isola_falha_do_motor_sem_quebrar_a_secao():
    """Mesmo padrao de fronteira de isolamento que
    dashboard_geral._carteira_modelo_us ja usa entre modulos: uma falha do
    motor (_gerar_recomendacoes) nao pode derrubar o resto do Portfolio
    Global."""
    import inspect
    fonte = inspect.getsource(portfolio_global._painel_recomendacoes)
    assert "_gerar_recomendacoes(" in fonte
    assert "except Exception" in fonte


def test_painel_de_recomendacoes_usa_cartoes_css_nunca_informacao_solta():
    """Regra do projeto: metricas sempre em card_metrica, nunca soltas."""
    import inspect
    fonte = inspect.getsource(portfolio_global._painel_recomendacoes)
    assert "card_metrica(" in fonte


def test_painel_de_recomendacoes_exibe_a_ressalva_de_limiares():
    import inspect
    fonte = inspect.getsource(portfolio_global._painel_recomendacoes)
    assert "_texto_de_limiares_motor()" in fonte


def test_painel_de_recomendacoes_conta_e_nomeia_as_nao_calibradas():
    """Ponto 1 do brief: custo nao calibrado precisa ser visivel sem
    precisar abrir cada recomendacao -- um card de contagem e um aviso que
    nomeia os ativos, mesmo padrao de sem_papel_symbols em _painel_papeis."""
    import inspect
    fonte = inspect.getsource(portfolio_global._painel_recomendacoes)
    assert "custo_calibrado" in fonte
    # O aviso nomeando as nao calibradas foi para o log de lacunas.
    assert "tela.portfolio_global.custo_nao_calibrado" in fonte


def _acao_de_teste(**kwargs):
    from core.global_portfolio.advisor import Acao

    base = dict(
        symbol="PETR4", acao="reduzir", peso_atual=0.12, peso_sugerido=0.08,
        score=-0.412, componentes={"concentracao": -0.8, "risco": -0.02},
        analisadores=frozenset({"concentration", "risk"}),
        custo_estimado=31.4, custo_calibrado=True, macro_delta=-2.5,
    )
    base.update(kwargs)
    return Acao(**base)


def test_card_de_recomendacao_abre_o_conteudo_que_estava_atras_do_clique():
    """O expander escondia peso, custo, sinais e analisadores atras de um
    clique por ativo — 41 cliques na carteira real. Tudo isso precisa estar
    no card, aberto."""
    from design.portfolio_global_cards import card_recomendacao_html

    acao = _acao_de_teste()
    html = card_recomendacao_html(acao, "Reduzir", "#F97316", "custo: R$ 31,40")

    assert "PETR4" in html and "Reduzir" in html
    assert "12.00%" in html and "8.00%" in html      # peso atual -> sugerido
    assert "R$ 31,40" in html
    assert "concentracao" in html and "-0.800" in html   # decomposicao do score
    assert "concentration, risk" not in html             # analisadores: so no log
    assert "-2.50/100" in html                           # macro delta
    assert html.count("<div") == html.count("</div>")


def test_card_de_recomendacao_nunca_imprime_o_nan_da_classe_sem_calibracao():
    """`custo_estimado` e math.nan exatamente quando a classe nao tem custo
    calibrado, e `texto_de_custo` existe para interceptar isso ANTES de
    qualquer formatacao. O card recebe o texto pronto justamente para nao
    reabrir esse buraco: formatar o numero aqui imprimiria 'nan' onde a regra
    manda dizer 'nao calibrado'."""
    import math

    from design.portfolio_global_cards import card_recomendacao_html

    acao = _acao_de_teste(custo_estimado=math.nan, custo_calibrado=False)
    texto = portfolio_global.texto_de_custo(acao)
    html = card_recomendacao_html(acao, "Manter", "#9CA3AF", texto)

    assert "nan" not in html.lower()
    assert "não calibrado" in html
    assert "mantida em vez de executada" in html


def test_paineis_por_ativo_nao_escondem_o_conteudo_atras_de_expander():
    """Regressao do pedido de 07/09/2026: um expander por ativo obrigava a
    clicar um por um para ler o painel. Informacao que custa um clique cada
    nao entra em decisao nenhuma — os dois paineis por ativo saem em cards
    abertos."""
    import ast
    import inspect
    import textwrap

    for painel in (portfolio_global._painel_papeis,
                   portfolio_global._painel_recomendacoes):
        arvore = ast.parse(textwrap.dedent(inspect.getsource(painel)))
        # Expander DENTRO de um laco e o padrao que obrigava a clicar um por
        # um. Fora dele ainda e legitimo (o "Contexto macro das carteiras" e
        # um bloco unico, opcional, nao um item por ativo).
        for laco in [n for n in ast.walk(arvore) if isinstance(n, ast.For)]:
            chamadas = {
                getattr(c.func, "attr", None)
                for c in ast.walk(laco) if isinstance(c, ast.Call)
            }
            assert "expander" not in chamadas, (
                f"{painel.__name__} voltou a esconder ativo atras de expander"
            )
    assert "card_papel_html(" in inspect.getsource(portfolio_global._painel_papeis)
    assert "card_recomendacao_html(" in inspect.getsource(
        portfolio_global._painel_recomendacoes)


# ---------------------------------------------------------------------------
# Chat com a LLM sobre o Portfolio Global
# ---------------------------------------------------------------------------


def test_o_chat_e_chamado_no_render_e_e_o_ultimo_painel():
    """Duas regressoes num teste. (1) Motor que ninguem consulta e decoracao
    -- mesmo risco de 'Diagnostico precisa de porta de entrada'. (2) st.chat_input
    toma o foco quando renderiza; no meio da tela ele empurraria a rolagem
    para longe dos paineis (efeito ja anotado em views/fiis.py)."""
    import ast
    import inspect
    import textwrap

    fonte = textwrap.dedent(inspect.getsource(portfolio_global.render))
    arvore = ast.parse(fonte)
    chamadas = [
        n.func.id for n in ast.walk(arvore)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        and n.func.id.startswith("_painel_")
    ]
    assert "_painel_chat" in chamadas
    assert chamadas[-1] == "_painel_chat"


def test_o_chat_le_o_resultado_dos_paineis_em_vez_de_recalcular():
    """O chat precisa ler os MESMOS papeis e recomendacoes que a tela mostrou.
    Recalcular por outro caminho e como o gate que lia o cadastro cru enquanto
    a tela lia a vitrine: diverge em silencio, sem erro em lugar nenhum."""
    import inspect

    fonte = inspect.getsource(portfolio_global.render)
    assert "papeis = _painel_papeis(" in fonte
    assert "acoes = _painel_recomendacoes(" in fonte
    assert "papeis=papeis" in fonte and "acoes=acoes" in fonte

    chat = inspect.getsource(portfolio_global._painel_chat)
    assert "roles.classificar" not in chat
    assert "_gerar_recomendacoes" not in chat
    from core import chat_portfolio_global_fluxo as fluxo_chat

    # O contexto so le o que recebe; quem monta os insumos (a web) e
    # `fluxo_chat.insumos`, com as mesmas funcoes dos paineis (teste abaixo).
    regra = inspect.getsource(fluxo_chat.contexto)
    assert "roles.classificar" not in regra
    assert "gerar_recomendacoes" not in regra


def _insumos_espionados(monkeypatch, *, quebra=()):
    """Troca as funcoes que `fluxo_chat.insumos` chama por espias sinteticas."""
    from types import SimpleNamespace

    from core import chat_portfolio_global_fluxo as fluxo_chat

    df = pd.DataFrame({"symbol": ["AAAA3", "CCCC11"], "weight_global": [0.6, 0.4]})
    ordem: list = []
    bl = SimpleNamespace(disponivel=True)
    macro = SimpleNamespace(impactos={"AAAA3": 0.1})

    def espia(nome, valor):
        def f(*a, **k):
            ordem.append((nome, a, k))
            if nome in quebra:
                raise RuntimeError("falha sintetica")
            return valor
        return f

    monkeypatch.setattr(fluxo_chat.tela, "estado_vazio", lambda s, a: False)
    monkeypatch.setattr(fluxo_chat, "montar_posicoes", espia("posicoes", df))
    monkeypatch.setattr(fluxo_chat, "retornos_mensais", espia("retornos", ("RET", "COB")))
    monkeypatch.setattr(fluxo_chat.correlation, "correlacao_media_por_ativo",
                        espia("correlacao", "CORR"))
    monkeypatch.setattr(fluxo_chat.roles, "classificar", espia("papeis", ["P"]))
    monkeypatch.setattr(fluxo_chat, "ler_restricoes_da_politica", espia("restricoes", "R"))
    monkeypatch.setattr(fluxo_chat.alocacao_bl, "black_litterman_global", espia("bl", bl))
    monkeypatch.setattr(fluxo_chat.rec, "carregar_macro_carteiras", espia("macro", macro))
    monkeypatch.setattr(fluxo_chat, "alvo_do_motor_bl", espia("alvo_bl", {"AAAA3": 1.0}))
    monkeypatch.setattr(fluxo_chat.rec, "gerar_recomendacoes", espia("acoes", ["A"]))
    alocacao = {"targets": {"acoes_br": 1.0}, "total_brl": 500.0, "renda_fixa": 0.2}
    return fluxo_chat, alocacao, ordem, df, bl, macro


def test_insumos_do_chat_seguem_a_ordem_e_as_funcoes_dos_paineis(monkeypatch):
    """A web monta os insumos sem a tela; precisa chamar o mesmo que `render()`:
    uma leitura de retornos, papeis, Black-Litterman com a politica, uma
    leitura macro e o motor com o alvo escolhido."""
    import inspect

    fluxo_chat, alocacao, ordem, df, bl, macro = _insumos_espionados(monkeypatch)
    ins = fluxo_chat.insumos({"b3": "snap"}, alocacao)
    assert [o[0] for o in ordem] == ["posicoes", "retornos", "correlacao", "papeis",
                                     "restricoes", "bl", "macro", "acoes"]
    assert ordem[0][2] == {"total_brl": 500.0}
    assert ordem[4][1] == (0.2,)
    acoes = ordem[-1]
    assert acoes[1] == (df, "RET", {"AAAA3": 0.6, "CCCC11": 0.4}, {"acoes_br": 1.0}, 500.0)
    assert acoes[2] == {"macro_impacts": macro.impactos, "pesos_alvo": None}
    assert ins == {"df": df, "alvos": {"acoes_br": 1.0}, "total_brl": 500.0,
                   "ret": "RET", "cob": "COB", "pesos": {"AAAA3": 0.6, "CCCC11": 0.4},
                   "papeis": ["P"], "acoes": ["A"], "macro": macro, "bl": bl}

    ordem.clear()
    fluxo_chat.insumos({"b3": "snap"}, alocacao, alvo_motor="bl")
    assert "alvo_bl" in [o[0] for o in ordem]
    assert ordem[-1][2]["pesos_alvo"] == {"AAAA3": 1.0}

    # A ordem da tela, para quem mudar uma sem a outra.
    fonte = inspect.getsource(portfolio_global.render)
    posicoes = [fonte.index(t) for t in ("retornos_mensais(", "_painel_papeis(",
                                          "_painel_black_litterman(",
                                          "_carregar_macro_carteiras(",
                                          "_painel_recomendacoes(", "_painel_chat(")]
    assert posicoes == sorted(posicoes)


def test_insumos_do_chat_painel_que_falha_entra_vazio(monkeypatch):
    fluxo_chat, alocacao, _, _, _, _ = _insumos_espionados(
        monkeypatch, quebra=("papeis", "bl", "acoes"))
    ins = fluxo_chat.insumos({"b3": "snap"}, alocacao, alvo_motor="bl")
    assert ins["papeis"] == [] and ins["bl"] is None and ins["acoes"] == []


def test_insumos_do_chat_sem_carteira_devolve_none(monkeypatch):
    from core import chat_portfolio_global_fluxo as fluxo_chat

    monkeypatch.setattr(fluxo_chat.tela, "estado_vazio", lambda s, a: True)
    assert fluxo_chat.insumos({}, {}) is None
    monkeypatch.setattr(fluxo_chat.tela, "estado_vazio", lambda s, a: False)
    monkeypatch.setattr(fluxo_chat, "montar_posicoes", lambda *a, **k: pd.DataFrame())
    assert fluxo_chat.insumos({"b3": "snap"}, {"targets": {}}) is None


def test_paineis_devolvem_lista_vazia_quando_nao_ha_o_que_mostrar():
    """A assinatura passou a devolver valor; os caminhos de saida antecipada
    precisam devolver lista, nunca None -- `list(None)` explodiria no chat."""
    import ast
    import inspect
    import textwrap

    for funcao in (portfolio_global._painel_papeis, portfolio_global._painel_recomendacoes):
        arvore = ast.parse(textwrap.dedent(inspect.getsource(funcao)))
        retornos = [n for n in ast.walk(arvore) if isinstance(n, ast.Return)]
        assert retornos, f"{funcao.__name__} nao devolve nada"
        assert all(n.value is not None for n in retornos), (
            f"{funcao.__name__} tem um 'return' nu que viraria None no chat"
        )


def test_falha_do_provedor_de_llm_nao_derruba_o_portfolio_global():
    """Fronteira de isolamento, mesmo padrao de _painel_recomendacoes."""
    import inspect
    fonte = inspect.getsource(portfolio_global._painel_chat)
    assert "except Exception" in fonte
    # Desde a LLM-A11 a mensagem vem de core.llm_falha: amigavel na tela,
    # detalhe so no log.
    assert "mensagem_falha_llm(exc" in fonte


def test_card_mostra_a_causa_do_indeterminado_quando_ela_e_conhecida():
    from core.global_portfolio.roles import PapelDoAtivo
    from design.portfolio_global_cards import card_papel_html

    entrada = PapelDoAtivo(
        "EW", (), (), ("renda",), "",
        motivos_indeterminado=(("renda", "a vitrine EUA nao publica dividend yield"),),
    )

    html = card_papel_html(entrada)

    assert "dividend yield" in html
    assert "sem dado suficiente" not in html, \
        "com causa conhecida, a frase generica so dilui"


def test_card_mantem_a_frase_generica_para_indeterminado_sem_causa():
    from core.global_portfolio.roles import PapelDoAtivo
    from design.portfolio_global_cards import card_papel_html

    html = card_papel_html(PapelDoAtivo("XPTO3", (), (), ("crescimento",), ""))

    assert "sem dado suficiente" in html


# ---------------------------------------------------------------------------
# Ordem dos paineis por ativo: classe (tipo/origem) e peso, nao alfabeto
# ---------------------------------------------------------------------------

def _quadro_de_posicoes() -> pd.DataFrame:
    """Carteira minima com as tres classes e pesos deliberadamente fora da
    ordem alfabetica — se a ordenacao regredir para o alfabeto, o teste ve."""
    return pd.DataFrame([
        {"symbol": "AAPL", "asset_class": "us", "weight_global": 0.02},
        {"symbol": "ZZZZ3", "asset_class": "b3", "weight_global": 0.30},
        {"symbol": "MXRF11", "asset_class": "fii", "weight_global": 0.10},
        {"symbol": "PETR4", "asset_class": "b3", "weight_global": 0.12},
        {"symbol": "ABEV3", "asset_class": "b3", "weight_global": 0.12},
        {"symbol": "NVDA", "asset_class": "us", "weight_global": 0.34},
    ])


def test_secoes_saem_da_classe_mais_pesada_para_a_mais_leve():
    """Classe e tipo e origem ao mesmo tempo no registry: agrupar por ela e o
    que impede o painel de intercalar acao brasileira, FII e empresa
    americana. A ordem das SECOES e a participacao agregada, nao o alfabeto —
    'b3' viria antes de 'us' por acaso, e 'fii' antes de 'us' tambem."""
    secoes = portfolio_global.secoes_por_classe(_quadro_de_posicoes())
    assert [c for c, _, _ in secoes] == ["b3", "us", "fii"]
    pesos = {c: p for c, p, _ in secoes}
    assert pesos["b3"] == pytest.approx(0.54)
    assert pesos["us"] == pytest.approx(0.36)
    assert pesos["fii"] == pytest.approx(0.10)


def test_dentro_da_classe_a_ordem_e_o_peso_e_o_desempate_e_o_ticker():
    """Peso decrescente responde 'o que importa mais nesta carteira'. Com peso
    igual o desempate e o ticker: ordenacao parcial ja produziu resultado
    diferente para a mesma carteira neste projeto, e um painel que troca de
    ordem entre renderizacoes nao e legivel."""
    secoes = dict((c, sub) for c, _, sub in
                  portfolio_global.secoes_por_classe(_quadro_de_posicoes()))
    assert list(secoes["b3"]["symbol"]) == ["ZZZZ3", "ABEV3", "PETR4"]
    assert list(secoes["us"]["symbol"]) == ["NVDA", "AAPL"]


def test_secoes_por_classe_com_quadro_vazio_devolve_lista_vazia():
    assert portfolio_global.secoes_por_classe(pd.DataFrame()) == []
    assert portfolio_global.secoes_por_classe(None) == []


def test_composicao_e_papel_estrategico_usam_a_mesma_ordenacao():
    """Duas ordens para o mesmo patrimonio na mesma pagina e o que confunde de
    fato: o ativo que aparece em terceiro na Composicao tem que ser o terceiro
    no Papel estrategico. A garantia e as duas chamarem a MESMA funcao."""
    import inspect
    for painel in (portfolio_global._cards_de_ativos_por_classe,
                   portfolio_global._painel_papeis):
        assert "secoes_por_classe(" in inspect.getsource(painel), (
            f"{painel.__name__} voltou a ordenar por conta propria"
        )
    # E o criterio antigo — sem-papel primeiro, depois alfabetico — saiu.
    # (`e.symbol` sozinho nao serve de sonda: ele segue no `sem_papel_symbols`,
    # que nomeia os ativos no aviso e nao tem nada a ver com ordenacao.)
    assert "(bool(e.papeis), e.symbol)" not in inspect.getsource(
        portfolio_global._painel_papeis)


def test_recomendacoes_desempatam_por_peso_dentro_da_mesma_acao():
    """A ordem das acoes segue o fluxo de decisao; o que muda e o desempate.
    Reduzir 12% do patrimonio e reduzir 0,4% apareciam lado a lado com o
    alfabeto decidindo qual vinha primeiro."""
    import inspect

    from core import portfolio_global_recomendacoes as rec
    # A ordem mora no core, a mesma da web; a tela chama a função.
    assert "rec.ordenar_acoes(" in inspect.getsource(portfolio_global._painel_recomendacoes)
    fonte = inspect.getsource(rec.ordenar_acoes)
    assert "-(a.peso_atual or 0.0)" in fonte
    assert "a.symbol" in fonte      # desempate deterministico continua


def test_card_de_papel_diz_a_origem_e_quanto_pesa():
    """Fora da secao da classe, PETR4, MXRF11 e AAPL sao indistinguiveis quanto
    a origem, e nada dizia se o papel vale para 0,4% ou para 12% do
    patrimonio."""
    from core.global_portfolio.roles import PapelDoAtivo
    from design.portfolio_global_cards import card_papel_html

    html = card_papel_html(
        PapelDoAtivo("AAPL", (), (), (), ""),
        classe_label="Empresas Americanas", peso=0.0234,
    )
    assert "Empresas Americanas" in html
    assert "2.34% do patrim" in html
    assert html.count("<div") == html.count("</div>")


def test_peso_ausente_nao_vira_zero_por_cento_no_card():
    """Omitir e diferente de afirmar que a posicao e irrelevante — o card sem
    peso informado nao pode imprimir '0.00% do patrimonio'."""
    from core.global_portfolio.roles import PapelDoAtivo
    from design.portfolio_global_cards import card_papel_html

    html = card_papel_html(PapelDoAtivo("AAPL", (), (), (), ""),
                           classe_label="Empresas Americanas", peso=None)
    assert "Empresas Americanas" in html
    assert "do patrim" not in html
    assert html.count("<div") == html.count("</div>")


def test_cards_por_ativo_saem_em_token_de_tema_e_nao_em_literal():
    """Os cards do Portfolio Global ficavam escuros no tema claro.

    O fundo, a borda e o texto eram literais (``#12151E``, ``#E2E8F0``)
    escritos direto no atributo ``style``. Estilo inline nao e alcancado por
    regra de folha sem ``!important``, e o tema claro nem tinha o seletor —
    o card ficava azul-escuro no meio da pagina branca, com o resto da tela
    ja claro (pedido de 23/09/2026).

    A checagem e sobre a SAIDA, nao sobre a constante: quem inventar um
    literal novo dentro de uma f-string continua sendo pego. Cor literal so
    passa se vier como fallback de um ``var(--app-...)``, que e o que mantem
    o card identico no escuro caso o token falte.
    """
    import re

    from core.global_portfolio import roles
    from design.portfolio_global_cards import card_papel_html, card_recomendacao_html

    entrada = roles.PapelDoAtivo(
        symbol="PETR4", papeis=frozenset(), indeterminados=frozenset(),
        evidencias=(), justificativa="sem dado",
    )
    htmls = [
        card_recomendacao_html(_acao_de_teste(), "Reduzir", "#F97316",
                               "custo: R$ 31,40"),
        card_papel_html(entrada, classe_label="Acoes BR", peso=0.12),
    ]

    # Todo valor de cor do card: `color:`, `background-color:` e a cor que
    # fecha `border...:1px solid <cor>`.
    padrao = re.compile(r"(?:background-)?color:\s*([^;\"]+)|solid\s+(#[0-9A-Fa-f]{3,8}|var\([^)]*\)|rgba?\([^)]*\))")
    for html in htmls:
        valores = [a or b for a, b in padrao.findall(html)]
        assert valores, "nenhuma cor encontrada — o padrao do teste envelheceu"
        for valor in valores:
            assert valor.strip().startswith("var(--app-"), (
                f"cor literal {valor!r} no card: o tema claro nao alcanca "
                "estilo inline, use um token via design.componentes.cor_token"
            )

    # O atalho `background` reescreve `background-image` junto; o projeto ja
    # perdeu os logos da B3 por isso (`memoria: atalho-background-apaga-imagem-inline`).
    for html in htmls:
        assert "background:" not in html


# ---------------------------------------------------------------------------
# Camada macro: uma leitura para o motor, a tela e o chat
# ---------------------------------------------------------------------------


def test_macro_e_lido_uma_vez_e_chega_ao_motor_e_ao_chat():
    """O chat recebia só o macro genérico e via 'macro_data' nas recomendações
    sem o snapshot que as ajustou. Recarregar no chat seria outra leitura --
    a mesma armadilha de 'medir-a-fonte-que-a-decisao-le'."""
    import inspect

    fonte = inspect.getsource(portfolio_global.render)
    assert "macro = _carregar_macro_carteiras(df)" in fonte
    assert fonte.count("macro=macro") == 2
    from core import chat_portfolio_global_fluxo as fluxo_chat

    chat = inspect.getsource(portfolio_global._painel_chat)
    assert "macro=macro" in chat
    assert "_carregar_macro_carteiras" not in chat
    regra = inspect.getsource(fluxo_chat.contexto)
    assert "macro.para_llm()" in regra
    assert "carregar_macro_carteiras" not in regra
    # Na web, quem le e `fluxo_chat.insumos`: uma leitura, a mesma do motor.
    montagem = inspect.getsource(fluxo_chat.insumos)
    assert montagem.count("carregar_macro_carteiras(") == 1
    assert "macro_impacts=macro.impactos" in montagem


def test_falha_do_macro_vira_texto_que_nomeia_a_falha(monkeypatch):
    import core.macro_data.database as macro_db

    def cai():
        raise RuntimeError("arquivo publicado ilegível")

    monkeypatch.setattr(macro_db, "get_macro_source", cai)
    macro = portfolio_global._carregar_macro_carteiras(pd.DataFrame())
    assert macro.impactos == {}
    texto = macro.para_llm()
    assert "arquivo publicado ilegível" in texto and "não trate isso como macro neutro" in texto


def test_macro_carteiras_leva_snapshot_e_limitacoes():
    macro = portfolio_global.MacroCarteiras(
        impactos={"PETR4": 1.0}, textos=("SNAPSHOT B3",), limitacoes=("AAPL: sem comparação",))
    texto = macro.para_llm()
    assert "SNAPSHOT B3" in texto and "limitação: AAPL: sem comparação" in texto

