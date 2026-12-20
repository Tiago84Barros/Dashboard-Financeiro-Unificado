"""Versão congelada e leitor único, sem banco (engine falso)."""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from core.base_validada import inventario
from core.base_validada import versao as V


@pytest.fixture
def pasta(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "DIR_VERSOES", tmp_path / "versoes")
    monkeypatch.setattr(V, "ARQ_VIGENTE", tmp_path / "VIGENTE")
    return tmp_path


CHECK_OK = [{"nome": "a", "status": "passou", "resumo": "ok"}]
TABELAS = {"market.historical_prices": {"fisica": "market.historical_prices",
                                        "filtro": "\"date\" <= DATE '2026-12-01'",
                                        "linhas": 10, "soma": "123"}}


def _gravar(nome="base_2026-12-01"):
    m = V.montar_manifesto(nome, date(2026, 12, 1), TABELAS, CHECK_OK, {})
    V.gravar(m)
    return m


def test_filtro_com_corte_e_exclusoes_escapadas():
    spec = inventario.POR_NOME["market.historical_prices"]
    f = V.filtro_de(spec, date(2026, 12, 1), [{"chave": "AB'C3"}, {"chave": "XPTO3"}])
    assert f == "\"date\" < DATE '2026-12-01' + 1 AND \"ticker\" NOT IN ('AB''C3', 'XPTO3')"


def test_filtro_tira_so_o_dia_e_ignora_a_quebra():
    spec = inventario.POR_NOME["market_us.prices_daily"]
    excl = [{"chave": "AAA", "data": "2020-03-02", "acao": "tirar", "motivo": "x"},
            {"chave": "B'B", "data": "2021-01-04", "acao": "tirar", "motivo": "x"},
            {"chave": "CCC", "data": "2022-05-05", "acao": "quebra", "motivo": "x"}]
    f = V.filtro_de(spec, date(2026, 12, 1), excl)
    assert f == ("\"date\" < DATE '2026-12-01' + 1 AND NOT ((\"symbol\", \"date\"::date) IN "
                 "(VALUES ('AAA', DATE '2020-03-02'), ('B''B', DATE '2021-01-04')))")
    assert "CCC" not in f


def test_dia_de_ativo_inteiro_excluido_nao_se_repete():
    spec = inventario.POR_NOME["market_us.prices_daily"]
    f = V.filtro_de(spec, date(2026, 12, 1), [
        {"chave": "AAA", "motivo": "x"},
        {"chave": "AAA", "data": "2020-03-02", "acao": "tirar", "motivo": "x"}])
    assert "VALUES" not in f and "NOT IN ('AAA')" in f


def test_filtro_em_memoria_igual_ao_sql():
    """O que o filtro SQL deixa é o que o mesmo critério deixa em memória."""
    import sqlite3
    spec = inventario.POR_NOME["market_us.prices_daily"]
    df = pd.DataFrame({"symbol": ["AAA"] * 3 + ["BBB"] * 3,
                       "date": ["2020-03-02", "2020-03-03", "2020-03-04"] * 2,
                       "close": [1.0, 50.0, 1.1, 2.0, 2.1, 2.2]})
    excl = [{"chave": "AAA", "data": "2020-03-03", "acao": "tirar", "motivo": "x"}]
    f = V.filtro_de(spec, date(2026, 12, 1), excl)
    # sqlite não tem DATE 'x' nem ::date; o resto da sintaxe é o mesmo
    f_sqlite = f.replace("DATE ", "").replace('::date', "")
    con = sqlite3.connect(":memory:")
    df.to_sql("t", con, index=False)
    lido = pd.read_sql(f"select * from t where {f_sqlite}", con)
    assert list(zip(lido["symbol"], lido["date"])) == [
        ("AAA", "2020-03-02"), ("AAA", "2020-03-04"),
        ("BBB", "2020-03-02"), ("BBB", "2020-03-03"), ("BBB", "2020-03-04")]


def test_retorno_sem_quebra():
    df = pd.DataFrame({"t": ["A"] * 4 + ["B"] * 2,
                       "d": pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03",
                                            "2020-01-06", "2020-01-01", "2020-01-02"]),
                       "p": [10.0, 11.0, 1.1, 1.2, 5.0, 5.5]})
    q = V.quebras_de([{"chave": "A", "data": "2020-01-03", "acao": "quebra", "motivo": "x"},
                      {"chave": "A", "data": "2020-01-02", "acao": "tirar", "motivo": "x"}])
    r = V.retorno_sem_quebra(df, q, chave="t", data="d", preco="p")
    assert r.isna().tolist() == [True, False, True, False, True, False]
    assert round(r.iloc[3], 6) == round(1.2 / 1.1 - 1, 6)


def test_leitor_expoe_as_quebras(pasta, monkeypatch):
    m = V.montar_manifesto("base_2026-12-01", date(2026, 12, 1), TABELAS, CHECK_OK,
                           {"market.historical_prices": [
                               {"chave": "X", "data": "2020-01-03", "acao": "quebra",
                                "motivo": "m"}]})
    V.gravar(m)
    base, _ = _leitor(monkeypatch, (10, "123"))
    q = base.quebras("market.historical_prices")
    assert q.to_dict("records") == [{"chave": "X", "data": pd.Timestamp("2020-01-03")}]


def test_filtro_sem_chave_de_ativo_ignora_exclusoes():
    spec = inventario.POR_NOME["public.info_economica_mensal"]
    assert "NOT IN" not in V.filtro_de(spec, date(2026, 12, 1), [{"chave": "x"}])


def test_checagem_reprovada_bloqueia_o_congelamento():
    chk = CHECK_OK + [{"nome": "b", "status": "reprovou", "resumo": "x"}]
    with pytest.raises(V.BaseNaoValidada, match="b"):
        V.montar_manifesto("base_2026-12-01", date(2026, 12, 1), TABELAS, chk, {})
    m = V.montar_manifesto("base_2026-12-01", date(2026, 12, 1), TABELAS, chk, {},
                           aceites={"b": "avaliado pelo Tiago"})
    assert m["aceites"] == {"b": "avaliado pelo Tiago"}


def test_inconclusivo_tambem_bloqueia():
    chk = [{"nome": "c", "status": "inconclusivo", "resumo": "x"}]
    with pytest.raises(V.BaseNaoValidada):
        V.montar_manifesto("base_2026-12-01", date(2026, 12, 1), TABELAS, chk, {})


def test_nome_invalido_recusado():
    with pytest.raises(ValueError):
        V.caminho("../fora")


def test_sem_versao_aprovada_o_estudo_falha(pasta):
    with pytest.raises(V.BaseNaoValidada, match="validar_base.py"):
        V.carregar()


def test_versao_nao_se_regrava(pasta):
    m = _gravar()
    assert V.carregar()["nome"] == "base_2026-12-01"
    with pytest.raises(V.BaseNaoValidada, match="já existe"):
        V.gravar(m)


class _Con:
    def __init__(self, log):
        self.log = log

    def execution_options(self, **kw):
        self.log.append(("opcoes", kw))
        return self

    def execute(self, sql, *a):
        self.log.append(("sql", str(sql)))

    def rollback(self):
        self.log.append(("rollback",))

    def close(self):
        self.log.append(("close",))


class _Engine:
    def __init__(self):
        self.log = []
        self.conexoes = 0

    def connect(self):
        self.conexoes += 1
        return _Con(self.log)


def _leitor(monkeypatch, medida, engine=None):
    monkeypatch.setattr(V, "medir", lambda con, f, filtro: medida)
    lidos = []
    monkeypatch.setattr(pd, "read_sql", lambda sql, con, params=None: (
        lidos.append(str(sql)), pd.DataFrame({"x": [1, 2]}))[1])
    return V.LeitorBase(engine=engine or _Engine()), lidos


def test_conferencia_e_leituras_no_mesmo_retrato(pasta, monkeypatch):
    """A soma conferida e as linhas lidas vêm da mesma transação."""
    _gravar()
    eng = _Engine()
    base, lidos = _leitor(monkeypatch, (10, "123"), eng)
    base.ler("market.historical_prices")
    base.ler("market.historical_prices", ["close"])
    assert eng.conexoes == 1
    assert eng.log[0] == ("opcoes", {"isolation_level": "REPEATABLE READ"})
    assert eng.log[1] == ("sql", "SET TRANSACTION READ ONLY")
    base.fechar()
    assert eng.log[-2:] == [("rollback",), ("close",)]
    with V.LeitorBase(engine=eng) as b2:
        b2.ler("market.historical_prices")
    assert eng.conexoes == 2 and eng.log[-1] == ("close",)


def test_leitor_le_com_o_filtro_da_versao_e_carimba(pasta, monkeypatch):
    _gravar()
    base, lidos = _leitor(monkeypatch, (10, "123"))
    df = base.ler("market.historical_prices", ["ticker", "close"])
    assert len(df) == 2
    assert "DATE '2026-12-01'" in lidos[0]
    assert base.carimbo() == {"versao_base": "base_2026-12-01", "data_corte": "2026-12-01",
                              "tabelas_lidas": {"market.historical_prices": 2},
                              "aceites": {}}


def test_leitor_recusa_tabela_fora_da_versao(pasta, monkeypatch):
    _gravar()
    base, _ = _leitor(monkeypatch, (10, "123"))
    with pytest.raises(V.BaseNaoValidada, match="não está na versão"):
        base.ler("market_us.prices_daily")


def test_leitor_falha_se_o_dado_mudou(pasta, monkeypatch):
    _gravar()
    base, _ = _leitor(monkeypatch, (10, "999"))  # mesma contagem, linha reescrita
    with pytest.raises(V.BaseNaoValidada, match="mudou"):
        base.ler("market.historical_prices")


def test_leitor_recusa_coluna_com_sql(pasta, monkeypatch):
    _gravar()
    base, _ = _leitor(monkeypatch, (10, "123"))
    with pytest.raises(ValueError):
        base.ler("market.historical_prices", ["close; drop table x"])


def test_conferir_versao_serve_a_migracao(monkeypatch):
    medidas = iter([(10, "123"), (11, "5")])
    monkeypatch.setattr(V, "medir", lambda con, f, filtro: next(medidas))
    m = {"tabelas": {"a.a": {"fisica": "a.a", "filtro": "true", "linhas": 10, "soma": "123"},
                     "b.b": {"fisica": "b.b", "filtro": "true", "linhas": 10, "soma": "5"}}}
    out = V.conferir_versao(None, m)
    assert out["a.a"] == "ok" and out["b.b"].startswith("mudou")


def test_tabela_sem_data_entra_inteira_e_ignora_dia_tirado():
    spec = inventario.POR_NOME["market.ticker_alias"]
    assert V.filtro_de(spec, date(2026, 12, 1), []) == "TRUE"
    f = V.filtro_de(spec, date(2026, 12, 1),
                    [{"chave": "VELH3", "data": "2026-01-02", "acao": "tirar", "motivo": "m"}])
    assert f == "TRUE"


def test_inventario_coerente():
    for t in inventario.TABELAS:
        assert V._IDENT_OK.match(t.nome), t.nome
        assert t.fonte and t.uso
    assert len(inventario.POR_NOME) == len(inventario.TABELAS)


class _ConMedida:
    def __init__(self):
        self.sqls = []

    def execute(self, sql, *a):
        self.sqls.append(str(sql))
        return self

    def one(self):
        return (3, 42)


def test_medida_fixa_a_serializacao_da_sessao():
    """Fuso e estilo de data mudam linha::text; a medida os fixa antes de somar."""
    con = _ConMedida()
    assert V.medir(con, "market.dividends", "true") == (3, "42")
    assert "TimeZone', 'UTC', true" in con.sqls[0]
    assert "DateStyle', 'ISO, MDY', true" in con.sqls[0]
    assert "hashtextextended" in con.sqls[1]


def test_preco_faltante_nao_vira_retorno_zero():
    df = pd.DataFrame({"t": ["A"] * 3, "d": pd.to_datetime(["2020-01-01", "2020-01-02",
                                                             "2020-01-03"]),
                       "p": [100.0, float("nan"), 110.0]})
    r = V.retorno_sem_quebra(df, pd.DataFrame(columns=["chave", "data"]),
                             chave="t", data="d", preco="p")
    assert r.isna().all()


def test_quebra_em_dia_tirado_passa_ao_pregao_seguinte():
    # bruto [10, 100, 100] dá quebra no dia 2; ajustado [10, 100, 10] dá
    # tirar no mesmo dia. Tirado o dia 2, o retorno do dia 3 cruza a quebra.
    df = pd.DataFrame({"t": ["X", "X"], "d": pd.to_datetime(["2020-01-01", "2020-01-03"]),
                       "p": [10.0, 100.0]})
    q = V.quebras_de([{"chave": "X", "data": "2020-01-02", "acao": "quebra", "motivo": "m"}])
    r = V.retorno_sem_quebra(df, q, chave="t", data="d", preco="p")
    assert r.isna().all()
    # sem a quebra, o mesmo par daria +900%
    assert V.retorno_sem_quebra(df, q.iloc[0:0], chave="t", data="d", preco="p").iloc[1] == 9.0


def test_inventario_tem_o_que_a_regua_b3_e_a_rodada_fii_leem():
    # pedido de 20/12: os estudos B3 e FII leem estas tabelas; sem elas na
    # versão, o LeitorBase recusa e o estudo não roda sobre a base congelada
    for nome in ("market.calculated_metrics", "market.calculated_metric_vintages",
                 "market.income_statements", "market.balance_sheets",
                 "market.cash_flow_statements", "market.assets", "market.companies",
                 "public.setores", "public.macro", "market.cvm_filing_publications",
                 "market.fii_metric_observations", "market.fii_exposures", "market.fiis",
                 "market.fii_backtest_periods"):
        assert inventario.POR_NOME[nome].copiar, nome
    # fora de propósito: payload bruto (~2 GB) e cotação ao vivo
    assert "market.brapi_raw_payloads" not in inventario.POR_NOME
    assert "market.b3_cotacao_atual" not in inventario.POR_NOME


def test_corte_inclui_o_dia_inteiro_em_coluna_com_hora():
    # achado do Codex no #1004: "<= DATE" pára à meia-noite numa coluna
    # timestamptz e perde o que ficou disponível no dia do corte
    spec = inventario.POR_NOME["market.calculated_metric_vintages"]
    f = V.filtro_de(spec, date(2026, 12, 19), [])
    assert f.startswith("\"available_at\" < DATE '2026-12-19' + 1")
    assert "<=" not in f
