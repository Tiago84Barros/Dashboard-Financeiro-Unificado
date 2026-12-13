"""A carga de FII antigo grava so no armazem local, mesmo com segredo remoto.

``core.config._get_secret`` da prioridade ao ``st.secrets`` sobre o ambiente.
Um ``.streamlit/secrets.toml`` com ``SUPABASE_UNIFICADO_URL`` remoto faria
``get_engine()`` apontar para a nuvem. O script nao pode depender disso.
"""
from __future__ import annotations

import pytest

import scripts.carregar_fii_historico_antigo as carga

URL_LOCAL = "postgresql://u:s@localhost:5433/db"
URL_REMOTA = "postgresql://u:s@aws-1-sa-east-1.pooler.supabase.com:5432/postgres"


def test_url_remota_do_armazem_e_recusada(monkeypatch):
    monkeypatch.setenv("WAREHOUSE_DB_URL", URL_REMOTA)
    with pytest.raises(SystemExit, match="nao e o armazem local"):
        carga._engine_do_armazem_local()


def test_engine_nasce_da_url_do_armazem_local(monkeypatch):
    monkeypatch.setenv("WAREHOUSE_DB_URL", URL_LOCAL)
    engine = carga._engine_do_armazem_local()
    try:
        assert engine.url.host == "localhost"
        assert engine.url.port == 5433
    finally:
        engine.dispose()


def test_apply_ignora_secrets_remoto_e_nunca_pede_o_engine_principal(monkeypatch):
    """st.secrets aponta para a nuvem; a gravacao usa a engine local mesmo assim."""
    import streamlit as st

    monkeypatch.setattr(st, "secrets", {"SUPABASE_UNIFICADO_URL": URL_REMOTA,
                                        "DATABASE_URL": URL_REMOTA}, raising=False)
    monkeypatch.setenv("SUPABASE_UNIFICADO_URL", URL_REMOTA)
    monkeypatch.setenv("WAREHOUSE_DB_URL", URL_LOCAL)

    from data_pipeline.market import fii_b3_history as hist

    def _proibido():
        raise AssertionError("get_pipeline_engine nao pode ser usado na carga antiga")

    usados = {}

    def _falso_ingest(*, years=10, first_year=None, last_year=None, engine=None):
        usados["host"] = engine.url.host if engine is not None else None
        return {"status": "completed", "errors": []}

    monkeypatch.setattr(hist, "get_pipeline_engine", _proibido)
    monkeypatch.setattr(hist, "ingest_b3_history", _falso_ingest)
    monkeypatch.setattr("sys.argv", ["x", "--de", "2002", "--ate", "2009", "--apply"])
    assert carga.main() == 0
    assert usados["host"] == "localhost"


def test_ingest_usa_a_engine_passada_e_nao_a_do_pipeline(monkeypatch):
    from data_pipeline.market import fii_b3_history as hist

    monkeypatch.setattr(hist, "get_pipeline_engine",
                        lambda: (_ for _ in ()).throw(AssertionError("nao deveria ser chamado")))

    class _Conn:
        def __enter__(self):
            raise RuntimeError("parou aqui, depois de escolher a engine")

        def __exit__(self, *a):
            return False

    class _Engine:
        def begin(self):
            return _Conn()

    with pytest.raises(RuntimeError, match="parou aqui"):
        hist.ingest_b3_history(first_year=2002, last_year=2002, engine=_Engine())


def test_backfill_de_documentos_recusa_engine_remota():
    """Gemeo: o backfill de documentos so trocava variaveis de ambiente."""
    from types import SimpleNamespace

    import scripts.backfill_fii_documents_local as backfill

    remota = SimpleNamespace(url=SimpleNamespace(host="aws-1-sa-east-1.pooler.supabase.com"))
    with pytest.raises(SystemExit, match="nao e o armazem local"):
        backfill._exigir_armazem_local(remota)
    backfill._exigir_armazem_local(SimpleNamespace(url=SimpleNamespace(host="localhost")))
