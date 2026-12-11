"""Núcleo dos cards de Ações e FIIs e da lista de Alertas (4e4).

Dados sintéticos: o repositório é público.
"""
from __future__ import annotations

import json

import core.fundamentus as fund
from core import investimentos_fundamentos_tela as ft


def _pos(ticker, classe, **extra):
    base = {"ticker": ticker, "classe": classe, "pct_carteira": 10.0,
            "total_investido": 1000.0, "preco_medio": 10.0, "nome": ticker}
    base.update(extra)
    return base


def test_ticker_base_tira_o_f_do_fracionario():
    assert ft.ticker_base("AAAA3F") == "AAAA3"
    assert ft.ticker_base("AAAA3") == "AAAA3"
    assert ft.ticker_base("ABCF") == "ABCF"  # curto demais para ser fracionário


def test_acao_estrangeira_fica_so_no_exterior():
    posicoes = [
        _pos("AAAA3", "Ações BR"),
        _pos("USAA", "Ações", pais="US", moeda="USD"),
        _pos("CCCC11", "FII"),
        _pos("DDDD11", "Fundo Imobiliário"),
        _pos("TIPCA2029", "Tesouro Direto"),
    ]
    assert [p["ticker"] for p in ft.posicoes_acoes(posicoes)] == ["AAAA3"]
    assert [p["ticker"] for p in ft.posicoes_fiis(posicoes)] == ["CCCC11", "DDDD11"]


def test_tickers_acoes_juntam_fracionario_e_lote():
    acoes = [_pos("AAAA3", "Ações"), _pos("AAAA3F", "Ações")]
    assert ft.tickers_acoes(acoes) == ("AAAA3",)
    fd = {"AAAA3": {"pl": 5.0}}
    assert ft.fundamentos_por_ticker_acoes(acoes, fd) == {
        "AAAA3": {"pl": 5.0}, "AAAA3F": {"pl": 5.0}}


def test_dy_sobre_custo_troca_so_o_denominador():
    assert ft.dy_sobre_custo(5.0, 20.0, 10.0) == 10.0
    assert ft.dy_sobre_custo(0, 20.0, 10.0) is None
    assert ft.dy_sobre_custo("x", 20.0, 10.0) is None


def test_card_acao_tem_tons_e_chips_e_e_serializavel():
    pos = _pos("AAAA3", "Ações")
    fd = {"cotacao": 20.0, "pl": 5.0, "pvp": 0.8, "roe": 25.0, "dy": 5.0}
    card = ft.card_acao(pos, fd, {"change_pct": 1.5}, [])
    json.dumps(card)
    assert card["ticker"] == "AAAA3"
    assert card["variacao"]["tom"] == "positivo"
    assert "▲" in card["variacao"]["texto"]
    textos = [c["texto"] for c in card["chips"]]
    assert "P/VP < 1" in textos and "P/L baixo" in textos
    tons = {linha["tom"] for s in card["secoes"] for linha in s["linhas"]}
    assert tons <= {"neutro", "positivo", "negativo", "atencao"}


def test_card_vazio_mantem_as_secoes():
    card = ft.card_fii(_pos("CCCC11", "FII"), {}, {}, 0.0, [])
    assert card["secoes"], "o card sempre desenha os títulos das seções"
    assert card["preco_texto"]


def test_nome_longo_e_cortado():
    card = ft.card_acao(_pos("AAAA3", "Ações", nome="N" * 80), {}, {}, [])
    assert len(card["nome"]) == ft.LIMITE_NOME


def test_alertas_saem_na_ordem_risco_atencao_oportunidade_informacao():
    alertas = [("blue", "b", "Info", "i"), ("green", "g", "Opo", "o"),
               ("red", "r", "Risco", "x"), ("yellow", "y", "Aten", "a")]
    niveis = [a["nivel"] for a in ft.alertas_consolidados(alertas)]
    assert niveis == ["red", "yellow", "green", "blue"]


def test_alertas_da_carteira_usam_os_mesmos_fundamentos_que_os_cards(monkeypatch):
    vistos = []
    monkeypatch.setattr(fund, "alerts_stock", lambda pos, fd: vistos.append(("a", fd)) or [])
    monkeypatch.setattr(fund, "alerts_fii", lambda pos, fd: vistos.append(("f", fd)) or [])
    acoes = [_pos("AAAA3F", "Ações")]
    fiis = [_pos("CCCC11", "FII")]
    ft.alertas_da_carteira(acoes, {"AAAA3": {"pl": 1}}, fiis, {"CCCC11": {"pvp": 1}})
    assert vistos == [("a", {"pl": 1}), ("f", {"pvp": 1})]
