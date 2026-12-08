"""Equivalência: para a mesma entrada, o JSON da API e a tela mostram os mesmos números.

Só dado sintético (os mesmos de ``test_api_dashboard_payload``); nada de banco
nem de rede. A tela escreve HTML nos KPIs e desenha gráficos Plotly nos
demais blocos: o teste lê o HTML (com um ``st.markdown`` falso) e os dados das
figuras (``_fig_*``) e compara com o JSON de ``montar_dashboard``.
"""
# ruff: noqa: F811  (a fixture `fontes` importada é usada como argumento)
from __future__ import annotations

import json
from decimal import Decimal

import pytest

import api.dashboard_payload as dp
import views.dashboard_geral as view
from core import dashboard_geral_calc as calc
from core.utils import fmt_moeda, fmt_percentual
from tests.test_api_dashboard_payload import (  # dados sintéticos compartilhados
    AREAS,
    CARTEIRA,
    CASHFLOW,
    CATS,
    EVOLUCAO,
    HIST_ANUAL,
    HOJE,
    VISAO,
    fontes,  # noqa: F401  (fixture)
)


class _Capturador:
    def __init__(self):
        self.html: list[str] = []

    def markdown(self, corpo, *a, **k):
        self.html.append(str(corpo))


def _html_dos_kpis(monkeypatch) -> str:
    cap = _Capturador()
    monkeypatch.setattr(view.st, "markdown", cap.markdown)
    # Mesma entrada que a tela de verdade recebe em ``render``: o mês corrente
    # sai do cashflow (dezembro) e o aporte, de `investimentos`.
    view._render_kpi_grid(
        VISAO["patrimonio"], 10000.0, 6000.0, 1500.0, CARTEIRA, VISAO["portfolio"],
        HOJE, areas=AREAS,
    )
    return "".join(cap.html)


def _serie(fig, nome: str) -> list:
    return list(next(t for t in fig.data if t.name == nome).y)


# ── KPIs (HTML) ───────────────────────────────────────────────────────────────

def test_kpis_da_api_aparecem_formatados_no_html_da_tela(fontes, monkeypatch):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    html = _html_dos_kpis(monkeypatch)
    assert fmt_moeda(k["patrimonio_investido"]["valor"]) in html
    assert fmt_moeda(k["saldo_mes"]["valor"]) in html
    assert fmt_percentual(k["taxa_poupanca"]["valor"], sinal=False) in html
    assert f'{k["rentabilidade"]["valor"]:+.2f}%' in html
    assert fmt_moeda(k["proventos"]["mes"]) in html
    assert fmt_moeda(k["proventos"]["ano"]) in html
    assert k["saldo_mes"]["rotulo_status"] in html
    assert k["taxa_poupanca"]["rotulo_status"] in html


def test_detalhes_dos_kpis_da_api_aparecem_no_html_da_tela(fontes, monkeypatch):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    html = _html_dos_kpis(monkeypatch)
    t = k["taxa_poupanca"]
    assert f"Sobra do mês {fmt_moeda(t['sobra'])} + aportes {fmt_moeda(t['aportes'])}" in html
    assert ("no teto da renda" in html) is t["no_teto"]
    assert f"{k['patrimonio_investido']['num_ativos']} ativos" in html


def test_a_cor_de_cada_kpi_vem_do_mesmo_tom(fontes, monkeypatch):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    assert view._cor_saldo_caixa(k["saldo_mes"]["status"]) == view._COR_POR_TOM[k["saldo_mes"]["tom"]]


def test_raio_x_da_api_e_o_da_tela():
    assert dp.split_br_ext is calc.split_br_ext
    assert dp.n_efetivo is calc.n_efetivo
    assert dp.rotulo_do_periodo is calc.rotulo_do_periodo
    assert view._split_br_ext is dp.split_br_ext


def test_o_tom_de_cada_kpi_na_api_e_o_que_a_tela_pinta(fontes):
    k = dp.montar_dashboard(HOJE, AREAS)["kpis"]
    assert k["rentabilidade"]["tom"] == "positivo"
    assert view._COR_POR_TOM[k["rentabilidade"]["tom"]] == view._COR_FLUXO


# ── Gráficos: os dados das figuras da tela == o JSON ──────────────────────────

def test_historico_6m_da_api_e_o_da_figura_da_tela(fontes):
    h = dp.montar_dashboard(HOJE, AREAS)["historico_6m"]
    hist6 = sorted(CASHFLOW, key=lambda x: (x["ano"], x["mes"]))[-6:]
    fig = view._fig_historico(hist6)
    assert [p["rotulo"] for p in h] == list(fig.data[0].x)
    assert [p["receitas"] for p in h] == _serie(fig, "Receitas")
    assert [p["despesas"] for p in h] == _serie(fig, "Despesas")
    assert [p["investimentos"] for p in h] == _serie(fig, "Investimentos")


def test_categorias_da_api_sao_as_da_figura_e_da_lista_da_tela(fontes):
    c = dp.montar_dashboard(HOJE, AREAS)["categorias_ano"]
    fig = view._fig_donut_cats(CATS)
    assert [i["nome"] for i in c["itens"]] == list(fig.data[0].labels)
    assert [i["gasto"] for i in c["itens"]] == list(fig.data[0].values)
    # Percentual: mesma conta da lista da tela (`gasto / total * 100`).
    total = sum(x["gasto"] for x in CATS)
    for item, bruto in zip(c["itens"], CATS):
        assert item["pct"] == pytest.approx(bruto["gasto"] / total * 100)


def test_ano_a_ano_da_api_e_o_da_figura_da_tela(fontes):
    a = dp.montar_dashboard(HOJE, AREAS)["ano_a_ano"]
    anos = HIST_ANUAL["anos"]
    fig = view._fig_yoy(HIST_ANUAL["por_ano"], anos)
    assert [str(x["ano"]) for x in a] == list(fig.data[0].x)
    assert [x["receitas"] for x in a] == _serie(fig, "Receitas")
    assert [x["despesas"] for x in a] == _serie(fig, "Despesas")
    assert [x["investimentos"] for x in a] == _serie(fig, "Investimentos")


def test_raio_x_graficos_da_api_sao_os_da_tela(fontes):
    r = dp.montar_dashboard(HOJE, AREAS)["raio_x"]
    posicoes = CARTEIRA["posicoes"]

    donut = view._fig_donut_classes(VISAO["classes_ativo"])
    assert [c["nome"] for c in r["classes"]] == list(donut.data[0].labels)
    assert [c["valor"] for c in r["classes"]] == list(donut.data[0].values)

    br, ext = r["br_ext"]["brasil"], r["br_ext"]["exterior"]
    barras = view._fig_br_exterior(br, ext)
    assert list(barras.data[0].y) == [br, ext]

    # A tela inverte a ordem (maior no topo do gráfico horizontal).
    top = view._fig_top_posicoes(posicoes)
    assert [p["rotulo"] for p in r["top_posicoes"]] == list(reversed(top.data[0].y))
    assert [p["valor"] for p in r["top_posicoes"]] == list(reversed(top.data[0].x))

    evo = view._fig_evolucao_investimentos(EVOLUCAO)
    assert [e["rotulo"] for e in r["evolucao"]] == list(evo.data[0].x)
    assert [e["mercado"] for e in r["evolucao"]] == list(evo.data[0].y)
    assert [e["investido"] for e in r["evolucao"]] == _serie(evo, "Custo histórico")


def test_metricas_do_raio_x_batem_com_o_que_a_tela_calcula(fontes):
    m = dp.montar_dashboard(HOJE, AREAS)["raio_x"]["metricas"]
    posicoes = CARTEIRA["posicoes"]
    total = float(CARTEIRA["total_mercado"])
    _, ext = calc.split_br_ext(posicoes)
    assert m["pct_exterior"] == ext / total * 100                  # `_secao_raio_x_portfolio`
    assert m["valor_exterior"] == ext
    assert m["n_efetivo"] == calc.n_efetivo(posicoes)
    assert m["top5_pct"] == calc.top5_pct(posicoes)
    top1 = calc.maior_posicao(posicoes)
    assert m["maior_posicao"]["pct"] == float(top1["pct_carteira"])
    assert m["maior_posicao"]["rotulo"] == calc.short_asset_label(calc.portfolio_position_label(top1), 24)


def test_leitura_do_mes_e_o_texto_que_a_tela_mostra(fontes):
    out = dp.montar_dashboard(HOJE, AREAS)
    assert out["leitura_mes"] == view.leitura_do_mes(out["kpis"]["saldo_mes"]["status"])


# ── Tipos reais do core (Decimal) ─────────────────────────────────────────────

def _fontes_com_decimal(monkeypatch, snapshots=None):
    """Mesma entrada sintética, mas com `Decimal` nos campos numéricos."""
    dec = lambda v: Decimal(str(v))  # noqa: E731
    visao = {
        **VISAO,
        "fluxo_mes": {"receitas": dec(10000.0), "despesas": dec(6000.0)},
        "portfolio": {"dividendos_mes": dec(12.5), "dividendos_ano": dec(300.0)},
        "classes_ativo": [
            {**c, "valor": dec(c["valor"]), "pct_carteira": dec(c["pct_carteira"])}
            for c in VISAO["classes_ativo"]
        ],
    }
    carteira = {
        **CARTEIRA,
        "total_mercado": dec(1000.0),
        "rentabilidade_total_pct": dec(8.5),
        "posicoes": [
            {**p, "valor_mercado": dec(p["valor_mercado"]), "pct_carteira": dec(p["pct_carteira"])}
            for p in CARTEIRA["posicoes"]
        ],
    }
    cashflow = [
        {**c, "receitas": dec(c["receitas"]), "despesas": dec(c["despesas"]),
         "investimentos": dec(c["investimentos"])}
        for c in CASHFLOW
    ]
    monkeypatch.setattr(dp, "get_visao_geral", lambda: visao)
    monkeypatch.setattr(dp, "get_carteira", lambda: carteira)
    monkeypatch.setattr(dp, "get_cashflow_mensal_estrito", lambda: cashflow)
    if snapshots is not None:
        monkeypatch.setattr(dp, "get_evolucao_patrimonial", lambda: {"snapshots": snapshots})


def test_decimal_nas_fontes_nao_vaza_para_o_json(fontes, monkeypatch):
    """Visão, carteira, fluxo de caixa e proventos com `Decimal`: o JSON sai numérico."""
    _fontes_com_decimal(monkeypatch)
    out = dp.montar_dashboard(HOJE, AREAS)
    json.dumps(out)
    assert out["kpis"]["saldo_mes"]["valor"] == 4000.0
    assert out["kpis"]["proventos"] == {"mes": 12.5, "ano": 300.0}
    assert out["raio_x"]["metricas"]["pct_exterior"] == 20.0


def test_decimal_em_aportes_e_valor_investido_serializa(fontes, monkeypatch):
    _fontes_com_decimal(
        monkeypatch,
        snapshots=[{"label": "Jan/26", "valor_mercado": Decimal("900.00"),
                    "valor_investido": Decimal("800.00")}],
    )
    out = dp.montar_dashboard(HOJE, AREAS)
    json.dumps(out)
    assert out["kpis"]["taxa_poupanca"]["aportes"] == 1500.0
    assert type(out["kpis"]["taxa_poupanca"]["aportes"]) is float
    assert out["raio_x"]["evolucao"] == [{"rotulo": "Jan/26", "mercado": 900.0, "investido": 800.0}]


def test_valor_investido_ausente_continua_null_com_decimal_nos_demais(fontes, monkeypatch):
    """`None` em `valor_investido` é ausência, não zero: o `float()` não pode tirar isso."""
    _fontes_com_decimal(
        monkeypatch,
        snapshots=[{"label": "Jan/26", "valor_mercado": Decimal("900.00"), "valor_investido": None}],
    )
    out = dp.montar_dashboard(HOJE, AREAS)
    json.dumps(out)
    assert out["raio_x"]["evolucao"][0]["investido"] is None
