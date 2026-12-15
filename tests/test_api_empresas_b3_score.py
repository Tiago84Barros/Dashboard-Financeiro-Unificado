"""Score e critérios de avaliação da B3 na API web. Dado sintético.

A conta é a de ``core.b3_score_empresa.bloco_score_b3``, conferida em
``tests/test_b3_score_empresa.py``. Aqui se confere o caminho da API: ticker
inválido, falha nomeada, avisos e detalhes, cache, rota e o que a API não pode
fazer (gravar lacuna).
"""
from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import api.empresas_b3_payload as ebp
import api.empresas_b3_score as ebs
from api.main import app
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna

cliente = TestClient(app, base_url="http://127.0.0.1")


def _bloco(ticker: str, **mudancas) -> dict:
    bloco = {
        "ticker": ticker,
        "selo": {"rotulo": "Forte", "tipo": "sucesso"},
        "cards": [{"rotulo": "Pontuação fundamentalista", "valor": "72,0"},
                  {"rotulo": "Cobertura", "valor": "80%"},
                  {"rotulo": "ROIC", "valor": "12,0%"},
                  {"rotulo": "Retorno do fluxo de caixa operacional", "valor": "9,0%"}],
        "radar": [{"rotulo": "Qualidade", "nota": 70.0}, {"rotulo": "Valuation", "nota": 55.0},
                  {"rotulo": "Crescimento", "nota": 61.0}],
        "referencia": "pares do segmento",
        "cobertura_da_nota": "Nota com 80% dos indicadores.",
        "metodologia": "Metodologia sintética.",
        "degradacoes": ["Pares insuficientes: comparação com o setor."],
        "atualidade": None,
        "dossie_erro": None,
        "flags": {"risco": ["Risco sintético."], "contexto": [], "cobertura": []},
        "pontos_fortes": ["Qualidade acima dos pares."],
        "invalidacao": ["Queda da qualidade abaixo de 40."],
        "criterios": [{"trilha": "Qualidade", "pontuacao": 70.0, "cobertura": 80.0,
                       "indicadores": "ROE, ROIC"}],
        "juros": "Sensibilidade sintética.",
        "eventos": [{"data": "2026-01-02", "categoria": "Fato relevante",
                     "titulo": "Evento sintético"}],
    }
    bloco.update(mudancas)
    return bloco


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    ebs._score_cache.clear()
    ebs._contexto_cache.clear()
    monkeypatch.setattr(ebp, "aviso_reserva", lambda: None)
    monkeypatch.setattr(ebp, "conferir_volta", lambda: False)
    monkeypatch.setattr(ebs, "geracao", lambda: 0)
    monkeypatch.setattr(ebs._db, "load_multiplos", lambda _t: pd.Series({"ROIC": 0.12}))
    monkeypatch.setattr(ebs, "_setores", lambda: pd.DataFrame())
    monkeypatch.setattr(ebs, "_validacao", lambda: "Validação sintética.")
    monkeypatch.setattr(ebs, "_cobertura_universo", lambda: "Cobertura sintética.")
    chamadas: list[str] = []

    def bloco(tk, _mult, _setores):
        chamadas.append(tk)
        return _bloco(tk)

    monkeypatch.setattr(ebs, "bloco_score_b3", bloco)
    return chamadas


def test_score_monta_selo_cards_radar_e_dossie(_isolado):
    out = ebs.montar_score("aaaa3")
    assert out["ticker"] == "AAAA3" and out["vazio"] is None
    assert out["selo"] == {"rotulo": "Forte", "tipo": "sucesso", "tom": "positivo"}
    assert [c["rotulo"] for c in out["cards"]][0] == "Pontuação fundamentalista"
    assert len(out["radar"]) == 3
    assert out["avisos"] == ["Pares insuficientes: comparação com o setor."]
    assert out["detalhes"] == ["Metodologia sintética.", "Nota com 80% dos indicadores.",
                               "Validação sintética.", "Cobertura sintética."]
    assert out["aviso_escala"]
    d = out["dossie"]
    assert d["classificacao"] == "Classificação quantitativa relativa a pares do segmento."
    assert d["flags"]["risco"] == ["Risco sintético."]
    assert d["criterios"][0]["trilha"] == "Qualidade" and d["juros"]
    assert d["eventos"][0]["titulo"] == "Evento sintético"
    json.dumps(out, allow_nan=False)


def test_atualidade_vira_aviso(monkeypatch):
    monkeypatch.setattr(ebs, "bloco_score_b3",
                        lambda tk, *_a: _bloco(tk, degradacoes=[], atualidade="Score velho."))
    assert ebs.montar_score("AAAA3")["avisos"] == ["Score velho."]


def test_dossie_indisponivel_vai_no_dossie(monkeypatch):
    monkeypatch.setattr(ebs, "bloco_score_b3",
                        lambda tk, *_a: _bloco(tk, dossie_erro="Dossiê determinístico "
                                               "indisponível: sem dado."))
    out = ebs.montar_score("AAAA3")
    assert out["dossie"]["erro"].startswith("Dossiê determinístico indisponível")


@pytest.mark.parametrize("ticker", ["", "   ", "AAAA-3", "A" * 13])
def test_ticker_invalido_nao_calcula(_isolado, ticker):
    out = ebs.montar_score(ticker)
    assert out["vazio"] == ebs.MSG_TICKER_INVALIDO and _isolado == []


def test_falha_da_pontuacao_e_nomeada(monkeypatch):
    def quebra(*_a):
        raise RuntimeError("segredo-do-banco")

    monkeypatch.setattr(ebs, "bloco_score_b3", quebra)
    out = ebs.montar_score("AAAA3")
    assert out["vazio"] == ebs.AVISO_FALHA_SCORE
    assert out["detalhes"] == ["Score da empresa: RuntimeError."]
    assert "segredo" not in json.dumps(out)


def test_falha_do_contexto_nao_derruba_a_secao(monkeypatch):
    def quebra():
        raise ConnectionError("x")

    monkeypatch.setattr(ebs, "_validacao", quebra)
    out = ebs.montar_score("AAAA3")
    assert out["vazio"] is None
    assert "Validação do motor: ConnectionError." in out["detalhes"]
    assert "Cobertura sintética." in out["detalhes"]


def test_cache_por_ticker_e_copia_independente(_isolado):
    a = ebs.montar_score("AAAA3")
    a["avisos"].append("mexido")
    b = ebs.montar_score("AAAA3")
    assert _isolado == ["AAAA3"] and "mexido" not in b["avisos"]
    ebs.montar_score("BBBB4")
    assert _isolado == ["AAAA3", "BBBB4"]


def test_contexto_real_le_validacao_e_universo(monkeypatch):
    import core.universo_decisao as ud
    import core.validacao_motor as vm

    class _Val:
        texto = "Validação lida."

    class _Uni:
        def texto_cobertura(self):
            return "Universo lido."

    monkeypatch.undo()
    _sem_escrita_de_lacuna(monkeypatch)
    ebs._contexto_cache.clear()
    monkeypatch.setattr(vm, "validacao_b3", lambda *a, **k: _Val())
    monkeypatch.setattr(ud, "universo_b3", lambda *a, **k: _Uni())
    monkeypatch.setattr(ebs, "geracao", lambda: 0)
    assert ebs._validacao() == "Validação lida."
    assert ebs._cobertura_universo() == "Universo lido."


def test_rota_score(_isolado):
    r = cliente.get("/api/empresas-b3/empresa/AAAA3/score")
    assert r.status_code == 200 and r.json()["ticker"] == "AAAA3"
    assert cliente.get("/api/empresas-b3/empresa/" + "A" * 13 + "/score").status_code == 422


def test_nao_resta_nota_legada_na_analise_da_empresa():
    # Score e relatório do analista estão na web: a análise não diz mais que algo fica no Streamlit.
    assert not hasattr(ebp, "NOTA_STREAMLIT")
