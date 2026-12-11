"""Tela Portfólio Global na API web (etapas 4h1 e 4h2). Dado sintético.

As contas são as de ``core.portfolio_global_tela``, conferidas contra o
Streamlit em ``tests/test_portfolio_global_tela.py``. Aqui se confere o
caminho: leitura, erro de carga, alocação mostrada, rota e o que a API não
pode fazer (gravar alocação ou lacuna).
"""
from __future__ import annotations

import functools
import inspect
import json

import pytest
from fastapi.testclient import TestClient

import api.portfolio_global_payload as pgp
from api.comum import TelaIndisponivel
from api.main import app
from api.telas import portfolio_global as rota
from core import portfolio_global_analise as analise_core
from core import portfolio_global_tela as tela
from core.global_portfolio.aggregate import montar_posicoes
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from tests.test_portfolio_global_tela import _ALVOS, _snaps

cliente = TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture(autouse=True)
def _sem_lacuna(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)


_ANALISE_FALSA = {"correlacao": {"info": "c"}, "fatores": {"info": "f"},
                  "risco": {"info": "r"}, "papeis": {"info": "p"},
                  "avisos": ["aviso da análise"], "detalhes": ["detalhe da análise"]}


@pytest.fixture(autouse=True)
def _analise_sem_preco(monkeypatch):
    """Sem banco de preço no teste: a análise é trocada por uma resposta fixa."""
    chamadas = []

    def falsa(df):
        chamadas.append(df)
        return json.loads(json.dumps(_ANALISE_FALSA))
    monkeypatch.setattr(pgp, "montar_analise", falsa)
    return chamadas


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
    assert out["avisos"] == [*esperado["avisos"], "aviso da análise"]
    assert out["detalhes"] == [*esperado["detalhes"], "detalhe da análise"]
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


def test_analise_e_a_do_core_com_as_mesmas_posicoes(monkeypatch, _analise_sem_preco):
    _fontes(monkeypatch)
    pgp.montar_portfolio_global()
    (df,) = _analise_sem_preco
    esperado = montar_posicoes(_snaps(), _ALVOS, total_brl=100000.0)
    assert df.equals(esperado)


def test_analise_real_sem_serie_avisa_na_ordem_do_streamlit(monkeypatch):
    """Com o montador de verdade e sem série de preço, os avisos da análise
    vêm depois dos da composição — a ordem em que o Streamlit os mostra."""
    import pandas as pd

    from core.global_portfolio.returns import Cobertura

    _fontes(monkeypatch)
    real = functools.partial(
        analise_core.montar_analise, serie_fatores=pd.DataFrame,
        retornos=lambda df: (pd.DataFrame(), Cobertura((), tuple(df["symbol"]), 0.0, 0)))
    monkeypatch.setattr(pgp, "montar_analise", real)
    out = pgp.montar_portfolio_global()
    composicao = tela.montar_leitura(_snaps(), _ALVOS, total_brl=100000.0)["avisos"]
    assert out["avisos"][:len(composicao)] == composicao
    for texto in (analise_core.TEXTO_CORRELACAO_SEM_SERIE,
                  analise_core.TEXTO_FATORES_SEM_SERIE, analise_core.TEXTO_RISCO_SEM_SERIE):
        assert texto in out["avisos"][len(composicao):]
    assert out["analise"]["risco"]["info"] == tela.MSG_INDISPONIVEL
    assert out["analise"]["papeis"]["classes"], "papéis não dependem de série"
    assert "avisos" not in out["analise"] and "detalhes" not in out["analise"]
    json.dumps(out)


def test_falha_na_analise_nao_derruba_a_composicao(monkeypatch):
    _fontes(monkeypatch)

    def quebra(df):
        raise RuntimeError("host=segredo")
    monkeypatch.setattr(pgp, "montar_analise", quebra)
    out = pgp.montar_portfolio_global()
    assert out["analise"] is None
    assert out["leitura"] is not None
    assert out["avisos"][-1] == pgp.AVISO_ANALISE_FALHOU
    assert "segredo" not in json.dumps(out)


def test_sem_leitura_nao_calcula_analise(monkeypatch, _analise_sem_preco):
    _fontes(monkeypatch, snaps={})
    out = pgp.montar_portfolio_global()
    assert out["analise"] is None
    assert _analise_sem_preco == []


def test_nota_diz_o_que_ficou_no_streamlit():
    for parte in ("alocação-alvo", "Black-Litterman", "recomendações", "aporte", "chat"):
        assert parte in pgp.NOTA
    for parte in ("correlação", "fatores", "risco", "papéis"):
        assert parte not in pgp.NOTA
