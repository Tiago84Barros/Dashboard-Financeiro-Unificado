"""Retirada do payload bruto da brapi do Supabase: simula, bloqueia, apaga só o conferido.

Tudo sintético: o repositório é público, nenhum payload real entra aqui. A
"nuvem" e o "armazém" são dois SQLite em memória com o schema ``market``.
"""
from __future__ import annotations

import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from scripts import retirar_brapi_raw_nuvem as rt

ROOT = Path(__file__).resolve().parents[1]
AGORA = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

_DDL_PAYLOADS = """
CREATE TABLE market.brapi_raw_payloads (
    id INTEGER PRIMARY KEY, ticker TEXT, endpoint TEXT NOT NULL,
    fetched_at TIMESTAMP NOT NULL, request_status TEXT NOT NULL,
    content_sha256 TEXT, payload_json TEXT)
"""
_DDL_MANIFESTO = """
CREATE TABLE market.brapi_remote_archive_manifest (
    endpoint TEXT, fetched_at TIMESTAMP, request_status TEXT, ticker TEXT,
    content_sha256 TEXT)
"""


def _sqlite():
    # Uma conexão só: o banco em memória e o ATTACH valem por conexão.
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True,
                           poolclass=StaticPool)
    event.listen(engine, "connect",
                 lambda c, _r: c.execute("ATTACH DATABASE ':memory:' AS market"))
    return engine


def _linha(id_, *, dias=10, endpoint="quote", ticker="XPTO3", status="success",
           sha=None):
    return {"id": id_, "endpoint": endpoint, "ticker": ticker,
            "fetched_at": AGORA - timedelta(days=dias), "request_status": status,
            "content_sha256": sha if sha is not None else f"sha{id_}"}


def _nuvem(linhas, **extra):
    return {"linhas": linhas, "tabela_bytes": 77 * 1048576, "banco_mb": 500.4,
            "por_endpoint": [], "fks_externas": [], "sessoes_travadas": [], **extra}


def _armazem_que_cobre(linhas):
    return {"manifesto": {rt.chave_de_payload(r) for r in linhas},
            "por_chave": {rt.chave_de_payload(r): 1000 + r["id"] for r in linhas},
            "por_hash": {}}


_LINHAGEM_OK = {"gerado_em": "2026-12-19T00:00:00+00:00", "idade_dias": 1.5,
                "velho": False}


# --- decisão --------------------------------------------------------------

def test_tudo_coberto_e_quieto_nao_bloqueia_e_estima_o_ganho():
    linhas = [_linha(1), _linha(2, endpoint="quote_fii_full", ticker="XPTO11")]
    rel = rt.avaliar(_nuvem(linhas), _armazem_que_cobre(linhas), agora=AGORA,
                     linhagem=_LINHAGEM_OK)
    assert rel["bloqueios"] == []
    assert rel["linhas_na_nuvem"] == 2
    assert rel["ganho_estimado_mb"] == pytest.approx(77 - rt.RESIDUO_BYTES / 1048576, abs=0.1)
    assert rel["banco_mb_estimado_depois"] == pytest.approx(500.4 - 77, abs=0.2)
    assert rel["casamento"] == {"chave": 2, "hash": 0, "sem_copia_local": 0}


def test_payload_fora_do_manifesto_bloqueia():
    linhas = [_linha(1), _linha(2)]
    armazem = _armazem_que_cobre(linhas[:1])
    rel = rt.avaliar(_nuvem(linhas), armazem, agora=AGORA, linhagem=_LINHAGEM_OK)
    assert rel["fora_do_manifesto"] == 1
    assert rel["sucesso_sem_copia"] == 1
    assert any("manifesto" in b for b in rel["bloqueios"])
    assert any("sem cópia" in b for b in rel["bloqueios"])


def test_conteudo_igual_coletado_em_outro_dia_casa_pelo_hash():
    """O arquivamento guarda UM payload por conteúdo; o segundo dia casa pelo hash."""
    linhas = [_linha(1, sha="igual", dias=10), _linha(2, sha="igual", dias=9)]
    armazem = {"manifesto": {rt.chave_de_payload(r) for r in linhas},
               "por_chave": {rt.chave_de_payload(linhas[0]): 501},
               "por_hash": {"igual": 501}}
    rel = rt.avaliar(_nuvem(linhas), armazem, agora=AGORA, linhagem=_LINHAGEM_OK)
    assert rel["bloqueios"] == []
    assert rel["casamento"] == {"chave": 1, "hash": 1, "sem_copia_local": 0}
    assert rt.casar(linhas[1], armazem) == (501, "hash")


def test_erro_sem_conteudo_nao_exige_copia_mas_exige_manifesto():
    linhas = [_linha(1, status="error", sha="")]
    rel = rt.avaliar(_nuvem(linhas), {"manifesto": {rt.chave_de_payload(linhas[0])},
                                      "por_chave": {}, "por_hash": {}},
                     agora=AGORA, linhagem=_LINHAGEM_OK)
    assert rel["bloqueios"] == []
    assert rel["casamento"]["sem_copia_local"] == 1


def test_sucesso_sem_hash_e_sem_copia_local_bloqueia_mesmo_no_manifesto():
    """Linha anterior à migration 024: sem ``content_sha256``. O arquivamento
    a põe no manifesto, mas não copia o corpo; apagá-la perderia a única cópia."""
    linhas = [_linha(1), _linha(2, sha="")]
    armazem = _armazem_que_cobre(linhas)
    del armazem["por_chave"][rt.chave_de_payload(linhas[1])]
    rel = rt.avaliar(_nuvem(linhas), armazem, agora=AGORA, linhagem=_LINHAGEM_OK)
    assert rel["fora_do_manifesto"] == 0
    assert rel["sucesso_sem_copia"] == 1
    assert rel["sucesso_sem_copia_sem_hash"] == 1
    assert any("sem content_sha256" in b for b in rel["bloqueios"])


def test_sucesso_sem_hash_com_copia_pela_identidade_nao_bloqueia():
    linhas = [_linha(1, sha="")]
    rel = rt.avaliar(_nuvem(linhas), _armazem_que_cobre(linhas), agora=AGORA,
                     linhagem=_LINHAGEM_OK)
    assert rel["bloqueios"] == []
    assert rel["casamento"]["chave"] == 1


def test_payload_recente_na_nuvem_bloqueia_porque_o_coletor_ainda_grava_la():
    linhas = [_linha(1, dias=0)]
    rel = rt.avaliar(_nuvem(linhas), _armazem_que_cobre(linhas), agora=AGORA,
                     linhagem=_LINHAGEM_OK)
    assert any("coletor ainda grava" in b for b in rel["bloqueios"])
    rel = rt.avaliar(_nuvem(linhas), _armazem_que_cobre(linhas), agora=AGORA,
                     linhagem=_LINHAGEM_OK, quieto_horas=0)
    assert rel["bloqueios"] == []


@pytest.mark.parametrize("linhagem, trecho", [
    (None, "ausente"),
    ({**_LINHAGEM_OK, "velho": True, "idade_dias": 20}, "velho"),
])
def test_linhagem_publicada_ausente_ou_velha_bloqueia(linhagem, trecho):
    linhas = [_linha(1)]
    rel = rt.avaliar(_nuvem(linhas), _armazem_que_cobre(linhas), agora=AGORA,
                     linhagem=linhagem)
    assert any("b3_linhagem.json" in b and trecho in b for b in rel["bloqueios"])


def test_sessao_travada_e_fk_externa_bloqueiam():
    linhas = [_linha(1)]
    rel = rt.avaliar(_nuvem(linhas, sessoes_travadas=["(1, 'idle in transaction')"],
                            fks_externas=[{"tabela": "market.x", "nome": "fk",
                                           "ao_apagar": "n"}]),
                     _armazem_que_cobre(linhas), agora=AGORA, linhagem=_LINHAGEM_OK)
    assert any("idle in transaction" in b for b in rel["bloqueios"])
    assert any("FK de outra tabela" in b for b in rel["bloqueios"])


def test_tabela_ja_vazia_nao_bloqueia_e_nao_promete_ganho_negativo():
    rel = rt.avaliar(_nuvem([], tabela_bytes=8192), _armazem_que_cobre([]),
                     agora=AGORA, linhagem=_LINHAGEM_OK)
    assert rel["bloqueios"] == []
    assert rel["ganho_estimado_mb"] == 0


# --- orquestração com dois bancos ---------------------------------------------

def _montar(linhas_nuvem, linhas_armazem, manifesto):
    nuvem, local = _sqlite(), _sqlite()
    with nuvem.begin() as c:
        c.execute(text(_DDL_PAYLOADS))
        for r in linhas_nuvem:
            c.execute(text("""INSERT INTO market.brapi_raw_payloads
                (id, ticker, endpoint, fetched_at, request_status, content_sha256,
                 payload_json) VALUES (:id, :ticker, :endpoint, :fetched_at,
                 :request_status, :content_sha256, '{}')"""), r)
    with local.begin() as c:
        c.execute(text(_DDL_PAYLOADS))
        c.execute(text(_DDL_MANIFESTO))
        for r in linhas_armazem:
            c.execute(text("""INSERT INTO market.brapi_raw_payloads
                (id, ticker, endpoint, fetched_at, request_status, content_sha256,
                 payload_json) VALUES (:id, :ticker, :endpoint, :fetched_at,
                 :request_status, :content_sha256, '{}')"""), r)
        for r in manifesto:
            c.execute(text("""INSERT INTO market.brapi_remote_archive_manifest
                VALUES (:endpoint, :fetched_at, :request_status, :ticker,
                        :content_sha256)"""), r)
    return nuvem, local


def _ler_nuvem_sqlite(conn):
    """O catálogo do Postgres não existe no SQLite: só as linhas e números fixos."""
    return _nuvem([dict(r) for r in conn.execute(rt._METADADOS).mappings()])


@pytest.fixture
def ambiente(monkeypatch, tmp_path):
    artefato = tmp_path / "b3_linhagem.json"
    artefato.write_text(json.dumps({
        "schema": rt.bv.LINHAGEM_SCHEMA, "gerado_em": (AGORA - timedelta(days=1)).isoformat(),
        "tabelas": {"market.income_statements": {}}}), encoding="utf-8")
    monkeypatch.setattr(rt, "ler_nuvem", _ler_nuvem_sqlite)
    chamadas = []
    monkeypatch.setattr(rt, "compactar_na_nuvem",
                        lambda nuvem: chamadas.append("vacuum") or {"restantes": 0})
    return artefato, chamadas


def _contar(engine, tabela):
    with engine.connect() as c:
        return c.execute(text(f"SELECT count(*) FROM {tabela}")).scalar()


def test_simulacao_nao_escreve_em_nenhum_dos_dois_bancos(ambiente):
    artefato, chamadas = ambiente
    linhas = [_linha(1), _linha(2)]
    local_ids = [{**r, "id": 1000 + r["id"]} for r in linhas]
    nuvem, local = _montar(linhas, local_ids, linhas)

    rel = rt.executar(nuvem, local, aplicar=False, agora=AGORA, artefato=artefato)

    assert rel["bloqueios"] == [] and rel["aplicar"] is False
    assert _contar(nuvem, "market.brapi_raw_payloads") == 2
    with local.connect() as c:
        assert not c.dialect.has_table(c, "brapi_remote_retirada", schema="market")
    assert chamadas == []


def test_apply_com_bloqueio_nao_grava_nem_apaga(ambiente):
    artefato, chamadas = ambiente
    linhas = [_linha(1), _linha(2)]
    nuvem, local = _montar(linhas, [{**linhas[0], "id": 1001}], linhas[:1])

    rel = rt.executar(nuvem, local, aplicar=True, agora=AGORA, artefato=artefato)

    assert rel["abortado"]
    assert _contar(nuvem, "market.brapi_raw_payloads") == 2
    with local.connect() as c:
        assert not c.dialect.has_table(c, "brapi_remote_retirada", schema="market")
    assert chamadas == []


def test_apply_grava_o_mapa_no_armazem_e_apaga_so_os_ids_conferidos(ambiente, monkeypatch):
    artefato, chamadas = ambiente
    linhas = [_linha(1), _linha(2, sha="igual"), _linha(3, sha="igual", dias=9)]
    local_ids = [{**linhas[0], "id": 1001}, {**linhas[1], "id": 1002}]
    nuvem, local = _montar(linhas, local_ids, linhas)

    # Um payload que chega à nuvem DEPOIS da leitura não está na lista conferida.
    ler_original = rt.ler_nuvem

    def _ler_e_chegar_mais_um(conn):
        dados = ler_original(conn)
        with nuvem.begin() as c2:
            c2.execute(text("""INSERT INTO market.brapi_raw_payloads
                (id, ticker, endpoint, fetched_at, request_status, content_sha256)
                VALUES (99, 'NOVO3', 'quote', :f, 'success', 'novo')"""),
                {"f": AGORA - timedelta(days=5)})
        return dados

    monkeypatch.setattr(rt, "ler_nuvem", _ler_e_chegar_mais_um)
    rel = rt.executar(nuvem, local, aplicar=True, agora=AGORA, artefato=artefato)

    assert rel["bloqueios"] == [] and rel["apagadas"] == 3 and rel["mapa_gravado"] == 3
    with nuvem.connect() as c:
        assert [r[0] for r in c.execute(text(
            "SELECT id FROM market.brapi_raw_payloads"))] == [99]
    with local.connect() as c:
        mapa = {r.remote_id: (r.local_payload_id, r.casamento) for r in c.execute(text(
            f"SELECT remote_id, local_payload_id, casamento FROM {rt.MAPA}"))}
    assert mapa == {1: (1001, "chave"), 2: (1002, "chave"), 3: (1002, "hash")}
    assert chamadas == ["vacuum"]


def test_mapa_recusa_destino_remoto():
    from core.destino_local import DestinoRemotoRecusado

    remoto = create_engine("postgresql+psycopg2://u:p@db.exemplo.supabase.co/postgres")
    with pytest.raises(DestinoRemotoRecusado):
        rt.gravar_mapa(remoto, [], {"por_chave": {}, "por_hash": {}}, "lote")


# --- o que nunca chega à nuvem ------------------------------------------------

def test_nenhum_drop_create_ou_truncate_sobre_a_tabela_da_nuvem():
    """DROP/CREATE reinicia o BIGSERIAL; TRUNCATE pula a conferência por id."""
    fonte = (ROOT / "scripts" / "retirar_brapi_raw_nuvem.py").read_text(encoding="utf-8")
    sqls = [n.value for n in ast.walk(ast.parse(fonte))
            if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    sqls += [n.values[0].value for n in ast.walk(ast.parse(fonte))
             if isinstance(n, ast.JoinedStr) and n.values
             and isinstance(n.values[0], ast.Constant)]
    for s in sqls:
        u = s.upper()
        assert "TRUNCATE" not in u or "nunca" in s.lower(), s
        assert "DROP " not in u or "nunca" in s.lower() or "DROP/CREATE" in s, s
    # O único CREATE é o do mapa, e ele só vai para o armazém.
    assert "CREATE TABLE IF NOT EXISTS {MAPA}" in fonte
    assert fonte.count("CREATE TABLE") == 1


def test_sem_apply_o_script_so_simula():
    fonte = (ROOT / "scripts" / "retirar_brapi_raw_nuvem.py").read_text(encoding="utf-8")
    assert '"--apply"' in fonte and "aplicar=args.apply" in fonte
