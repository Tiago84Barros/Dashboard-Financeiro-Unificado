"""Tela Empresas Americanas na API web (etapa 5a: Empresas por Setor). Dado sintético.

A grade e a busca são as de ``core.empresas_por_setor``, conferidas contra o
código anterior do Streamlit em ``tests/test_empresas_por_setor.py``. Aqui se
confere o caminho: estados vazios, selo de frescor, busca, paginação, rota e o
que a API não pode fazer (gravar lacuna).
"""
from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_americanas_payload as eap
from api.main import app
from core.empresas_por_setor import NOTA_PARECIDOS, SEM_RESULTADO
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")


def _brutas(n_extra: int = 0) -> pd.DataFrame:
    linhas = [
        {"symbol": "USAA", "name": "Alpha Bank Corp", "sector": "Financials",
         "industry": "Banks", "exchange": "NYSE"},
        {"symbol": "USBB", "name": "Bravo Systems", "sector": "Technology",
         "industry": "Hardware", "exchange": "NASDAQ"},
        {"symbol": "USCC", "name": "Charlie Software", "sector": "Technology",
         "industry": "Software", "exchange": "NASDAQ"},
    ]
    linhas += [{"symbol": f"UX{i:03d}", "name": f"Extra {i}", "sector": "Utilities",
                "industry": "Power", "exchange": "NYSE"} for i in range(n_extra)]
    return pd.DataFrame(linhas)


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(eap, "carimbo_do_modulo", lambda _m: None)
    monkeypatch.setattr(eap, "data_do_preco", lambda _m: None)
    monkeypatch.setattr(eap.us, "data_status", lambda: {"offline": False})
    monkeypatch.setattr(eap.us, "companies", lambda limit=500: _brutas())


def test_lista_por_setor_com_os_cards():
    out = eap.montar_setores()
    json.dumps(out)
    assert out["vazio"] is None and out["total"] == 3 and out["restantes"] == 0
    tickers = [c["ticker"] for g in out["setores"] for c in g["cards"]]
    assert sorted(tickers) == ["USAA", "USBB", "USCC"]
    assert {"ticker", "nome", "tag", "logo"} <= set(out["setores"][0]["cards"][0])
    assert out["metadados"][0] == {"rotulo": "Mercado", "valor": "NYSE · Nasdaq · AMEX"}


def test_le_com_o_mesmo_teto_do_streamlit(monkeypatch):
    pedidos = []
    monkeypatch.setattr(eap.us, "companies", lambda limit=500: pedidos.append(limit) or _brutas())
    eap.montar_setores()
    assert pedidos == [5000]


def test_offline_vira_estado_vazio_e_aviso(monkeypatch):
    monkeypatch.setattr(eap.us, "data_status", lambda: {"offline": True})
    out = eap.montar_setores()
    assert out["vazio"] == eap.VAZIO_OFFLINE
    assert eap.AVISO_OFFLINE in out["avisos"] and out["setores"] == []


def test_estado_do_armazem_que_falha_conta_como_offline(monkeypatch):
    def quebra():
        raise RuntimeError("fora")
    monkeypatch.setattr(eap.us, "data_status", quebra)
    assert eap.montar_setores()["vazio"] == eap.VAZIO_OFFLINE


def test_sem_empresas(monkeypatch):
    monkeypatch.setattr(eap.us, "companies", lambda limit=500: pd.DataFrame())
    assert eap.montar_setores()["vazio"] == eap.VAZIO_SEM_EMPRESAS


def test_leitura_que_falha_e_nomeada(monkeypatch):
    def quebra(limit=500):
        raise RuntimeError("fora")
    monkeypatch.setattr(eap.us, "companies", quebra)
    out = eap.montar_setores()
    assert eap.AVISO_FALHA_LEITURA in out["avisos"]
    assert "Leitura das empresas: RuntimeError." in out["detalhes"]


def test_ticker_exato_indica_a_analise_no_streamlit():
    out = eap.montar_setores(" usbb ")
    assert out["busca"] == "usbb" and out["abrir"] == "USBB"
    assert "USBB" in out["nota_abrir"]


def test_busca_por_nome_parecido_avisa():
    out = eap.montar_setores("Charly Softwar")
    assert out["nota_busca"] == NOTA_PARECIDOS
    assert [c["ticker"] for g in out["setores"] for c in g["cards"]] == ["USCC"]


def test_busca_sem_resultado():
    out = eap.montar_setores("qqqqqqqq")
    assert out["vazio"] == SEM_RESULTADO and out["setores"] == []


def test_paginacao_conta_os_restantes(monkeypatch):
    monkeypatch.setattr(eap.us, "companies", lambda limit=500: _brutas(200))
    out = eap.montar_setores(limite=160)
    assert out["total"] == 203 and out["mostradas"] == 160 and out["restantes"] == 43
    assert sum(len(g["cards"]) for g in out["setores"]) == 160
    # O total do setor conta a lista inteira, não só os cards visíveis.
    util = next(g for g in out["setores"] if g["titulo"] == "Serviços Públicos")
    assert util["total"] == 200


def test_selo_vencido_vira_aviso(monkeypatch):
    monkeypatch.setattr(eap, "selo_medido", lambda *a: {"vencida": True, "idade": 90,
                                                         "texto": "há 90 dias"})
    monkeypatch.setattr(eap, "resumo_curto", lambda d: "90 dias")
    out = eap.montar_setores()
    assert "Vitrine fora do prazo de publicação: há 90 dias" in out["avisos"]
    assert out["metadados"][1] == {"rotulo": "Vitrine", "valor": "90 dias"}


def test_rota_e_validacao():
    r = cliente.get("/api/empresas-americanas/setores", params={"busca": "USAA"})
    assert r.status_code == 200 and r.json()["abrir"] == "USAA"
    assert cliente.get("/api/empresas-americanas/setores", params={"limite": 0}).status_code == 422
    assert cliente.get("/api/empresas-americanas/setores",
                       params={"busca": "x" * 121}).status_code == 422
    assert cliente.post("/api/empresas-americanas/setores").status_code == 405
