"""Aba Retrospectiva da Seleção de FIIs na API web (etapa 7d). Dado sintético.

As regras de exibição moram em ``core.fii_retrospectiva``, que a tela
Streamlit (``views.fiis._tab_backtest``) e a API usam. Aqui se confere o
caminho gêmeo: a tela e a API, com a mesma validação e a mesma seleção, mostram
os mesmos cards, alertas e detalhes técnicos; o validador da seleção; a série
vazia; e que a API não grava lacuna.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import api.fiis_retrospectiva as retro
from api.main import app
from core import fii_retrospectiva as fre
from tests.test_api_investimentos_payload_analise import _sem_escrita_de_lacuna
from views import fiis as view

# views.fiis é importado no topo, antes de qualquer monkeypatch: ver
# tests/test_api_fiis_carteira_integrada.py.

cliente = TestClient(app, base_url="http://127.0.0.1")


def _backtest(caso: str) -> dict:
    base = {
        "status": "calculated", "periods": 70, "mean_excess": -0.003,
        "excess_bootstrap": {"n": 70, "mean": -0.003, "lower": -0.006, "upper": -0.0005},
        "verified_snapshot_fraction": 0.83, "return_observation_coverage": 0.97,
        "saida_de_campo": {"peso_ausente_medio": 0.021, "peso_ausente_maximo": 0.11,
                           "periodos": 70, "periodos_com_ausencia": 9},
        "mean_excess_bruto": 0.004, "mean_excess_apos_custos": 0.001,
        "ir_calculado": True, "mean_ir_periodo": 0.0007,
        "premissas_liquido": {"custo_transacao_bps": 10, "slippage_bps": 5,
                              "ir_ganho_capital": 0.2},
        "curvas_por_padrao": {
            "padrao_da_casa": {"periods": 50, "mean_return": 0.01, "mean_excess": 0.001,
                               "max_drawdown_concatenado": -0.2},
            "excecao": {"periods": 0}},
        "curvas_por_publicacao": {
            "publicavel": {"periods": 60, "mean_return": 0.009, "mean_excess": None,
                           "max_drawdown_concatenado": -0.1},
            "caixa": {"periods": 10, "mean_return": 0.008, "mean_excess": -0.002,
                      "max_drawdown_concatenado": 0}},
        "sensibilidade_rascunho": {"periods": 4, "periodos_com_rascunho": ["a", "b", "c", "d"],
                                   "mean_return": 0.012, "mean_excess": 0.003},
    }
    if caso == "negativo":
        base["excess_bootstrap"] = {"n": 70, "mean": -0.0015, "lower": -0.004, "upper": 0.001}
        base["mean_excess"] = -0.0015
        for chave in ("mean_excess_bruto", "saida_de_campo", "curvas_por_publicacao"):
            base.pop(chave)
    if caso == "sem_ir":
        base["excess_bootstrap"] = {"n": 70, "mean": 0.002, "lower": -0.001, "upper": 0.004}
        base["mean_excess"] = 0.002
        base["ir_calculado"] = False
        base["curvas_por_publicacao"] = {
            "publicacao_recusada": {"periods": 3, "mean_return": 0.01},
            "publicavel": {"periods": 67}}
    return base


def _validacao(caso: str) -> dict:
    if caso == "bloqueada":
        return {"status": "blocked", "metrics": {}, "blockers": ["motivo um", "motivo dois"]}
    return {"status": "passed", "metrics": {"backtest": _backtest(caso)}, "blockers": []}


CASOS = ("perde", "negativo", "sem_ir", "bloqueada")


def _serie(tickers, d0=date(2020, 1, 31)):
    return {"precos": {tk: [(d0 + timedelta(days=30 * j), 100.0 + j * (1 + n) + (j % 3))
                            for j in range(40)] for n, tk in enumerate(tickers)}}


@pytest.fixture
def dados(monkeypatch):
    """Validação e séries sintéticas, as mesmas para a tela e para a API."""
    estado = {"caso": "perde", "vazia": False}

    def _status(*_a):
        return _validacao(estado["caso"])

    def _series(tickers):
        return {"precos": {}} if estado["vazia"] else _serie(tickers)

    for mod in (view._mr, retro._mr):
        monkeypatch.setattr(mod, "load_fii_validation_status", _status)
        monkeypatch.setattr(mod, "load_fii_series", _series)
    return estado


def _tela(monkeypatch, selecao: dict | None):
    """Roda ``_tab_backtest`` no AppTest; devolve o app e o que a tela registrou."""
    registrado: list[tuple[str, str, str]] = []
    monkeypatch.setattr(view, "detalhe_tecnico",
                        lambda m, *, codigo, **_k: registrado.append(("detalhe", codigo, m)))
    monkeypatch.setattr(view, "aviso_lacuna",
                        lambda m, *, codigo, **_k: registrado.append(("lacuna", codigo, m)))

    def script(selecao):
        import streamlit as st

        from views import fiis
        if selecao:
            st.session_state["fii_port"] = selecao
        fiis._tab_backtest()

    at = AppTest.from_function(script, args=(selecao,), default_timeout=60).run()
    assert not at.exception, at.exception
    return at, registrado


def _textos_de_card(cards: list[dict]) -> list[str]:
    return [str(c[k]) for c in cards for k in ("label", "value", "sub") if c.get(k)]


def _detalhes_da_api(out: dict) -> list[tuple[str, str]]:
    itens = [out["saida_de_campo"]]
    if out["liquido"]:
        itens += [out["liquido"]["pre_liquido"], out["liquido"]["premissas"]]
    for bloco in out["coortes"]:
        itens += [bloco["detalhe"], bloco["sensibilidade"]]
    itens.append(out["bloqueios"])
    return [(d["codigo"], d["texto"]) for d in itens if d]


@pytest.fixture(autouse=True)
def _sem_lacuna(monkeypatch):
    _sem_escrita_de_lacuna(monkeypatch)


@pytest.mark.parametrize("caso", CASOS)
def test_validacao_igual_a_da_tela(monkeypatch, dados, caso):
    dados["caso"] = caso
    out = retro.montar_validacao()
    json.dumps(out)
    at, registrado = _tela(monkeypatch, None)

    markdown = " ".join(m.value for m in at.markdown)
    cards = list(out["cards"])
    if out["liquido"] and out["liquido"]["cards"]:
        cards += out["liquido"]["cards"]
    for bloco in out["coortes"]:
        for coorte in bloco["coortes"]:
            cards += coorte["cards"]
    for texto in _textos_de_card(cards):
        assert texto in markdown, texto

    detalhes_tela = [(c.removeprefix("detalhe."), m) for tipo, c, m in registrado
                     if tipo == "detalhe"]
    assert _detalhes_da_api(out) == detalhes_tela

    assert [e.value for e in at.error] == (
        [out["alerta"]["texto"]] if out["alerta"] and out["alerta"]["tipo"] == "error" else [])
    avisos = [w.value for w in at.warning]
    if out["bloqueada"]:
        assert avisos == [out["bloqueada_texto"]] and out["alerta"] is None
        assert [s.value for s in at.success] == []
    else:
        assert [s.value for s in at.success] == [out["gates_atendidos"]]
        esperado = ([out["alerta"]["texto"]]
                    if out["alerta"] and out["alerta"]["tipo"] == "warning" else [])
        assert avisos == esperado
    assert [i.value for i in at.info] == [out["retrospectiva"]["sem_carteira"]]


def test_alerta_de_perda_e_bloqueio(dados):
    dados["caso"] = "perde"
    out = retro.montar_validacao()
    assert out["alerta"]["tipo"] == "error"
    assert "a carteira perde do IFIX" in out["alerta"]["texto"]
    dados["caso"] = "bloqueada"
    out = retro.montar_validacao()
    assert out["bloqueada"] is True and out["gates_atendidos"] is None
    assert "motivo um · motivo dois" in out["bloqueios"]["texto"]
    assert out["liquido"] is None and out["coortes"] == []


def test_certificado_anterior_ao_liquido_avisa_em_vez_de_rotular(dados):
    dados["caso"] = "negativo"
    out = retro.montar_validacao()
    assert out["liquido"]["pre_liquido"] == {"texto": fre.TEXTO_PRE_LIQUIDO,
                                             "codigo": fre.CODIGO_PRE_LIQUIDO}
    assert out["liquido"]["cards"] == []


SELECAO = {"CCCC11": 0.5, "DDDD11": 0.3}


def test_retrospectiva_igual_a_da_tela(monkeypatch, dados):
    out = retro.montar_retrospectiva(retro.ler_selecao("CCCC11,DDDD11", "0.5,0.3"))
    json.dumps(out)
    at, registrado = _tela(monkeypatch, SELECAO)
    markdown = " ".join(m.value for m in at.markdown)
    for texto in _textos_de_card(out["kpis"]):
        assert texto in markdown, texto
    assert out["sem_serie"] is None and out["avisos"] == []
    detalhes_tela = [(c.removeprefix("detalhe."), m) for tipo, c, m in registrado
                     if tipo == "detalhe" and c.removeprefix("detalhe.").startswith(
                         "fii.retrospectiva")]
    assert [(d["codigo"], d["texto"]) for d in out["detalhes"]] == detalhes_tela
    grafico = at.get("arrow_vega_lite_chart") or at.get("vega_lite_chart")
    assert grafico, "a tela desenha o gráfico"
    assert len(out["serie"]) == 40
    assert out["serie"][0]["carteira"] == pytest.approx(100.0)
    assert out["serie"][0]["bench"] == pytest.approx(100.0)
    assert out["legenda_grafico"] == fre.LEGENDA_GRAFICO


def test_serie_vazia_vira_aviso_sem_registrar_lacuna(monkeypatch, dados):
    dados["vazia"] = True
    out = retro.montar_retrospectiva({"CCCC11": 1.0})
    assert out["sem_serie"] == fre.SEM_SERIE
    assert out["avisos"] == [fre.LACUNA_SEM_SERIE]
    assert out["kpis"] == [] and out["serie"] == []
    _, registrado = _tela(monkeypatch, {"CCCC11": 1.0})
    assert ("lacuna", "tela.fii.backtest_sem_serie", fre.LACUNA_SEM_SERIE) in registrado


@pytest.mark.parametrize(("tickers", "pesos"), [
    ("", ""),
    ("CCCC11,DDDD11", "0.5"),
    ("CCCC11,CCCC11", "0.5,0.3"),
    ("CC-11", "0.5"),
    ("CCCC11", "0"),
    ("CCCC11", "1.5"),
    ("CCCC11", "nan"),
    ("CCCC11,DDDD11", "0.7,0.6"),
    (",".join(f"X{i:03d}11" for i in range(61)), ",".join(["0.01"] * 61)),
])
def test_ler_selecao_recusa_o_que_nao_e_carteira(tickers, pesos):
    with pytest.raises(ValueError):
        retro.ler_selecao(tickers, pesos)


def test_ler_selecao_aceita_soma_menor_que_um():
    assert retro.ler_selecao(" cccc11 , DDDD11", "0.5, 0.3") == SELECAO


def test_rotas(dados):
    r = cliente.get("/api/fiis/retrospectiva")
    assert r.status_code == 200 and r.json()["titulo"] == fre.TITULO_VALIDACAO
    r = cliente.get("/api/fiis/retrospectiva/selecao",
                    params={"tickers": "CCCC11,DDDD11", "pesos": "0.5,0.3"})
    assert r.status_code == 200 and len(r.json()["kpis"]) == 4
    r = cliente.get("/api/fiis/retrospectiva/selecao",
                    params={"tickers": "CCCC11", "pesos": "2"})
    assert r.status_code == 422
    r = cliente.get("/api/fiis/retrospectiva/selecao",
                    params={"tickers": "C" * 901, "pesos": "0.5"})
    assert r.status_code == 422


def test_api_nao_grava_nem_registra_lacuna():
    import inspect
    fonte = inspect.getsource(retro)
    for proibido in ("registrar_lacuna(", "aviso_lacuna(", "detalhe_tecnico(",
                     "falha_de_acao(", "registrar_limitacoes(", "save_", "restore_"):
        assert proibido not in fonte, proibido


def test_coorte_vazia_sai_com_o_texto_da_tela():
    bloco = fre.coortes_por_padrao({
        "padrao_da_casa": {"periods": 3, "mean_return": 0.01, "mean_excess": 0.002,
                           "max_drawdown_concatenado": -0.05},
        "excecao": {"periods": 0},
    })
    cheia, vazia = bloco["coortes"]
    assert cheia["vazio"] is None and len(cheia["cards"]) == 4
    assert vazia == {"titulo": "Carteiras de exceção", "cards": [],
                     "vazio": fre.SEM_PERIODO_NA_COORTE}
    assert fre.coortes_por_padrao({}) is None
