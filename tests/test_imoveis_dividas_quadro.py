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
    linha_oferta,
    linha_saldo,
    linha_solta,
    linha_vinculo,
    registro,
)


def montar(reg=None, soltos=(), ipca=IPCA, hoje=HOJE):
    (reg,), _ = qd.com_pagamentos_novos([reg or registro()], soltos, ipca)
    return qd.montar_quadro(reg, hoje)


def contados(reg, soltos, ipca=IPCA):
    """Os lançamentos que o app ligou sozinho, na ordem."""
    (reg,), _ = qd.com_pagamentos_novos([reg], soltos, ipca)
    return [(v["transaction_id"], v["role"]) for v in reg.vinculos if v.get("automatico")]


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


# ── pagamentos novos contam sozinhos ─────────────────────────────────────────

MAIO = date(2030, 5, 10)
#: Parado em março: 990 x 51.
MARCO = {"saldos": [linha_saldo(MES_ANTERIOR, 990, 51)], "vinculos": []}


def test_conta_a_parcela_que_bate_e_o_condominio_repetido():
    antes = registro(**{**MARCO, "vinculos": [linha_vinculo("c3", "condominio", -300, MES_ANTERIOR)]})
    soltos = [linha_solta("ok", -950, MES), linha_solta("longe", -960, MES),
              linha_solta("cond", D("-300.50"), MES), linha_solta("velho", -300, MES_ANTERIOR)]
    q = montar(antes, soltos)
    assert contados(antes, soltos) == [("cond", "condominio"), ("ok", "parcela")]
    assert (q.saldo.valor, q.saldo.confianca, q.quitacao.restantes.valor) == (50_000, "estimativa", 50)
    assert (q.custo.valor, q.mes_do_custo) == (D("1250.50"), date(2030, 4, 1))
    (_,), sobra = qd.com_pagamentos_novos([antes], soltos, IPCA)
    assert [t["id"] for t in sobra] == ["velho", "longe"]
    assert (len(antes.saldos), len(antes.vinculos)) == (1, 1)  # o que veio do banco não muda


def test_meses_seguidos_contam_em_cadeia_em_qualquer_ordem():
    # maio: 1.000 x 1,005 x 1,005 = 1.010,03; com 5% de desconto, 959,53
    ipca = {**IPCA, date(2030, 3, 1): D("0.5")}
    soltos = [linha_solta("maio", D("-959.53"), MAIO), linha_solta("abril", -950, MES)]
    antes = registro(**MARCO)
    assert contados(antes, soltos, ipca) == [("abril", "parcela"), ("maio", "parcela")]
    q = montar(antes, soltos, ipca, hoje=date(2030, 5, 20))
    assert (q.quitacao.restantes.valor, q.parcelas_ligadas) == (49, (2, D("1909.53")))
    assert q.saldo.data == MAIO


def test_ipca_negativo_tambem_conta():
    # 990 x 0,995 x 1,005 = 989,98; com 5% de desconto, 940,48
    assert contados(registro(**MARCO), [linha_solta("ok", D("-940.48"), MES)],
                    {date(2030, 2, 1): D("-0.5")}) == [("ok", "parcela")]


def test_sem_ipca_ou_com_outro_indice_nao_adivinha():
    antes, soltos = registro(**MARCO), [linha_solta("ok", -950, MES)]
    assert contados(antes, soltos, {}) == []
    assert contados(replace(antes, dividas=[{**DIVIDA, "index_code": "INCC"}]), soltos) == []


def test_a_descricao_de_sempre_conta_mesmo_com_outro_valor():
    """O valor pago manda: 900 com 5% de desconto é parcela cheia de 947,37."""
    antes = registro(**{**MARCO, "vinculos": [
        linha_vinculo("p3", "parcela", -940, MES_ANTERIOR, "[Financiamento] Lote Exemplo 03/2030")]})
    pago = linha_solta("p", -900, MES, "LOTE EXEMPLO 04/2030")
    assert contados(antes, [pago]) == [("p", "parcela")]
    q = montar(antes, [pago])
    assert (q.saldo.confianca, q.quitacao.restantes.valor) == ("estimativa", 50)
    assert abs(q.saldo.valor - D("47368.50")) < 1


@pytest.mark.parametrize("descricao, valor", [
    ("Lote Exemplo", -400),      # valor longe demais do último
    ("Outra Coisa", -900),       # descrição nunca ligada
    ("Pagamento Boleto", -900),  # descrição que qualquer conta tem
])
def test_descricao_parecida_nao_basta(descricao, valor):
    antes = registro(**{**MARCO, "vinculos": [
        linha_vinculo("p3", "parcela", -940, MES_ANTERIOR, "Lote Exemplo"),
        linha_vinculo("p2", "parcela", -940, date(2030, 2, 10), "Pagamento Boleto")]})
    assert contados(antes, [linha_solta("x", valor, MES, descricao)]) == []


def test_mesma_descricao_separa_parcela_de_condominio_pelo_valor():
    antes = registro(**{**MARCO, "vinculos": [
        linha_vinculo("p3", "parcela", -940, MES_ANTERIOR, "Lote Exemplo"),
        linha_vinculo("c3", "condominio", -300, MES_ANTERIOR, "Lote Exemplo")]})
    soltos = [linha_solta("a", -330, MES, "Lote Exemplo"), linha_solta("b", -930, MES, "Lote Exemplo")]
    assert contados(antes, soltos) == [("a", "condominio"), ("b", "parcela")]


def test_condominio_lancado_com_atraso_preenche_so_o_mes_pulado():
    def no_mes(id, mes, valor=-310, descricao="Lote Exemplo"):
        return linha_solta(id, valor, date(2030, mes, 5), descricao)

    antes = registro(**{**MARCO, "vinculos": [
        linha_vinculo("c1", "condominio", -300, date(2030, 1, 10), "Lote Exemplo"),
        linha_vinculo("c4", "condominio", -320, MES, "Lote Exemplo")]})
    assert contados(antes, [no_mes("mar", 3), no_mes("fev", 2), no_mes("maio", 5)]) == [
        ("fev", "condominio"), ("mar", "condominio"), ("maio", "condominio")]
    assert montar(antes, [no_mes("fev", 2), no_mes("mar", 3)]).sem_registro == {}
    # Mês já pago, mês anterior ao primeiro, só o valor igual ou valor longe: fica de fora.
    fora = [no_mes("jan", 1), {**no_mes("dez", 1), "due_date": date(2029, 12, 5)},
            no_mes("igual", 2, -320, "Oficina"), no_mes("longe", 3, -500)]
    assert contados(antes, fora) == []
    # Dois valores para o mesmo mês pulado: na dúvida, nenhum.
    assert contados(antes, [no_mes("a", 2), no_mes("b", 2, -330)]) == []


def test_na_duvida_entre_dois_imoveis_a_ordem_do_cadastro_nao_decide():
    def com(id, descricao):
        r = registro(**{**MARCO, "vinculos": [
            linha_vinculo(f"v{id}", "parcela", -940, MES_ANTERIOR, descricao)]})
        return replace(r, imovel={**r.imovel, "id": id})

    def ligados(regs, descricao, valor=-950):
        regs, sobra = qd.com_pagamentos_novos(
            regs, [linha_solta("a", valor, MES, descricao)], IPCA)
        return [r.imovel["id"] for r in regs if len(r.vinculos) > 1], len(sobra)

    a, b = com("A", "Lote Alfa"), com("B", "Lote Beta")
    for regs in ([a, b], [b, a]):
        assert ligados(regs, "Lote Beta") == (["B"], 0)
        assert ligados(regs, "Pagamento") == ([], 1)  # serve aos dois: fica sem dono
    # A descrição é do B, mas o valor só serve ao A: não vai para o A.
    longe = replace(b, vinculos=[{**b.vinculos[0], "amount": -5_000}], saldos=[
        linha_saldo(MES_ANTERIOR, 5_000, 51)])
    assert ligados([a, longe], "Lote Beta") == ([], 1)


@pytest.mark.parametrize("descricao, papel, saldo", [
    ("Associacao Alfa", "condominio", 50_490),  # só o condomínio confirmado se chama assim
    ("Lote Alfa", "parcela", 50_000),
    ("Pagamento", None, 50_490),                # serve aos dois: fica sem ligação
])
def test_na_duvida_entre_parcela_e_condominio_a_divida_nao_baixa(descricao, papel, saldo):
    antes = registro(**{**MARCO, "vinculos": [
        linha_vinculo("p3", "parcela", -940, MES_ANTERIOR, "Lote Alfa"),
        linha_vinculo("c3", "condominio", -950, MES_ANTERIOR, "Associacao Alfa")]})
    pago = [linha_solta("a", -950, MES, descricao)]
    assert contados(antes, pago) == ([("a", papel)] if papel else [])
    assert montar(antes, pago).saldo.valor == saldo


@pytest.mark.parametrize("uma, outra, iguais", [
    ("Lote 1", "Lote 2", False), ("Exemplo [Lote 1]", "Exemplo [Lote 2]", False),
    ("Quadra 3/12", "Quadra 3/13", False), ("Lote 1 03/2030", "Lote 2 04/2030", False),
    ("Lote 1 03/2030", "LOTE 01 04/2030", True), ("Lote 1 10/03/2030", "Lote 1 10/04/2030", True),
    ("Lote 1 parcela 9/60", "Lote 1 Parcela 10 de 60", True),
    ("Lote 1 [Financiamento]", "Lote 1", True)])
def test_numero_que_identifica_o_imovel_fica_na_descricao(uma, outra, iguais):
    a, b = (qd._descricao({"description": d}) for d in (uma, outra))
    assert a and b and (a == b) is iguais


@pytest.mark.parametrize("descricao", ["Financiamento", "Pagamento 123", "Boleto 04/2030", "", None])
def test_descricao_generica_nao_identifica(descricao):
    assert qd._descricao({"description": descricao}) == ""


def test_pagamento_do_lote_2_nao_baixa_a_divida_do_lote_1():
    um = registro(**{**MARCO, "vinculos": [
        linha_vinculo("p1", "parcela", -940, MES_ANTERIOR, "Lote 1 03/2030")]})
    assert contados(um, [linha_solta("x", -900, MES, "Lote 2 04/2030")]) == []
    assert contados(um, [linha_solta("x", -900, MES, "Lote 1 04/2030")]) == [("x", "parcela")]


COMECO_DO_MES = MES.replace(day=1)


def test_gasto_igual_no_comeco_do_mes_nao_toma_o_lugar_da_parcela():
    antes = registro(**{**MARCO, "vinculos": [
        linha_vinculo("p3", "parcela", -940, MES_ANTERIOR, "Lote Exemplo")]})
    alheio = linha_solta("x", -950, COMECO_DO_MES, "Oficina")
    certo = linha_solta("p", -900, MES, "Lote Exemplo")
    assert contados(antes, [alheio, certo]) == [("p", "parcela")]
    assert abs(montar(antes, [alheio, certo]).saldo.valor - D("47368.50")) < 1
    # Dois sem descrição confirmada, ou dois confirmados de valor diferente: nenhum conta.
    assert contados(antes, [alheio, linha_solta("y", -950, MES, "Padaria")]) == []
    assert contados(antes, [certo, linha_solta("q", -950, MES, "Lote Exemplo"), alheio]) == []


def test_vaga_de_descricao_confirmada_libera_a_outra_em_qualquer_ordem():
    """Com a parcela já reconhecida, o outro pagamento igual só pode ser o condomínio."""
    antes = registro(**{**MARCO, "vinculos": [
        linha_vinculo("p3", "parcela", -940, MES_ANTERIOR, "Lote Alfa"),
        linha_vinculo("c3", "condominio", -950, MES_ANTERIOR, "Associacao Alfa")]})
    for dia_do_outro in (COMECO_DO_MES, MES.replace(day=20)):
        soltos = [linha_solta("o", -950, dia_do_outro), linha_solta("p", -950, MES, "Lote Alfa")]
        assert contados(antes, soltos) == [("p", "parcela"), ("o", "condominio")]


def test_um_lancamento_conta_uma_vez_so_no_mes():
    um = registro(**MARCO)
    repetido = [linha_solta(i, -950, MES, "Lote Exemplo") for i in "ab"]
    assert contados(um, repetido) == [("a", "parcela")]


@pytest.mark.parametrize("uma, outra", [("PIX", "Pagamento Boleto"), ("PIX", "PIX"), (None, "")])
def test_descricao_generica_nao_prova_que_o_pagamento_e_repetido(uma, outra):
    antes = registro(**MARCO)
    soltos = [linha_solta("a", -950, COMECO_DO_MES, uma), linha_solta("b", -950, MES, outra)]
    assert contados(antes, soltos) == []
    assert montar(antes, soltos).saldo.valor == 50_490
    assert contados(antes, soltos[:1]) == [("a", "parcela")]


def test_custo_com_pagamento_ligado_sozinho_e_estimativa():
    """O valor é do banco, mas que ele é deste imóvel foi o app que deduziu."""
    extras = [linha_vinculo("i1", "iptu", -50, MES), linha_vinculo("m1", "manutencao", -20, MES)]
    antes = registro(**MARCO)
    q = montar(replace(antes, vinculos=[
        *antes.vinculos, linha_vinculo("c1", "condominio", -300, MES), *extras]),
        [linha_solta("a", -950, MES)])
    assert (q.custo.valor, q.custo.confianca, q.custo.faltam) == (1_320, "estimativa", ())
    assert (qd.FONTE_LIGADO_PELO_APP in q.custo.fonte, q.ligados_pelo_app) == (True, 1)
    confirmado = montar(registro(vinculos=[*registro().vinculos, *extras]))
    assert (confirmado.custo.confianca, confirmado.ligados_pelo_app) == ("fato", 0)


# ── valor de mercado pelos anúncios do mesmo condomínio ──────────────────────

def _faixa(ofertas, avaliacao=AVALIACAO, hoje=HOJE):
    q = montar(registro(ofertas=ofertas, avaliacao=avaliacao), hoje=hoje)
    return q.valor.baixo.valor, q.valor.alto.valor


PROPRIOS = [linha_oferta("proprio:1", "Lote Exemplo", 63_000, 300),
            linha_oferta("proprio:2", "Lote Exemplo", 50_000, 200, seen_on=date(2030, 4, 14))]


def test_anuncios_mais_novos_do_condominio_dao_a_faixa_pela_area():
    q = montar(registro(ofertas=PROPRIOS))
    # 210 e 250 por m² x 300; a ponta de baixo segue a da avaliação, que ainda vale.
    assert (q.valor.baixo.valor, q.valor.alto.valor) == (60_000, 75_000)
    assert (q.valor.alto.confianca, q.valor.alto.data) == ("estimativa", date(2030, 4, 15))
    assert "2 anúncios do mesmo condomínio" in q.avaliacao_nota
    assert _faixa(PROPRIOS, avaliacao=None) == (63_000, 75_000)


@pytest.mark.parametrize("dia", [AVALIACAO["valued_on"], date(2030, 4, 15)])
def test_um_anuncio_novo_nao_apaga_a_faixa_da_avaliacao(dia):
    """A avaliação resume vários anúncios; um só, do mesmo dia ou depois, não a substitui."""
    q = montar(registro(ofertas=[{**PROPRIOS[0], "seen_on": dia}]))
    assert (q.valor.baixo.valor, q.valor.alto.valor) == (60_000, 70_000)
    assert q.avaliacao_nota == AVALIACAO["source_note"]
    barato = linha_oferta("proprio:4", "Lote Exemplo", 54_000, 300, seen_on=dia)
    assert _faixa([barato]) == (54_000, 70_000)


@pytest.mark.parametrize("troca", [
    {"item_key": "similar:a:1"}, {"confidence": "estimativa"}, {"area_m2": None},
    {"seen_on": date(2029, 1, 1)}, {"seen_on": date(2030, 3, 31)}])
def test_anuncio_que_nao_serve_nao_muda_a_faixa(troca):
    assert _faixa([{**PROPRIOS[0], **troca}]) == (60_000, 70_000)


def test_avaliacao_sem_valor_deixa_a_faixa_com_os_anuncios():
    sem_valor = {**AVALIACAO, "value_low": None, "value_high": None, "confidence": "faltando"}
    assert _faixa(PROPRIOS, sem_valor) == (63_000, 75_000)
    assert _faixa([], sem_valor) == (None, None)


def test_anuncio_mais_velho_que_a_avaliacao_nao_volta_com_um_novo():
    velho = linha_oferta("proprio:3", "Lote Exemplo", 15_000, 300, seen_on=date(2030, 3, 31))
    assert _faixa([*PROPRIOS, velho]) == (60_000, 75_000)
    assert _faixa([*PROPRIOS, velho], avaliacao=None) == (15_000, 75_000)


def test_sem_a_area_do_imovel_o_anuncio_nao_da_a_faixa():
    """Lotes de 100 e 1.000 m² ao mesmo preço por m² não dizem quanto vale um sem área."""
    for avaliacao, esperado in ((None, (None, None)), (AVALIACAO, (60_000, 70_000))):
        q = montar(registro(imovel={**registro().imovel, "area_m2": None}, ofertas=PROPRIOS,
                            avaliacao=avaliacao))
        assert (q.valor.baixo.valor, q.valor.alto.valor) == esperado


def test_corretor_vale_mais_que_anuncio_ate_vencer():
    corretor = {**AVALIACAO, "source_type": "corretor"}
    assert _faixa(PROPRIOS, corretor) == (60_000, 70_000)
    assert _faixa(PROPRIOS, {**corretor, "valued_on": date(2029, 1, 1)}) == (63_000, 75_000)


def test_preco_e_data_da_compra():
    q = montar(financiado(imovel={"acquired_on": date(2023, 5, 20)}))
    assert (q.preco_de_compra, q.comprado_em) == (40_000, date(2023, 5, 20))
    q = montar()
    assert (q.preco_de_compra, q.comprado_em) == (None, None)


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
