"""O desvio troca a tabela viva pela congelada, e recusa o que está fora."""
from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text

from core.base_validada.desvio import desviado, desviar_sql
from core.base_validada.versao import BaseNaoValidada, LeitorBase

FONTES = {
    "market.dividends": "base_validada.v1__dividends WHERE (ex_date < DATE '2026-12-20')",
    "public.setores": "base_validada.v1__setores WHERE (TRUE)",
}


def _fonte(nome):
    if nome not in FONTES:
        raise BaseNaoValidada(nome)
    return FONTES[nome]


def test_troca_no_from_e_no_join_e_mantem_o_apelido():
    sql = desviar_sql("SELECT d.x FROM market.dividends d\nLEFT JOIN public.setores AS s ON 1=1",
                      _fonte)
    assert "FROM (SELECT * FROM base_validada.v1__dividends WHERE (ex_date < DATE '2026-12-20')) d" in sql
    assert "JOIN (SELECT * FROM base_validada.v1__setores WHERE (TRUE)) AS s" in sql


def test_sem_apelido_ganha_o_nome_da_tabela():
    sql = desviar_sql("SELECT dividends.x FROM market.dividends WHERE x > 0", _fonte)
    assert sql.endswith(") dividends WHERE x > 0")
    assert desviar_sql("SELECT 1 FROM market.dividends", _fonte).endswith(") dividends")


def test_nome_entre_aspas_tambem_troca():
    assert "v1__dividends" in desviar_sql('SELECT 1 FROM "market"."dividends"', _fonte)


def test_tabela_fora_da_versao_recusa():
    with pytest.raises(BaseNaoValidada):
        desviar_sql("SELECT 1 FROM market.b3_cotacao_atual", _fonte)


def test_catalogo_e_subconsulta_ficam_como_estao():
    for sql in ("SELECT 1 FROM information_schema.tables", "SELECT 1 FROM (SELECT 2) x",
                "SELECT date_trunc('month', d) FROM barras"):
        assert desviar_sql(sql, _fonte) == sql


def test_escrita_recusa():
    with pytest.raises(BaseNaoValidada):
        desviar_sql("INSERT INTO market.dividends SELECT 1", _fonte)


class _Leitor:
    fora: list = []

    def fonte_congelada(self, nome):
        if nome == "market.dividends":
            return "congelada WHERE (x < 3)"
        raise BaseNaoValidada(nome)


def _banco():
    eng = create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(text("CREATE TABLE congelada (x INTEGER)"))
        c.execute(text("INSERT INTO congelada VALUES (1), (2), (9)"))
    return eng


def test_desvio_vale_dentro_do_bloco_e_sai_depois():
    eng = _banco()
    with desviado(_Leitor()), eng.connect() as c:
        assert c.execute(text("SELECT count(*) FROM market.dividends")).scalar() == 2
    with eng.connect() as c, pytest.raises(Exception, match="market"):
        c.execute(text("SELECT count(*) FROM market.dividends"))


def test_recusa_engolida_pelo_codigo_ainda_derruba_no_fim():
    """O app troca erro de leitura por tabela vazia: a medição não pode seguir calada."""
    eng = _banco()
    with pytest.raises(BaseNaoValidada, match="b3_cotacao_atual"):
        with desviado(_Leitor()), eng.connect() as c:
            try:
                c.execute(text("SELECT 1 FROM market.b3_cotacao_atual"))
            except Exception:  # noqa: BLE001 - é o que o app faz
                pass


def test_leitor_confere_a_soma_antes_de_entregar_a_fonte(monkeypatch):
    import core.base_validada.versao as v
    man = {"nome": "v1", "data_corte": "2026-12-19", "tabelas": {
        "market.dividends": {"fisica": "base_validada.v1__dividends", "filtro": "TRUE",
                             "linhas": 5, "soma": "a"}}}
    monkeypatch.setattr(v, "carregar", lambda n=None: man)
    monkeypatch.setattr(LeitorBase, "_conexao", lambda self: object())
    monkeypatch.setattr(v, "medir", lambda con, f, fi: (5, "a"))
    leitor = LeitorBase(engine=object())
    assert leitor.fonte_congelada("market.dividends") == "base_validada.v1__dividends WHERE (TRUE)"
    assert leitor.carimbo()["tabelas_lidas"] == {"market.dividends": 5}
    monkeypatch.setattr(v, "medir", lambda con, f, fi: (6, "b"))
    with pytest.raises(BaseNaoValidada):
        LeitorBase(engine=object()).fonte_congelada("market.dividends")


def test_tabela_depois_de_virgula_recusa_em_vez_de_ler_a_viva():
    with pytest.raises(BaseNaoValidada, match="vírgula"):
        desviar_sql("SELECT 1 FROM market.dividends d, public.setores s", _fonte)


def test_so_a_conexao_do_leitor_escapa_do_desvio():
    """A conferência lê a tabela real; outra conexão, no mesmo instante, não."""
    eng = _banco()
    with eng.connect() as do_leitor:
        leitor = _Leitor()
        leitor._con = do_leitor
        with desviado(leitor), eng.connect() as outra:
            with pytest.raises(Exception, match="market"):
                do_leitor.execute(text("SELECT count(*) FROM market.dividends"))
            assert outra.execute(text("SELECT count(*) FROM market.dividends")).scalar() == 2


def test_consulta_a_outro_banco_recusa_e_derruba_no_fim(tmp_path):
    """A nuvem não tem a versão congelada: ler dela não pode virar tabela vazia."""
    nuvem = create_engine(f"sqlite:///{tmp_path / 'nuvem.db'}")
    leitor = _Leitor()
    leitor.engine = _banco()
    with pytest.raises(BaseNaoValidada, match="outro banco"):
        with desviado(leitor), nuvem.connect() as c:
            try:
                c.execute(text("SELECT count(*) FROM market.dividends"))
            except Exception:  # noqa: BLE001 - é o que o app faz
                pass


def test_fonte_externa_declarada_e_lida_ate_o_corte_e_fica_registrada():
    eng = create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(text("ATTACH DATABASE ':memory:' AS market"))
        c.execute(text("CREATE TABLE market.fotos (dia INTEGER)"))
        c.execute(text("INSERT INTO market.fotos VALUES (1), (2), (9)"))
    externas = {"market.fotos": "dia < 3"}
    leitor = _Leitor()
    with desviado(leitor, externas=externas), eng.connect() as c:
        assert c.execute(text("SELECT count(*) FROM market.fotos")).scalar() == 2
    assert leitor.externas_lidas == {"market.fotos": "dia < 3"}


def test_fonte_externa_nao_passa_por_cima_da_tabela_congelada():
    """A exceção é para o que a versão não tem, não para furar a conferência."""
    leitor = _Leitor()
    leitor._manifesto = {"tabelas": {"market.dividends": {}}}
    with pytest.raises(BaseNaoValidada, match="market.dividends"):
        with desviado(leitor, externas={"market.dividends": "x < 3"}):
            pass
