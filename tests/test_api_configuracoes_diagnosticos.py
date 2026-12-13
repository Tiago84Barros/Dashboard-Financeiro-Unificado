"""API da ⚙️ Configurações: abas 🔄 Dados de mercado e 🗄️ Banco de dados.

Só leitura. Os testes conferem três coisas:

* a API monta as linhas com as MESMAS funções de ``core.diagnostico_ambiente``
  que o Streamlit usa;
* nenhuma função que grava (semear o registro, criar as tabelas do pipeline,
  rodar job, criar schema) é chamada;
* nenhum segredo sai: mensagem de erro de job é mascarada antes do corte, e o
  erro de medição do banco não vira texto na resposta.

Todo dado aqui é sintético (``job_teste``, ``tabela_um``).
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main  # noqa: E402
from core import diagnostico_ambiente as diag  # noqa: E402
from core.config import settings  # noqa: E402

cliente = TestClient(main.app, base_url="http://127.0.0.1")
_DADOS = "/api/configuracoes/dados-mercado"
_BANCO = "/api/configuracoes/banco"

from etl.schema_setup import inspecionar_schema as _INSPECAO_REAL  # noqa: E402
from etl.schema_setup import inspecionar_tabelas as _INSPECAO_TABELAS_REAL  # noqa: E402

# Chave sintética com o formato que o detector reconhece; nunca é real.
_CHAVE = "sk-ant-api03-" + "A" * 40
_URL_COM_CHAVE = f"https://api.exemplo.test/v1/dados?apikey={_CHAVE}"

_QUANDO = datetime(2026, 1, 5, 12, 30, tzinfo=timezone.utc)


def _fonte(job: str, status: str | None, **extra) -> dict:
    base = {
        "job_name": job, "description": f"Fonte {job}", "frequency": "diario",
        "freshness_status": status, "last_success_at": _QUANDO,
        "last_records_inserted": 3, "last_error_message": None,
    }
    base.update(extra)
    return base


@pytest.fixture
def proibidos(monkeypatch):
    """Faz qualquer escrita do pipeline ou do schema estourar o teste."""
    import data_pipeline.orchestrator as orq
    import data_pipeline.update_registry as reg
    import data_pipeline.utils.db_utils as dbu
    import etl.schema_setup as schema

    chamadas: list[str] = []

    def _barra(nome):
        def _f(*_a, **_k):
            chamadas.append(nome)
            raise AssertionError(f"{nome} grava e não pode ser chamado pela API")
        return _f

    monkeypatch.setattr(reg, "seed_registry", _barra("seed_registry"))
    monkeypatch.setattr(dbu, "ensure_pipeline_tables", _barra("ensure_pipeline_tables"))
    monkeypatch.setattr(orq, "run_updates", _barra("run_updates"))
    monkeypatch.setattr(schema, "criar_schema", _barra("criar_schema"))
    return chamadas


@pytest.fixture
def pipeline(monkeypatch, proibidos):
    import data_pipeline.orchestrator as orq
    import data_pipeline.update_registry as reg
    import etl.schema_setup as schema_setup

    estado = {
        "tabelas": True,
        "registry": [
            _fonte("job_teste", "updated"),
            _fonte("job_dois", "error", last_error_message=f"falhou em {_URL_COM_CHAVE}"),
            _fonte("job_tres", None, description="x" * 70, frequency="manual"),
        ],
        "logs": [
            {"started_at": _QUANDO, "job_name": "job_teste", "status": "success",
             "records_inserted": 2, "records_failed": 0, "execution_time_seconds": 1.25,
             "error_message": None},
            {"started_at": _QUANDO, "job_name": "job_dois", "status": "failed",
             "records_inserted": None, "records_failed": 1, "execution_time_seconds": None,
             "error_message": f"HTTP 500 {_URL_COM_CHAVE}"},
        ],
        "chamadas": {},
    }

    def _registry(active_only=False, *, estrito=False):
        estado["chamadas"]["active_only"] = active_only
        estado["chamadas"]["estrito_registry"] = estrito
        if estado.get("falha_leitura"):
            raise RuntimeError("leitura negada")
        return estado["registry"]

    def _logs(limit=50, *, estrito=False):
        estado["chamadas"]["limit"] = limit
        estado["chamadas"]["estrito_logs"] = estrito
        return estado["logs"]

    def _ultima(*, estrito=False):
        estado["chamadas"]["estrito_ultima"] = estrito
        return _QUANDO

    monkeypatch.setattr(settings, "SUPABASE_UNIFICADO_URL", "postgresql://teste")
    def _inspecionar(nomes):
        if estado["tabelas"] is None:
            return None
        return {n: estado["tabelas"] for n in nomes}

    monkeypatch.setattr(schema_setup, "inspecionar_tabelas", _inspecionar)
    monkeypatch.setattr(reg, "get_registry", _registry)
    monkeypatch.setattr(orq, "get_recent_update_logs", _logs)
    monkeypatch.setattr(orq, "get_last_global_update", _ultima)
    return estado


def _get(rota: str) -> dict:
    resp = cliente.get(rota)
    assert resp.status_code == 200, resp.text
    return resp.json()


# ── 🔄 Dados de mercado ────────────────────────────────────────────────────────

def test_dados_mercado_usa_as_linhas_do_core(pipeline, proibidos):
    corpo = _get(_DADOS)
    assert corpo["disponivel"] and corpo["pipeline_pronto"]
    assert corpo["resumo"] == diag.resumo_fontes(pipeline["registry"], _QUANDO)
    assert corpo["resumo"]["ok"] == 1 and corpo["resumo"]["precisam"] == 2
    assert corpo["resumo"]["detalhe_precisam"] == "2 fonte(s) exigem atenção"
    esperado = [diag.linha_fonte(s) for s in pipeline["registry"]]
    assert corpo["fontes"] == esperado
    assert corpo["fontes"][2]["Status"] == "⚪ Nunca atualizado"
    assert corpo["fontes"][2]["O que atualiza"].endswith("…")
    assert corpo["fontes"][2]["Frequência"] == "Manual"
    assert corpo["log"] == [diag.linha_log(lg) for lg in pipeline["logs"]]
    # Os botões de "Executar fonte": a de frequência manual não ganha botão.
    assert [e["job"] for e in corpo["executaveis"]] == ["job_teste", "job_dois"]
    assert corpo["log"][0]["Tempo"] == "1.2s" or corpo["log"][0]["Tempo"] == "1.3s"
    assert corpo["log"][1]["Tempo"] == "—" and corpo["log"][1]["Inserts"] == 0
    assert pipeline["chamadas"]["active_only"] is True and pipeline["chamadas"]["limit"] == 20
    assert proibidos == []


def test_dados_mercado_le_em_modo_estrito(pipeline):
    _get(_DADOS)
    ch = pipeline["chamadas"]
    assert ch["estrito_registry"] and ch["estrito_logs"] and ch["estrito_ultima"]


def test_leitura_que_falha_nao_vira_tudo_em_dia(pipeline, proibidos):
    """SELECT negado não é "nenhuma fonte, tudo em dia" (Codex, #915)."""
    pipeline["falha_leitura"] = True
    corpo = _get(_DADOS)
    assert corpo["conferido"] is False and not corpo["pipeline_pronto"]
    assert "resumo" not in corpo and "fontes" not in corpo and "log" not in corpo
    assert proibidos == []


class _ConexaoQueFalha:
    def __enter__(self):
        raise RuntimeError("permissão negada")

    def __exit__(self, *_a):
        return False


class _EngineSemLeitura:
    """Engine sintético: o catálogo responde, mas o SELECT é negado."""

    def connect(self):
        return _ConexaoQueFalha()


def test_leitores_reais_no_modo_estrito_relancam(monkeypatch):
    import data_pipeline.orchestrator as orq
    import data_pipeline.update_registry as reg
    import data_pipeline.utils.db_utils as dbu

    monkeypatch.setattr(dbu, "get_pipeline_engine", lambda: _EngineSemLeitura())
    monkeypatch.setattr(dbu, "table_exists", lambda _t: True)
    # Modo padrão (orquestrador): continua engolindo a falha.
    assert reg.get_registry(active_only=True) == []
    assert orq.get_recent_update_logs(limit=5) == []
    assert orq.get_last_global_update() is None
    # Modo estrito (telas de diagnóstico): a falha sobe.
    for chamada in (
        lambda: reg.get_registry(active_only=True, estrito=True),
        lambda: orq.get_recent_update_logs(limit=5, estrito=True),
        lambda: orq.get_last_global_update(estrito=True),
    ):
        with pytest.raises(RuntimeError):
            chamada()


def test_leitores_estritos_sem_engine_relancam(monkeypatch):
    import data_pipeline.orchestrator as orq
    import data_pipeline.update_registry as reg
    import data_pipeline.utils.db_utils as dbu

    monkeypatch.setattr(dbu, "get_pipeline_engine", lambda: None)
    assert reg.get_registry() == []
    with pytest.raises(RuntimeError):
        reg.get_registry(estrito=True)
    with pytest.raises(RuntimeError):
        orq.get_last_global_update(estrito=True)


def test_erro_de_job_sai_mascarado(pipeline):
    corpo = _get(_DADOS)
    texto = str(corpo)
    assert _CHAVE not in texto
    assert _CHAVE[:20] not in texto
    assert corpo["fontes"][1]["Erro"].startswith("falhou em")
    assert len(corpo["fontes"][1]["Erro"]) <= 80
    assert len(corpo["log"][1]["Erro"]) <= 60


def test_mascara_antes_de_cortar():
    # Se cortasse antes, sobraria um pedaço da chave que o detector já não pega.
    texto = "x" * 50 + " " + _CHAVE
    assert _CHAVE[:10] not in diag.erro_seguro(texto, 60)


def test_pipeline_sem_tabelas_nao_cria(pipeline, proibidos):
    pipeline["tabelas"] = False
    corpo = _get(_DADOS)
    assert corpo["disponivel"] and not corpo["pipeline_pronto"]
    assert corpo["conferido"] is True
    assert "fontes" not in corpo
    assert proibidos == []


def test_pipeline_banco_fora_do_ar_nao_vira_tabela_ausente(pipeline, proibidos):
    """Banco inacessível é "não conferido", não "tabelas não criadas" (Codex, #915)."""
    pipeline["tabelas"] = None
    corpo = _get(_DADOS)
    assert corpo["disponivel"] and not corpo["pipeline_pronto"]
    assert corpo["conferido"] is False
    assert "fontes" not in corpo
    assert proibidos == []


def test_pipeline_inspecao_real_que_falha_nao_e_conferida(pipeline, monkeypatch):
    import etl.schema_setup as schema

    monkeypatch.setattr(schema, "inspecionar_tabelas", _INSPECAO_TABELAS_REAL)
    monkeypatch.setattr(schema, "get_engine", lambda: _EngineQueFalha())

    def _inspect(_e):
        raise RuntimeError("catálogo indisponível")

    monkeypatch.setattr(schema, "sa_inspect", _inspect)
    corpo = _get(_DADOS)
    assert corpo["conferido"] is False and not corpo["pipeline_pronto"]


def test_sem_banco(monkeypatch, proibidos):
    monkeypatch.setattr(settings, "SUPABASE_UNIFICADO_URL", "")
    corpo = _get(_DADOS)
    assert corpo["disponivel"] is False
    assert [linha["nome"] for linha in corpo["explicacao"]["linhas"]] == [
        n for n, _, _ in diag.EXPLICACAO_ATUALIZACAO]
    assert corpo["explicacao"]["nota"] == diag.NOTA_ATUALIZACAO


# ── 🗄️ Banco de dados ─────────────────────────────────────────────────────────

@pytest.fixture
def banco(monkeypatch, proibidos):
    import core.database as db
    import etl.schema_setup as schema

    estado = {
        "status": {"configurado": True, "conectado": True, "mock_mode": False},
        "storage": {
            "ok": True, "status": "attention", "message": "Uso em atenção.",
            "used_mb": 420.0, "limit_mb": 500.0, "remaining_mb": 80.0, "pct_used": 84.0,
            "top_tables": [{"table_name": "tabela_um", "total_bytes": 2_097_152, "total_mb": 2.0}],
        },
        "presenca": {"tabela_um": True, "tabela_dois": False},
    }
    monkeypatch.setattr(db, "get_db_status", lambda: estado["status"])
    monkeypatch.setattr(db, "get_database_storage_status", lambda: estado["storage"])
    monkeypatch.setattr(schema, "inspecionar_schema", lambda: estado["presenca"])
    monkeypatch.setattr(schema, "TABELAS_ESPERADAS", ["tabela_um", "tabela_dois"])
    return estado


def test_banco_conectado(banco, proibidos):
    corpo = _get(_BANCO)
    con = corpo["conexao"]
    assert con["configurado"] and con["conectado"] and not con["mock_mode"]
    assert con["avisos"] == settings.validate()
    cap = corpo["capacidade"]
    esperado = diag.cartoes_capacidade(banco["storage"])
    assert cap["uso"] == esperado["uso"] and cap["livre"] == esperado["livre"]
    assert cap["nivel"] == "alerta"
    assert cap["livre"]["detalhe"] == "Margem confortável, mas vale acompanhar"
    assert cap["maiores"] == [{"tabela": "tabela_um", "mb": 2.0, "bytes": 2_097_152}]
    assert corpo["schema"] == {"total": 2, "existentes": 1, "ausentes": ["tabela_dois"]}
    assert proibidos == []


def test_banco_nao_configurado_para_na_conexao(banco):
    banco["status"] = {"configurado": False, "conectado": False, "mock_mode": False}
    corpo = _get(_BANCO)
    assert corpo["capacidade"] is None and corpo["schema"] is None


def test_medicao_falha_nao_vaza_erro(banco):
    banco["storage"] = {"ok": False, "error": "OperationalError", "message": "x"}
    corpo = _get(_BANCO)
    assert corpo["capacidade"] == {"ok": False}


def test_schema_que_falha_vira_nulo(banco, monkeypatch):
    import etl.schema_setup as schema

    def _falha():
        raise RuntimeError(_URL_COM_CHAVE)

    monkeypatch.setattr(schema, "inspecionar_schema", _falha)
    corpo = _get(_BANCO)
    assert corpo["schema"] is None
    assert _CHAVE not in str(corpo)


class _EngineQueFalha:
    """Engine sintético: a inspeção do catálogo cai, como num banco fora do ar."""


@pytest.mark.parametrize("engine", [None, _EngineQueFalha()])
def test_inspecao_que_falha_e_desconhecida_nao_schema_vazio(engine, monkeypatch):
    """Banco fora do ar não pode virar "0/N tabelas, todas ausentes" (Codex, #915)."""
    import etl.schema_setup as schema

    def _inspect(_e):
        raise RuntimeError("catálogo indisponível")

    monkeypatch.setattr(schema, "get_engine", lambda: engine)
    monkeypatch.setattr(schema, "sa_inspect", _inspect)
    monkeypatch.setattr(schema, "TABELAS_ESPERADAS", ["tabela_um", "tabela_dois"])
    assert schema.inspecionar_schema() is None
    # O leitor antigo continua devolvendo tudo False para o criar_schema.
    assert schema.verificar_schema() == {"tabela_um": False, "tabela_dois": False}


def test_rota_banco_com_inspecao_real_que_falha_devolve_nulo(banco, monkeypatch):
    import etl.schema_setup as schema

    monkeypatch.setattr(schema, "inspecionar_schema", _INSPECAO_REAL)

    def _inspect(_e):
        raise RuntimeError("catálogo indisponível")

    monkeypatch.setattr(schema, "get_engine", lambda: _EngineQueFalha())
    monkeypatch.setattr(schema, "sa_inspect", _inspect)
    assert _get(_BANCO)["schema"] is None


def test_inspecao_ok_le_o_catalogo(monkeypatch):
    import etl.schema_setup as schema

    class _Insp:
        def get_table_names(self):
            return ["tabela_um", "outra"]

    monkeypatch.setattr(schema, "get_engine", lambda: _EngineQueFalha())
    monkeypatch.setattr(schema, "sa_inspect", lambda _e: _Insp())
    monkeypatch.setattr(schema, "TABELAS_ESPERADAS", ["tabela_um", "tabela_dois"])
    assert schema.inspecionar_schema() == {"tabela_um": True, "tabela_dois": False}
    assert schema.verificar_schema() == {"tabela_um": True, "tabela_dois": False}


def test_avisos_nao_trazem_valor_de_variavel(banco, monkeypatch):
    monkeypatch.setattr(settings, "MOCK_MODE", False)
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    corpo = _get(_BANCO)
    texto = str(corpo)
    assert "OWNER_USER_ID" in texto
    assert "postgresql://" not in texto


@pytest.mark.parametrize("restante,texto", [
    (10.0, "Margem apertada — planejar limpeza ou upgrade"),
    (100.0, "Margem confortável, mas vale acompanhar"),
    (300.0, "Margem ampla para novos dados"),
])
def test_faixas_de_espaco_livre(restante, texto):
    cap = diag.cartoes_capacidade({"status": "ok", "remaining_mb": restante})
    assert cap["livre"]["detalhe"] == texto
    assert cap["nivel"] == "sucesso"
