"""Cesta por grupo do IPCA Pessoal v2: peso real dos gastos, sem contar nada em dobro."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from core.ipca_pessoal_v2 import cesta_por_grupos as cg
from core.ipca_pessoal_v2 import criacao
from core.ipca_pessoal_v2.catalogo import CatalogoIpca, ItemCatalogo

HOJE = date(2026, 12, 21)
OUT = date(2026, 10, 1)
AGORA = datetime(2026, 12, 21, tzinfo=timezone.utc)


def _item(cod, nome, pai, nivel, peso):
    return ((OUT, cod), ItemCatalogo(cod, nome, pai, nivel, Decimal(peso), Decimal("0.1"), OUT))


def _catalogo():
    itens = dict([
        _item("100", "Índice geral", None, "indice_geral", "100"),
        _item("1", "Alimentação e bebidas", "100", "grupo", "20"),
        _item("1.1", "Arroz", "1", "subitem", "15"),
        _item("1.2", "Feijão", "1", "subitem", "5"),
        _item("2", "Transportes", "100", "grupo", "20"),
        _item("2.1", "Gasolina", "2", "subitem", "10"),
        _item("3", "Educação", "100", "grupo", "5"),
        _item("3.1", "Curso", "3", "subitem", "5"),
    ])
    return CatalogoIpca(itens=itens, sha256="x")


def _l(cat, valor, mes=(2026, 6), tipo="expense", conta="cc", acc="checking", src="manual"):
    return {"categoria": cat, "valor": valor, "tipo": tipo, "account_type": acc,
            "source": src, "conta_id": conta, "vencimento": date(*mes, 10)}


def test_janela_sao_12_meses_fechados():
    assert cg.janela(HOJE) == (date(2025, 12, 1), date(2026, 12, 1))


def test_gasto_por_grupo_e_fora_da_conta():
    linhas = [
        _l("Mercado", -300), _l("Combustível", -100),
        _l("Pagamento de Cartão", -500, tipo="transfer"),
        _l("Renda Fixa", -50, tipo="investment"),
        _l("A revisar", -20),
        _l("Salário", 1000, tipo="income"),
        _l("Mercado", -999, mes=(2026, 12)),  # mês corrente: fora da janela
    ]
    r = cg.calcular_pesos_reais(linhas, HOJE)
    assert r.gasto_por_grupo == {"Alimentação e bebidas": 300.0, "Transportes": 100.0}
    motivos = {(f.categoria, f.motivo) for f in r.fora}
    assert ("Pagamento de Cartão", cg.MOTIVO_PAGAMENTO_CARTAO) in motivos
    assert ("Renda Fixa", cg.MOTIVO_INVESTIMENTO) in motivos
    assert ("A revisar", cg.MOTIVO_A_REVISAR) in motivos
    assert r.peso(["Alimentação e bebidas", "Transportes"]) == {
        "Alimentação e bebidas": 0.75, "Transportes": 0.25}


def test_compra_no_cartao_conta_uma_vez_so_e_csv_vence():
    linhas = [
        _l("Mercado", -100, acc="credit_card", src="csv", conta="c6"),
        _l("Mercado", -100, acc="credit_card", src="open_banking", conta="c6"),   # mesma fatura: sai
        _l("Mercado", -60, acc="credit_card", src="open_banking", conta="c6", mes=(2026, 7)),  # só OF: entra
        _l("Pagamento de Cartão", -160, tipo="transfer"),  # conta corrente: fora
    ]
    r = cg.calcular_pesos_reais(linhas, HOJE)
    assert r.gasto_por_grupo == {"Alimentação e bebidas": 160.0}


def test_credito_no_cartao_nao_e_gasto():
    r = cg.calcular_pesos_reais([_l("Pagamento de Cartão", 9938.51, tipo="transfer", acc="credit_card", src="csv")], HOJE)
    assert r.gasto_por_grupo == {} and r.fora == []


def test_peso_dos_subitens_usa_a_proporcao_do_ibge_dentro_do_grupo():
    pesos = cg.pesos_dos_subitens(_catalogo(), {"Alimentação e bebidas": 0.8, "Transportes": 0.2})
    assert pesos == pytest.approx({"1.1": 0.6, "1.2": 0.2, "2.1": 0.2})


def test_cesta_so_com_grupos_marcados():
    r = cg.calcular_pesos_reais([_l("Mercado", -300), _l("Combustível", -100), _l("Educação", -600)], HOJE)
    snap = cg.montar_cesta_por_grupos(_catalogo(), ["Alimentação e bebidas", "Transportes"], r, AGORA)
    assert set(snap.pesos) == {"1.1", "1.2", "2.1"}
    assert sum(snap.pesos.values()) == 1
    assert float(snap.pesos["2.1"]) == pytest.approx(0.25)


@pytest.mark.parametrize("grupos,msg", [
    ([], cg.MSG_SEM_GRUPO),
    (["Marte"], cg.MSG_GRUPO_INVALIDO),
    (["Educação"], cg.MSG_SEM_GASTO),
])
def test_cesta_recusa(grupos, msg):
    r = cg.calcular_pesos_reais([_l("Mercado", -300)], HOJE)
    with pytest.raises(criacao.CestaInvalida, match=msg):
        cg.montar_cesta_por_grupos(_catalogo(), grupos, r, AGORA)


def test_grupos_do_catalogo_sem_indice_geral():
    assert cg.grupos_do_catalogo(_catalogo()) == ["Alimentação e bebidas", "Transportes", "Educação"]


def _catalogo_sem_peso(peso_arroz, peso_feijao):
    cat = _catalogo()
    itens = dict(cat.itens)
    for cod, p in (("1.1", peso_arroz), ("1.2", peso_feijao)):
        chave = (OUT, cod)
        i = itens[chave]
        itens[chave] = ItemCatalogo(i.codigo, i.nome, i.pai, i.nivel, p, i.variacao_pct, i.competencia)
    return CatalogoIpca(itens=itens, sha256="x")


def test_peso_ausente_no_ibge_nao_vira_zero_nem_divisao_igual():
    for pesos in ((Decimal("10"), None), (None, None)):
        with pytest.raises(criacao.CestaInvalida, match="não traz o peso"):
            cg.pesos_dos_subitens(_catalogo_sem_peso(*pesos), {"Alimentação e bebidas": 1.0})


def test_peso_publicado_igual_a_zero_continua_valendo_zero():
    cat = _catalogo_sem_peso(Decimal("10"), Decimal("0"))
    assert cg.pesos_dos_subitens(cat, {"Alimentação e bebidas": 1.0}) == {"1.1": 1.0}


def test_sql_de_gastos_usa_o_previsto_canonico():
    from core.previstos import sql_realizado
    sql = cg._SQL_GASTOS.format(realizado=sql_realizado("t", "a"))
    assert "'pending'" in sql and "'previsto'" not in sql


def test_supermercados_e_compras_ganham_grupo_so_na_v2():
    from core.ipca_grupos import INDICE_GERAL, grupo_da_categoria
    from core.ipca_pessoal_v2.cesta_por_grupos import grupo_do_gasto

    mercearia = "Supermercados / Mercearia / Padarias / Lojas de Conveniência"
    assert grupo_do_gasto(mercearia) == ("Alimentação e bebidas", True)
    assert grupo_do_gasto("Compras") == ("Artigos de residência", True)
    assert grupo_do_gasto("Compras / Varejo") == ("Artigos de residência", True)
    # a regra geral (que a v1 usa) fica como estava
    assert grupo_da_categoria("Compras") == (INDICE_GERAL, False)
    assert grupo_da_categoria(mercearia) == (INDICE_GERAL, False)
    # quem a regra geral já ligava não muda; o que ninguém liga segue fora
    assert grupo_do_gasto("Mercado") == ("Alimentação e bebidas", True)
    assert grupo_do_gasto("Financiamento")[1] is False


def test_gasto_em_supermercados_e_compras_entra_no_peso():
    from datetime import date

    from core.ipca_pessoal_v2.cesta_por_grupos import calcular_pesos_reais

    def linha(cat, valor):
        return {"categoria": cat, "valor": -valor, "tipo": "expense", "account_type": "checking",
                "source": "manual", "conta_id": "1", "vencimento": date(2026, 3, 1)}

    pesos = calcular_pesos_reais(
        [linha("Supermercados / Mercearia / Padarias / Lojas de Conveniência", 100),
         linha("Compras", 50), linha("Compras / Varejo", 25), linha("Financiamento", 999)],
        date(2026, 12, 21))
    assert pesos.gasto_por_grupo == {"Alimentação e bebidas": 100.0, "Artigos de residência": 75.0}
    assert [f.categoria for f in pesos.fora] == ["Financiamento"]
