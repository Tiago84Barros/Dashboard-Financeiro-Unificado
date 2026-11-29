"""Limpeza das métricas que o parser 1.8.3 corrige -- só dados sintéticos.

Usa SQLite em memória com o schema ``market`` anexado: confere que só as três
métricas-alvo das duas fontes da CVM saem, só nos anos que o reprocessamento
relê, junto com a linhagem e o checkpoint do parser atual.
"""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import create_engine, text

from scripts import limpar_metricas_em_branco_fii as limpa


@pytest.fixture
def conn():
    engine = create_engine("sqlite://")
    with engine.connect() as c:
        c.execute(text("ATTACH DATABASE ':memory:' AS market"))
        c.execute(text("""CREATE TABLE market.fii_metric_observations (
            id INTEGER PRIMARY KEY, ticker TEXT, metric_name TEXT, source TEXT,
            reference_date DATE, vintage TEXT, value_numeric REAL)"""))
        c.execute(text("""CREATE TABLE market.fii_lineage_edges (
            parent_type TEXT, parent_id TEXT, child_type TEXT, child_id TEXT)"""))
        c.execute(text("""CREATE TABLE market.fii_cvm_archive_loads (
            archive_kind TEXT, archive_year INT, parser_name TEXT, parser_version TEXT)"""))
        linhas = [
            # (id, ticker, métrica, fonte, referência, versão, valor)
            (1, "AAA11", "vacancia_fisica", "cvm_informe_trimestral", "2020-03-31", 1, 0.0),
            (2, "AAA11", "vacancia_fisica", "cvm_informe_trimestral", "2020-03-31", 2, 0.12),
            (3, "AAA11", "delinquency", "cvm_informe_trimestral", "2021-06-30", 1, 0.02),
            (4, "BBB11", "liquidity_ratio", "cvm_informe_mensal", "2022-01-31", 1, 0.0),
            (5, "BBB11", "liquidity_ratio", "brapi_fii_v2_derived", "2022-01-31", 1, 0.0),
            (6, "AAA11", "leverage", "cvm_informe_mensal", "2022-01-31", 1, 0.0),
            (7, "AAA11", "vacancia_fisica", "cvm_informe_trimestral", "2014-03-31", 1, 0.0),
        ]
        for i, t, m, s, r, v, val in linhas:
            c.execute(text("INSERT INTO market.fii_metric_observations VALUES "
                           "(:i,:t,:m,:s,:r,:vin,:val)"),
                      {"i": i, "t": t, "m": m, "s": s, "r": date.fromisoformat(r),
                       "vin": f"{s}:{r}:v{v}", "val": val})
            c.execute(text("INSERT INTO market.fii_lineage_edges VALUES "
                           "('source_raw_payload','9','fii_metric_observation',:i)"),
                      {"i": str(i)})
        for kind, ano, versao in [("quarterly", 2020, "1.8.3"), ("quarterly", 2020, "1.8.2"),
                                  ("annual", 2020, "1.8.3"), ("monthly", 2015, "1.8.3")]:
            c.execute(text("INSERT INTO market.fii_cvm_archive_loads VALUES "
                           "(:k,:a,'cvm_fii_structured',:v)"), {"k": kind, "a": ano, "v": versao})
        c.commit()
        yield c


def test_primeiro_ano_segue_o_piso_do_ingest():
    assert limpa.primeiro_ano(11, date(2026, 11, 29)) == 2016
    assert limpa.primeiro_ano(3, date(2026, 11, 29)) == 2024
    assert limpa.primeiro_ano(0, date(2026, 11, 29)) == 2026


def test_versao_do_parser_precisa_ser_a_que_corrige():
    assert limpa.parser_atual_basta("1.8.3")
    assert limpa.parser_atual_basta("1.10.0")
    assert not limpa.parser_atual_basta("1.8.2")


def _ids(conn, tabela="fii_metric_observations", col="id"):
    return {r[0] for r in conn.execute(text(f"SELECT {col} FROM market.{tabela}"))}


def test_relato_conta_zero_e_versao_antiga_sem_apagar(conn):
    linhas = limpa.ler_alvos(conn, 2016)
    assert {li["id"] for li in linhas} == {1, 2, 3, 4}
    tab = limpa.resumo(linhas)
    assert tab[("cvm_informe_trimestral", "vacancia_fisica", 2020)] == {
        "linhas": 2, "zero": 1, "versao_antiga": 1}
    assert tab[("cvm_informe_mensal", "liquidity_ratio", 2022)]["zero"] == 1
    assert _ids(conn) == {1, 2, 3, 4, 5, 6, 7}


def test_aplicar_apaga_so_os_alvos_com_linhagem_e_checkpoint(conn):
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    feito = limpa.apagar(conn, ids, desde=2016, parser_name="cvm_fii_structured",
                         parser_version="1.8.3")
    assert feito == {"observacoes": 4, "arestas_linhagem": 4, "checkpoints": 1}
    # brapi, outra métrica e ano que o reprocessamento não relê ficam
    assert _ids(conn) == {5, 6, 7}
    assert _ids(conn, "fii_lineage_edges", "child_id") == {"5", "6", "7"}
    # só o checkpoint 1.8.3 de mensal/trimestral na janela sai
    sobra = set(conn.execute(text(
        "SELECT archive_kind, archive_year, parser_version FROM market.fii_cvm_archive_loads")))
    assert sobra == {("quarterly", 2020, "1.8.2"), ("annual", 2020, "1.8.3"),
                     ("monthly", 2015, "1.8.3")}
