"""Regra comum da tela "quanto de bolsa": a web e o Streamlit leem daqui.

Carteiras sintéticas. Nada de banco nem de rede.
"""
from __future__ import annotations

from core.estrategia import encaixe_fluxo as fluxo
from core.estrategia import encaixe_queda as eq
from core.estrategia import encaixe_tela as tela

CARTEIRA = {
    "data_source": "real", "total_mercado": 1000.0,
    "posicoes": [
        {"ticker": "TESTE3", "classe": "Ações BR", "moeda": "BRL", "valor_mercado": 300.0,
         "valor_atual": 300.0},
        {"ticker": "Tesouro Selic 2099", "nome": "Tesouro Selic 2099", "classe": "Tesouro Direto",
         "moeda": "BRL", "valor_mercado": 700.0, "valor_atual": 700.0},
    ],
}
SEM_GLOBAL = {"targets": {}, "renda_fixa": None}


def _politica(**valores):
    from core.estrategia import politica as pol
    nova, erros = pol.aplicar({}, valores, fonte="manual")
    assert not erros
    return nova


def test_carteira_com_erro_ou_ausente_fica_de_fora():
    assert fluxo.carteira_lida(None) is None
    assert fluxo.carteira_lida({"data_source": "error", "posicoes": []}) is None
    assert fluxo.carteira_lida(CARTEIRA) is CARTEIRA


def test_avisos_da_carteira_nomeiam_falha_e_demonstracao():
    assert fluxo.avisos_da_carteira(None) == [fluxo.SEM_CARTEIRA]
    mock = {**CARTEIRA, "data_source": "mock", "avisos_dados": ["preço velho", "preço velho"]}
    assert fluxo.avisos_da_carteira(mock) == [fluxo.DEMONSTRACAO, "preço velho"]


def test_inicio_usa_valor_da_carteira_e_a_resposta_salva():
    d = fluxo.inicio(_politica(max_drawdown_tolerance_pct=30), CARTEIRA, lambda: SEM_GLOBAL)
    assert (d["valor_carteira"], d["exemplo"], d["queda_salva_pct"]) == (1000.0, False, 30.0)
    assert d["tabela"] == eq.tabela() and d["avisos_fixos"] == list(eq.AVISOS_FIXOS)
    assert (d["legenda"], d["origem"], d["avisos"]) == (tela.LEGENDA_TABELA, tela.ORIGEM_TABELA, [])


def test_inicio_sem_carteira_diz_que_o_valor_e_exemplo():
    d = fluxo.inicio({}, None, lambda: SEM_GLOBAL)
    assert (d["valor_carteira"], d["exemplo"]) == (fluxo.VALOR_EXEMPLO, True)
    assert d["queda_salva_pct"] is None and d["avisos"] == [fluxo.SEM_CARTEIRA]


def test_falha_no_portfolio_global_e_nomeada():
    def quebra():
        raise RuntimeError("segredo")
    assert fluxo.inicio({}, CARTEIRA, quebra)["avisos"] == [fluxo.SEM_GLOBAL]


def test_conta_traz_plano_e_carteira_sem_repetir_avisos_fixos():
    divisao = _politica(asset_class_targets={"renda_fixa": 90, "acoes_br": 10})
    r = fluxo.conta(divisao, CARTEIRA, 20.0, None)
    assert r["teto"] == tela.texto_do_teto(20.0)
    assert r["carteira"]["situacao"] == eq.PASSA and r["carteira"]["oscila_pct"] == 30.0
    assert r["carteira"]["passado"]
    assert not set(r["carteira"]["avisos"]) & set(eq.AVISOS_FIXOS)
    assert r["plano"]["situacao"] == eq.INDEFINIDO


def test_conta_sem_resposta_nao_supoe():
    r = fluxo.conta({}, CARTEIRA, None, None)
    assert r["teto"] is None and r["carteira"]["situacao"] == eq.FALTA_RESPOSTA


def test_conta_sem_carteira_deixa_a_comparacao_de_fora():
    r = fluxo.conta({}, None, 20.0, None)
    assert r["carteira"] is None and r["avisos"] == [fluxo.SEM_CARTEIRA]


def test_marcas_da_tabela_no_limite_e_no_plano():
    linhas = eq.tabela()
    marcas = fluxo.marcas(linhas, teto_pct=22.0, plano_pct=41.0)
    assert marcas == {20: ["seu limite: 22%"], 45: ["seu plano: 41%"]}
    assert fluxo.marcas(linhas, None, None) == {}


def test_plano_incompleto_nao_e_marcado():
    fechado = {"oscila_pct": 40.0, "oscila_max_pct": 40.0}
    aberto = {"oscila_pct": 40.0, "oscila_max_pct": 60.0}
    assert fluxo.plano_marcavel(fechado) == 40.0
    assert fluxo.plano_marcavel(aberto) is None and fluxo.plano_marcavel({}) is None
