"""Trimestres errados da B3: zero falso, outra companhia e valor já corrigido.
Números fictícios."""
import uuid

import pytest
from sqlalchemy import create_engine, text

from data_pipeline.market import correcao_trimestral as ct
from data_pipeline.market import ingest as ig
from data_pipeline.market import normalize as nz

CVM = {"AAAA3": 1, "BBBB3": 2, "CCCC3": 1, "BRIT3": 10, "BRST3": 20}


# ── A: zero que quer dizer "não informado" ──────────────────────────────────

def test_lucro_zero_com_receita_e_ausente():
    assert nz._lucro({"totalRevenue": 100, "netIncome": 0}, trimestral=True) is None


def test_lucro_zero_sem_receita_continua_zero():
    assert nz._lucro({"totalRevenue": 0, "netIncome": 0}, trimestral=True) == 0
    assert nz._lucro({"netIncome": 0}, trimestral=True) == 0


def test_lucro_diferente_de_zero_nao_muda():
    assert nz._lucro({"totalRevenue": 100, "netIncome": -7}, trimestral=True) == -7


def test_zero_do_ano_fica_e_o_do_trimestre_vira_ausente():
    linha = {"endDate": "2015-12-31", "totalRevenue": 100, "netIncome": 0}
    linhas = nz.income_rows({
        "symbol": "AAAA3",
        "incomeStatementHistory": [dict(linha)],
        "incomeStatementHistoryQuarterly": [dict(linha)],
    })
    assert {r["period"]: r["net_income"] for r in linhas} == {
        "annual": 0, "quarterly": None}


def test_trimestre_com_netincome_zero_nao_usa_operacoes_continuadas():
    it = {"totalRevenue": 100, "netIncome": 0, "netIncomeFromContinuingOps": 77}
    assert nz._lucro(it, trimestral=True) is None
    assert nz._lucro(it) == 77                      # no ano nada muda


def test_trimestre_sem_netincome_segue_usando_operacoes_continuadas():
    it = {"totalRevenue": 100, "netIncome": None, "netIncomeFromContinuingOps": 77}
    assert nz._lucro(it, trimestral=True) == 77


# ── B: a brapi devolveu outra companhia ─────────────────────────────────────

@pytest.mark.parametrize("tk,sym,novo,esperado", [
    ("AAAA3", "BBBB3", None, True),
    ("AAAA3", "CCCC3", None, False),      # mesmo registro
    ("AAAA3", "BBBB3", "BBBB3", False),   # troca provada
    ("AAAA3", "ZZZZ3", None, False),      # registro desconhecido: não afirma
    ("AAAA3", None, None, False),
    ("BRIT3", "BRST3", None, False),      # mesma série, registro novo
])
def test_companhia_alheia(tk, sym, novo, esperado):
    assert ct.companhia_alheia(tk, sym, novo, CVM) is esperado


# ── C: o trimestre conferido na CVM não volta atrás ─────────────────────────

def _linha(lucro, period="quarterly"):
    return {"ticker": "AAAA3", "period": period, "year": 2020, "quarter": 3,
            "revenue": 100, "net_income": lucro}


@pytest.mark.parametrize("chega", [50, 60, 0, None, 42])
def test_vale_o_oficial_qualquer_que_seja_o_numero_da_brapi(chega):
    linhas = [_linha(chega)]
    ct.corrigir_lucros(linhas, {("AAAA3", 2020, 3): {"errado": 50, "oficial": 42}})
    assert linhas[0]["net_income"] == 42


@pytest.mark.parametrize("chega,oficial", [(0, None), (None, 0)])
def test_ausente_e_zero_nao_sao_o_mesmo_oficial(chega, oficial):
    linhas = [_linha(chega)]
    ct.corrigir_lucros(linhas, {("AAAA3", 2020, 3): {"errado": 50, "oficial": oficial}})
    assert linhas[0]["net_income"] == oficial
    assert (linhas[0]["net_income"] is None) == (oficial is None)


def test_numero_novo_da_brapi_e_avisado(caplog):
    c = {("AAAA3", 2020, 3): {"errado": 50, "oficial": 42}}
    ct.corrigir_lucros([_linha(50), _linha(42)], c)
    assert not caplog.records
    ct.corrigir_lucros([_linha(60)], c)
    assert "AAAA3 2020T3" in caplog.text


@pytest.mark.parametrize("tri_da_correcao,ano,trimestre", [(3, 50, 42), (0, 42, 50)])
def test_correcao_do_ano_e_a_do_trimestre_nao_se_misturam(tri_da_correcao, ano, trimestre):
    linhas = [{**_linha(50, "annual"), "quarter": 0}, _linha(50)]
    ct.corrigir_lucros(linhas, {("AAAA3", 2020, tri_da_correcao):
                                {"errado": 50, "oficial": 42}})
    assert [r["net_income"] for r in linhas] == [ano, trimestre]


# ── os três caminhos de escrita passam pela mesma regra ─────────────────────

class _Result:
    def __init__(self, rows=None):
        self._rows = rows or []

    def fetchall(self):
        return self._rows

    def scalar(self):
        return None


class _Conn:
    def __init__(self, payloads):
        self.payloads = payloads

    def execute(self, clause, params=None):
        sql = str(clause)
        if "brapi_raw_payloads" in sql and "defaultKeyStatistics" not in sql:
            return _Result(self.payloads)
        return _Result()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Engine:
    def __init__(self, conn):
        self._c = conn

    def connect(self):
        return self._c

    begin = connect


def _data(sym, period="quarterly"):
    base = {"ticker": sym, "period": period, "year": 2020,
            "quarter": 3 if period == "quarterly" else 0}
    return {"companies": [{"codigo_cvm": None, "name": "X"}], "assets": [{"ticker": sym}],
            "historical_prices": [], "dividends": [], "calculated_metrics": [],
            "income_statements": [{**base, "revenue": 100, "net_income": 50}],
            "balance_sheets": [dict(base)], "cash_flow_statements": [dict(base)]}


_CORRECOES = {("AAAA3", 2020, 3): {"errado": 50, "oficial": 42}}


def _rodar(monkeypatch, caminho, sym, correcoes=_CORRECOES, erros=0,
           period="quarterly"):
    quote = {"symbol": sym}
    linha = (("AAAA3", "AAAA3", 9, quote) if caminho == "demonstracoes"
             else ("AAAA3", 9, {"results": [quote]}))
    engine = _Engine(_Conn([linha]))
    gravado = {}

    def _upsert(c, t, rows):
        gravado.setdefault(t, []).extend(rows or [])
        return len(rows or [])
    monkeypatch.setattr(ig, "_engine", lambda: engine)
    monkeypatch.setattr(ig, "_carregar_trocas", lambda e: {})
    monkeypatch.setattr(ig.correcao, "carregar", lambda e: correcoes)
    monkeypatch.setattr(ig.nz, "normalize_all", lambda q, composicao=None: _data(sym, period))
    monkeypatch.setattr(ig.repo, "upsert", _upsert)
    monkeypatch.setattr(ig.repo, "upsert_company", lambda *a, **k: 1, raising=False)
    monkeypatch.setattr(ig.repo, "save_raw_payload", lambda *a, **k: 9)
    monkeypatch.setattr(ig.repo, "log_quality", lambda *a, **k: None)
    monkeypatch.setattr(ig.repo, "reset_db_cols_cache", lambda: None)
    monkeypatch.setattr(ig.repo, "schema_exists", lambda c: True)
    monkeypatch.setattr(ig.repo, "load_cvm_to_ticker", lambda c: dict(CVM))
    if caminho == "ingest":
        monkeypatch.setattr(ig.brapi, "fetch_quote", lambda *a, **k: quote, raising=False)
        ig.ingest_ticker(engine, "AAAA3", range_="1mo", full=False, cvm_map=dict(CVM),
                         prog=ig._new_progress(), trocas={}, correcoes=correcoes)
    elif caminho == "renormalize":
        prog = ig.renormalize()
        assert prog["erros"] == erros
    else:
        prog = ig.renormalize_demonstracoes()
        assert prog["erros"] == erros
    return gravado


CAMINHOS = ["ingest", "renormalize", "demonstracoes"]


@pytest.mark.parametrize("caminho", CAMINHOS)
def test_outra_companhia_nao_grava_demonstracao(monkeypatch, caminho):
    g = _rodar(monkeypatch, caminho, "BBBB3")
    for t in ("income_statements", "balance_sheets", "cash_flow_statements"):
        assert g.get(t, []) == []


@pytest.mark.parametrize("caminho", CAMINHOS)
def test_valor_corrigido_sobrevive_a_regravacao(monkeypatch, caminho):
    g = _rodar(monkeypatch, caminho, "AAAA3")
    assert [r["net_income"] for r in g["income_statements"]] == [42]


@pytest.mark.parametrize("caminho", CAMINHOS)
def test_lucro_anual_corrigido_sobrevive_a_regravacao(monkeypatch, caminho):
    g = _rodar(monkeypatch, caminho, "AAAA3", period="annual",
               correcoes={("AAAA3", 2020, 0): {"errado": 50, "oficial": 42}})
    assert [r["net_income"] for r in g["income_statements"]] == [42]


def test_falha_ao_ler_as_correcoes_nao_e_ausencia_de_correcao():
    class _Fora:
        def connect(self):
            raise RuntimeError("banco fora do ar")
    assert ct.carregar(_Fora()) is ct.NAO_CARREGADAS


@pytest.mark.parametrize("caminho", CAMINHOS)
def test_sem_ler_as_correcoes_nenhuma_demonstracao_e_gravada(monkeypatch, caminho):
    g = _rodar(monkeypatch, caminho, "AAAA3", ct.NAO_CARREGADAS, erros=-1)
    for t in ("income_statements", "balance_sheets", "cash_flow_statements"):
        assert g.get(t, []) == []


# ── aplicar e reverter, num banco descartável ───────────────────────────────

@pytest.fixture
def banco():
    try:
        from scripts.publish_fii_selection_from_local import _warehouse_url
        url = _warehouse_url()
        adm = create_engine(url, isolation_level="AUTOCOMMIT")
        nome = f"teste_correcao_{uuid.uuid4().hex[:10]}"
        with adm.connect() as c:
            c.execute(text(f'CREATE DATABASE "{nome}"'))
    except Exception as erro:  # noqa: BLE001
        pytest.skip(f"sem armazém local ({erro})")
    eng = create_engine(url.rsplit("/", 1)[0] + f"/{nome}")
    with eng.begin() as c:
        c.exec_driver_sql("""CREATE SCHEMA market;
            CREATE TABLE market.income_statements (id bigserial PRIMARY KEY,
              ticker text, period text, year int, quarter int, revenue numeric,
              gross_profit numeric, ebit numeric, ebitda numeric, net_income numeric,
              eps numeric, raw_payload_id bigint, updated_at timestamptz);
            INSERT INTO market.income_statements
              (ticker, period, year, quarter, revenue, net_income, raw_payload_id)
            VALUES ('AAAA3','quarterly',2020,3,100.25,50.75,7),
                   ('AAAA3','quarterly',2020,4,100,0,7);
            CREATE TABLE market.balance_sheets (id bigserial PRIMARY KEY,
              ticker text, period text, year int, quarter int, total_assets numeric,
              equity numeric, cash numeric, raw_payload_id bigint,
              updated_at timestamptz);
            CREATE TABLE market.cash_flow_statements (id bigserial PRIMARY KEY,
              ticker text, period text, year int, quarter int,
              operating_cash_flow numeric, capex numeric, raw_payload_id bigint,
              updated_at timestamptz);""")
    try:
        yield eng
    finally:
        eng.dispose()
        with adm.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)'))
        adm.dispose()


def _item(id_, q, errado, novo, motivo=ct.MOTIVO_LUCRO):
    return {"id": id_, "ticker": "AAAA3", "year": 2020, "quarter": q,
            "errado": errado, "motivo": motivo, "escopo": "con", "novo": novo}


def _lucros(eng):
    with eng.connect() as c:
        return [None if r[0] is None else float(r[0]) for r in c.execute(text(
            "SELECT net_income FROM market.income_statements ORDER BY id"))]


def test_aplica_carrega_e_reverte(banco):
    assert ct.carregar(banco) == {}
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "l1", [_item(1, 3, 50.75, {"net_income": 42.5}),
                             _item(2, 4, 0, {"net_income": None, "revenue": None},
                                   ct.MOTIVO_ALHEIA)])
    assert _lucros(banco) == [42.5, None]
    corr = ct.carregar(banco)          # a de outra companhia não vira correção
    assert list(corr) == [("AAAA3", 2020, 3)]
    assert float(corr[("AAAA3", 2020, 3)]["oficial"]) == 42.5
    with banco.begin() as c:
        # a ingestão trouxe um número novo depois da correção: não se perde
        c.execute(text("UPDATE market.income_statements SET net_income = 43 WHERE id = 1"))
        assert ct.reverter(c, "l1") == {"linhas": 2, "colunas": 2, "mantidas": 1}
    assert _lucros(banco) == [43, 0]
    assert ct.carregar(banco) == {}
    with pytest.raises(ValueError), banco.begin() as c:
        ct.reverter(c, "l1")


def test_linha_que_mudou_desde_a_medicao_aborta_o_lote_inteiro(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
    with pytest.raises(ValueError), banco.begin() as c:
        ct.aplicar(c, "l1", [_item(1, 3, 50.75, {"net_income": 1}),
                             _item(2, 4, 999, {"net_income": 1})])
    assert _lucros(banco) == [50.75, 0]


def _anuais(eng):
    with eng.begin() as c:
        ct.criar_tabela(c)
        c.exec_driver_sql("""
            INSERT INTO market.income_statements
              (ticker, period, year, quarter, revenue, net_income, raw_payload_id)
              VALUES ('AAAA3','annual',2020,0,900,90,7);
            INSERT INTO market.balance_sheets
              (ticker, period, year, quarter, total_assets, equity, cash, raw_payload_id)
              VALUES ('AAAA3','annual',2020,0,5000,2000,30,7);
            INSERT INTO market.cash_flow_statements
              (ticker, period, year, quarter, operating_cash_flow, capex, raw_payload_id)
              VALUES ('AAAA3','annual',2020,0,300,-20,7);""")


def _tudo(eng):
    with eng.connect() as c:
        return [[tuple(r) for r in c.execute(text(
            f"SELECT (to_jsonb(s) - 'updated_at')::text FROM market.{t} s ORDER BY id"))]
            for t in ct.CAMPOS]


def test_ano_das_tres_demonstracoes_aplica_e_volta(banco):
    _anuais(banco)
    antes = _tudo(banco)
    alheia = ct.MOTIVO_ALHEIA
    linhas = [
        _item(3, 0, 90, {"net_income": 9, "revenue": 80, "raw_payload_id": None}, alheia),
        {**_item(1, 0, 5000, {"total_assets": 700, "cash": None}, alheia),
         "tabela": "balance_sheets"},
        {**_item(1, 0, 300, {"operating_cash_flow": None, "capex": None}, alheia),
         "tabela": "cash_flow_statements"}]
    with banco.begin() as c:
        ct.aplicar(c, "anual", linhas)
        assert c.execute(text("SELECT total_assets, equity, cash "
                              "FROM market.balance_sheets")).one() == (700, 2000, None)
        assert c.execute(text("SELECT operating_cash_flow, capex "
                              "FROM market.cash_flow_statements")).one() == (None, None)
    assert _lucros(banco) == [50.75, 0, 9]
    assert ct.carregar(banco) == {}
    with banco.begin() as c:
        assert ct.reverter(c, "anual") == {"linhas": 3, "colunas": 7, "mantidas": 0}
    assert _tudo(banco) == antes


def test_lucro_anual_aplicado_e_repetido_na_carga_ate_reverter(banco):
    _anuais(banco)
    with banco.begin() as c:
        ct.aplicar(c, "ano", [_item(3, 0, 90, {"net_income": 9})])
    linha = {**_linha(90, "annual"), "quarter": 0}
    ct.corrigir_lucros([linha], ct.carregar(banco))
    assert linha["net_income"] == 9
    with banco.begin() as c:
        ct.reverter(c, "ano")
    linha["net_income"] = 90
    assert ct.corrigir_lucros([linha], ct.carregar(banco)) == 0


@pytest.mark.parametrize("troca", [
    {"tabela": "balance_sheets", "errado": 5000, "id": 1, "novo": {"total_assets": 7}},
    {"novo": {"revenue": 80}}])
def test_correcao_de_lucro_sem_lucro_e_recusada(banco, troca):
    """A carga repetiria como lucro um número que não é, ou o apagaria."""
    _anuais(banco)
    item = {**_item(3, 0, 90, {"net_income": 9}), **troca}
    with pytest.raises(ValueError, match="exige net_income"), banco.begin() as c:
        ct.aplicar(c, "x", [item])


def test_mesmo_id_em_outra_demonstracao_nao_cobre_o_lote(banco):
    _anuais(banco)
    with banco.begin() as c:
        ct.aplicar(c, "a", [_item(1, 3, 50.75, {"raw_payload_id": None},
                                  ct.MOTIVO_ALHEIA)])
        ct.aplicar(c, "b", [{**_item(1, 0, 5000, {"raw_payload_id": None}, ct.MOTIVO_ALHEIA),
                             "tabela": "balance_sheets"}])
        ct.reverter(c, "a")
        assert c.execute(text("SELECT raw_payload_id FROM market.balance_sheets")
                         ).scalar() is None
        # some só a linha do balanço: a do resultado, de mesmo id, não a encobre
        c.exec_driver_sql("DELETE FROM market.balance_sheets")
    with pytest.raises(ValueError, match="não existem mais"), banco.begin() as c:
        ct.reverter(c, "b")


@pytest.mark.parametrize("troca", [
    {"tabela": "prices_daily"}, {"novo": {"revenue": 1}, "tabela": "balance_sheets"},
    {"quarter": 1, "tabela": "balance_sheets"}])
def test_item_que_nao_casa_com_a_demonstracao_e_recusado(banco, troca):
    _anuais(banco)
    with pytest.raises(ValueError), banco.begin() as c:
        ct.aplicar(c, "x", [{**_item(1, 0, 5000, {"total_assets": 1},
                                         ct.MOTIVO_ALHEIA), **troca}])


def test_lote_gravado_antes_da_coluna_tabela_ainda_reverte(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "a", [_item(1, 3, 50.75, {"net_income": 42})])
        c.exec_driver_sql(f"ALTER TABLE {ct.TABELA} DROP COLUMN tabela")
        ct.reverter(c, "a")
    assert _lucros(banco) == [50.75, 0]


def test_reverter_lote_coberto_por_outro_mais_novo_e_recusado(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "a", [_item(1, 3, 50.75, {"net_income": 42})])
        ct.aplicar(c, "b", [_item(1, 3, 42, {"net_income": 40})])
    with pytest.raises(ValueError, match="b"), banco.begin() as c:
        ct.reverter(c, "a")
    assert _lucros(banco) == [40, 0]
    for lote in ("b", "a"):
        with banco.begin() as c:
            ct.reverter(c, lote)
    assert _lucros(banco) == [50.75, 0]


def test_reverter_lote_antigo_sem_sobreposicao_continua_livre(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "a", [_item(1, 3, 50.75, {"net_income": 42})])
        ct.aplicar(c, "b", [_item(2, 4, 0, {"net_income": 5})])
        ct.reverter(c, "a")
    assert _lucros(banco) == [50.75, 5]


def test_reverter_recusa_lote_cuja_linha_a_troca_de_codigo_apagou(banco):
    """Dois códigos com o mesmo trimestre: a unificação apaga a linha do antigo,
    que é a corrigida. Desfazer a correção ali não tocaria linha nenhuma."""
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "a", [_item(1, 3, 50.75, {"net_income": 42})])
        c.exec_driver_sql("""INSERT INTO market.income_statements
            (ticker, period, year, quarter, revenue, net_income, raw_payload_id)
            VALUES ('BBBB3','quarterly',2020,3,100.25,42,8)""")
        c.exec_driver_sql("CREATE TABLE guardada AS "
                          "SELECT * FROM market.income_statements WHERE id = 1")
        c.exec_driver_sql("DELETE FROM market.income_statements WHERE id = 1")
    with pytest.raises(ValueError, match="AAAA3 2020T3"):
        with banco.begin() as c:
            ct.reverter(c, "a")
    assert _oficial(banco, "AAAA3") == 42  # o lote segue em vigor
    # desfeita a troca de código, a linha volta com o mesmo id e a reversão vale
    with banco.begin() as c:
        c.exec_driver_sql("INSERT INTO market.income_statements SELECT * FROM guardada")
        ct.reverter(c, "a")
    assert _lucros(banco)[0] == 50.75


# ── D: a correção acompanha a companhia na troca de código ──────────────────

def _trocas(c, *pares):
    from data_pipeline.market.troca_codigo import MOTIVO_TROCA
    c.exec_driver_sql("CREATE TABLE IF NOT EXISTS market.ticker_alias "
                      "(brapi_symbol text, b3_ticker text, motivo text)")
    for antigo, novo in pares:
        c.execute(text("INSERT INTO market.ticker_alias VALUES (:a, :n, :m)"),
                  {"a": antigo, "n": novo, "m": MOTIVO_TROCA})


def _oficial(eng, tk):
    c = ct.carregar(eng).get((tk, 2020, 3))
    return None if c is None else float(c["oficial"])


def test_correcao_vale_no_codigo_atual_mesmo_em_cadeia_e_desfaz_com_a_troca(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "l1", [_item(1, 3, 50.75, {"net_income": 42})])
        _trocas(c, ("AAAA3", "BBBB3"), ("BBBB3", "CCCC3"))
        c.execute(text("UPDATE market.income_statements SET ticker = 'CCCC3'"))
    assert _oficial(banco, "CCCC3") == 42
    assert _oficial(banco, "AAAA3") == 42
    with banco.begin() as c:
        c.execute(text("DELETE FROM market.ticker_alias"))
    assert _oficial(banco, "CCCC3") is None
    assert _oficial(banco, "AAAA3") == 42


def test_correcao_do_proprio_codigo_atual_prevalece(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
        # a do código atual é a mais antiga: quem decide não é a ordem
        c.execute(text("INSERT INTO market.income_statements (ticker, period, year, "
                       "quarter, net_income) VALUES ('BBBB3','quarterly',2020,3,9)"))
        ct.aplicar(c, "l1", [{**_item(3, 3, 9, {"net_income": 8}), "ticker": "BBBB3"}])
        ct.aplicar(c, "l2", [_item(1, 3, 50.75, {"net_income": 42})])
        _trocas(c, ("AAAA3", "BBBB3"))
    assert _oficial(banco, "BBBB3") == 8


def test_entre_codigos_antigos_vale_a_correcao_mais_recente(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "l1", [_item(1, 3, 50.75, {"net_income": 42})])
        c.execute(text("UPDATE market.income_statements SET ticker = 'BBBB3'"))
        ct.aplicar(c, "l2", [{**_item(1, 3, 42, {"net_income": 40}), "ticker": "BBBB3"}])
        c.execute(text("UPDATE market.income_statements SET ticker = 'CCCC3'"))
        _trocas(c, ("AAAA3", "BBBB3"), ("BBBB3", "CCCC3"))
    assert _oficial(banco, "CCCC3") == 40
    # desfeita a segunda, volta a valer a primeira
    with banco.begin() as c:
        c.execute(text("UPDATE market.correcao_trimestral SET revertido_em = "
                       "CURRENT_TIMESTAMP WHERE lote = 'l2'"))
    assert _oficial(banco, "CCCC3") == 42


def test_falha_ao_ler_as_trocas_tambem_impede_a_gravacao(banco):
    with banco.begin() as c:
        ct.criar_tabela(c)
        ct.aplicar(c, "l1", [_item(1, 3, 50.75, {"net_income": 42})])
        c.exec_driver_sql("CREATE TABLE market.ticker_alias (outra_coluna text)")
    assert ct.carregar(banco) is ct.NAO_CARREGADAS


@pytest.mark.parametrize("extra,esperado", [
    ({}, 42), ({("BBBB3", 2020, 3): {"errado": 50, "oficial": 8}}, 8)])
def test_troca_ainda_pendente_usa_a_correcao_do_codigo_antigo(extra, esperado):
    correcoes = {**_CORRECOES, **extra}
    antes = dict(correcoes)
    linha = {**_linha(50), "ticker": "BBBB3"}      # já reetiquetada
    ct.preparar({"income_statements": [linha]}, "AAAA3", "BBBB3", "BBBB3",
                CVM, correcoes)
    assert linha["net_income"] == esperado
    assert correcoes == antes


# ── E: sem as correções, ninguém declara o trabalho concluído ───────────────

def _sem_correcoes(monkeypatch):
    chamados = {"ingest": [], "marcados": []}
    monkeypatch.setattr(ig, "_engine", lambda: _Engine(_Conn([])))
    monkeypatch.setattr(ig, "_carregar_trocas", lambda e: {})
    monkeypatch.setattr(ig.correcao, "carregar", lambda e: ct.NAO_CARREGADAS)
    monkeypatch.setattr(ig.repo, "reset_db_cols_cache", lambda: None)
    monkeypatch.setattr(ig.repo, "schema_exists", lambda c: True)
    monkeypatch.setattr(ig.repo, "load_cvm_to_ticker", lambda c: {})
    monkeypatch.setattr(ig, "_ensure_bootstrap_state", lambda c: None)
    monkeypatch.setattr(ig, "_bootstrap_done", lambda c: set())
    monkeypatch.setattr(ig, "_carteira_tickers", lambda c: set())
    monkeypatch.setattr(ig.sched, "sleep_jittered", lambda **k: None)
    monkeypatch.setattr(ig, "_mark_bootstrap",
                        lambda e, tk, *a: chamados["marcados"].append(tk))
    monkeypatch.setattr(ig, "ingest_ticker",
                        lambda e, tk, **k: chamados["ingest"].append(tk))
    return chamados


def test_bootstrap_sem_correcoes_deixa_os_tickers_pendentes(monkeypatch):
    chamados = _sem_correcoes(monkeypatch)
    prog = ig.bootstrap(["AAAA3"])
    assert chamados == {"ingest": [], "marcados": []}
    assert prog["erros"] == -1 and prog["restantes"] is None


def test_rotina_sem_correcoes_grava_o_resto_e_sai_com_erro(monkeypatch):
    chamados = _sem_correcoes(monkeypatch)
    prog = ig._run(_Engine(_Conn([])), ["AAAA3"], range_="1mo", full=False,
                   batch_label="teste", delay=0)
    assert chamados["ingest"] == ["AAAA3"]
    assert prog["erros"] == -1


def test_validacao_sem_correcoes_nao_diz_que_gravou(monkeypatch):
    chamados = _sem_correcoes(monkeypatch)
    monkeypatch.setattr(ig.brapi, "fetch_quote_full", lambda t: {"symbol": t})
    monkeypatch.setattr(ig.nz, "normalize_all", lambda q: {k: [] for k in (
        "companies", "historical_prices", "income_statements", "balance_sheets",
        "cash_flow_statements", "dividends", "calculated_metrics")})
    monkeypatch.setattr(ig.repo, "market_table_stats", lambda c: {})
    report = ig.validate(["AAAA3"], persist=True)
    assert chamados["ingest"] == []
    assert report["persistido"] is False and report["erro"]
