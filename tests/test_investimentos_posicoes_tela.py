from __future__ import annotations

import datetime as _dt
from pathlib import Path

import design.tabela_posicoes as tp
from core.carteira_tabela import (
    ABERTURA, GRUPO_ACOES, GRUPO_AMERICANAS, GRUPO_FII, GRUPO_RENDA_FIXA, montar_tabela,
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
