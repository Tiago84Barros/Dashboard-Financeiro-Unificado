"""Contas de "Imóveis e dívidas" com o exemplo fictício "Lote Exemplo"."""
import ast
from datetime import date
from decimal import Decimal as D
from pathlib import Path

import pytest

from core import imoveis_dividas as im
from core.imoveis_dividas import Condicoes, Dado, Faixa, Pagamento, Saldo

MES_ANTERIOR, MES = date(2030, 3, 10), date(2030, 4, 10)
IPCA = {date(2030, 2, 1): D("0.5")}


def fato(valor, em=MES, fonte="exemplo"):
    return Dado(D(str(valor)), em, fonte, "fato")


def estimativa(valor, em=MES):
    return Dado(D(str(valor)), em, "anúncio", "estimativa")


FALTA = Dado.ausente("dado de teste")
FAIXA = Faixa(estimativa(60_000), estimativa(70_000))
CONDICOES = Condicoes(indice="IPCA", defasagem_meses=2, taxa_mensal_pct=fato("0.5", None),
                      desconto_pct=fato(5, None))
ANTERIOR = Saldo(MES_ANTERIOR, fato(990, MES_ANTERIOR), fato(51, MES_ANTERIOR), "pag-03")


def saldo_de(valor, em=MES):
    return Saldo(em, fato(valor, em), fato(1, em), None)


def pagamento(pago=950, *, id="pag-04", vencimento=MES, atrasado=False, multa=None):
    return Pagamento(id, vencimento, fato(pago, vencimento), atrasado, multa)


def registrar(pago=None, *, historico=(ANTERIOR,), condicoes=CONDICOES, ipca=IPCA):
    return im.registrar_pagamento(historico, pago or pagamento(), condicoes, ipca)


def test_lote_exemplo_resultado_exato():
    r = registrar()
    assert r.situacao == "liberado"
    saldo = r.saldo_liberado.saldo_cheio
    assert (r.saldo_liberado.parcela_cheia.valor, r.saldo_liberado.restantes.valor) == (1000, 50)
    assert saldo.valor == 50_000
    com_desconto = im.saldo_com_desconto(saldo, CONDICOES.desconto_pct)
    assert (com_desconto.valor, com_desconto.confianca) == (47_500, "estimativa")
    taxa = im.taxa_de_venda(FAIXA, fato(5))
    assert (taxa.baixo.valor, taxa.alto.valor) == (3_000, 3_500)
    liquido = im.liquido_estimado(FAIXA, taxa, saldo)
    assert (liquido.baixo.valor, liquido.alto.valor) == (7_000, 16_500)
    custo = im.custo_mensal(fato(950), fato(300))
    virou = im.virou_patrimonio(ANTERIOR, r.saldo_liberado)
    assert (custo.valor, virou.valor, im.foi_custo(custo, virou).valor) == (1_250, 490, 760)


# ── confiança, fonte e data ──────────────────────────────────────────────────

def test_estimativa_contamina_e_a_data_e_a_mais_antiga():
    r = im.liquido_estimado(FAIXA, im.taxa_de_venda(FAIXA, fato(5)), fato(50_000, MES_ANTERIOR))
    assert r.baixo.confianca == "estimativa"
    assert r.baixo.data == MES_ANTERIOR
    assert r.baixo.fonte == "anúncio + exemplo"
    assert im.saldo_cheio(fato(1000), fato(50)).confianca == "fato"


def test_dado_ausente_nunca_vira_zero_e_contamina():
    saldo = im.saldo_cheio(FALTA, fato(50))
    assert (saldo.valor, saldo.confianca, saldo.faltam) == (None, "faltando", ("dado de teste",))
    assert im.saldo_com_desconto(saldo, fato(5)).valor is None
    assert im.saldo_com_desconto(fato(50_000), FALTA).valor is None
    taxa = im.taxa_de_venda(FAIXA, FALTA)
    assert im.liquido_estimado(FAIXA, taxa, fato(50_000)).baixo.valor is None
    assert im.liquido_estimado(FAIXA, im.taxa_de_venda(FAIXA, fato(5)), saldo).alto.valor is None
    sem_parcela = Saldo(MES_ANTERIOR, FALTA, fato(51), None)
    assert im.virou_patrimonio(sem_parcela, saldo_de(50_000)).faltam == ("dado de teste",)
    assert im.foi_custo(fato(1250), FALTA).valor is None
    assert im.custo_mensal(FALTA, fato(300)).valor is None
    assert im.custo_mensal(fato(950), FALTA).valor is None


def test_iptu_ausente_nao_trava_mas_marca_incompleto():
    parcial = im.custo_mensal(fato(950), fato(300), manutencao=fato(0))
    assert parcial.valor == 1_250
    assert parcial.incompleto and parcial.faltam == ("IPTU do mês",)
    assert parcial.confianca == "estimativa"
    assert im.foi_custo(parcial, fato(490)).incompleto
    inteiro = im.custo_mensal(fato(950), fato(300), fato(100), fato(40))
    assert (inteiro.valor, inteiro.incompleto, inteiro.confianca) == (1_390, False, "fato")


@pytest.mark.parametrize("valor, confianca", [(None, "fato"), (D(1), "faltando"),
                                              (D("NaN"), "fato"), (1.5, "fato"), (D(1), "certeza")])
def test_dado_incoerente_e_recusado(valor, confianca):
    with pytest.raises(ValueError):
        Dado(valor, MES, "x", confianca)


def test_percentual_e_faixa_invalidos_sao_recusados():
    with pytest.raises(ValueError):
        im.saldo_com_desconto(fato(100), fato(101))
    with pytest.raises(ValueError):
        Faixa(fato(70_000), fato(60_000))


# ── saldo e patrimônio ───────────────────────────────────────────────────────

def test_liquido_pode_ser_negativo():
    r = im.liquido_estimado(FAIXA, im.taxa_de_venda(FAIXA, fato(5)), fato(80_000))
    assert (r.baixo.valor, r.alto.valor) == (-23_000, -13_500)


def test_partes_do_valor_somam_a_base():
    def partes(saldo, valor=FAIXA.baixo, taxa=None):
        taxa = im.taxa_de_venda(FAIXA, fato(5)).baixo if taxa is None else taxa
        return [(p.nome, p.valor) for p in im.partes_do_valor(valor, taxa, saldo)]
    assert partes(fato(50_000)) == [("divida", 50_000), ("taxa", 3_000), ("liquido", 7_000)]
    assert partes(fato(80_000)) == [("coberto", 60_000), ("descoberto", 23_000)]
    assert partes(fato(0)) == [("taxa", 3_000), ("liquido", 57_000)]
    assert partes(fato(57_000)) == [("divida", 57_000), ("taxa", 3_000)]
    assert partes(FALTA) == partes(fato(1), valor=FALTA) == partes(fato(1), taxa=FALTA) == []
    for saldo in (0, 50_000, 80_000):
        soma = sum(p.pct for p in im.partes_do_valor(
            FAIXA.baixo, im.taxa_de_venda(FAIXA, fato(5)).baixo, fato(saldo)))
        assert abs(soma - 100) < D("0.0001")


def test_saldo_que_subiu_vira_patrimonio_negativo():
    virou = im.virou_patrimonio(saldo_de(50_000, MES_ANTERIOR), saldo_de(50_200))
    assert virou.valor == -200
    assert im.foi_custo(fato(1_250), virou).valor == 1_450


@pytest.mark.parametrize("antes", [date(2030, 2, 10), MES, None])
def test_patrimonio_exige_o_mes_imediatamente_anterior(antes):
    anterior = antes and saldo_de(50_490, antes)
    assert im.virou_patrimonio(anterior, saldo_de(50_000)).faltam == ("saldo do mês anterior",)


def test_condicao_antiga_do_contrato_nao_muda_o_mes_do_saldo():
    antiga = date(2029, 1, 5)
    condicoes = Condicoes("IPCA", 2, fato("0.5", antiga), fato(5, antiga))
    novo = registrar(condicoes=condicoes).saldo_liberado
    virou = im.virou_patrimonio(ANTERIOR, novo)
    assert (virou.valor, virou.data) == (490, antiga)
    assert im.foi_custo(im.custo_mensal(fato(950), fato(300)), virou).valor == 760


# ── pagamento ────────────────────────────────────────────────────────────────

def test_mesmo_pagamento_duas_vezes_baixa_uma_parcela():
    novo = registrar().saldo_liberado
    r = registrar(historico=(ANTERIOR, novo))
    assert (r.situacao, r.saldo_liberado, r.proposta) == ("ja_registrado", None, None)
    # Continua reconhecido depois que outros saldos entraram por cima.
    correcao = Saldo(date(2030, 5, 10), fato(1010), fato(49), None)
    assert registrar(historico=(ANTERIOR, novo, correcao)).situacao == "ja_registrado"


def test_outro_lancamento_no_mesmo_mes_nao_baixa_sozinho():
    novo = registrar().saldo_liberado
    r = registrar(pagamento(id="copia"), historico=(ANTERIOR, novo))
    assert (r.situacao, r.saldo_liberado) == ("sem_conferencia", None)


def test_correcao_gravada_depois_no_mesmo_dia_e_a_que_vale():
    correcao = Saldo(MES_ANTERIOR, fato(990, MES_ANTERIOR), fato(41, MES_ANTERIOR), None)
    assert registrar(historico=(ANTERIOR, correcao)).saldo_liberado.restantes.valor == 40


def test_atraso_vai_para_custo_e_nao_muda_a_parcela_cheia():
    r = registrar(pagamento(1020, atrasado=True, multa=fato(20)))
    assert r.situacao == "liberado"
    assert r.saldo_liberado.parcela_cheia.valor == 1_000
    virou = im.virou_patrimonio(ANTERIOR, r.saldo_liberado)
    custo = im.foi_custo(im.custo_mensal(fato(1020), fato(300)), virou)
    assert virou.valor == 490
    assert custo.valor == 760 + 20 + 50  # multa e desconto perdido


def test_atraso_sem_multa_informada_nao_inventa_parcela():
    r = registrar(pagamento(1020, atrasado=True))
    assert (r.situacao, r.saldo_liberado) == ("sem_conferencia", None)
    assert r.conferencia.observada.faltam == ("multa do atraso",)


def test_ultima_parcela_zera_e_nao_passa_de_zero():
    ultima = Saldo(MES_ANTERIOR, fato(990, MES_ANTERIOR), fato(1, MES_ANTERIOR), None)
    fim = registrar(historico=(ultima,)).saldo_liberado
    assert (fim.restantes.valor, fim.saldo_cheio.valor) == (0, 0)
    assert im.virou_patrimonio(ultima, fim).valor == 990
    r = registrar(pagamento(id="extra", vencimento=date(2030, 5, 10)), historico=(ultima, fim))
    assert (r.situacao, r.proposta) == ("sem_conferencia", None)


# ── conferência da parcela ───────────────────────────────────────────────────

def test_conferencia_usa_o_mes_da_defasagem():
    c = registrar().conferencia
    assert c.esperadas["indice_aplicado"].valor == D("999.92")
    assert c.bateu == ("indice_aplicado",)
    assert registrar(ipca={MES.replace(day=1): D("0.5")}).situacao == "sem_conferencia"


@pytest.mark.parametrize("parcela, situacao", [("1000.92", "liberado"), ("1000.93", "conferir_parcela"),
                                               ("998.92", "liberado"), ("998.91", "conferir_parcela")])
def test_um_real_e_o_limite(parcela, situacao):
    sem_desconto = Condicoes("IPCA", 2, fato("0.5"), fato(0))
    r = registrar(pagamento(parcela), condicoes=sem_desconto)
    assert r.situacao == situacao
    assert r.proposta.parcela_cheia.valor == D(parcela)  # o pago manda
    assert (r.saldo_liberado is None) == (situacao != "liberado")


@pytest.mark.parametrize("cheia, bateu", [("985.05", ("indice_aplicado",)),
                                          ("994.95", ("indice_negativo_ignorado",)), ("970", ())])
def test_ipca_negativo_devolve_as_duas_regras_e_diz_qual_bateu(cheia, bateu):
    condicoes = Condicoes("IPCA", 2, fato("0.5"), fato(0))
    r = registrar(pagamento(cheia), condicoes=condicoes, ipca={date(2030, 2, 1): D("-1")})
    assert {k: v.valor for k, v in r.conferencia.esperadas.items()} == {
        "indice_aplicado": D("985.00"), "indice_negativo_ignorado": D("994.95")}
    assert r.conferencia.bateu == bateu
    assert r.situacao == ("liberado" if bateu else "conferir_parcela")


def test_ipca_negativo_pequeno_bate_nas_duas_regras():
    r = registrar(pagamento("994.90"), condicoes=Condicoes("IPCA", 2, fato("0.5"), fato(0)),
                  ipca={date(2030, 2, 1): D("-0.01")})
    assert r.conferencia.bateu == ("indice_aplicado", "indice_negativo_ignorado")


@pytest.mark.parametrize("troca", [{"indice": None}, {"defasagem_meses": None},
                                   {"taxa_mensal_pct": FALTA}, {"desconto_pct": FALTA}])
def test_condicao_ausente_nao_libera_saldo(troca):
    campos = {"indice": "IPCA", "defasagem_meses": 2, "taxa_mensal_pct": fato("0.5"),
              "desconto_pct": fato(5)} | troca
    r = registrar(condicoes=Condicoes(**campos))
    assert (r.situacao, r.saldo_liberado) == ("sem_conferencia", None)


def test_divida_sem_indice_nao_pede_serie():
    r = registrar(pagamento("994.95"), ipca={},
                  condicoes=Condicoes("nenhum", None, fato("0.5"), fato(0)))
    assert r.situacao == "liberado"


def test_sem_historico_ou_com_mes_pulado_nao_libera():
    assert registrar(historico=()).situacao == "sem_conferencia"
    antigo = Saldo(date(2030, 2, 10), fato(990), fato(51), None)
    assert registrar(historico=(antigo,)).situacao == "sem_conferencia"


# ── atualidade ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("hoje, esperado", [(date(2030, 2, 28), "atual"), (date(2030, 3, 1), "desatualizado"),
                                            (date(2029, 8, 30), "data_futura")])
def test_avaliacao_vence_depois_de_seis_meses(hoje, esperado):
    assert im.atualidade_da_avaliacao(date(2029, 8, 31), hoje) == esperado


def test_saldo_vence_depois_de_45_dias():
    assert im.atualidade_do_saldo(date(2030, 1, 1), date(2030, 2, 15)) == "atual"
    assert im.atualidade_do_saldo(date(2030, 1, 1), date(2030, 2, 16)) == "desatualizado"
    assert im.atualidade_do_saldo(None, MES) == "sem_data"


def test_modulo_e_conta_pura():
    arvore = ast.parse(Path(im.__file__).read_text(encoding="utf-8"))
    modulos = {n.module for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
    modulos |= {a.name for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names}
    assert modulos <= {"__future__", "calendar", "collections.abc", "dataclasses", "datetime",
                       "decimal", "typing"}


# ── quitação ─────────────────────────────────────────────────────────────────

def test_caminho_ate_quitar_termina_em_zero_e_os_juros_so_aumentam():
    caminho = im.caminho_ate_quitar(Saldo(MES, fato(1000), fato(4), None), fato("0.5", None))
    assert [p.mes for p in caminho] == [date(2030, m, 1) for m in (4, 5, 6, 7, 8)]
    assert [p.parcela_de_hoje for p in caminho] == [4000, 3000, 2000, 1000, 0]
    assert [p.com_juros for p in caminho] == [4000, D("3015.00"), D("2020.05"), D("1015.08"), 0]


def test_caminho_sem_juros_nao_inventa_a_segunda_conta():
    caminho = im.caminho_ate_quitar(Saldo(MES, fato(1000), fato(2), None), FALTA)
    assert [p.com_juros for p in caminho] == [None, None, None]


def test_caminho_e_mes_final_vazios_sem_parcelas_restantes():
    for restantes in (FALTA, fato(0)):
        saldo = Saldo(MES, fato(1000), restantes, None)
        assert im.caminho_ate_quitar(saldo, fato(1)) == ()
        assert im.mes_da_quitacao(saldo) is None


def test_somar_meses_vira_o_ano():
    assert im.somar_meses(date(2030, 12, 31), 1) == date(2031, 1, 1)
    assert im.somar_meses(date(2030, 1, 5), -1) == date(2029, 12, 1)


@pytest.mark.parametrize("custo, patrimonio", [(FALTA, fato(1)), (fato(10), FALTA), (fato(10), fato(11)),
                                               (fato(10), fato(-1)), (fato(0), fato(0))])
def test_custo_que_nao_se_divide_nao_vira_barra(custo, patrimonio):
    assert im.partes_do_custo(custo, patrimonio) == ()
