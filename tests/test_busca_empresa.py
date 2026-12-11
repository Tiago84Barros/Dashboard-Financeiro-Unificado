"""Busca de empresa por ticker ou nome (aba Análise de Empresas B3)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from core.busca_empresa import buscar_empresas, normalizar

RAIZ = Path(__file__).resolve().parents[1]

_SET = pd.DataFrame({
    "ticker": ["BBAS3", "PETR3", "PETR4", "WEGE3", "ITUB4", "BBDC4", "VALE3"],
    "nome_empresa": [
        "Banco do Brasil S.A.", "Petróleo Brasileiro S.A. Petrobras",
        "Petróleo Brasileiro S.A. Petrobras", "WEG S.A.", "Itaú Unibanco Holding",
        "Banco Bradesco", "Vale S.A.",
    ],
})


def _tks(consulta, universo=()):
    return [tk for tk, _ in buscar_empresas(consulta, _SET, universo)]


def test_ticker_exato_vence_em_qualquer_caixa_e_com_sufixo():
    assert _tks("bbas3") == ["BBAS3"]
    assert _tks("PETR4.SA") == ["PETR4"]


def test_nome_sem_acento_e_sem_caixa():
    assert _tks("banco do brasil") == ["BBAS3"]
    assert _tks("itau") == ["ITUB4"]
    assert _tks("petroleo") == ["PETR3", "PETR4"]


def test_nome_ambiguo_devolve_todos_os_candidatos():
    assert set(_tks("banco")) == {"BBAS3", "BBDC4"}


def test_prefixo_de_ticker():
    assert _tks("PETR") == ["PETR3", "PETR4"]


def test_palavra_casa_pelo_inicio_nao_pelo_meio():
    # "ale" está dentro de "Vale", mas não começa palavra nenhuma.
    assert _tks("ale") == []


def test_erro_de_digitacao_no_nome():
    assert _tks("banco do brazil") == ["BBAS3"]


def test_ticker_sem_nome_cadastrado_vem_do_universo():
    assert buscar_empresas("enat3", _SET, ["ENAT3"]) == [("ENAT3", "ENAT3")]


def test_nada_casa_e_banco_vazio_nao_quebra():
    assert _tks("xyzw9") == []
    assert buscar_empresas("banco", pd.DataFrame(), []) == []
    assert buscar_empresas("   ", _SET) == []


def test_normalizar():
    assert normalizar("  Itaú-Unibanco  S.A. ") == "ITAU UNIBANCO S A"


def test_tela_usa_a_busca_por_nome():
    fonte = (RAIZ / "views" / "empresas_b3.py").read_text(encoding="utf-8")
    corpo = fonte.split("def _tab_analise(")[1].split("# ── Header ──")[0]
    assert "buscar_empresas(" in corpo


_US = pd.DataFrame({
    "symbol": ["AAPL", "MSFT", "V", "GOOGL", "GOOG"],
    "name": ["Apple Inc.", "Microsoft Corporation", "Visa Inc.",
             "Alphabet Inc. Class A", "Alphabet Inc. Class C"],
})


def _us(consulta):
    return [tk for tk, _ in buscar_empresas(consulta, _US, col_ticker="symbol", col_nome="name")]


def test_eua_colunas_symbol_e_name():
    assert _us("microsoft") == ["MSFT"]
    assert _us("visa") == ["V"]
    assert _us("v") == ["V"]
    assert set(_us("alphabet")) == {"GOOGL", "GOOG"}


def test_tela_eua_usa_a_busca_por_nome():
    fonte = (RAIZ / "views" / "empresas_americanas.py").read_text(encoding="utf-8")
    corpo = fonte.split("def _tab_empresa(")[1].split("def ")[0]
    assert "buscar_empresas(" in corpo


def test_aba_setor_eua_usa_a_busca_por_nome():
    fonte = (RAIZ / "views" / "empresas_americanas.py").read_text(encoding="utf-8")
    corpo = fonte.split("def _tab_empresas_setor(")[1].split("\ndef ")[0]
    # A busca da aba mora na regra única (core/empresas_por_setor.py), que a API também usa.
    assert "resolver_busca(" in corpo
    regra = (RAIZ / "core" / "empresas_por_setor.py").read_text(encoding="utf-8")
    assert "buscar_empresas(" in regra.split("def resolver_busca(")[1].split("\ndef ")[0]


def test_erro_de_digitacao_em_nome_parcial():
    assert _us("microsft") == ["MSFT"]
    assert _tks("petrolio") == ["PETR3", "PETR4"]
