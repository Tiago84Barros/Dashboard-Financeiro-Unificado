"""O quadro do "Lote Exemplo" montado das linhas do banco. Sem banco."""
from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from core import imoveis_dividas_quadro as qd
from tests.lote_exemplo import (
    AVALIACAO,
    DIVIDA,
    HOJE,
    IPCA,
    MES,
    MES_ANTERIOR,
    linha_saldo,
    linha_solta,
    linha_vinculo,
    registro,
)


def montar(reg=None, soltos=(), ipca=IPCA, hoje=HOJE):
    return qd.montar_quadro(reg or registro(), soltos, ipca, hoje)


def test_lote_exemplo_exato():
    q = montar()
    assert (q.saldo.valor, q.saldo_com_desconto.valor) == (50_000, 47_500)
    assert (q.taxa.baixo.valor, q.taxa.alto.valor) == (3_000, 3_500)
    assert (q.liquido.baixo.valor, q.liquido.alto.valor) == (7_000, 16_500)
    assert (q.custo.valor, q.patrimonio.valor, q.foi_custo.valor) == (1_250, 490, 760)
    assert (q.mes_do_custo, q.atualidade_saldo, q.atualidade_avaliacao) == (
        date(2030, 4, 1), "atual", "atual")
    assert (q.saldo.fonte, q.saldo.confianca) == ("calculado das parcelas", "estimativa")
    assert q.custo.faltam == ("IPTU do mês", "manutenção do mês")


def test_saldo_da_construtora_vale_mais_que_a_multiplicacao():
    reg = registro(saldos=[linha_saldo(MES, 1000, 50, "p4"),
                           linha_saldo(MES, 1000, 50, None, "extrato", "fato", saldo=49_200)])
    q = montar(reg)
    assert (q.saldo.valor, q.saldo.confianca, q.saldo.fonte) == (
        49_200, "fato", "escrito pela construtora")


def test_no_empate_de_data_vale_a_correcao_gravada_por_ultimo():
    reg = registro(saldos=[linha_saldo(MES, 1000, 50), linha_saldo(MES, 1010, 50, metodo="manual")])
    assert montar(reg).saldo.valor == 50_500


def test_linha_antiga_gravada_depois_nao_rebaixa_o_saldo():
    reg = registro(saldos=[linha_saldo(MES, 1000, 50), linha_saldo(MES_ANTERIOR, 990, 51)])
    assert montar(reg).saldo.valor == 50_000


def test_liquido_pode_ficar_negativo():
    q = montar(registro(avaliacao={**AVALIACAO, "value_low": D(40_000), "value_high": D(50_000)}))
    assert (q.liquido.baixo.valor, q.liquido.alto.valor) == (-12_000, -2_500)


def test_dado_faltando_nunca_e_zero():
    q = montar(registro(avaliacao=None, dividas=[], saldos=[], vinculos=[]))
    for dado in (q.valor.baixo, q.saldo, q.saldo_com_desconto, q.taxa.alto, q.liquido.baixo,
                 q.custo, q.patrimonio, q.foi_custo):
        assert (dado.valor, dado.confianca) == (None, "faltando")
        assert dado.faltam and all(dado.faltam)
    assert (q.atualidade_saldo, q.atualidade_avaliacao, q.tem_divida) == (
        "sem_data", "sem_data", False)


def test_duas_dividas_nao_escolhe_no_escuro():
    q = montar(registro(dividas=[DIVIDA, {**DIVIDA, "id": "outra"}]))
    assert q.saldo.valor is None
    assert "escolha" in q.saldo.faltam[0]


@pytest.mark.parametrize(("hoje", "avaliacao", "saldo"), [
    (date(2030, 5, 25), "atual", "atual"),
    (date(2030, 5, 26), "atual", "desatualizado"),
    (date(2030, 10, 2), "desatualizado", "desatualizado"),
])
def test_avaliacao_e_saldo_vencidos(hoje, avaliacao, saldo):
    q = montar(hoje=hoje)
    assert (q.atualidade_avaliacao, q.atualidade_saldo) == (avaliacao, saldo)


def test_divida_quitada_nao_vence():
    q = montar(registro(saldos=[linha_saldo(MES, 1000, 0, "p4")]), hoje=date(2032, 1, 1))
    assert (q.saldo.valor, q.atualidade_saldo) == (0, "atual")


def test_parcela_atrasada_conta_no_mes_do_vencimento():
    """Paga em maio, vencida em abril: o custo é de abril, com o condomínio de abril."""
    reg = registro(vinculos=[linha_vinculo("p4", "parcela", -1050, date(2030, 5, 3)),
                             linha_vinculo("c4", "condominio", -300, MES)])
    q = montar(reg)
    assert (q.mes_do_custo, q.custo.valor, q.patrimonio.valor, q.foi_custo.valor) == (
        date(2030, 4, 1), 1_350, 490, 860)


def test_sugere_a_parcela_que_bate_e_o_condominio_repetido():
    maio = date(2030, 5, 10)
    antes = registro(saldos=[linha_saldo(MES_ANTERIOR, 990, 51)],
                     vinculos=[linha_vinculo("c3", "condominio", -300, MES_ANTERIOR)])
    soltos = [linha_solta("ok", -950, MES), linha_solta("longe", -960, MES),
              linha_solta("cond", D("-300.50"), MES), linha_solta("velho", -300, MES_ANTERIOR),
              linha_solta("maio", -950, maio)]
    q = montar(antes, soltos)
    assert [(s.lancamento_id, s.papel, s.valor) for s in q.sugestoes] == [
        ("ok", "parcela", 950), ("cond", "condominio", D("300.50"))]


def test_ipca_negativo_tambem_sugere():
    # 990 x 0,995 x 1,005 = 989,98; com 5% de desconto, 940,48
    antes = registro(saldos=[linha_saldo(MES_ANTERIOR, 990, 51)], vinculos=[])
    q = montar(antes, [linha_solta("ok", D("-940.48"), MES)], ipca={date(2030, 2, 1): D("-0.5")})
    assert [s.lancamento_id for s in q.sugestoes] == ["ok"]


def test_sem_ipca_ou_com_outro_indice_nao_sugere():
    antes = registro(saldos=[linha_saldo(MES_ANTERIOR, 990, 51)], vinculos=[])
    soltos = [linha_solta("ok", -950, MES)]
    assert montar(antes, soltos, ipca={}).sugestoes == ()
    outro = replace(antes, dividas=[{**DIVIDA, "index_code": "INCC"}])
    assert montar(outro, soltos).sugestoes == ()
