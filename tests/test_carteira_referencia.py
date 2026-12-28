"""A divisão do estudo e a conta de quanto falta para a carteira chegar nela."""
from __future__ import annotations

import pytest

from core.estrategia import carteira_referencia as cr
from core.estrategia import politica as pol


def _p(ticker, classe, valor, **extra):
    return {"ticker": ticker, "classe": classe, "valor_mercado": valor, **extra}


CARTEIRA = [
    _p("AAAA3", "Ações BR", 300.0), _p("BBBB3", "Ações BR", 300.0),
    _p("FUND11", "FII", 100.0),
    _p("SPY", "ETF Internacional", 100.0, moeda="USD"),
    _p("Tesouro Selic 2030", "Tesouro Direto", 200.0),
]


def _linha(p, classe):
    return next(x for x in p.linhas if x.classe == classe)


def test_divisao_soma_cem_e_usa_as_classes_da_estrategia():
    assert sum(cr.DIVISAO.values()) == 100
    assert set(cr.DIVISAO) == {c for c, _ in pol.CLASSES}
    assert sum(f for _, f in cr.ETFS) == 100
    valor, erro = pol.normalizar("asset_class_targets", cr.DIVISAO)
    assert erro is None and valor == cr.DIVISAO


def test_etfs_viram_fatia_do_patrimonio():
    assert cr.etfs_no_total(40) == (("SPY", 24.0), ("IEFA", 8.0), ("IEMG", 8.0))


def test_progresso_compara_atual_com_alvo():
    p = cr.progresso(CARTEIRA, cr.DIVISAO)
    assert p.total == 1000
    b3 = _linha(p, "acoes_br")
    assert (b3.atual_pct, b3.alvo_pct, b3.diferenca_pp) == (60, 30, 30)
    ext = _linha(p, "exterior")
    assert (ext.atual_pct, ext.diferenca_pp) == (10, -30)
    # 40 pontos fora do lugar (30 da B3 e 10 da renda fixa)
    assert p.fora_do_lugar_pct == 40
    assert p.no_lugar_pct == 60


def test_aporte_vai_so_para_quem_esta_abaixo_e_nada_e_vendido():
    p = cr.progresso(CARTEIRA, cr.DIVISAO, aporte=100)
    assert _linha(p, "acoes_br").aportar == 0
    assert _linha(p, "renda_fixa").aportar == 0
    assert sum(x.aportar for x in p.linhas) == pytest.approx(100)
    assert _linha(p, "exterior").aportar > _linha(p, "fiis").aportar > 0
    assert all(x.aportar >= 0 for x in p.linhas)


def test_quanto_falta_aportar_para_chegar_sem_vender():
    # A B3 (600) só vira 30% quando o total chega a 2.000: faltam 1.000.
    p = cr.progresso(CARTEIRA, cr.DIVISAO, aporte=100)
    assert p.falta_aportar == pytest.approx(1000)
    assert p.meses == 10
    depois = {x.classe: x.valor + x.falta for x in p.linhas}
    assert depois["exterior"] == pytest.approx(800)
    assert _linha(p, "acoes_br").falta == 0


def test_sem_aporte_nao_ha_prazo():
    p = cr.progresso(CARTEIRA, cr.DIVISAO)
    assert p.meses is None
    assert all(x.aportar == 0 for x in p.linhas)


def test_ativo_sem_classe_entra_no_total_e_nunca_recebe_aporte():
    p = cr.progresso([*CARTEIRA, _p("BTC", "Cripto", 250.0)], cr.DIVISAO, aporte=100)
    fora = _linha(p, cr.SEM_CLASSE)
    assert fora.atual_pct == 20 and fora.alvo_pct == 0 and fora.aportar == 0
    # Só vendendo sairia do 0%: não existe prazo que resolva com aporte.
    assert p.falta_aportar is None and p.meses is None


def test_classe_com_alvo_zero_e_saldo_nao_tem_prazo():
    alvo = {"acoes_br": 50, "fiis": 0, "exterior": 40, "renda_fixa": 10}
    assert cr.progresso(CARTEIRA, alvo, aporte=100).falta_aportar is None


def test_carteira_vazia_ou_alvo_vazio_devolve_none():
    assert cr.progresso([], cr.DIVISAO) is None
    assert cr.progresso(CARTEIRA, {}) is None
    assert cr.progresso(CARTEIRA, None) is None


def test_carteira_na_divisao_esta_cem_por_cento_no_lugar():
    pos = [_p("A3", "Ações BR", 30), _p("F11", "FII", 20),
           _p("SPY", "ETF Internacional", 40, moeda="USD"), _p("T", "Tesouro Direto", 10)]
    p = cr.progresso(pos, cr.DIVISAO, aporte=10)
    assert p.no_lugar_pct == 100 and p.falta_aportar == 0 and p.meses == 0


def test_por_dentro_conta_ativos_e_os_tres_etfs():
    d = cr.por_dentro(CARTEIRA)
    assert d.empresas_b3 == 2 and d.fundos == 1
    assert d.etfs == (("SPY", 100.0, 60.0), ("IEFA", 0.0, 20.0), ("IEMG", 0.0, 20.0))
    assert d.fora_dos_etfs_pct == 0


def test_por_dentro_mede_o_que_no_exterior_nao_e_dos_tres_etfs():
    d = cr.por_dentro([_p("SPY", "ETF Internacional", 25, moeda="USD"),
                       _p("AAPL", "Ações EUA", 75, moeda="USD")])
    assert d.fora_dos_etfs_pct == 75
    assert d.etfs[0] == ("SPY", 25.0, 60.0)


def test_por_dentro_sem_exterior_nao_inventa_fatia():
    d = cr.por_dentro([_p("A3", "Ações BR", 30)])
    assert d.etfs == (("SPY", None, 60.0), ("IEFA", None, 20.0), ("IEMG", None, 20.0))
    assert d.fora_dos_etfs_pct is None


@pytest.mark.parametrize("mercado,classe,por_ativo", [("b3", "acoes_br", 1.5), ("fii", "fiis", 2.0)])
def test_fatia_de_cada_ativo_no_total(mercado, classe, por_ativo):
    assert cr.CLASSE_DO_MERCADO[mercado] == classe
    n = cr.EMPRESAS_B3_MAX if mercado == "b3" else cr.FUNDOS
    assert cr.fatia_media(cr.DIVISAO[classe], n) == por_ativo
    assert cr.fatia_media(30, 0) is None
