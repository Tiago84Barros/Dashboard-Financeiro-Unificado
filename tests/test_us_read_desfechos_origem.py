"""Desfechos de saída: a medição no armazém local não pode perder as deslistadas.

O armazém local não tem a vitrine `market_us.delisting_outcomes` (ela só existe
no Supabase). Antes, `_ler_desfechos` devolvia `{}` em silêncio ali, e a medição
oficial (`scripts/medir_vantagem_oos.py`, que roda no armazém) tirava da conta
as ~840 empresas que saíram da bolsa. Agora ela cai na origem, `market_us.assets`.
"""
from __future__ import annotations

from datetime import date


def _sqlite_com_schema():
    from sqlalchemy import create_engine, event

    eng = create_engine("sqlite:///:memory:")

    @event.listens_for(eng, "connect")
    def _anexa(dbapi_conn, _rec):  # noqa: ANN001
        dbapi_conn.execute("ATTACH DATABASE ':memory:' AS market_us")

    return eng


def test_le_a_vitrine_quando_ela_existe():
    from sqlalchemy import text

    import core.us_read as ur

    eng = _sqlite_com_schema()
    with eng.connect() as c:
        c.execute(text("CREATE TABLE market_us.delisting_outcomes "
                       "(symbol TEXT, delisted_date TEXT, cause TEXT)"))
        c.execute(text("INSERT INTO market_us.delisting_outcomes VALUES "
                       "('AAA', '2015-03-31', 'sumiu')"))
        assert ur._ler_desfechos(c) == {
            "AAA": {"delisted_date": "2015-03-31", "cause": "sumiu"}}


def test_sem_vitrine_nem_origem_devolve_vazio():
    import core.us_read as ur

    with _sqlite_com_schema().connect() as c:
        assert ur._ler_desfechos(c) == {}


class _Res:
    def __init__(self, valor=None, linhas=()):
        self._valor, self._linhas = valor, list(linhas)

    def scalar(self):
        return self._valor

    def fetchall(self):
        return self._linhas


class _ConnArmazem:
    """Postgres do armazém: `assets` existe, a vitrine não."""

    class dialect:  # noqa: N801
        name = "postgresql"

    def __init__(self):
        self.sqls: list[str] = []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.sqls.append(sql)
        if "to_regclass" in sql:
            existe = params["n"] == "market_us.assets"
            return _Res(valor="market_us.assets" if existe else None)
        return _Res(linhas=[("BBB", date(2012, 6, 30), "adquirida"),
                            ("CCC", date(2019, 1, 31), "sumiu")])


def test_sem_vitrine_cai_na_origem_do_armazem():
    import core.us_read as ur

    conn = _ConnArmazem()
    out = ur._ler_desfechos(conn)
    assert set(out) == {"BBB", "CCC"}
    assert out["CCC"]["cause"] == "sumiu"
    assert any("FROM market_us.assets" in s for s in conn.sqls)
    # nunca tenta o SELECT na vitrine ausente: no Postgres o erro abortaria a
    # transação e derrubaria as consultas seguintes do mesmo `conn`
    assert not any("FROM market_us.delisting_outcomes" in s for s in conn.sqls)


def test_publicacao_e_medicao_usam_o_mesmo_sql():
    import core.us_read as ur
    import scripts.publish_us_score_vintages as pub

    assert pub._SQL_DESFECHOS is ur.SQL_DESFECHOS_ORIGEM


class _ConnImpressao(_ConnArmazem):
    def execute(self, stmt, params=None):
        sql = str(stmt)
        if "to_regclass" in sql:
            return super().execute(stmt, params)
        self.sqls.append(sql)

        class _Linha:
            def fetchone(self_inner):
                return (10, 20, "2025-06-30", 2)
        return _Linha()


def test_impressao_conta_desfechos_na_mesma_fonte_do_leitor():
    """Gêmeo do leitor: sem a vitrine, a impressão conta a origem.

    Contar só a vitrine deixava `n_desfechos` nulo no armazém, e o painel
    guardado -- montado antes, sem as saídas -- passava por atual.
    """
    import core.us_read as ur

    conn = _ConnImpressao()
    imp = ur.impressao_do_painel(conn, "x")
    assert imp["n_desfechos"] == 2
    assert any("FROM market_us.assets" in s for s in conn.sqls)
