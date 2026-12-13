"""Payload bruto da brapi fora do Supabase: desvio para arquivo, importação, procedência.

Tudo sintético: o repositório é público, nenhum payload real entra aqui.
"""
from __future__ import annotations

import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml
from sqlalchemy import create_engine, event, text

from data_pipeline.market import brapi_raw_arquivo as arquivo

ROOT = Path(__file__).resolve().parents[1]


class _ConnProibida:
    """Qualquer acesso ao banco falha: o desvio não pode tocar a conexão."""

    def __getattr__(self, nome):
        raise AssertionError(f"save_raw_payload tocou a conexão ({nome})")


def _sqlite_com_market():
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _anexa(dbapi_conn, _rec):
        dbapi_conn.execute("ATTACH DATABASE ':memory:' AS market")

    return engine


# --- o desvio para arquivo -------------------------------------------------

def test_com_o_desvio_ligado_o_payload_vai_para_o_arquivo_e_nao_para_o_banco(
        monkeypatch, tmp_path):
    from data_pipeline.market import repository as repo

    destino = tmp_path / "brapi_raw" / "brapi_raw.jsonl.gz"
    monkeypatch.setenv(arquivo.ENV, str(destino))
    coleta = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)

    pid = repo.save_raw_payload(
        _ConnProibida(), "XPTO11", "quote_fii_full", {"results": [{"symbol": "XPTO11"}]},
        request_params={"range": "1d"}, http_status=200, collected_at=coleta,
        request_fingerprint="fp-sintetico")
    repo.save_raw_payload(_ConnProibida(), "XPTO11", "quote_fii_full", None,
                          status="error", error="x" * 900)

    assert pid is None
    regs = list(arquivo.ler(destino))
    assert [r["request_status"] for r in regs] == ["success", "error"]
    assert regs[0]["payload"] == {"results": [{"symbol": "XPTO11"}]}
    assert regs[0]["collected_at"] == coleta.isoformat()
    assert regs[0]["request_fingerprint"] == "fp-sintetico"
    assert regs[0]["fetched_at"]  # hora da coleta, não da importação
    assert len(regs[1]["error_message"]) == 500
    assert set(regs[0]) == set(arquivo.CAMPOS)


def test_sem_o_desvio_nao_ha_destino(monkeypatch):
    monkeypatch.delenv(arquivo.ENV, raising=False)
    assert arquivo.destino() is None
    monkeypatch.setenv(arquivo.ENV, "   ")
    assert arquivo.destino() is None


def test_arquivo_truncado_e_recusado_inteiro(tmp_path):
    destino = tmp_path / "a.jsonl.gz"
    for i in range(50):
        arquivo.acrescentar(destino, arquivo.registro(
            ticker=f"T{i}", endpoint="quote", payload={"i": i}, status="success",
            error=None, request_params=None, response_headers=None, http_status=200,
            source="brapi.dev", source_published_at=None, request_fingerprint=None,
            collected_at=None))
    dados = destino.read_bytes()
    assert len(list(arquivo.ler_bytes(dados))) == 50
    with pytest.raises(ValueError, match="truncado"):
        list(arquivo.ler_bytes(dados[:-20]))


def test_linha_de_outro_formato_e_recusada():
    dados = gzip.compress(b'{"formato":"outro"}\n')
    with pytest.raises(ValueError, match="formato"):
        list(arquivo.ler_bytes(dados))


def test_fetched_at_da_coleta_chega_ao_insert(monkeypatch):
    """Sem isso o importador gravaria a hora da importação, e o lote de FII
    (`_latest_fii_payloads`, por janela de `fetched_at`) se misturaria."""
    from data_pipeline.market import repository as repo

    monkeypatch.delenv(arquivo.ENV, raising=False)
    monkeypatch.setattr(repo, "_db_cols",
                        lambda _c, _t: {"content_sha256", "fetched_at"})
    vistos = []

    class _Res:
        def __init__(self, valor):
            self._v = valor

        def scalar(self):
            return self._v

    class _Conn:
        def execute(self, sql, params=None):
            vistos.append((str(sql), params or {}))
            return _Res(7 if "INSERT" in str(sql) else None)

    quando = datetime(2026, 11, 30, 22, 15, tzinfo=timezone.utc)
    assert repo.save_raw_payload(_Conn(), "XPTO11", "quote", {"a": 1},
                                 fetched_at=quando) == 7
    sql, params = next(v for v in vistos if "INSERT" in v[0])
    assert "fetched_at" in sql and params["fetched"] == quando


# --- os workflows ----------------------------------------------------------

def _jobs_que_coletam():
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        dados = yaml.safe_load(wf.read_text(encoding="utf-8"))
        for nome, job in (dados.get("jobs") or {}).items():
            passos = job.get("steps") or []
            if any("run_market_ingest.py" in str(p.get("run", "")) for p in passos) \
                    and "DATABASE_URL" in json.dumps(job.get("env") or {}):
                yield wf.name, nome, job


def test_todo_job_que_coleta_a_brapi_no_github_desvia_o_bruto_para_artefato():
    """Um job novo que roda a ingestão com o banco remoto e esquece o desvio
    volta a gravar o payload bruto no Supabase (~77 MB em 12/12/2026)."""
    achados = list(_jobs_que_coletam())
    assert achados, "nenhum job de coleta encontrado: o filtro deste teste quebrou"
    for wf, nome, job in achados:
        caminho = job["env"].get(arquivo.ENV)
        assert caminho and caminho.startswith("brapi_raw/"), (wf, nome)
        uploads = [p for p in job["steps"]
                   if str(p.get("uses", "")).startswith("actions/upload-artifact@")]
        assert len(uploads) == 1, (wf, nome)
        passo = uploads[0]
        assert passo.get("if") == "always()", (wf, nome)
        assert passo["with"]["path"].rstrip("/") == "brapi_raw", (wf, nome)
        assert passo["with"]["name"].startswith("brapi-raw-${{ github.run_id }}-"), (wf, nome)


# --- tabela vazia conta como ausente -----------------------------------------

def test_tabela_de_payloads_vazia_conta_como_ausente():
    from core.b3_validation import payloads_brutos_presentes

    engine = _sqlite_com_market()
    with engine.connect() as conn:
        assert payloads_brutos_presentes(conn) is False
        conn.execute(text("CREATE TABLE market.brapi_raw_payloads (id INTEGER PRIMARY KEY)"))
        assert payloads_brutos_presentes(conn) is False
        conn.execute(text("INSERT INTO market.brapi_raw_payloads VALUES (1)"))
        assert payloads_brutos_presentes(conn) is True


def test_linhagem_com_a_tabela_vazia_cai_no_artefato_do_armazem(tmp_path):
    """Depois da retirada o Supabase fica com a tabela vazia: medir ali daria
    tudo como "ponteiro órfão". A contagem tem de vir do armazém."""
    from core.b3_validation import lineage_counts

    agora = datetime(2026, 12, 13, tzinfo=timezone.utc)
    artefato = tmp_path / "b3_linhagem.json"
    artefato.write_text(json.dumps({
        "schema": "b3_linhagem.v1", "gerado_em": "2026-12-12T03:00:00+00:00",
        "base": "armazem_local",
        "tabelas": {"market.income_statements": {
            "rows": 3, "pointer_rows": 3, "traced_rows": 3, "dangling_rows": 0,
            "impossible_rows": 0}},
    }), encoding="utf-8")
    engine = _sqlite_com_market()
    with engine.connect() as conn:
        conn.execute(text("CREATE TABLE market.brapi_raw_payloads (id INTEGER PRIMARY KEY)"))
        conn.execute(text("""CREATE TABLE market.income_statements (
            ticker TEXT, period TEXT, first_seen_at TEXT, raw_payload_id INTEGER)"""))
        conn.execute(text("INSERT INTO market.income_statements VALUES ('X','annual','2026',9)"))
        medida = lineage_counts(conn, "market.income_statements",
                                artefato=artefato, agora=agora)
    assert medida["verificacao"] == "artefato_armazem"
    assert medida["traced_rows"] == 3 and medida["dangling_rows"] == 0
    assert medida["rows_banco_atual"] == 1


# --- o importador ----------------------------------------------------------

def _artefato(id_, nome, criado, *, expirado=False, run=None):
    return {"id": id_, "name": nome, "expired": expirado, "created_at": criado,
            "size_in_bytes": 10, "run_id": run or id_ * 100}


def _executor(artefatos, conteudos):
    """Finge o `gh`: lista os artefatos e "baixa" um .jsonl.gz por nome."""
    chamadas = []

    def executar(args):
        chamadas.append(args)
        if args[:2] == ["gh", "api"]:
            return "\n".join(json.dumps(a) for a in artefatos).encode()
        if args[:3] == ["gh", "run", "download"]:
            nome = args[args.index("--name") + 1]
            pasta = Path(args[args.index("--dir") + 1])
            (pasta / "brapi_raw.jsonl.gz").write_bytes(conteudos[nome])
            return b""
        raise AssertionError(args)

    executar.chamadas = chamadas
    return executar


def _gz(*registros):
    return gzip.compress("".join(json.dumps(r) + "\n" for r in registros).encode())


def _reg(ticker, fetched):
    return arquivo.registro(
        ticker=ticker, endpoint="quote_fii_full", payload={"t": ticker},
        status="success", error=None, request_params=None, response_headers=None,
        http_status=200, source="brapi.dev", source_published_at=None,
        request_fingerprint=None, collected_at=None,
        agora=datetime.fromisoformat(fetched))


@pytest.fixture
def armazem(monkeypatch):
    """SQLite com `market.brapi_raw_payloads` e uma `save_raw_payload` dublê."""
    import scripts.importar_brapi_raw_actions as imp

    monkeypatch.delenv(arquivo.ENV, raising=False)
    engine = _sqlite_com_market()
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE market.brapi_raw_payloads (
            id INTEGER PRIMARY KEY, ticker TEXT, fetched_at TEXT)"""))
    gravados = []

    def _gravar(conn, reg):
        gravados.append(reg)
        if reg["ticker"] == "QUEBRA":
            raise RuntimeError("falha sintética")
        return conn.execute(text(
            "INSERT INTO market.brapi_raw_payloads (ticker, fetched_at) "
            "VALUES (:t, :f) RETURNING id"),
            {"t": reg["ticker"], "f": reg["fetched_at"]}).scalar()

    monkeypatch.setattr(imp, "gravar_registro", _gravar)
    return imp, engine, gravados


def test_importador_simula_por_omissao_e_nao_baixa_nada(armazem):
    imp, engine, gravados = armazem
    ex = _executor([_artefato(2, "brapi-raw-2-refresh-fiis", "2026-12-02T03:00:00Z")], {})
    rel = imp.executar_importacao(engine, aplicar=False, executar=ex)
    assert rel["dry_run"] is True
    assert rel["pendentes"] == ["brapi-raw-2-refresh-fiis"]
    assert gravados == []
    assert all(c[:3] != ["gh", "run", "download"] for c in ex.chamadas)
    with engine.connect() as conn:  # simulação não cria o livro
        assert conn.execute(text(
            "SELECT count(*) FROM market.sqlite_master WHERE name='brapi_actions_importados'"
        )).scalar() == 0


def test_importador_grava_em_ordem_registra_e_nao_repete(armazem):
    imp, engine, gravados = armazem
    artefatos = [
        _artefato(5, "brapi-raw-5-refresh-fiis", "2026-12-03T03:00:00Z"),
        _artefato(4, "brapi-raw-4-refresh-fiis", "2026-12-02T03:00:00Z"),
        _artefato(1, "brapi-raw-1-refresh-fiis", "2026-11-01T03:00:00Z", expirado=True),
    ]
    conteudos = {
        "brapi-raw-4-refresh-fiis": _gz(_reg("AAAA11", "2026-12-02T02:00:00+00:00")),
        "brapi-raw-5-refresh-fiis": _gz(_reg("BBBB11", "2026-12-03T02:00:00+00:00"),
                                        _reg("CCCC11", "2026-12-03T02:01:00+00:00")),
    }
    rel = imp.executar_importacao(engine, aplicar=True,
                                  executar=_executor(artefatos, conteudos))
    assert rel["falhas"] == []
    assert rel["perdidos_por_expirar"] == ["brapi-raw-1-refresh-fiis"]
    # Mais antigo primeiro: a cadeia de `supersedes_id` depende disso.
    assert [g["ticker"] for g in gravados] == ["AAAA11", "BBBB11", "CCCC11"]
    assert [i["inseridos"] for i in rel["importados"]] == [1, 2]
    # O fetched_at gravado é o da coleta.
    with engine.connect() as conn:
        assert conn.execute(text(
            "SELECT fetched_at FROM market.brapi_raw_payloads WHERE ticker='AAAA11'"
        )).scalar() == "2026-12-02T02:00:00+00:00"

    gravados.clear()
    ex = _executor(artefatos, conteudos)
    rel = imp.executar_importacao(engine, aplicar=True, executar=ex)
    assert rel["pendentes"] == [] and rel["ja_importados"] == 2 and gravados == []
    assert all(c[:3] != ["gh", "run", "download"] for c in ex.chamadas)


def test_artefato_que_falha_nao_e_registrado_e_volta_na_proxima(armazem):
    imp, engine, _ = armazem
    artefatos = [_artefato(7, "brapi-raw-7-refresh-b3", "2026-12-04T03:00:00Z"),
                 _artefato(8, "brapi-raw-8-refresh-fiis", "2026-12-05T03:00:00Z")]
    conteudos = {
        "brapi-raw-7-refresh-b3": _gz(_reg("DDDD3", "2026-12-04T02:00:00+00:00"),
                                      _reg("QUEBRA", "2026-12-04T02:01:00+00:00")),
        "brapi-raw-8-refresh-fiis": _gz(_reg("EEEE11", "2026-12-05T02:00:00+00:00")),
    }
    rel = imp.executar_importacao(engine, aplicar=True,
                                  executar=_executor(artefatos, conteudos))
    assert [f["artefato"] for f in rel["falhas"]] == ["brapi-raw-7-refresh-b3"]
    assert [i["artefato"] for i in rel["importados"]] == ["brapi-raw-8-refresh-fiis"]
    with engine.connect() as conn:
        # A transação do artefato que falhou voltou inteira: nem o DDDD3 ficou.
        assert conn.execute(text(
            "SELECT count(*) FROM market.brapi_raw_payloads WHERE ticker='DDDD3'")).scalar() == 0
    rel = imp.executar_importacao(engine, aplicar=False,
                                  executar=_executor(artefatos, conteudos))
    assert rel["pendentes"] == ["brapi-raw-7-refresh-b3"]


def test_importador_recusa_rodar_com_o_desvio_ligado(armazem, monkeypatch):
    """Com o desvio ligado, a regravação iria para outro arquivo e o artefato
    ficaria marcado como importado sem ter entrado no banco."""
    imp, engine, _ = armazem
    monkeypatch.setenv(arquivo.ENV, "x/brapi_raw.jsonl.gz")
    with pytest.raises(RuntimeError, match=arquivo.ENV):
        imp.executar_importacao(engine, aplicar=True, executar=_executor([], {}))


def test_importador_recusa_banco_remoto(monkeypatch):
    import scripts.importar_brapi_raw_actions as imp
    from core.destino_local import DestinoRemotoRecusado

    monkeypatch.delenv(arquivo.ENV, raising=False)
    engine = create_engine("postgresql+psycopg2://u:p@db.exemplo.supabase.co:5432/postgres")
    with pytest.raises(DestinoRemotoRecusado):
        imp.executar_importacao(engine, aplicar=True, executar=_executor([], {}))


def test_importacao_roda_antes_da_poda_na_rotina():
    """A poda renormaliza as demonstrações a partir do armazém: o payload que
    chegou do GitHub tem de estar lá antes."""
    from core.publicacao_agenda import ALVOS

    ordem = [a.chave for a in ALVOS]
    assert ordem.index("brapi_raw_actions") < ordem.index("brapi_raw_poda")
