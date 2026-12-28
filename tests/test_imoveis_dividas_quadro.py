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
    financiado,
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


# ── taxa sobre o preço de compra corrigido ───────────────────────────────────

def test_taxa_do_financiado_incide_sobre_a_compra_corrigida():
    # 40.000 x 1.000/800 = 50.000; 5% = 2.500, seja qual for o valor de mercado
    q = montar(financiado())
    assert (q.taxa.baixo.valor, q.taxa.alto.valor) == (2_500, 2_500)
    assert (q.liquido.baixo.valor, q.liquido.alto.valor) == (7_500, 17_500)
    assert (q.taxa.baixo.confianca, q.taxa.baixo.data) == ("estimativa", MES)
    assert q.taxa_base == qd.TAXA_SOBRE_COMPRA
    assert {p.nome: p.valor for p in q.partes} == {"divida": 50_000, "taxa": 2_500, "liquido": 7_500}


def test_taxa_da_compra_e_estimativa_mesmo_com_tudo_fato():
    q = montar(financiado(saldos=[linha_saldo(MES, 1000, 50, None, "extrato", "fato")]))
    assert (q.saldo.confianca, q.taxa.baixo.confianca) == ("fato", "estimativa")


@pytest.mark.parametrize("reg", [
    registro(),
    financiado(imovel={"purchase_price": None}),
    financiado(dividas=[], saldos=[]),
])
def test_sem_divida_ou_sem_preco_a_taxa_segue_o_valor_de_mercado(reg):
    q = montar(reg)
    assert (q.taxa.baixo.valor, q.taxa.alto.valor) == (3_000, 3_500)
    assert (q.taxa_base, q.atualidade_taxa) == (qd.TAXA_SOBRE_MERCADO, q.atualidade_avaliacao)


@pytest.mark.parametrize(("troca", "falta"), [
    ({"divida": {"original_amount": None}}, "valor financiado"),
    ({"divida": {"original_amount": D(0)}}, "valor financiado"),
    ({"divida": {"total_installments": None}}, "total de parcelas"),
    ({"divida": {"total_installments": 0}}, "total de parcelas"),
    ({"saldos": []}, "parcela sem desconto"),
    ({"imovel": {"sale_fee_pct": None}}, "taxa de venda"),
])
def test_dado_que_falta_nao_troca_a_base_em_silencio(troca, falta):
    q = montar(financiado(**troca))
    assert (q.taxa.baixo.valor, q.liquido.baixo.valor) == (None, None)
    assert falta in q.taxa.baixo.faltam
    assert q.taxa_base == qd.TAXA_SOBRE_COMPRA


def test_saldo_sem_parcela_usa_a_ultima_conhecida_e_avisa_se_venceu():
    sem_parcela = {**linha_saldo(date(2030, 6, 10), 1, 1, None, "manual", saldo=48_000),
                   "installment_full": None, "installments_left": 48}
    q = montar(financiado(saldos=[linha_saldo(MES, 1000, 50), sem_parcela]), hoje=date(2030, 6, 20))
    assert (q.saldo.valor, q.taxa.baixo.valor) == (48_000, 2_500)
    assert (q.atualidade_saldo, q.atualidade_taxa, q.atualidade_liquido) == (
        "atual", "desatualizado", "desatualizado")


def test_quitada_mantem_a_taxa_e_nao_vence():
    q = montar(financiado(saldos=[linha_saldo(MES, 1000, 0, "p4")]), hoje=date(2030, 9, 1))
    assert (q.taxa.baixo.valor, q.atualidade_taxa, q.atualidade_liquido) == (2_500, "atual", "atual")


# ── quitação e pagamentos por mês ────────────────────────────────────────────

def test_quitacao_conta_do_ultimo_saldo():
    t = montar(financiado()).quitacao
    assert (t.restantes.valor, t.fim, t.pagas, t.total, t.quitada) == (
        50, date(2034, 6, 1), 50, 100, False)


def test_quitacao_sem_divida_sem_saldo_e_quitada():
    assert montar(registro(dividas=[], saldos=[])).quitacao is None
    sem_saldo = montar(financiado(saldos=[])).quitacao
    assert (sem_saldo.restantes.valor, sem_saldo.fim, sem_saldo.caminho) == (None, None, ())
    paga = montar(financiado(saldos=[linha_saldo(MES, 1000, 0, "p4")])).quitacao
    assert (paga.quitada, paga.fim, paga.caminho) == (True, None, ())


def test_total_menor_que_o_que_falta_nao_vira_progresso():
    assert montar(financiado(divida={"total_installments": 40})).quitacao.pagas is None


def pagos(*vinculos, hoje=HOJE, **troca):
    return montar(registro(vinculos=[linha_vinculo(f"v{i}", *v) for i, v in enumerate(vinculos)],
                           **troca), hoje=hoje)


def test_pagos_para_em_doze_meses_e_nao_cobra_o_mes_em_curso():
    q = pagos(("parcela", -900, date(2028, 12, 10)), ("parcela", -950, date(2030, 3, 10)))
    assert (q.pagos[0].mes, q.pagos[-1].mes, len(q.pagos)) == (date(2029, 4, 1), date(2030, 3, 1), 12)
    assert q.sem_registro["parcela"] == tuple(m.mes for m in q.pagos[:-1])


def test_lacuna_so_depois_do_primeiro_pagamento_e_so_do_que_e_mensal():
    q = pagos(("parcela", -950, date(2030, 1, 10)), ("iptu", -400, date(2030, 1, 15)),
              ("condominio", -300, date(2030, 2, 10)), ("parcela", -950, MES))
    assert q.sem_registro == {"parcela": (date(2030, 2, 1), date(2030, 3, 1)),
                              "condominio": (date(2030, 3, 1), date(2030, 4, 1))}


def test_pago_e_estornado_e_mes_sem_pagamento():
    q = pagos(("parcela", -950, MES_ANTERIOR), ("condominio", -300, MES), ("condominio", 300, MES))
    assert all("condominio" not in m.valores for m in q.pagos)


def test_quitada_nao_deixa_lacuna_de_parcela():
    q = pagos(("parcela", -950, MES), hoje=date(2030, 9, 1), saldos=[linha_saldo(MES, 1000, 0)])
    assert "parcela" not in q.sem_registro


def test_grafico_poe_a_parcela_atrasada_no_mes_do_vencimento():
    q = montar(registro(vinculos=[linha_vinculo("p3", "parcela", -940, date(2030, 4, 2)),
                                  linha_vinculo("p4", "parcela", -950, MES)]))
    assert [m.valores["parcela"] for m in q.pagos] == [940, 950]


def test_saldos_no_tempo_um_ponto_por_data_e_o_gravado_por_ultimo_vale():
    q = montar(registro(saldos=[linha_saldo(MES_ANTERIOR, 990, 51), linha_saldo(MES, 1000, 50),
                                linha_saldo(MES, 1010, 50, metodo="manual")]))
    assert q.saldos == ((date(2030, 3, 10), D(990 * 51)), (date(2030, 4, 10), D(1010 * 50)))


def test_parcelas_por_ano_segue_o_calendario_do_contrato():
    q = montar(financiado())
    anos = {a.ano: (a.pagas, a.restantes) for a in q.por_ano}
    assert sum(p for p, _ in anos.values()) == 50 and sum(r for _, r in anos.values()) == 50
    # Último saldo em abril de 2030: 4 meses pagos no ano e 8 por vir.
    assert anos[2030] == (4, 8)
    assert min(anos) == 2026 and anos[2026] == (10, 0)
    assert max(anos) == 2034 == q.quitacao.fim.year and anos[2034] == (0, 6)


def test_sem_saldo_nao_inventa_parcelas_por_ano_nem_linha():
    q = montar(replace(financiado(), saldos=[]))
    assert q.por_ano == () and q.saldos == ()


def test_parcelas_ligadas_e_custo_aberto_por_tipo():
    q = montar(registro())
    assert q.parcelas_ligadas == (1, D(950))
    assert q.custo_por_papel == {"parcela": D(950), "condominio": D(300)}
    vazio = montar(replace(registro(), vinculos=[]))
    assert vazio.parcelas_ligadas is None and vazio.custo_por_papel == {}
