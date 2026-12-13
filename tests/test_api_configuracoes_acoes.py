"""⚙️ Configurações → 🔄 Dados de mercado e 🗄️ Banco de dados: os botões que gravam.

Dado sintético; pipeline e schema simulados -- nada aqui roda o pipeline de
verdade nem cria tabela. Confere que as rotas chamam as MESMAS funções do
Streamlit (``run_updates``, ``ensure_pipeline_tables``, ``criar_schema``), com
o grupo e a força que o botão do Streamlit usa; que toda rota exige o token e
recusa campo a mais; que criar tabela exige confirmação; que fonte fora da
lista executável é recusada; que duas execuções não correm juntas; e que erro
de job sai mascarado.
"""
from __future__ import annotations

import threading

import pytest
from fastapi.testclient import TestClient

import api.diagnosticos_acoes as acoes
import data_pipeline.orchestrator as orquestrador
import data_pipeline.update_registry as registro
import data_pipeline.utils.db_utils as db_utils
import etl.schema_setup as schema_setup
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core import diagnostico_ambiente as diag
from core.config import settings

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
# Montada em tempo de execução, para o varredor de segredos não a tomar por real.
SEGREDO = "postgresql://usuario:" + "senha_teste_123" + "@exemplo.test:5432/db"

REGISTRO = [
    {"job_name": "job_teste", "source_name": "Fonte Teste", "frequency": "diario"},
    {"job_name": "job_manual", "source_name": "Fonte Manual", "frequency": "manual"},
]


@pytest.fixture
def pipeline(monkeypatch):
    p: dict = {"chamadas": [], "criou": 0, "inicializou": 0}
    monkeypatch.setattr(settings, "SUPABASE_UNIFICADO_URL", "postgresql://exemplo.test/db")
    monkeypatch.setattr(registro, "get_registry", lambda active_only=True, estrito=False: list(REGISTRO))

    def run_updates(update_group="all", force=False):
        p["chamadas"].append((update_group, force))
        return {"status": "partial_success", "total_jobs": 2, "success_count": 1,
                "failed_count": 1, "skipped_count": 0,
                "results": [
                    {"job_name": "job_teste", "source_name": "Fonte Teste", "status": "success",
                     "records_inserted": 7, "records_failed": 0, "execution_time_seconds": 1.25},
                    {"job_name": "job_dois", "status": "failed", "records_inserted": 0,
                     "records_failed": 3, "execution_time_seconds": 0.5,
                     "error_message": f"falhou em {SEGREDO}"},
                ]}

    def criar_schema():
        p["criou"] += 1
        return {"ok": True, "criadas": ["tabela_um"], "ja_existiam": ["tabela_dois"], "erros": []}

    def ensure():
        p["inicializou"] += 1
        if p.get("ensure_ok"):
            return {"ok": True, "criadas": ["tabela_um"], "erros": []}
        return {"ok": False, "criadas": [], "erros": [f"sem acesso a {SEGREDO}"]}

    monkeypatch.setattr(orquestrador, "run_updates", run_updates)
    monkeypatch.setattr(schema_setup, "criar_schema", criar_schema)
    monkeypatch.setattr(db_utils, "ensure_pipeline_tables", ensure)
    return p


def test_atualizar_tudo_chama_run_updates_como_o_streamlit(pipeline):
    r = cliente.post("/api/configuracoes/dados-mercado/executar", json={}, headers=COM_TOKEN)
    assert r.status_code == 200
    assert pipeline["chamadas"] == [("all", False)]
    corpo = r.json()
    assert corpo["tom"] == "alerta"
    assert corpo["mensagem"] == "🟡 1 OK · 1 com falha · 0 pulados"
    assert corpo["detalhes"][0] == {"icone": "✅", "nome": "Fonte Teste", "inseridos": 7,
                                    "falhas": 0, "tempo": "1.2s", "erro": ""}
    assert corpo["detalhes"][1]["nome"] == "job_dois"


def test_forcar_atualizacao_e_fonte_individual_vao_forcadas(pipeline):
    cliente.post("/api/configuracoes/dados-mercado/executar", json={"forcar": True}, headers=COM_TOKEN)
    cliente.post("/api/configuracoes/dados-mercado/executar", json={"fonte": "job_teste"}, headers=COM_TOKEN)
    assert pipeline["chamadas"] == [("all", True), ("job_teste", True)]


def test_erro_de_job_sai_mascarado(pipeline):
    r = cliente.post("/api/configuracoes/dados-mercado/executar", json={}, headers=COM_TOKEN)
    assert "senha_teste_123" not in r.text
    assert r.json()["detalhes"][1]["erro"]


def test_fonte_fora_da_lista_executavel_e_recusada(pipeline):
    for fonte in ("job_manual", "job_que_nao_existe"):
        r = cliente.post("/api/configuracoes/dados-mercado/executar", json={"fonte": fonte},
                         headers=COM_TOKEN)
        assert r.status_code == 422
        assert r.json()["detail"] == acoes.FONTE_DESCONHECIDA
    assert pipeline["chamadas"] == []


def test_fonte_com_caractere_estranho_nem_chega_ao_registro(pipeline):
    r = cliente.post("/api/configuracoes/dados-mercado/executar", json={"fonte": "job;drop"},
                     headers=COM_TOKEN)
    assert r.status_code == 422
    assert pipeline["chamadas"] == []


def test_registro_fora_do_ar_nao_vira_fonte_desconhecida(pipeline, monkeypatch, caplog):
    def quebra(active_only=True, estrito=False):
        raise RuntimeError(SEGREDO)
    monkeypatch.setattr(registro, "get_registry", quebra)
    r = cliente.post("/api/configuracoes/dados-mercado/executar", json={"fonte": "job_teste"},
                     headers=COM_TOKEN)
    assert r.status_code == 503
    assert r.json()["detail"] == acoes.SEM_LEITURA
    assert "senha_teste_123" not in caplog.text
    assert pipeline["chamadas"] == []


def test_criar_tabelas_exige_confirmacao_e_chama_criar_schema(pipeline):
    sem = cliente.post("/api/configuracoes/banco/criar-tabelas", json={}, headers=COM_TOKEN)
    assert sem.status_code == 422
    falso = cliente.post("/api/configuracoes/banco/criar-tabelas", json={"confirmar": False},
                         headers=COM_TOKEN)
    assert falso.status_code == 422
    assert pipeline["criou"] == 0
    r = cliente.post("/api/configuracoes/banco/criar-tabelas", json={"confirmar": True},
                     headers=COM_TOKEN)
    assert r.status_code == 200
    assert r.json() == {"ok": True, "mensagem": "Criadas: tabela_um", "criadas": ["tabela_um"],
                        "erros": []}
    assert pipeline["criou"] == 1


def test_inicializar_pipeline_chama_ensure_e_mascara_o_erro(pipeline):
    r = cliente.post("/api/configuracoes/dados-mercado/inicializar", json={"confirmar": True},
                     headers=COM_TOKEN)
    assert r.status_code == 200
    assert pipeline["inicializou"] == 1
    corpo = r.json()
    assert corpo["ok"] is False
    assert corpo["mensagem"] == "Erros ao criar schema:"
    assert corpo["erros"] and "senha_teste_123" not in r.text
    pipeline["ensure_ok"] = True
    r = cliente.post("/api/configuracoes/dados-mercado/inicializar", json={"confirmar": True},
                     headers=COM_TOKEN)
    assert r.json()["mensagem"] == "Pipeline inicializado."


@pytest.mark.parametrize("caminho,corpo", [
    ("/api/configuracoes/dados-mercado/executar", {}),
    ("/api/configuracoes/dados-mercado/inicializar", {"confirmar": True}),
    ("/api/configuracoes/banco/criar-tabelas", {"confirmar": True}),
])
def test_toda_acao_exige_token_e_recusa_campo_a_mais(pipeline, caminho, corpo):
    assert cliente.post(caminho, json=corpo).status_code == 403
    assert cliente.post(caminho, json={**corpo, "extra": 1}, headers=COM_TOKEN).status_code == 422
    assert pipeline["chamadas"] == [] and pipeline["criou"] == 0 and pipeline["inicializou"] == 0


def test_sem_banco_configurado_nada_roda(pipeline, monkeypatch):
    for chave in ("SUPABASE_UNIFICADO_URL", "DATABASE_URL", "SUPABASE_DB_URL"):
        monkeypatch.setattr(settings, chave, "")
    for caminho, corpo in [("/api/configuracoes/dados-mercado/executar", {}),
                           ("/api/configuracoes/banco/criar-tabelas", {"confirmar": True})]:
        r = cliente.post(caminho, json=corpo, headers=COM_TOKEN)
        assert r.status_code == 422
        assert r.json()["detail"] == acoes.SEM_BANCO
    assert pipeline["chamadas"] == [] and pipeline["criou"] == 0


def test_duas_execucoes_nao_correm_juntas(pipeline, monkeypatch):
    dentro, solta = threading.Event(), threading.Event()

    def lenta(update_group="all", force=False):
        dentro.set()
        solta.wait(5)
        return {"status": "success", "total_jobs": 0, "success_count": 0,
                "failed_count": 0, "skipped_count": 0, "results": []}

    monkeypatch.setattr(orquestrador, "run_updates", lenta)
    primeira: dict = {}
    t = threading.Thread(target=lambda: primeira.update(
        r=cliente.post("/api/configuracoes/dados-mercado/executar", json={}, headers=COM_TOKEN)))
    t.start()
    assert dentro.wait(5)
    try:
        r = cliente.post("/api/configuracoes/banco/criar-tabelas", json={"confirmar": True},
                         headers=COM_TOKEN)
        assert r.status_code == 409
        assert r.json()["detail"] == acoes.OCUPADO
    finally:
        solta.set()
        t.join(5)
    assert primeira["r"].status_code == 200
    assert primeira["r"].json()["mensagem"] == "✅ 0/0 concluídos · 0 pulados por frequência"
    assert pipeline["criou"] == 0


def test_mensagens_do_resultado_seguem_o_streamlit():
    base = {"total_jobs": 3, "success_count": 2, "failed_count": 1, "skipped_count": 0, "results": []}
    assert diag.resultado_execucao({**base, "status": "failed"})["mensagem"] == "❌ 1/3 falharam"
    erro = diag.resultado_execucao({"status": "error", "error": f"x {SEGREDO}"})
    assert erro["tom"] == "erro" and "senha_teste_123" not in erro["mensagem"]
    assert diag.resultado_criacao({"ok": True, "criadas": []})["mensagem"] == "Nenhuma tabela nova."

