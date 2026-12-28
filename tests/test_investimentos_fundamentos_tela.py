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


def test_sem_fundamentos_aponta_o_ativo_que_veio_vazio():
    # Fundamentus fora do ar: o lote de FIIs devolve o ticker com tudo None.
    acoes = [_pos("AAAA3F", "Ações"), _pos("BBBB4", "Ações")]
    fiis = [_pos("CCCC11", "FII"), _pos("DDDD11", "FII")]
    fd_acoes = {"AAAA3": {"pl": 8.0}, "BBBB4": {"cotacao": 10.0, "pl": None, "pvp": ""}}
    fd_fiis = {"CCCC11": {"pvp": None, "dy": None, "vacancia_financ": 2.0},
               "DDDD11": {"dy": 9.0}}
    assert ft.sem_fundamentos(acoes, fd_acoes, fiis, fd_fiis) == ["BBBB4", "CCCC11"]
    assert ft.sem_fundamentos(acoes, {}, [], {}) == ["AAAA3F", "BBBB4"]


def test_resumo_sem_alertas_so_diz_dentro_dos_parametros_com_cobertura_completa():
    assert ft.resumo_sem_alertas([]) == (ft.TEXTO_SEM_ALERTAS, True)
    texto, completo = ft.resumo_sem_alertas(["BBBB4", "CCCC11"])
    assert not completo and "dentro dos parâmetros" not in texto
    assert ft.aviso_sem_fundamentos(["BBBB4", "CCCC11"]) == (
        "Sem fundamentos para BBBB4, CCCC11: os alertas não cobrem esses ativos.")
    assert ft.aviso_sem_fundamentos([]) is None


def test_carga_com_fundamentos_exige_um_valor_que_os_alertas_leem():
    assert ft.carga_tem_fundamentos("acoes", {"AAAA3": {"pl": 8.0}})
    assert not ft.carga_tem_fundamentos("acoes", {"AAAA3": {"pl": None, "cotacao": 10.0}})
    assert not ft.carga_tem_fundamentos("fiis", {"CCCC11": {"pvp": None, "vacancia_financ": 2.0}})
    assert not ft.carga_tem_fundamentos("fiis", {})


def _linhas_posicao(card):
    return {linha["chave"]: linha["valor"] for linha in card["secoes"][0]["linhas"]}


def test_topo_traz_a_variacao_sobre_o_preco_medio_alem_da_do_dia():
    acao = ft.card_acao(_pos("AAAA3", "Ações"), {"cotacao": 12.0}, {"change_pct": -1.0}, [])
    assert acao["variacao"] == {"tom": "negativo", "texto": "▼ 1.00% hoje"}
    assert acao["variacao_custo"] == {"tom": "positivo", "texto": "▲ 20.00% vs. preço médio"}

    fii = ft.card_fii(_pos("CCCC11", "FII", quantidade=100), {}, {"price": 8.0}, 0.0, [])
    assert fii["variacao_custo"] == {"tom": "negativo", "texto": "▼ 20.00% vs. preço médio"}
    assert _linhas_posicao(fii)["Preço médio"] == "R$ 10,00"


def test_variacao_sobre_o_custo_sem_fonte_nunca_vira_zero():
    ausente = {"tom": "neutro", "texto": "— vs. preço médio"}
    pos = _pos("AAAA3", "Ações")
    assert ft.card_acao(pos, {}, {}, [])["variacao_custo"] == ausente  # sem preço
    sem_pm = {**pos, "preco_medio": 0}
    assert ft.card_acao(sem_pm, {"cotacao": 12.0}, {}, [])["variacao_custo"] == ausente
    for fonte in ("mercado_fallback", "cambio_atual_estimado"):
        p = {**pos, "custo_fonte": fonte, "quantidade": 100}
        assert ft.card_acao(p, {"cotacao": 12.0}, {}, [])["variacao_custo"] == ausente
        fii = ft.card_fii(p, {"cotacao": 12.0}, {}, 0.0, [])
        assert fii["variacao_custo"] == ausente
        assert "Preço médio" not in _linhas_posicao(fii)


def test_fii_sem_preco_medio_usa_custo_por_cota():
    pos = _pos("CCCC11", "FII", preco_medio=0, quantidade=50)
    card = ft.card_fii(pos, {"cotacao": 20.0}, {}, 0.0, [])
    assert card["variacao_custo"] == {"tom": "neutro", "texto": "0.00% vs. preço médio"}
