"""Valuation médio do portfólio na Visão Geral (API web, etapa 4e4b). Dado sintético."""
from __future__ import annotations

import json

import pytest

import api.investimentos_payload as ip
import core.investimentos_valuation_portfolio_tela as vp
from tests.test_api_investimentos_payload_analise import _pos, _sem_escrita_de_lacuna

_DADOS = {"AAAA3": {"dy": 6.0, "pl": 8.0, "pvp": 1.2}, "CCCC11": {"dy": 11.0, "pvp": 0.9}}


@pytest.fixture(autouse=True)
def _cache_limpo():
    ip._limpar_cache_valuation()
    yield
    ip._limpar_cache_valuation()


def _posicoes():
    return [_pos(), _pos(ticker="CCCC11", classe="FII", valor_mercado=800.0),
            _pos(ticker="TIPCA2029", classe="Tesouro Direto", valor_mercado=2000.0),
            _pos(ticker="USAA", classe="Ações", pais="US", moeda="USD")]


def _cenario(monkeypatch, posicoes=None, dados=None, indisponiveis=None):
    chamadas = []
    posicoes = _posicoes() if posicoes is None else posicoes
    monkeypatch.setattr(ip, "_carteira", lambda: {"posicoes": posicoes, "data_source": "real"})

    def carga(stocks, fiis):
        chamadas.append((stocks, fiis))
        if isinstance(dados, Exception):
            raise dados
        return (dict(_DADOS) if dados is None else dados), list(indisponiveis or [])
    monkeypatch.setattr(ip.pv, "load_valuation_fundamentals", carga)
    return posicoes, chamadas


def test_monta_cards_pelo_mesmo_nucleo_do_streamlit(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)
    posicoes, chamadas = _cenario(monkeypatch)
    out = ip.montar_analise_valuation_portfolio()
    assert chamadas == [(("AAAA3",), ("CCCC11",))]
    d = vp.montar_valuation_portfolio(posicoes, _DADOS)
    assert out["aplicavel"] is True and out["titulo"] == vp.TITULO
    assert out["cards"] == d["cards"]
    assert out["legenda"] == vp.LEGENDA
    assert out["avisos"] == [x["texto"] for x in d["lacunas"] if x["tipo"] == "aviso"]
    detalhes_core = [x["texto"] for x in d["lacunas"] if x["tipo"] == "detalhe"]
    assert out["detalhes"][:len(detalhes_core)] == detalhes_core
    assert vp.DETALHE_FONTES in out["detalhes"] and vp.DETALHE_LIMITACOES in out["detalhes"]
    assert any(t.startswith("Consulta: ") for t in out["detalhes"])
    json.dumps(out)


def test_sem_acoes_nem_fiis_nao_busca(monkeypatch):
    _, chamadas = _cenario(monkeypatch, posicoes=[_pos(ticker="TIPCA2029", classe="Tesouro Direto")])
    out = ip.montar_analise_valuation_portfolio()
    assert chamadas == []
    assert out["aplicavel"] is False and out["info"] == vp.INFO_SEM_ATIVOS
    assert out["cards"] == [] and out["avisos"] == [] and out["detalhes"] == []


def test_fonte_indisponivel_vira_aviso_e_nao_fica_em_cache(monkeypatch):
    _, chamadas = _cenario(monkeypatch, indisponiveis=["FIIs"])
    out = ip.montar_analise_valuation_portfolio()
    assert vp.texto_fonte_indisponivel(["FIIs"]) in out["avisos"]
    ip.montar_analise_valuation_portfolio()
    assert len(chamadas) == 2


def test_carga_vazia_nao_fica_em_cache(monkeypatch):
    _, chamadas = _cenario(monkeypatch, dados={"AAAA3": {"dy": None}})
    ip.montar_analise_valuation_portfolio()
    ip.montar_analise_valuation_portfolio()
    assert len(chamadas) == 2


def test_carga_boa_fica_em_cache_e_devolve_copia(monkeypatch):
    _, chamadas = _cenario(monkeypatch)
    a = ip.montar_analise_valuation_portfolio()
    a["cards"][0]["valor"] = "mexido"
    b = ip.montar_analise_valuation_portfolio()
    assert len(chamadas) == 1
    assert b["cards"][0]["valor"] != "mexido"
    # A consulta mostrada é a da carga guardada, não a hora do pedido.
    assert [t for t in a["detalhes"] if t.startswith("Consulta")] == \
           [t for t in b["detalhes"] if t.startswith("Consulta")]


def test_excecao_na_carga_vira_aviso_sem_derrubar(monkeypatch):
    _cenario(monkeypatch, dados=RuntimeError("fora"))
    out = ip.montar_analise_valuation_portfolio()
    assert out["aplicavel"] is True
    assert all(c["valor"] == "—" for c in out["cards"])
    assert any(a.startswith("Fonte indisponível") for a in out["avisos"])


def test_visao_geral_sem_nota_de_pendencia():
    # O editor de preço médio foi para a web; nada na Visão Geral manda ao Streamlit.
    assert not hasattr(ip, "NOTA_PENDENTE_VG")
