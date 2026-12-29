"""Conta da casa financiada (SAC). Só a "Casa Exemplo"."""
from datetime import date
from decimal import Decimal as D

import pytest

from core import casa_financiada as cf
from tests.casa_exemplo import CONTRATO, HOJE, PAGAS, casa, parcela
from tests.lote_exemplo import linha_solta, linha_vinculo, registro

ABRIL = date(2030, 4, 14)


def montar(reg, tr=None, hoje=HOJE):
    return cf.montar_casa(reg, tr or {}, hoje)


def extrato(em, saldo, restantes):
    return {"debt_id": "dc", "reference_date": em, "balance_full": D(saldo), "installments_left": restantes,
            "method": "extrato", "confidence": "fato"}


def test_saldo_prazo_e_divisao_das_parcelas():
    c = montar(casa())
    assert (c.saldo.valor, c.restantes.valor, c.total, c.fim) == (70_000, 7, 12, date(2030, 11, 14))
    assert (c.abatido.valor, c.juros_pagos, c.correcao) == (50_000, 5_000, 0)
    assert [(p.amortizacao, p.juros, p.outros, p.pago) for p in c.parcelas][-1] == (10_000, 800, 100, 10_900)
    assert c.saldo.confianca == "estimativa"
    assert c.a_lancar == c.sem_pagamento == c.abaixo_do_calculado == c.sem_tr == ()


def test_saldo_vai_da_obra_ate_zero_e_as_partes_fecham():
    c = montar(casa())
    assert c.saldos[0] == (date(2029, 11, 14), 120_000, False)  # obra: só juros
    assert c.saldos[-1] == (date(2030, 11, 14), 0, True)
    assert sum(a.amortizacao for a in c.por_ano) == 120_000
    assert [(a.ano, a.previsto) for a in c.por_ano] == [(2029, False), (2030, True)]


def test_tr_do_mes_anterior_corrige_a_divida():
    divida = {"index_code": "TR"}
    zero = {cf.mesmo_dia(date(2029, 10, 14), k): D(0) for k in range(7)}
    c = montar(casa(divida), {**zero, date(2029, 10, 14): D(1)})
    assert c.correcao == 1_200
    assert c.saldo.valor == D("70700.00")
    assert c.sem_tr == ()
    sem = montar(casa(divida), {k: v for k, v in zero.items() if k != date(2030, 3, 14)})
    assert sem.sem_tr == (ABRIL,)


def test_extrato_do_banco_vence_o_calculo():
    c = montar(casa(saldos=[extrato(date(2030, 4, 15), 69_000, 7)]))
    assert (c.saldo.valor, c.saldo.confianca, c.restantes.valor) == (69_000, "fato", 7)
    antigo = montar(casa(saldos=[extrato(date(2030, 3, 15), 79_000, 8)]))
    assert (antigo.saldo.valor, antigo.saldo.confianca) == (D("69125.00"), "estimativa")


def test_mes_sem_pagamento_parcela_menor_e_parcela_a_lancar():
    vinculos = [parcela(PAGAS[0][0], 11_300), parcela(PAGAS[2][0], 9_000)]
    c = montar(casa(vinculos=vinculos))
    assert c.sem_pagamento == (date(2030, 1, 14),)
    assert c.abaixo_do_calculado == (date(2030, 2, 14),)
    assert c.a_lancar == (date(2030, 3, 14), ABRIL)
    assert c.parcelas[-1].outros is None  # valor que falta não vira zero
    assert c.saldo.valor == 90_000


def test_pagamento_atrasado_e_parcelas_juntas_caem_no_vencimento_certo():
    meses = cf.evolucao(cf.contrato_da_divida(CONTRATO)[0], {}, HOJE).meses
    atrasado = cf.competencias([parcela(date(2030, 3, 1), 11_100), parcela(date(2030, 3, 31), 11_000)], meses)
    assert sorted(atrasado) == [date(2030, 2, 14), date(2030, 3, 14)]
    juntas = cf.competencias([parcela(date(2030, 2, 14), 33_600)], meses)
    assert juntas == {date(2029, 12, 14): 11_200, date(2030, 1, 14): 11_200, date(2030, 2, 14): 11_200}


@pytest.mark.parametrize("troca, falta", [
    ({"type": "loan"}, "contrato na tabela SAC"),
    ({"terms_source": "contrato"}, "contrato na tabela SAC"), ({"original_amount": None}, "valor financiado"),
    ({"interest_rate": None}, "juros do contrato"), ({"total_installments": 0}, "número de parcelas"),
    ({"index_code": "IPCA"}, "índice de correção (TR ou nenhum)"),
    ({"total_installments": 40}, "datas do contrato que combinem com o número de parcelas"),
])
def test_contrato_incompleto_diz_o_que_falta(troca, falta):
    c = montar(casa(troca))
    assert c.saldo.valor is None and falta in c.saldo.faltam
    assert c.saldos == () and c.juros_pagos is None
    assert c.custo.valor == 10_900  # o que foi pago não depende do contrato


def test_custo_soma_condominio_e_doze_avos_do_iptu():
    extras = [linha_vinculo("c", "condominio", -500, date(2030, 4, 5)),
              linha_vinculo("i", "iptu", -1_200, date(2030, 1, 20))]
    base = casa()
    c = montar(casa(vinculos=[*base.vinculos, *extras]))
    assert c.custo.valor == 11_500
    assert c.custo_partes[-1][:2] == ("iptu", 100)


def test_pagamento_novo_entra_uma_vez_so():
    reg = casa(vinculos=[parcela(em, v) for em, v in PAGAS[:-1]])
    novo = linha_solta("n1", -10_900, ABRIL, "Banco Exemplo")
    repetido = linha_solta("n2", -10_900, ABRIL, "Banco Exemplo")
    outro = linha_solta("n3", -10_900, ABRIL, "Mercado Exemplo")
    regs, sobra = cf.com_pagamentos_novos([reg], [novo, repetido, outro], {}, HOJE)
    assert {t["id"] for t in sobra} == {"n2", "n3"}
    c = montar(regs[0])
    assert (c.saldo.valor, c.ligados_pelo_app, c.a_lancar) == (70_000, 1, ())


def test_moradia_e_investimento_nao_se_misturam():
    lote = registro(vinculos=[linha_vinculo("p", "parcela", -950, date(2030, 4, 10), "Lote Pix")])
    soltos = [linha_solta("a", -950, ABRIL, "Lote Pix"), linha_solta("b", -10_900, ABRIL, "Banco Exemplo"),
              linha_solta("c", -1, ABRIL, "Outro")]
    casas, da_casa = cf.separar([lote, casa()], soltos, moradia=True)
    lotes, do_lote = cf.separar([lote, casa()], soltos, moradia=False)
    assert [r.imovel["name"] for r in casas] == ["Casa Exemplo"]
    assert [r.imovel["name"] for r in lotes] == ["Lote Exemplo"]
    assert ([t["id"] for t in da_casa], [t["id"] for t in do_lote]) == (["b", "c"], ["a", "c"])


def test_devolucao_abate_o_pagamento():
    abril = date(2030, 4, 5)
    pagos = [linha_vinculo("c1", "condominio", -450, date(2030, 3, 5)), linha_vinculo("c2", "condominio", -500, abril),
             linha_vinculo("i", "iptu", -1_200, date(2030, 1, 20))]
    devolvidos = [linha_vinculo("d1", "condominio", 500, date(2030, 4, 9)),
                  linha_vinculo("d2", "iptu", 600, date(2030, 2, 1)),
                  linha_vinculo("d3", "parcela", 10_900, date(2030, 4, 15))]
    c = montar(casa(vinculos=[*casa().vinculos, *pagos, *devolvidos]))
    assert {p: v for p, v, _ in c.custo_partes} == {"parcela": 11_000, "condominio": 450, "iptu": 50}
    assert c.a_lancar == (ABRIL,)
    # Devolução sem pagamento anterior ligado não inventa crédito, e a parcial só reduz.
    assert cf.sem_estornos([linha_vinculo("d", "iptu", 9, abril)]) == []
    parcial = cf.sem_estornos([linha_vinculo("a", "iptu", -100, abril), linha_vinculo("b", "iptu", 30, abril)])
    assert [v["amount"] for v in parcial] == [-70]


def test_custo_com_pagamento_ligado_pelo_app_e_estimativa():
    assert montar(casa()).custo.confianca == "fato"
    base = casa().vinculos
    antigo, novo = ({**linha_vinculo("c", "condominio", -500, date(2030, m, 5)), "automatico": True} for m in (3, 4))
    confirmado = linha_vinculo("c4", "condominio", -500, date(2030, 4, 5))
    assert montar(casa(vinculos=[*base, novo])).custo.confianca == "estimativa"
    assert montar(casa(vinculos=[*base[:-1], {**base[-1], "automatico": True}])).custo.confianca == "estimativa"
    iptu = {**linha_vinculo("i", "iptu", -1_200, date(2030, 1, 20)), "automatico": True}
    assert montar(casa(vinculos=[*base, iptu])).custo.confianca == "estimativa"
    # Mês antigo ligado pelo app não entra no valor mostrado.
    assert montar(casa(vinculos=[*base, antigo, confirmado])).custo.confianca == "fato"


def test_saldo_gravado_de_outra_divida_nao_vale():
    outra = {**CONTRATO, "id": "velha", "active": False}
    saldos = [extrato(date(2030, 3, 14), 100_000, 10), {**extrato(ABRIL, 0, 0), "debt_id": "velha"}]
    sem_contrato = {**CONTRATO, "terms_source": "contrato"}
    assert montar(casa(dividas=[sem_contrato, outra], saldos=saldos)).saldo.valor == 100_000
    assert montar(casa(dividas=[sem_contrato, {**outra, "active": True}], saldos=saldos)).saldo.valor is None
