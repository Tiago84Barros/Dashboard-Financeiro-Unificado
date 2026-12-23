"""Textos e comparações da tela "quanto de bolsa combina com a queda". Dados sintéticos."""
from __future__ import annotations

from core.estrategia import encaixe_queda as eq
from core.estrategia import encaixe_tela as tela

PLANO = {"renda_fixa": 55, "acoes_br": 25, "fiis": 5, "exterior": 15}


def _ver(queda, rf_oscila=0, plano=PLANO):
    return eq.avaliar(queda, eq.composicao_do_plano(plano, rf_oscila_pct=rf_oscila))


def test_texto_do_teto_traz_o_limite_e_o_passado():
    t = tela.texto_do_teto(20)
    assert "no máximo 20%" in t
    assert "11,1%" in t and "15,1%" in t


def test_sem_resposta_nao_ha_texto_de_teto():
    assert tela.texto_do_teto(None) is None


def test_texto_do_que_ja_caiu_para_a_fatia_de_hoje():
    t = tela.texto_da_queda(_ver(20))
    assert "45%" in t and "29%" in t and "35,4%" in t


def test_texto_da_queda_mostra_a_faixa_quando_falta_identificar():
    t = tela.texto_da_queda(_ver(20, rf_oscila=None))
    assert "entre 45% e 100%" in t
    assert "29%" in t and "60%" in t


def test_texto_da_queda_some_sem_conta():
    assert tela.texto_da_queda(_ver(None)) is None


def test_texto_da_queda_some_quando_ha_posicao_sem_valor():
    """O percentual do que sobrou não é o da carteira: "0% oscila, caiu 0%" seria falso."""
    selic = {"ticker": "T", "nome": "Tesouro Selic 2029", "classe": "Tesouro Direto",
             "moeda": "BRL", "valor_mercado": 100.0, "valor_atual": 100.0}
    comp = eq.composicao_da_carteira([selic], excluidas=["SPY"])
    assert tela.texto_da_queda(eq.avaliar(20, comp)) is None


def test_origem_da_tabela_diz_fonte_periodo_e_premissas():
    for trecho in ("Ibovespa", "1999", "2024", "21 países", "1975", "1926", "estimativa",
                   "CDI", "todo mês", "antes de imposto", "não é a queda da sua carteira"):
        assert trecho in tela.ORIGEM_TABELA, trecho


def test_global_igual_nao_avisa():
    alvos = {"b3": 25 / 45, "fii": 5 / 45, "us": 15 / 45}
    assert tela.diferenca_do_global(PLANO, {"targets": alvos, "renda_fixa": 0.55}) is None


def test_global_diferente_avisa_quanto_oscila_em_cada_um():
    alvos = {"b3": 1.0}
    t = tela.diferenca_do_global(PLANO, {"targets": alvos, "renda_fixa": 0.30})
    assert "Portfólio Global" in t and "Ações Brasil" in t
    assert "70%" in t and "25%" in t


def test_global_sem_renda_fixa_diz_que_nao_compara():
    t = tela.diferenca_do_global(PLANO, {"targets": {"b3": 1.0}, "renda_fixa": None})
    assert "renda fixa" in t and "comparar" in t


def test_global_ou_plano_vazio_nao_avisa():
    assert tela.diferenca_do_global(PLANO, {"targets": {}, "renda_fixa": None}) is None
    assert tela.diferenca_do_global(None, {"targets": {"b3": 1.0}, "renda_fixa": 0.1}) is None
