from __future__ import annotations

import datetime as _dt
from pathlib import Path

import design.tabela_posicoes as tp
from core.carteira_tabela import (
    ABERTURA,
    GRUPO_ACOES,
    GRUPO_AMERICANAS,
    GRUPO_FII,
    GRUPO_RENDA_FIXA,
    montar_tabela,
)

GOLDEN = Path(__file__).parent / "fixtures" / "tabela_posicoes_golden.html"
HOJE = _dt.date(2026, 12, 10)


class _DataFixa(_dt.date):
    @classmethod
    def today(cls):
        return HOJE


def _posicoes():
    return [
        {"ticker": "AAAA3", "nome": "Empresa A", "classe": "Ações BR", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "total_investido": 1000.0, "quantidade": 100,
         "preco_medio": 10.0, "valor_mercado": 1200.0, "rentab_pct": 20.0},
        {"ticker": "BBBB4", "nome": "BBBB4", "classe": "Ações BR", "setor": "Bancos",
         "moeda": "BRL", "cor": "#4C9BE8", "total_investido": 500.0, "quantidade": 50.5,
         "preco_medio": 10.0, "valor_mercado": 400.0, "rentab_pct": -20.0},
        {"ticker": "CCCC11", "nome": "Fundo C", "classe": "FII", "setor": "Logística",
         "moeda": "BRL", "cor": "#E84C9B", "total_investido": 2000.0, "quantidade": 20,
         "preco_medio": 100.0, "valor_mercado": 2100.0, "rentab_pct": None},
        {"ticker": "ZZZZ34", "nome": "Empresa Z", "classe": "Ações EUA", "setor": "Tecnologia",
         "moeda": "USD", "cor": "#22B8A6", "total_investido": 3000.0, "quantidade": 1.25,
         "preco_medio": 2400.0, "preco_medio_moeda_original": 480.0, "valor_mercado": 3300.0,
         "rentab_pct": 10.0, "pais": "US"},
        {"ticker": "TIPCA2029", "nome": "Tesouro IPCA+ 2029", "classe": "Tesouro Direto",
         "setor": "Tesouro Direto", "moeda": "BRL", "cor": "#A855F7", "total_investido": 1000.0,
         "quantidade": 0.5, "preco_medio": 0.0, "valor_mercado": 1000.0, "rentab_pct": 0.0},
    ]


def _extras():
    return {
        "primeiro_aporte": {
            "AAAA3": {"data": "2024-01-15", "fonte": "extrato"},
            "BBBB4": {"data": "2026-11-20", "fonte": "extrato"},
            "CCCC11": {"data": "2025-03-05", "fonte": "foto"},
            "ZZZZ34": {"data": None, "fonte": ABERTURA},
            "TIPCA2029": {"data": "2026-12-01", "fonte": "extrato"},
        },
        "corretoras": {"AAAA3": ["Corretora X"], "CCCC11": ["Corretora X", "Corretora Y"]},
    }


def _tabela():
    return montar_tabela(_posicoes(), {"AAAA3": 50.0, "CCCC11": 120.0}, _extras())


def _render(monkeypatch, ausentes=None):
    monkeypatch.setattr(tp, "date", _DataFixa)
    return tp.render_tabela_posicoes(_tabela(), ausentes)


def test_tabela_sintetica_cobre_os_quatro_grupos():
    assert {g["grupo"] for g in _tabela()["grupos"]} == {
        GRUPO_ACOES, GRUPO_FII, GRUPO_AMERICANAS, GRUPO_RENDA_FIXA}


def test_html_igual_ao_golden(monkeypatch):
    html = _render(monkeypatch, ["corretoras"])
    assert html == GOLDEN.read_text(encoding="utf-8")


def test_tabela_vazia_devolve_vazio():
    assert tp.render_tabela_posicoes({"grupos": [], "total": {}}) == ""


import core.investimentos_posicoes_tela as pt  # noqa: E402


def test_aporte_textos():
    assert pt.aporte(None, ABERTURA, HOJE) == {"texto": "antes de " + pt.INICIO_EXTRATO_B3,
                                               "nota": "posição de abertura"}
    assert pt.aporte(None, "negociacao", HOJE) == {"texto": None, "nota": None}
    assert pt.aporte("xx", "negociacao", HOJE) == {"texto": None, "nota": None}
    assert pt.aporte("2024-01-15", "negociacao", HOJE) == {"texto": "15/01/2024", "nota": "há 2 anos"}
    assert pt.aporte("2023-01-15", "negociacao", HOJE) == {"texto": "15/01/2023", "nota": "há 3 anos"}
    assert pt.aporte("2025-12-10", "negociacao", HOJE) == {"texto": "10/12/2025", "nota": "há 1 ano"}
    assert pt.aporte("2026-11-10", "negociacao", HOJE) == {"texto": "10/11/2026", "nota": "há 1 mês"}
    assert pt.aporte("2026-09-10", "negociacao", HOJE) == {"texto": "10/09/2026", "nota": "há 3 meses"}
    assert pt.aporte("2026-11-20", "negociacao", HOJE) == {"texto": "20/11/2026", "nota": "este mês"}
    assert pt.aporte("2025-03-05", "foto", HOJE) == {"texto": "até 05/03/2025", "nota": "1ª foto de posição"}


def test_quantidade_e_num_br():
    assert pt.fmt_quantidade(1000) == "1.000"
    assert pt.fmt_quantidade(50.5) == "50,5"
    assert pt.fmt_quantidade(1.25) == "1,25"
    assert pt.num_br(1234.5, 2) == "1.234,50"


def test_tag_nome_e_largura():
    assert pt.tag_ativo({"classe": "Tesouro Direto", "moeda": "BRL"}, GRUPO_RENDA_FIXA) == "Tesouro Direto"
    assert pt.tag_ativo({"classe": "Ações", "moeda": "USD"}, GRUPO_AMERICANAS) == "USD"
    assert pt.tag_ativo({"classe": "Ações", "moeda": "BRL"}, GRUPO_ACOES) is None
    assert pt.nome_visivel({"ticker": "BBBB4", "nome": "bbbb4"}) is None
    assert pt.nome_visivel({"ticker": "AAAA3", "nome": "Empresa A"}) == "Empresa A"
    assert pt.largura_peso(0.0, 10.0) == 0
    assert pt.largura_peso(0.01, 10.0) == 2.0
    assert pt.largura_peso(5.0, 10.0) == 50.0
    assert pt.largura_peso(5.0, 0.0) == 0


def test_cor_e_icone_de_grupo():
    assert pt.cor_grupo(GRUPO_FII) == "#E84C9B"
    assert pt.cor_grupo("Outro") == "#F5A623"
    assert pt.icone_grupo(GRUPO_ACOES) == "📈"
    assert pt.icone_grupo("Outro") == "◆"


def test_montar_tela_tabela():
    tela = pt.montar_tela_tabela(_tabela(), ["corretoras", ""], HOJE)
    assert tela["titulo"] == "Posições por tipo de ativo"
    assert tela["n_ativos"] == 5 and tela["rotulo_tipos"] == "tipos"
    assert [c["rotulo"] for c in tela["colunas"]][0] == "Ativo"
    assert {g["grupo"] for g in tela["grupos"]} == {GRUPO_ACOES, GRUPO_FII, GRUPO_AMERICANAS, GRUPO_RENDA_FIXA}
    acoes = next(g for g in tela["grupos"] if g["grupo"] == GRUPO_ACOES)
    assert acoes["rotulo_n"] == "2 ativos" and acoes["cor"] == "#4C9BE8" and acoes["icone"] == "📈"
    a = next(ln for ln in acoes["linhas"] if ln["ticker"] == "AAAA3")
    assert a["nome"] == "Empresa A" and a["tag"] is None
    assert a["quantidade_texto"] == "100"
    assert a["aporte_texto"] == "15/01/2024" and a["aporte_nota"] == "há 2 anos"
    assert a["corretoras"] == ["Corretora X"]
    z = next(ln for g in tela["grupos"] for ln in g["linhas"] if ln["ticker"] == "ZZZZ34")
    assert z["tag"] == "USD" and z["preco_medio_usd"] == 480.0
    assert z["aporte_texto"].startswith("antes de ")
    t = next(ln for g in tela["grupos"] for ln in g["linhas"] if ln["ticker"] == "TIPCA2029")
    assert t["preco_medio"] is None  # preço médio zero vira "—"
    assert tela["total"]["n"] == 5
    assert tela["aviso_ausentes"] == "corretoras"
    assert tela["total"]["rotulo"] == "Total · 5 ativos"
    assert tela["aviso_ausentes_texto"] == (
        "Indisponível agora:", ' corretoras — as células que dependem disso ficam "—".')
    assert pt.montar_tela_tabela(_tabela(), None, HOJE)["aviso_ausentes_texto"] is None
    lns = {ln["ticker"]: ln for g in tela["grupos"] for ln in g["linhas"]}
    assert (lns["AAAA3"]["rentab_seta"], lns["AAAA3"]["rentab_texto"], lns["AAAA3"]["rentab_tom"]) == ("▲", "20,0%", "positivo")
    assert (lns["BBBB4"]["rentab_seta"], lns["BBBB4"]["rentab_texto"], lns["BBBB4"]["rentab_tom"]) == ("▼", "20,0%", "negativo")
    assert (lns["TIPCA2029"]["rentab_seta"], lns["TIPCA2029"]["rentab_tom"]) == ("▲", "positivo")  # zero é positivo
    assert (lns["CCCC11"]["rentab_seta"], lns["CCCC11"]["rentab_texto"], lns["CCCC11"]["rentab_tom"]) == (None, None, None)
    assert [neg for neg, _ in tela["rodape"]] == ["Valores em R$", "% do setor", "1º aporte", "Corretora"]
    assert pt.montar_tela_tabela({"grupos": [], "total": {}}, None, HOJE) is None


def test_data_aporte_sem_data_vira_traco():
    nil = '<span class="tp-nil">—</span>'
    assert tp.fmt_data_aporte(None, "extrato") == nil
    assert tp.fmt_data_aporte("xx", "extrato") == nil


def test_ajudantes_unicos_do_nucleo():
    assert pt.rotulo_tipos(1) == "tipo" and pt.rotulo_tipos(2) == "tipos"
    assert pt.valor_ou_none(0) is None and pt.valor_ou_none(3.5) == 3.5
    assert pt.preco_medio_usd({"preco_medio_moeda_original": 480, "moeda": "USD", "preco_medio": 2400}) == 480.0
    assert pt.preco_medio_usd({"preco_medio_moeda_original": 480, "moeda": "BRL", "preco_medio": 2400}) is None
    assert pt.setor_visivel({"setor": ""}) == "—"
