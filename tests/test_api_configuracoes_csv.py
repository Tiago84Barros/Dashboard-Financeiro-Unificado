"""⚙️ Configurações → Banco → Importar arquivo (CSV/Excel), na web.

Dados sintéticos (AAAA3, CCCC11, "CORRETORA TESTE"); a gravação é simulada --
nada aqui grava no banco. Confere que as rotas chamam as MESMAS funções de
``core.importacao_csv`` do Streamlit, como o dono configurado; que simular não
grava; que o resultado traz contadores e problemas por linha sem o conteúdo
da linha; que toda rota POST exige o token e recusa campo a mais; e que falha
do banco sai em frase neutra.
"""
from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

import api.configuracoes_csv as csv_
import core.importacao_csv as nucleo
from api.main import app
from api.seguranca_escrita import CABECALHO, TOKEN
from core.config import settings
from core.user_context import require_user

cliente = TestClient(app, base_url="http://127.0.0.1")
COM_TOKEN = {CABECALHO: TOKEN}
DONO = "88888888-8888-8888-8888-888888888888"
BASE = "/api/configuracoes/importacao/csv"

OPERACOES = (
    "ticker;tipo;quantidade;preco_unitario;data_operacao;taxas;corretora\n"
    "AAAA3;compra;100;38,20;10/02/2026;0,50;CORRETORA TESTE\n"
    "CCCC11;venda;10;95,00;15/03/2026;;\n"
    "AAAA3;doacao;5;1,00;16/03/2026;;\n"
)


def b64(texto: str) -> str:
    return base64.b64encode(texto.encode("utf-8")).decode("ascii")


def corpo(texto: str = OPERACOES, *, tipo: str = "operacoes", nome: str = "ops.csv") -> dict:
    return {"tipo": tipo, "nome": nome, "conteudo": b64(texto)}


@pytest.fixture(autouse=True)
def dono(monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", DONO)


@pytest.fixture
def banco(monkeypatch):
    """Gravação simulada; registra como quem e o quê."""
    b: dict = {"gravou": [], "uids": []}
    original = nucleo.importar_csv

    def importar(tipo, df, *, simular, engine=None):
        if simular:
            return original(tipo, df, simular=True)
        b["uids"].append(require_user())
        b["gravou"].append((tipo, len(df)))
        resumo = original(tipo, df, simular=True)
        resumo.update(simulado=False, transactions_imported=resumo["linhas_validas"])
        return resumo

    monkeypatch.setattr(nucleo, "importar_csv", importar)
    return b


def test_usa_o_modulo_do_streamlit():
    assert csv_.imp is nucleo


def test_contexto_tem_os_tipos_e_o_modelo():
    r = cliente.get(BASE)
    assert r.status_code == 200
    dados = r.json()
    assert [t["chave"] for t in dados["tipos"]] == list(nucleo.TIPOS)
    ops = next(t for t in dados["tipos"] if t["chave"] == "operacoes")
    assert ops["obrigatorias"] == list(nucleo.COLUNAS["operacoes"]["obrigatorias"])
    assert ops["modelo_csv"] == nucleo.modelo_csv("operacoes")
    assert dados["extensoes"] == ["csv", "xlsx"] and dados["tem_dono"] is True


def test_simular_valida_sem_gravar_e_mostra_a_previa(banco):
    r = cliente.post(f"{BASE}/simular", headers=COM_TOKEN, json=corpo())
    assert r.status_code == 200
    dados = r.json()
    resumo = dados["resumo"]
    assert resumo["simulado"] is True and resumo["status"] == "partial_success"
    assert resumo["linhas_validas"] == 2 and resumo["gravadas"] == 0
    assert resumo["erros_total"] == 1 and resumo["erros"][0].startswith("Linha 4")
    assert "doacao" not in resumo["erros"][0]  # nomeia a linha, não copia o conteúdo
    assert dados["previa"]["total"] == 3
    assert dados["previa"]["linhas"][0][0] == "AAAA3"
    assert banco["gravou"] == []


def test_importar_grava_como_dono(banco):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=corpo())
    assert r.status_code == 200
    resumo = r.json()["resumo"]
    assert resumo["simulado"] is False and resumo["gravadas"] == 2
    assert banco["gravou"] == [("operacoes", 3)] and banco["uids"] == [DONO]


def test_coluna_faltando_volta_no_resumo(banco):
    r = cliente.post(f"{BASE}/simular", headers=COM_TOKEN,
                     json=corpo("ticker;tipo\nAAAA3;compra\n"))
    assert r.status_code == 200
    resumo = r.json()["resumo"]
    assert resumo["status"] == "failed" and "Faltam colunas" in resumo["erros"][0]


@pytest.mark.parametrize("pedido", [
    corpo(nome="ops.pdf"),
    {"tipo": "operacoes", "nome": "ops.csv", "conteudo": "%%%não é base64%%%"},
])
def test_arquivo_invalido_e_422(banco, pedido):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=pedido)
    assert r.status_code == 422 and banco["gravou"] == []


def test_tipo_desconhecido_e_422(banco):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=corpo(tipo="ativos"))
    assert r.status_code == 422 and banco["gravou"] == []


def test_falha_do_banco_e_503_neutro(monkeypatch):
    def explode(tipo, df, *, simular, engine=None):
        raise RuntimeError("conexão recusada em host interno")

    monkeypatch.setattr(nucleo, "importar_csv", explode)
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=corpo())
    assert r.status_code == 503 and r.json()["detail"] == csv_.FALHA_BANCO


def test_sem_dono_e_503(banco, monkeypatch):
    monkeypatch.setattr(settings, "OWNER_USER_ID", "")
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN, json=corpo())
    assert r.status_code == 503 and banco["gravou"] == []


@pytest.mark.parametrize("rota", ["simular", "importar"])
def test_post_exige_token(banco, rota):
    assert cliente.post(f"{BASE}/{rota}", json=corpo()).status_code in (401, 403)
    assert banco["gravou"] == []


def test_campo_a_mais_e_recusado(banco):
    r = cliente.post(f"{BASE}/importar", headers=COM_TOKEN,
                     json={**corpo(), "usuario": "outro"})
    assert r.status_code == 422 and banco["gravou"] == []
