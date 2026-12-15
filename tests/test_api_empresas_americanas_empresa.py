"""Tela Empresas Americanas na API web, etapa 5b: Análise de Empresa. Dado sintético.

Os números saem de ``core.analise_empresa_eua.montar_analise``, conferido contra o
cálculo antigo da view em ``tests/test_analise_empresa_eua.py``. Aqui se confere o
caminho da API: busca, estados vazios, varredura do armazém, forma do JSON, rota
e o que a API não pode fazer (gravar lacuna).
"""
from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_americanas_payload as eap
from api.main import app
from core import analise_empresa_eua as ae
from tests.test_analise_empresa_eua import _dividendos, _financials, _precos, _row
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")


def _universo() -> pd.DataFrame:
    return pd.DataFrame([
        _row().to_dict(),
        _row(symbol="usbb", name="Bravo Systems", score=40.0).to_dict(),
        _row(symbol="USBC", name="Bravo Cloud", score=30.0).to_dict(),
    ])


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    monkeypatch.setattr(eap.us, "data_status", lambda: {"offline": False})
    monkeypatch.setattr(eap.us, "scored_universe", _universo)
    monkeypatch.setattr(eap.us, "company_financials", lambda _s: _financials())
    monkeypatch.setattr(eap.us, "company_market_data",
                        lambda _s: {"prices": _precos(), "dividends": _dividendos()})
    monkeypatch.setattr("core.varredura_armazem.resumo_para_tela",
                        lambda classe, ticker: f"Varredura {classe} {ticker}.")


# ── Busca (botão Analisar) ─────────────────────────────────────────────────

def test_busca_vazia_pede_o_ticker():
    out = eap.buscar_empresa("  ")
    assert out["aviso"] == ae.MSG_SEM_BUSCA and out["abrir"] is None


def test_um_candidato_abre_direto():
    out = eap.buscar_empresa("usaa")
    assert out["abrir"] == "USAA" and out["candidatos"] == []


def test_varios_candidatos_viram_escolha():
    out = eap.buscar_empresa("Bravo")
    assert out["abrir"] is None
    assert sorted(c["ticker"] for c in out["candidatos"]) == ["USBB", "USBC"]
    assert {"ticker", "nome", "rotulo"} == set(out["candidatos"][0])


def test_busca_sem_resultado():
    out = eap.buscar_empresa("Zulu")
    assert out["aviso"] == ae.MSG_NADA_ACHADO and out["candidatos"] == []


def test_busca_offline(monkeypatch):
    monkeypatch.setattr(eap.us, "data_status", lambda: {"offline": True})
    assert eap.buscar_empresa("USAA")["vazio"] == eap.VAZIO_OFFLINE_EMPRESA


def test_busca_com_universo_vazio(monkeypatch):
    monkeypatch.setattr(eap.us, "scored_universe", lambda: pd.DataFrame())
    assert eap.buscar_empresa("USAA")["vazio"] == ae.MSG_SEM_UNIVERSO


def test_busca_com_leitura_que_falha(monkeypatch):
    def _falha():
        raise RuntimeError("sem banco")
    monkeypatch.setattr(eap.us, "scored_universe", _falha)
    out = eap.buscar_empresa("USAA")
    assert out["vazio"] == eap.AVISO_FALHA_EMPRESA
    assert out["detalhes"] == ["Universo pontuado: RuntimeError."]


# ── Análise ────────────────────────────────────────────────────────────────

def test_empresa_encontrada_tem_todas_as_secoes():
    out = eap.montar_empresa("usaa")
    json.dumps(out)
    assert out["symbol"] == "USAA" and out["encontrada"] is True and out["vazio"] is None
    for chave in ("cagr", "ultimo", "caixa", "capital", "rentabilidade", "valuation",
                  "estrutura"):
        assert out[chave] and {"rotulo", "valor", "legenda", "tom"} == set(out[chave][0])
    assert set(out["precos"][0]) == {"data", "preco"}
    assert out["periodo_padrao"] == "Máx"
    periodos = {p["rotulo"]: p["inicio"] for p in out["periodos"]}
    assert list(periodos) == ["1A", "3A", "5A", "Máx"] and periodos["Máx"] is None
    assert periodos["1A"] > periodos["3A"]
    assert "nota_streamlit" not in out  # o relatório do analista também está na web
    assert out["aviso_escala"].startswith("Nota relativa ao universo comparável")


def test_numeros_iguais_aos_do_core():
    row = eap.localize_us_company_frame(
        ae.preparar_universo(_universo()).iloc[[0]]).iloc[0]
    analise = ae.montar_analise("USAA", row, _financials(),
                                {"prices": _precos(), "dividends": _dividendos()})
    out = eap.montar_empresa("USAA")
    for chave in ("cagr", "ultimo", "caixa", "capital", "rentabilidade", "valuation",
                  "estrutura"):
        assert out[chave] == analise[chave], chave
    assert [r["texto"] for r in out["retornos"]] == analise["retornos"]["Texto"].tolist()
    assert out["preco_texto"] == analise["preco_texto"]
    assert len(out["precos"]) == len(analise["precos"])


def test_retorno_anual_separa_alta_e_queda():
    for r in eap.montar_empresa("USAA")["retornos"]:
        if r["retorno"] >= 0:
            assert r["alta"] == r["retorno"] and r["queda"] is None
        else:
            assert r["queda"] == r["retorno"] and r["alta"] is None


def test_series_com_seletor_e_padrao():
    out = eap.montar_empresa("USAA")
    demo = out["demonstracoes"]
    rotulos = {o["chave"]: o["rotulo"] for o in demo["opcoes"]}
    assert [rotulos[c] for c in demo["padrao"]] == ["Receita Líquida", "Lucro Líquido"]
    assert set(demo["linhas"][0]) == {"ano", *rotulos}
    # Fluxo e capital não têm seletor: tudo entra.
    assert out["fluxo"]["padrao"] == [o["chave"] for o in out["fluxo"]["opcoes"]]
    assert out["dividendos"] and set(out["dividendos"][0]) == {"ano", "valor"}


def test_score_traz_tom_do_selo():
    score = eap.montar_empresa("USAA")["score"]
    assert score["selo"] == {"rotulo": "Forte", "tipo": "info", "tom": "info"}
    assert len(score["principais"]) == 4 and len(score["acionista"]) == 3
    assert len(score["radar"]) == len(ae.TRILHAS)
    assert score["diluicao"] is None


def test_sem_dado_vira_aviso_com_texto_do_core(monkeypatch):
    monkeypatch.setattr(eap.us, "company_financials", lambda _s: None)
    monkeypatch.setattr(eap.us, "company_market_data", lambda _s: None)
    out = eap.montar_empresa("USAA")
    assert out["encontrada"] is True
    assert "Histórico de preços ainda não publicado para este ticker." in out["avisos"]
    assert out["precos"] == [] and out["demonstracoes"] is None


def test_fora_da_vitrine_mostra_a_varredura():
    out = eap.montar_empresa("USZZ")
    assert out["encontrada"] is False and out["vazio"] == ae.MSG_FORA_DA_VITRINE
    assert out["avisos"] == ["Varredura us USZZ."]


def test_simbolo_invalido_nao_consulta_nada(monkeypatch):
    def _proibido():
        raise AssertionError("não devia ler")
    monkeypatch.setattr(eap.us, "scored_universe", _proibido)
    assert eap.montar_empresa("../x")["vazio"] == ae.MSG_FORA_DA_VITRINE


def test_empresa_offline(monkeypatch):
    monkeypatch.setattr(eap.us, "data_status", lambda: {"offline": True})
    assert eap.montar_empresa("USAA")["vazio"] == eap.VAZIO_OFFLINE_EMPRESA


def test_analise_que_falha_e_nomeada(monkeypatch):
    def _falha(*_a, **_k):
        raise ValueError("quebrou")
    monkeypatch.setattr(eap, "montar_analise", _falha)
    out = eap.montar_empresa("USAA")
    assert out["vazio"] == eap.AVISO_FALHA_EMPRESA
    assert out["detalhes"] == ["Análise da empresa: ValueError."]


# ── Rotas ──────────────────────────────────────────────────────────────────

def test_rotas_e_validacao():
    r = cliente.get("/api/empresas-americanas/empresa", params={"busca": "usaa"})
    assert r.status_code == 200 and r.json()["abrir"] == "USAA"
    r = cliente.get("/api/empresas-americanas/empresa/USAA")
    assert r.status_code == 200 and r.json()["encontrada"] is True
    assert cliente.post("/api/empresas-americanas/empresa/USAA").status_code == 405
    assert cliente.get("/api/empresas-americanas/empresa/" + "A" * 13).status_code == 422
    r = cliente.get("/api/empresas-americanas/empresa", params={"busca": "x" * 121})
    assert r.status_code == 422
