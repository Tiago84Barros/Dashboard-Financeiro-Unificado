"""k do LPA anual das units (``acoes.k_do_lpa_anual``).

Desde 15/11/2026 a brapi dá as ações das units em units (e não em ações):
o k do spot cai a 1 para as units de 2 a 5 ações. O marketCap do spot segue
certo (units ÷ 1), mas o LPA anual da CVM é por AÇÃO, e o P/L do ano saía k
vezes alto. A correção refaz o k pelo próprio LPA anual e vale nos dois
caminhos que fazem a conta do ano: o reprocess e o publicador do histórico.

Os números são sintéticos (uma unit de 3 ações).
"""
import pytest

from data_pipeline.market import acoes as ac

# Unit de 3 ações: 300 mi de ações, 100 mi de units, lucro de R$ 600 mi.
ACOES, UNITS, LUCRO = 300e6, 100e6, 600e6
LPA_ACAO = LUCRO / ACOES          # R$ 2,00 por ação
PARES = [(2024, LUCRO, LPA_ACAO), (2023, LUCRO * 0.9, LPA_ACAO * 0.9)]


def test_unit_com_k_um_refaz_o_k_pelo_lpa_anual():
    k = ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=PARES)
    assert k == 3


def test_k_maior_que_um_e_o_que_nao_e_unit_ficam_como_vieram():
    assert ac.k_do_lpa_anual(unit=True, por_titulo=3, acoes_atuais=UNITS, pares=PARES) == 3
    assert ac.k_do_lpa_anual(unit=False, por_titulo=1, acoes_atuais=UNITS, pares=PARES) == 1
    assert ac.k_do_lpa_anual(unit=True, por_titulo=None, acoes_atuais=UNITS, pares=PARES) is None


def test_sem_pares_ou_sem_titulos_de_hoje_nada_muda():
    assert ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=[]) == 1.0
    assert ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=None, pares=PARES) == 1.0
    # lucro ou LPA zerado não é par: pula para o ano seguinte.
    pares = [(2025, 0, 1.0), (2024, LUCRO, LPA_ACAO)]
    assert ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=pares) == 3


def test_razao_que_nao_fecha_em_inteiro_deixa_o_k_desconhecido():
    # LPA na escala errada (ENGI11, KLBN11, SAPR11): razão de milhares.
    ruim = [(2024, LUCRO, LPA_ACAO / 3700)]
    assert ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=ruim) is None
    # 2,5 por unit não é k de unit.
    meio = [(2024, LUCRO, LUCRO / (2.5 * UNITS))]
    assert ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=meio) is None


def test_unit_de_verdade_com_uma_acao_por_unit_continua_com_k_um():
    pares = [(2024, LUCRO, LUCRO / UNITS)]
    assert ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=pares) == 1


def test_pl_do_ano_da_unit_fecha_com_o_da_epoca_em_que_o_spot_tinha_k_tres():
    """Equivalência: o P/L anual com o k do spot quebrado (1) e corrigido é o
    mesmo que com o spot certo (3). Sem a correção ele saía 3x alto."""
    preco_unit = 30.0
    certo = ac.acoes_e_lpa_do_ano(lucro=LUCRO, lpa=LPA_ACAO, por_titulo=3, acoes_atuais=UNITS)
    k = ac.k_do_lpa_anual(unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=PARES)
    corrigido = ac.acoes_e_lpa_do_ano(lucro=LUCRO, lpa=LPA_ACAO, por_titulo=k, acoes_atuais=UNITS)
    quebrado = ac.acoes_e_lpa_do_ano(lucro=LUCRO, lpa=LPA_ACAO, por_titulo=1.0, acoes_atuais=UNITS)
    assert corrigido == certo
    def pl(base):
        return preco_unit / base[1]

    assert pl(corrigido) == pytest.approx(5.0)
    assert pl(quebrado) == pytest.approx(15.0)


def test_publicador_e_reprocess_usam_a_mesma_regra():
    from scripts import publish_valuation_historico as pv
    por_titulo = {"XPTO11": 1.0, "XPTO3": 1, "XPTZ11": 1.0, "XPTK11": 4}
    titulos = {"XPTO11": UNITS, "XPTZ11": UNITS}
    pares = {"XPTO11": PARES, "XPTZ11": [(2024, LUCRO, LPA_ACAO / 3700)]}
    k = pv.k_das_units_pelos_pares(por_titulo, titulos, pares)
    assert k["XPTO11"] == ac.k_do_lpa_anual(
        unit=True, por_titulo=1.0, acoes_atuais=UNITS, pares=PARES) == 3
    assert k["XPTZ11"] is None
    # quem não está em ``pares`` não muda.
    assert k["XPTO3"] == 1 and k["XPTK11"] == 4
