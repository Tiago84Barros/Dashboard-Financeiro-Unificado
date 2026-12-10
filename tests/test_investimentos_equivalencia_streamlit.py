"""Investimentos: a view do Streamlit e o payload da API dão o mesmo resultado (dado sintético)."""
from __future__ import annotations

import html

from streamlit.testing.v1 import AppTest

import api.investimentos_payload as ip
from core import investimentos_painel as painel


def _app(caso):
    import streamlit as st
    st.session_state["_app4_user"] = {"id": "u1", "email": "t@example.com", "role": "admin"}
    import views.investimentos as v
    pos = [
        {"ticker": "AAA", "pct_carteira": 60.0, "valor_mercado": 600.0, "pais": "BR", "moeda": "BRL",
         "classe": "Ações"},
        {"ticker": "BBB", "pct_carteira": 40.0, "valor_mercado": 400.0, "pais": "US", "moeda": "USD",
         "classe": "FII Papel"},
    ]
    carteira = {"posicoes": pos,
                "por_classe": [{"nome": "Ações", "pct_carteira": 60.0, "valor_mercado": 600.0, "cor": "#123456"},
                               {"nome": "FII Papel", "pct_carteira": 40.0, "valor_mercado": 400.0, "cor": "#654321"}],
                "total_mercado": 1000.0, "total_investido": 800.0, "rentabilidade_total_pct": 25.0,
                "num_ativos": 2, "cotacoes_disponiveis": True, "data_source": "real"}
    prov = {"total_12m": 50.0, "num_eventos": 3, "data_source": "real"}
    if caso == "prov_erro":
        prov = {"data_source": "error", "error_message": "x"}
    st.session_state["dados"] = {"carteira": carteira, "prov": prov}
    capturado: dict = {}
    original = v._fig_radar

    def espia(*a, **kw):
        fig = original(*a, **kw)
        capturado["theta"] = list(fig.data[0].theta)
        capturado["r"] = list(fig.data[0].r)
        return fig
    v._fig_radar = espia
    try:
        v._tab_dashboard(carteira, prov, [], {})
    finally:
        v._fig_radar = original
    st.session_state["radar"] = capturado


def _roda(caso):
    at = AppTest.from_function(_app, args=(caso,)).run(timeout=60)
    assert not at.exception, [e.value for e in at.exception]
    return at, " ".join(m.value for m in at.markdown)


def _payload(monkeypatch, dados):
    def devolve(v):
        return lambda: v
    monkeypatch.setattr(ip, "get_carteira", devolve(dados["carteira"]))
    monkeypatch.setattr(ip, "get_proventos", devolve(dados["prov"]))
    monkeypatch.setattr(ip, "get_evolucao_patrimonial", devolve({}))
    monkeypatch.setattr(ip, "get_cashflow_mensal_estrito", devolve([]))
    return ip.montar_dashboard()


def _contem(md: str, texto: str) -> bool:
    return texto in md or html.escape(texto) in md


def test_view_e_payload_dizem_o_mesmo(monkeypatch):
    at, md = _roda("normal")
    d = _payload(monkeypatch, at.session_state["dados"])
    for i in d["estado"]["itens"]:
        assert _contem(md, i["titulo"]) and _contem(md, i["texto"])
    assert d["acoes"]
    for a in d["acoes"]:
        assert _contem(md, a["titulo"]) and _contem(md, a["texto"]) and a["tag"] in md
    resultado = next(k for k in d["kpis"] if k["id"] == "resultado")
    assert _contem(md, resultado["detalhe"])
    radar = at.session_state["radar"]
    assert [e["rotulo"].replace(" ", "<br>", 1) for e in d["radar"]["eixos"]] == radar["theta"][:-1]
    assert [e["nota"] for e in d["radar"]["eixos"]] == radar["r"][:-1]
    renda = next(k for k in d["kpis"] if k["id"] == "renda")
    assert renda["valor"] == 50.0 and "R$ 50,00" in md


def test_proventos_em_erro_view_e_payload_concordam(monkeypatch):
    at, md = _roda("prov_erro")
    d = _payload(monkeypatch, at.session_state["dados"])
    kp = {k["id"]: k for k in d["kpis"]}
    assert kp["renda"]["valor"] is None and kp["dy"]["valor"] is None
    assert not any(a["tag"] == "💵" for a in d["acoes"])
    for a in d["acoes"]:
        assert _contem(md, a["titulo"])
    # Mesmo critério de "proventos ok" nos dois caminhos.
    assert not painel.proventos_ok(at.session_state["dados"]["prov"])


def test_mesmas_funcoes_nos_dois_caminhos():
    import views.investimentos as v
    assert v._painel is painel and ip.painel is painel
    for nome in ("kpis_dashboard", "estado_carteira", "acoes_sugeridas", "radar_risco",
                 "serie_snapshots", "nota_evolucao", "detalhe_resultado", "tom_resultado",
                 "proventos_ok", "selo_cotacoes", "rotulo_cotacao_viva"):
        assert getattr(v._painel, nome) is getattr(ip.painel, nome)


def test_figura_da_evolucao_usa_serie_snapshots():
    import views.investimentos as v
    snaps = [
        {"label": "a", "valor_mercado": 900.0, "valor_investido": 850.0, "valor_com_dividendos": 910.0},
        {"label": "b", "valor_mercado": 1000.0, "valor_investido": None, "valor_com_dividendos": None},
        {"label": "c", "valor_mercado": None, "valor_investido": 900.0, "valor_com_dividendos": 20.0},
    ]
    serie = painel.serie_snapshots(snaps)
    fig = v._fig_evolucao_patrimonial(snaps)
    mercado, investido = fig.data
    assert (mercado.name, investido.name) == ("Valor de Mercado", "Valor Investido")
    assert list(mercado.y) == [p["mercado"] for p in serie]
    assert list(investido.y) == [p["investido"] for p in serie]
    assert list(mercado.customdata) == [p["proventos"] for p in serie]
    assert list(mercado.x) == [p["rotulo"] for p in serie]
    assert investido.mode == "lines+markers"
