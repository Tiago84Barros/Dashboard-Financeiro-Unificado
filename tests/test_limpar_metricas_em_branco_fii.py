"""Limpeza das métricas que o parser 1.8.3 corrige -- só dados sintéticos.

Usa SQLite em memória com o schema ``market`` anexado: confere que só as três
métricas-alvo das duas fontes da CVM saem, só nos anos que o reprocessamento
relê, junto com a linhagem e o checkpoint do parser atual; e que a cópia de
segurança confere e devolve tudo, inclusive o ``supersedes_id`` anulado.
"""
from __future__ import annotations

import json
from datetime import date

import pytest
from sqlalchemy import create_engine, text

from scripts import limpar_metricas_em_branco_fii as limpa


@pytest.fixture
def conn():
    engine = create_engine("sqlite://")
    with engine.connect() as c:
        c.execute(text("ATTACH DATABASE ':memory:' AS market"))
        c.execute(text("PRAGMA foreign_keys = ON"))
        c.execute(text("""CREATE TABLE market.fii_metric_observations (
            id INTEGER PRIMARY KEY, ticker TEXT, metric_name TEXT, source TEXT,
            reference_date DATE, vintage TEXT, value_numeric NUMERIC,
            supersedes_id INTEGER REFERENCES fii_metric_observations(id) ON DELETE SET NULL,
            available_at DATETIME,
            UNIQUE (ticker, metric_name, reference_date, available_at, vintage, source))"""))
        c.execute(text("""CREATE TABLE market.fii_lineage_edges (
            parent_type TEXT, parent_id TEXT, child_type TEXT, child_id TEXT,
            UNIQUE (parent_type, parent_id, child_type, child_id))"""))
        c.execute(text("""CREATE TABLE market.fii_cvm_archive_loads (
            archive_kind TEXT, archive_year INT, parser_name TEXT, parser_version TEXT,
            completed_at DATETIME,
            UNIQUE (archive_kind, archive_year, parser_name, parser_version))"""))
        linhas = [
            # (id, ticker, métrica, fonte, referência, versão, valor)
            (1, "AAA11", "vacancia_fisica", "cvm_informe_trimestral", "2020-03-31", 1, 0.0),
            (2, "AAA11", "vacancia_fisica", "cvm_informe_trimestral", "2020-03-31", 2, 0.12),
            (3, "AAA11", "delinquency", "cvm_informe_trimestral", "2021-06-30", 1, 0.02),
            (4, "BBB11", "liquidity_ratio", "cvm_informe_mensal", "2022-01-31", 1, 0.0),
            (5, "BBB11", "liquidity_ratio", "brapi_fii_v2_derived", "2022-01-31", 1, 0.0),
            (6, "AAA11", "leverage", "cvm_informe_mensal", "2022-01-31", 1, 0.0),
            (7, "AAA11", "vacancia_fisica", "cvm_informe_trimestral", "2014-03-31", 1, 0.0),
            # fora do alvo, mas aponta para um alvo: o banco anula o vínculo
            (8, "BBB11", "liquidity_ratio", "brapi_fii_v2_derived", "2022-02-28", 1, 1.5),
        ]
        for i, t, m, s, r, v, val in linhas:
            c.execute(text("INSERT INTO market.fii_metric_observations VALUES "
                           "(:i,:t,:m,:s,:r,:vin,:val,:sup,:disp)"),
                      {"i": i, "t": t, "m": m, "s": s, "r": date.fromisoformat(r),
                       "vin": f"{s}:{r}:v{v}", "val": val, "sup": 4 if i == 8 else None,
                       "disp": "2026-11-20 10:00:00.000000"})
            c.execute(text("INSERT INTO market.fii_lineage_edges VALUES "
                           "('source_raw_payload','9','fii_metric_observation',:i)"),
                      {"i": str(i)})
        for kind, ano, versao in [("quarterly", 2020, "1.8.3"), ("quarterly", 2020, "1.8.2"),
                                  ("annual", 2020, "1.8.3"), ("monthly", 2015, "1.8.3")]:
            c.execute(text("INSERT INTO market.fii_cvm_archive_loads VALUES "
                           "(:k,:a,'cvm_fii_structured',:v,'2026-11-20 10:00:00.000000')"),
                      {"k": kind, "a": ano, "v": versao})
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
    assert _ids(conn) == {1, 2, 3, 4, 5, 6, 7, 8}


def test_aplicar_apaga_so_os_alvos_com_linhagem_e_checkpoint(conn):
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    feito = limpa.apagar(conn, ids, desde=2016, parser_name="cvm_fii_structured",
                         parser_version="1.8.3")
    assert feito == {"observacoes": 4, "arestas_linhagem": 4, "checkpoints": 1}
    # brapi, outra métrica e ano que o reprocessamento não relê ficam
    assert _ids(conn) == {5, 6, 7, 8}
    assert _ids(conn, "fii_lineage_edges", "child_id") == {"5", "6", "7", "8"}
    # só o checkpoint 1.8.3 de mensal/trimestral na janela sai
    sobra = set(conn.execute(text(
        "SELECT archive_kind, archive_year, parser_version FROM market.fii_cvm_archive_loads")))
    assert sobra == {("quarterly", 2020, "1.8.2"), ("annual", 2020, "1.8.3"),
                     ("monthly", 2015, "1.8.3")}


_OPCOES = {"desde": 2016, "parser_name": "cvm_fii_structured", "parser_version": "1.8.3"}


def _foto(conn):
    return {
        "obs": set(conn.execute(text(
            "SELECT id, ticker, metric_name, source, reference_date, vintage, value_numeric,"
            " supersedes_id, available_at FROM market.fii_metric_observations"))),
        "arestas": set(conn.execute(text("SELECT * FROM market.fii_lineage_edges"))),
        "checkpoints": set(conn.execute(text("SELECT * FROM market.fii_cvm_archive_loads"))),
    }


def test_copia_confere_e_restaurar_devolve_tudo(conn, tmp_path):
    antes = _foto(conn)
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    copia = limpa.gravar_copia(limpa.ler_para_copia(conn, ids, **_OPCOES),
                               tmp_path / "copia.jsonl", {"criada_em": "teste", **_OPCOES})
    assert copia["contagem"] == {"fii_metric_observations": 4, "fii_lineage_edges": 4,
                                 "fii_cvm_archive_loads": 1, "supersedes": 1}
    assert len(copia["sha256"]) == 64
    limpa.apagar(conn, ids, **_OPCOES)
    # o banco anulou o vínculo da linha que ficou
    assert conn.execute(text(
        "SELECT supersedes_id FROM market.fii_metric_observations WHERE id = 8")).scalar() is None

    feito = limpa.restaurar(conn, tmp_path / "copia.jsonl")
    assert feito["fii_metric_observations"] == {
        "restauradas": 4, "puladas": 0, "regravadas_substituidas": 0}
    assert feito["supersedes"] == {"restauradas": 1, "sem_observacao": 0}
    assert _foto(conn) == antes

    # rodar de novo não duplica: as linhas já existem, e o checkpoint do
    # escopo é reposto igual ao da cópia
    feito = limpa.restaurar(conn, tmp_path / "copia.jsonl")
    assert {t: c.get("puladas") for t, c in feito.items()} == {
        "fii_metric_observations": 4, "fii_lineage_edges": 4,
        "fii_cvm_archive_loads": 0, "supersedes": None}
    assert feito["fii_cvm_archive_loads"]["removidos_pos_limpeza"] == 1
    assert _foto(conn) == antes


def test_copia_que_nao_confere_impede_a_limpeza(conn, tmp_path, monkeypatch):
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    dados = limpa.ler_para_copia(conn, ids, **_OPCOES)
    real = limpa.ler_copia

    def perde_uma_linha(arquivo):
        meta, lido = real(arquivo)
        lido["fii_metric_observations"].pop()
        return meta, lido

    monkeypatch.setattr(limpa, "ler_copia", perde_uma_linha)
    with pytest.raises(RuntimeError, match="não confere"):
        limpa.gravar_copia(dados, tmp_path / "copia.jsonl", {})
    assert _ids(conn) == {1, 2, 3, 4, 5, 6, 7, 8}


def test_copia_guarda_a_linha_inteira_em_json(conn, tmp_path):
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    limpa.gravar_copia(limpa.ler_para_copia(conn, ids, **_OPCOES),
                       tmp_path / "copia.jsonl", {})
    linhas = [json.loads(x) for x in (tmp_path / "copia.jsonl").read_text().splitlines()]
    obs = [r["linha"] for r in linhas[1:] if r["tabela"] == "fii_metric_observations"]
    assert set(obs[0]) == {"id", "ticker", "metric_name", "source", "reference_date",
                           "vintage", "value_numeric", "supersedes_id", "available_at"}


def test_restaurar_depois_de_reprocessamento_parcial_troca_a_regravada(conn, tmp_path):
    antes = _foto(conn)
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    limpa.gravar_copia(limpa.ler_para_copia(conn, ids, **_OPCOES),
                       tmp_path / "copia.jsonl", _OPCOES)
    limpa.apagar(conn, ids, **_OPCOES)
    # o reprocessamento regravou a vacância v2 de 2020 (mesma chave natural,
    # id novo, valor do 1.8.3) com a sua aresta e o seu checkpoint, e parou
    conn.execute(text("""INSERT INTO market.fii_metric_observations VALUES
        (100, 'AAA11', 'vacancia_fisica', 'cvm_informe_trimestral', '2020-03-31',
         'cvm_informe_trimestral:2020-03-31:v2', 0.15, NULL, '2026-11-20 10:00:00.000000')"""))
    conn.execute(text("INSERT INTO market.fii_lineage_edges VALUES "
                      "('source_raw_payload','9','fii_metric_observation','100')"))
    conn.execute(text("INSERT INTO market.fii_cvm_archive_loads VALUES ('quarterly', 2020,"
                      " 'cvm_fii_structured', '1.8.3', '2026-11-20 10:00:00.000000')"))

    feito = limpa.restaurar(conn, tmp_path / "copia.jsonl")
    assert feito["fii_metric_observations"] == {
        "restauradas": 4, "puladas": 0, "regravadas_substituidas": 1}
    assert feito["fii_lineage_edges"]["sem_observacao"] == 0
    assert feito["fii_cvm_archive_loads"] == {
        "restauradas": 1, "puladas": 0, "removidos_pos_limpeza": 1}
    # o banco volta ao estado de antes da limpeza: sem o id 100 nem a aresta dele
    assert _foto(conn) == antes


def test_restaurar_troca_a_regravada_com_outra_data_de_disponibilidade(conn, tmp_path):
    # sem data de publicação da CVM, o ingest grava a hora da coleta em
    # available_at: a regravada tem outra, e mesmo assim é o mesmo fato
    antes = _foto(conn)
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    limpa.gravar_copia(limpa.ler_para_copia(conn, ids, **_OPCOES),
                       tmp_path / "copia.jsonl", _OPCOES)
    limpa.apagar(conn, ids, **_OPCOES)
    conn.execute(text("""INSERT INTO market.fii_metric_observations VALUES
        (100, 'AAA11', 'vacancia_fisica', 'cvm_informe_trimestral', '2020-03-31',
         'cvm_informe_trimestral:2020-03-31:v2', 0.15, NULL, '2026-11-28 03:00:00.000000')"""))
    conn.execute(text("INSERT INTO market.fii_lineage_edges VALUES "
                      "('source_raw_payload','9','fii_metric_observation','100')"))

    feito = limpa.restaurar(conn, tmp_path / "copia.jsonl")
    assert feito["fii_metric_observations"] == {
        "restauradas": 4, "puladas": 0, "regravadas_substituidas": 1}
    assert _foto(conn) == antes


def test_restaurar_nao_cria_referencia_solta(conn, tmp_path):
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    limpa.gravar_copia(limpa.ler_para_copia(conn, ids, **_OPCOES),
                       tmp_path / "copia.jsonl", _OPCOES)
    limpa.apagar(conn, ids, **_OPCOES)
    # cópia adulterada: aresta e vínculo apontam para observação que não volta
    linhas = (tmp_path / "copia.jsonl").read_text().splitlines()
    linhas.append(json.dumps({"tabela": "fii_lineage_edges", "linha": {
        "parent_type": "source_raw_payload", "parent_id": "9",
        "child_type": "fii_metric_observation", "child_id": "999"}}))
    linhas.append(json.dumps({"tabela": "supersedes", "linha": {"id": 5, "supersedes_id": 999}}))
    (tmp_path / "copia.jsonl").write_text("\n".join(linhas) + "\n")

    feito = limpa.restaurar(conn, tmp_path / "copia.jsonl")
    assert feito["fii_lineage_edges"]["sem_observacao"] == 1
    assert feito["supersedes"]["sem_observacao"] == 1
    assert "999" not in _ids(conn, "fii_lineage_edges", "child_id")


def test_restaurar_tira_checkpoint_gravado_depois_da_limpeza(conn, tmp_path):
    # a limpeza roda antes do primeiro ingest 1.8.3: a cópia não tem checkpoint
    conn.execute(text("DELETE FROM market.fii_cvm_archive_loads WHERE parser_version = '1.8.3'"
                      " AND archive_kind = 'quarterly'"))
    antes = _foto(conn)
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    copia = limpa.gravar_copia(limpa.ler_para_copia(conn, ids, **_OPCOES),
                               tmp_path / "copia.jsonl", _OPCOES)
    assert copia["contagem"]["fii_cvm_archive_loads"] == 0
    limpa.apagar(conn, ids, **_OPCOES)
    # o reprocessamento concluiu o trimestral de 2020 e o mensal de 2022, e parou
    for kind, ano in [("quarterly", 2020), ("monthly", 2022)]:
        conn.execute(text("INSERT INTO market.fii_cvm_archive_loads VALUES (:k, :a,"
                          " 'cvm_fii_structured', '1.8.3', '2026-11-21 10:00:00.000000')"),
                     {"k": kind, "a": ano})

    feito = limpa.restaurar(conn, tmp_path / "copia.jsonl")
    assert feito["fii_cvm_archive_loads"] == {
        "restauradas": 0, "puladas": 0, "removidos_pos_limpeza": 2}
    # o próximo ingest relê os dois arquivos; o que está fora do escopo fica
    assert _foto(conn) == antes


def test_restaurar_recusa_copia_sem_escopo(conn, tmp_path):
    ids = [li["id"] for li in limpa.ler_alvos(conn, 2016)]
    limpa.gravar_copia(limpa.ler_para_copia(conn, ids, **_OPCOES),
                       tmp_path / "copia.jsonl", {})
    limpa.apagar(conn, ids, **_OPCOES)
    with pytest.raises(RuntimeError, match="escopo"):
        limpa.restaurar(conn, tmp_path / "copia.jsonl")
    assert _ids(conn) == {5, 6, 7, 8}
