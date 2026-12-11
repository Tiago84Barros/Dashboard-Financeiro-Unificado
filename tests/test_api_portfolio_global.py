"""Tela Portfólio Global na API web (etapa 4h1). Dado sintético.

As contas são as de ``core.portfolio_global_tela``, conferidas contra o
Streamlit em ``tests/test_portfolio_global_tela.py``. Aqui se confere o
caminho: leitura, erro de carga, alocação mostrada, rota e o que a API não
pode fazer (gravar alocação ou lacuna).
"""
from __future__ import annotations

import inspect
import json

import pytest
from fastapi.testclient import TestClient

import api.portfolio_global_payload as pgp
from api.comum import TelaIndisponivel
from api.main import app
from api.telas import portfolio_global as rota
from core import portfolio_global_tela as tela
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_portfolio_global_tela import _ALVOS, _snaps

cliente = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture(autouse=True)
def _sem_lacuna(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)


def _fontes(monkeypatch, snaps=None, alocacao=None, falha=None):
    snaps = _snaps() if snaps is None else snaps
    alocacao = ({"targets": _ALVOS, "total_brl": 100000.0, "notes": None,
                 "renda_fixa": 0.1} if alocacao is None else alocacao)

    def carregar(classe):
        if falha is not None:
            raise falha
        return snaps.get(classe, {})
    monkeypatch.setattr(pgp, "load_active_snapshots", carregar)
    monkeypatch.setattr(pgp, "load_allocation_targets", lambda: alocacao)


def test_leitura_completa_igual_ao_core(monkeypatch):
    _fontes(monkeypatch)
    out = pgp.montar_portfolio_global()
    esperado = tela.montar_leitura(_snaps(), _ALVOS, total_brl=100000.0)
    assert out["titulo"] == "🌐 Portfólio Global"
    assert out["info"] is None
    assert out["avisos"] == esperado["avisos"]
    assert out["detalhes"] == esperado["detalhes"]
    for chave in ("concentracao", "top_n", "metricas", "qualidade", "composicao"):
        assert out["leitura"][chave] == json.loads(json.dumps(esperado[chave]))
    json.dumps(out)  # serializável


def test_alocacao_salva_e_mostrada_em_ordem_de_peso(monkeypatch):
    _fontes(monkeypatch)
    aloc = pgp.montar_portfolio_global()["alocacao"]
    assert [a["id"] for a in aloc["alvos"]] == ["b3", "fii", "us"]
    assert aloc["alvos"][0]["valor"] == "50,0%"
    assert aloc["total"] == "R$ 100.000"
    assert aloc["renda_fixa"] == "10,0%"


def test_sem_total_nem_renda_fixa_fica_none(monkeypatch):
    _fontes(monkeypatch, alocacao={"targets": _ALVOS, "total_brl": None,
                                   "notes": None, "renda_fixa": None})
    aloc = pgp.montar_portfolio_global()["alocacao"]
    assert aloc["total"] is None and aloc["renda_fixa"] is None


def test_sem_alvo_pede_a_alocacao_no_streamlit(monkeypatch):
    _fontes(monkeypatch, alocacao={"targets": {}, "total_brl": None,
                                   "notes": None, "renda_fixa": None})
    out = pgp.montar_portfolio_global()
    assert out["info"] == tela.MSG_SEM_ALVO
    assert out["leitura"] is None
    assert out["alocacao"]["alvos"] == []


def test_sem_snapshot_fica_indisponivel_com_o_motivo(monkeypatch):
    _fontes(monkeypatch, snaps={})
    out = pgp.montar_portfolio_global()
    assert out["info"] == tela.MSG_INDISPONIVEL
    assert out["avisos"] == [tela.MSG_SEM_SNAPSHOT]
    assert out["leitura"] is None


def test_tabela_ausente_vira_indisponivel_e_nao_erro(monkeypatch):
    _fontes(monkeypatch, falha=RuntimeError('relation "x" does not exist'))
    out = pgp.montar_portfolio_global()
    assert out["info"] == tela.MSG_INDISPONIVEL
    assert out["avisos"] == [tela.MSG_SEM_SNAPSHOT]


def test_outra_falha_vira_503_sem_detalhe_do_erro(monkeypatch):
    _fontes(monkeypatch, falha=RuntimeError("host=segredo porta=5432"))
    with pytest.raises(TelaIndisponivel) as erro:
        pgp.montar_portfolio_global()
    assert str(erro.value) == tela.MSG_FALHA_AO_CARREGAR
    r = cliente.get("/api/portfolio-global")
    assert r.status_code == 503
    assert "segredo" not in r.text


def test_rota_entrega_o_que_o_montador_monta(monkeypatch):
    monkeypatch.setattr(rota, "montar_portfolio_global",
                        lambda: {"titulo": "x", "avisos": []})
    r = cliente.get("/api/portfolio-global")
    assert r.status_code == 200 and r.json() == {"titulo": "x", "avisos": []}


def test_rota_so_aceita_get(monkeypatch):
    monkeypatch.setattr(rota, "montar_portfolio_global", lambda: {})
    assert cliente.post("/api/portfolio-global").status_code in (403, 405)


def test_api_nao_grava_alocacao_nem_lacuna():
    fonte = inspect.getsource(pgp)
    for proibido in ("save_allocation_targets", "registrar_lacuna(", "aviso_lacuna(",
                     "detalhe_tecnico(", "falha_de_acao(", "streamlit"):
        assert proibido not in fonte
