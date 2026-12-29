"""Posição e proventos das corretoras na carga do Open Finance (custodia.mjs).

Todos os dados são inventados. O repositório é público.
"""
from __future__ import annotations

import re

import pytest

from data_pipeline.importers.investments.rico_extrato_conta import (
    classificar_lancamento,
)
from tests.test_open_finance_carga import PASTA, _node, pytestmark  # noqa: F401

RAIZ = PASTA.parents[2]


def _credito(id_, data, valor, desc, **mais):
    return {"id": id_, "date": data, "amount": valor, "description": desc, **mais}


def _proventos(transacoes, existentes=(), vistos=(), ativos=None, sumiveis=()):
    return _node("return m.planejarProventos(e)", {
        "transacoes": transacoes, "existentes": list(existentes), "vistos": list(vistos), "sumiveis": list(sumiveis),
        "ativos": ativos or {"AAAA3": "a1", "BBBB11": "b1"}}, "custodia.mjs")


def _linha(id_, data, total, ticker="BBBB11", tipo="reit_income"):
    return {"id": id_, "ticker": ticker, "tipo": tipo, "data": data, "total": str(total)}


def _posicao(investimentos, **mais):
    if "anteriores" in mais:
        mais["anteriores"] = [{"quantidade": "10", "valor": "100", **a} for a in mais["anteriores"]]
    return _node("return m.planejarPosicao(e)", {
        "investimentos": investimentos, "ativos": {"AAAA3": "a1", "BBBB11": "b1", "TSELIC2031": "t1", "TIPCA2032": "t2"},
        "mapa": {}, "emOutraCorretora": [], **mais}, "custodia.mjs")


# Vendas que cobrem qualquer foto destes testes.
VENDIDOS = {i: [{"data": "2026-12-31", "quantidade": -999}] for i in ("a1", "b1")}


def _papel(code, qtd, valor, subtype="STOCK", data="2026-12-21", **mais):
    return {"code": code, "name": code, "subtype": subtype, "quantity": qtd, "amount": valor,
            "balance": valor - 1, "date": f"{data}T00:00:00.000Z", "status": "ACTIVE", **mais}


# ── Proventos ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("texto", [
    "RENDIMENTOS DE CLIENTES BBBB11 S/ 549",
    "RENDIMENTO DE CLIENTES BBBB11 S/          1.073",
    "DIVIDENDOS DE CLIENTES AAAA3 S/ 343",
    "RENDIMENTO FUNDO FECHADO BALCÃO BBBB11 - Fundo Inventado",
])
def test_mesma_leitura_do_extrato_em_excel(texto):
    """O extrato em Excel e o Open Finance trazem o mesmo texto."""
    lido = _node("return m.lerProvento(e)", _credito("x", "2026-12-21", 10, texto), "custodia.mjs")
    planilha = classificar_lancamento(texto)
    assert (lido["ticker"], lido["tipo"], lido["quantidade"]) == (
        planilha["ticker"], planilha["tipo"], planilha["quantidade"])


@pytest.mark.parametrize("texto,ticker,tipo,quantidade", [
    ("JUROS S/ CAPITAL DE CLIENTES AAAA3 S/            149", "AAAA3", "jcp", 149),
    ("RENDIMENTOS DE CLIENTES BBBB11 S/ 1,073", "BBBB11", "reit_income", 1073),
    ("CREDITO DE REEMBOLSO DE EVENTO BRAAAAACNOR9", "AAAA3", "lending_reimbursement", None),
])
def test_formatos_que_so_vem_no_open_finance(texto, ticker, tipo, quantidade):
    lido = _node("return m.lerProvento(e)", _credito("x", "2026-12-21", 10, texto), "custodia.mjs")
    assert (lido["ticker"], lido["tipo"], lido["quantidade"]) == (ticker, tipo, quantidade)


@pytest.mark.parametrize("valor,texto", [
    (10, "Crédito Ref. Taxa de Remuneração BTC AAAA3"),
    (-10, "DIVIDENDOS DE CLIENTES AAAA3 S/ 343"),
    (-5, "REEMB. EVENTO EMPRÉSTIMO"),
    (900, "TED RECEBIDA"),
    (900, "AMORTIZAÇÃO - TESOURO DIRETO"),
])
def test_o_que_nao_e_provento(valor, texto):
    assert _node("return m.lerProvento(e)", _credito("x", "2026-12-21", valor, texto), "custodia.mjs") is None


def test_provento_que_ninguem_leu_vira_aviso():
    p = _proventos([_credito("x", "2026-12-21", 10, "AMORTIZACAO DE CLIENTES BBBB11")])
    assert len(p["naoLidos"]) == 1 and p["novos"] == []


def test_provento_que_o_app_ja_tem_nao_entra_de_novo():
    p = _proventos([_credito("x", "2026-12-21", 60.39, "RENDIMENTOS DE CLIENTES BBBB11 S/ 549")],
                   [_linha("d1", "2026-12-20", 60.39)])
    assert p["novos"] == [] and p["conhecidos"][0]["dividendId"] == "d1"


def test_reembolso_e_rendimento_sao_o_mesmo_provento():
    p = _proventos([_credito("x", "2026-12-21", 7, "CREDITO DE REEMBOLSO DE EVENTO BRAAAAACNOR9")],
                   [_linha("d1", "2026-12-21", 7, "AAAA3", "reit_income")])
    assert p["novos"] == []


def test_dois_creditos_iguais_so_casam_com_uma_linha():
    txs = [_credito(i, "2026-12-21", 5, "RENDIMENTOS DE CLIENTES BBBB11 S/ 50") for i in ("x", "y")]
    p = _proventos(txs, [_linha("d1", "2026-12-21", 5)])
    assert (len(p["novos"]), len(p["conhecidos"])) == (1, 1)


def test_rendimento_mensal_de_mesmo_valor_nao_e_repeticao():
    p = _proventos([_credito("x", "2026-12-07", 5, "RENDIMENTOS DE CLIENTES BBBB11 S/ 50")],
                   [_linha("d1", "2026-11-09", 5)])
    assert len(p["novos"]) == 1


def test_data_exata_escolhe_antes_da_proxima():
    txs = [_credito("x", "2026-12-18", 5, "RENDIMENTOS DE CLIENTES BBBB11 S/ 50"),
           _credito("y", "2026-12-21", 5, "RENDIMENTOS DE CLIENTES BBBB11 S/ 50")]
    p = _proventos(txs, [_linha("d1", "2026-12-21", 5)])
    assert [n["externalId"] for n in p["novos"]] == ["x"]


def test_provento_apagado_pelo_usuario_nao_volta():
    p = _proventos([_credito("x", "2026-12-21", 5, "RENDIMENTOS DE CLIENTES BBBB11 S/ 50")],
                   vistos=[{"external_id": "x", "dividend_id": None}])
    assert p["novos"] == [] and p["conhecidos"] == []


def test_ativo_sem_cadastro_e_avisado():
    p = _proventos([_credito("x", "2026-12-21", 5, "RENDIMENTOS DE CLIENTES ZZZZ11 S/ 50")])
    assert p["semAtivo"][0]["ticker"] == "ZZZZ11" and p["novos"] == []


# ── Posição ──────────────────────────────────────────────────────────────────

def test_a_corretora_inteira_sai_numa_data_so():
    p = _posicao([_papel("AAAA3", 10, 100, data="2026-12-21"),
                  _papel("BRSTN", 2, 50, "TREASURY", "2026-12-22", name="LFT", dueDate="2031-03-01T00:00:00.000Z")])
    assert p["data"] == "2026-12-22"
    assert [(x["codigo"], x["tipo"], x["valor"], x["preco"]) for x in p["linhas"]] == [
        ("AAAA3", "stock", 100, 10), ("TSELIC2031", "tesouro", 50, None)]


def test_ipca_principal_nao_se_confunde_com_o_de_juros():
    def titulo(nome):
        return _node("return m.tickerDaPosicao(e)",
                     {"subtype": "TREASURY", "name": nome, "dueDate": "2032-08-15"}, "custodia.mjs")
    assert titulo("NTNB PRINC") == "TIPCA2032"
    assert titulo("NTN-B") == ""


def test_posicao_zerada_nao_entra():
    p = _posicao([_papel("AAAA3", 0, 0), _papel("BBBB11", 5, 50, "REAL_ESTATE_FUND", status="TOTAL_WITHDRAWAL")])
    assert p["linhas"] == [] and p["data"] is None


def test_aluguel_tomado_fica_separado_e_negativo():
    p = _posicao([_papel("AAAA3", 10, 100), _papel("AAAA3", -4, 40)])
    assert [(x["tomado"], x["quantidade"], x["valor"]) for x in p["linhas"]] == [(False, 10, 100), (True, -4, -40)]


def test_papel_de_outra_corretora_e_sem_cadastro_ficam_de_fora():
    p = _posicao([_papel("AAAA3", 10, 100), _papel("ZZZZ3", 1, 9)], emOutraCorretora=["a1"])
    assert p["linhas"] == []
    assert (p["repetidos"][0]["codigo"], p["semAtivo"][0]["codigo"]) == ("AAAA3", "ZZZZ3")


def test_papel_de_outra_corretora_com_outro_codigo_tambem_fica_de_fora():
    """A B3 guarda o fundo sob um código e a corretora sob outro. É o mesmo papel."""
    cadastro = [{"id": "p1", "ticker": "PIER11"}, {"id": "p2", "ticker": "4606422UNA"},
                {"id": "a1", "ticker": "AAAA3"}, {"id": "a2", "ticker": "AAAA3F"},
                {"id": "n1", "ticker": None}, {"id": "n2", "ticker": ""}]
    iguais = _node("return m.registrosIguais(e)", cadastro, "custodia.mjs")
    assert iguais == {"p1": ["p1", "p2"], "p2": ["p1", "p2"]}
    antes = [{"asset_id": "p1", "ticker": "PIER11", "tipo": "fii", "data": "2026-12-19"}]
    caso = {"ativos": {"PIER11": "p1", "AAAA3": "a1"}, "emOutraCorretora": ["p2"], "iguais": iguais}
    p = _posicao([_papel("PIER11", 60, 600, "REAL_ESTATE_FUND"), _papel("AAAA3", 10, 100)], **caso)
    assert ([x["codigo"] for x in p["linhas"]], [x["codigo"] for x in p["repetidos"]]) == (["AAAA3"], ["PIER11"])
    # Vendido aqui e mantido na outra: o zero esconderia as cotas de lá.
    assert _posicao([_papel("AAAA3", 10, 100)], anteriores=antes, **caso)["encerradas"] == []


def test_fundo_casa_pelo_cnpj():
    p = _posicao([_papel("00.000.000/0001-00", 5.5, 80, None)], mapa={"00.000.000/0001-00": "f1"})
    assert (p["linhas"][0]["assetId"], p["linhas"][0]["tipo"]) == ("f1", "fundo_rf")

    p = _posicao([_papel("00.000.000/0001-00", 5.5, 80, None)], mapa={"00.000.000/0001-00": "f1"}, fiis=["f1"])
    assert p["linhas"][0]["tipo"] == "fii"


def test_carga_antiga_nao_ressuscita_papel_que_saiu():
    antiga = [{"asset_id": i, "ticker": t, "tipo": "fii", "data": "2026-12-19"} for i, t in (("a1", "AAAA3"), ("b1", "BBBB11"))]
    p = _posicao([_papel("AAAA3", 10, 100)], anteriores=antiga, negocios=VENDIDOS)
    assert [(x["assetId"], x["quantidade"], x["valor"]) for x in p["encerradas"]] == [("b1", 0, 0)]


def test_venda_de_tudo_zera_a_foto():
    antes = [{"asset_id": "a1", "ticker": "AAAA3", "tipo": "stock", "data": "2026-12-19"}]
    vendido = _papel("AAAA3", 0, 0, data="2026-11-01", status="TOTAL_WITHDRAWAL")
    p = _posicao([vendido], anteriores=antes, negocios=VENDIDOS, atualizado="2026-12-22T03:00:00.000Z")
    assert p["data"] == "2026-12-22" and [x["assetId"] for x in p["encerradas"]] == ["a1"]
    # Resposta sem papel nenhum não prova venda.
    p = _posicao([], anteriores=antes, atualizado="2026-12-22T03:00:00.000Z")
    assert p["data"] is None and p["encerradas"] == []


def test_zero_do_vendido_so_para_com_foto_mais_nova_de_outra_fonte():
    def zera(saida, outra):
        antes = [{"asset_id": "b1", "ticker": "BBBB11", "tipo": "fii", "data": "2026-11-01",
                  "saida": saida, "outra": outra}]
        return bool(_posicao([_papel("AAAA3", 10, 100, data="2026-12-22")], anteriores=antes, negocios=VENDIDOS)["encerradas"])

    # A primeira saída é sempre gravada, mesmo com a carga parada por semanas.
    assert zera(None, None) and zera(None, "2026-12-10")
    # Foto antiga de outra fonte não ressuscita o papel, por mais que o tempo passe.
    assert zera("2026-11-02", None) and zera("2026-12-01", "2026-11-01")
    # Até cinco dias depois, a B3 ainda pode mostrar a venda sem liquidar.
    assert zera("2026-12-01", "2026-12-06") and not zera("2026-12-01", "2026-12-07")


def test_quantidade_ausente_nao_vira_venda():
    antes = [{"asset_id": "a1", "ticker": "AAAA3", "tipo": "stock", "data": "2026-12-19"}]
    for ausente in (None, "", "x"):
        p = _posicao([_papel("AAAA3", ausente, 100)], anteriores=antes, atualizado="2026-12-22T03:00:00.000Z")
        assert p["linhas"] == [] and [x["codigo"] for x in p["semValor"]] == ["AAAA3"]


def test_papel_sem_classificacao_ou_sem_codigo_nao_vira_venda():
    def antes(id_, ticker, tipo, saida=None):
        return {"asset_id": id_, "ticker": ticker, "tipo": tipo, "data": "2026-12-19", "saida": saida}

    acao = antes("a1", "AAAA3", "stock")
    for subtipo in (None, "NOVO"):
        p = _posicao([_papel("AAAA3", 10, 100, subtipo)], anteriores=[acao])
        assert [(x["assetId"], x["tipo"], x["quantidade"]) for x in p["linhas"]] == [("a1", "stock", 10)]
        assert p["encerradas"] == [] and p["semValor"] == []
    titulo = _papel("BRSTNCLF1RU6", 1, 100, None, name="LFT", dueDate="2031-03-01T00:00:00.000Z")
    p = _posicao([titulo], anteriores=[antes("t1", "TSELIC2031", "tesouro")])
    assert [(x["assetId"], x["tipo"]) for x in p["linhas"]] == [("t1", "tesouro")] and p["encerradas"] == []
    # Sem código: segura a foto só se um papel sumiu agora.
    lista = [_papel(None, 10, 100), _papel("BBBB11", 5, 50, "REAL_ESTATE_FUND")]
    assert len(_posicao(lista, anteriores=[acao], negocios=VENDIDOS)["semValor"]) == 1
    p = _posicao(lista, anteriores=[acao])
    assert p["semValor"] == [] and [x["codigo"] for x in p["mantidas"]] == ["AAAA3"]
    p = _posicao(lista, anteriores=[antes("a1", "AAAA3", "stock", "2026-12-20")], negocios=VENDIDOS)
    assert p["semValor"] == [] and len(p["semAtivo"]) == 1 and len(p["encerradas"]) == 1


def test_provento_que_troca_de_id_nao_entra_de_novo():
    texto = "RENDIMENTOS DE CLIENTES BBBB11 S/ 50"
    velho = {"external_id": "velho", "ticker": "BBBB11", "tipo": "reit_income", "data": "2026-12-21", "total": "5"}
    vistos = [{"external_id": "velho", "dividend_id": "d1"}]
    app = [_linha("d1", "2026-12-21", 5)]
    p = _proventos([_credito("novo", "2026-12-21", 5, texto)], app, vistos, sumiveis=[velho])
    assert [(r["de"], r["para"]) for r in p["revincular"]] == [("velho", "novo")]
    assert p["novos"] == [] and p["conhecidos"] == []
    # O antigo continua lá: o segundo crédito igual é outro provento.
    p = _proventos([_credito(i, "2026-12-21", 5, texto) for i in ("velho", "novo")], app, vistos, sumiveis=[velho])
    assert p["revincular"] == [] and [x["externalId"] for x in p["novos"]] == ["novo"]


def test_correcao_da_corretora_no_mesmo_credito():
    texto = "RENDIMENTOS DE CLIENTES BBBB11 S/ 50"
    visto = {"external_id": "x", "dividend_id": "d1", "data": "2026-12-21", "total": "5.00", "quantidade": "50"}
    igual = _proventos([_credito("x", "2026-12-21", 5, texto)], vistos=[visto])
    assert igual["corrigir"] == []
    p = _proventos([_credito("x", "2026-12-22", 6, texto)], vistos=[visto])
    assert p["novos"] == [] and p["corrigir"] == [{
        "externalId": "x", "data": "2026-12-22", "total": 6, "quantidade": None,
        "antes": {"data": "2026-12-21", "total": 5}}]
    p = _proventos([_credito("x", "2026-12-21", 5, texto.replace("50", "60"))], vistos=[visto])
    assert [c["quantidade"] for c in p["corrigir"]] == [60]
    # Trocou de id e de dia: a data nova também chega ao app.
    velho = {**visto, "ticker": "BBBB11", "tipo": "reit_income"}
    p = _proventos([_credito("y", "2026-12-23", 5, texto)], vistos=[visto], sumiveis=[velho])
    assert p["revincular"] == [{"de": "x", "para": "y"}]
    assert [(c["externalId"], c["data"]) for c in p["corrigir"]] == [("y", "2026-12-23")]


def test_aluguel_tomado_em_outra_corretora_nao_conta_como_cota():
    fonte = (PASTA / "index.ts").read_text(encoding="utf-8")
    trecho = fonte[fonte.index("const outras = "):fonte.index("const posicao = planejarPosicao")]
    # Só a última foto da própria corretora ainda aceita negativo: tomado que saiu também zera.
    assert re.findall(r"\w*\.?quantity <> 0", trecho) == ["s.quantity <> 0"]


def test_debito_com_texto_de_provento_nao_e_renda():
    texto = "DIVIDENDOS DE CLIENTES AAAA3 S/ 50"
    p = _proventos([_credito("x", "2026-12-21", 5, texto, type="DEBIT"), _credito("y", "2026-12-21", 5, texto, type="CREDIT")])
    assert [n["externalId"] for n in p["novos"]] == ["y"] and p["lidos"] == 1


def test_vender_as_cotas_e_seguir_devendo_zera_as_cotas():
    def antes(tomado, saida=None):
        return {"asset_id": "a1", "ticker": "AAAA3", "tipo": "stock", "tomado": tomado,
                "data": "2026-12-20", "saida": saida, "outra": None}

    devendo = [_papel("AAAA3", -4, 40)]
    p = _posicao(devendo, anteriores=[antes(False), antes(True)], negocios=VENDIDOS)
    assert [(x["quantidade"], x["tomado"]) for x in p["encerradas"]] == [(0, False)]
    assert [x["quantidade"] for x in p["linhas"]] == [-4]
    # Quem só devia nunca teve cotas para zerar.
    assert _posicao(devendo, anteriores=[antes(True)])["encerradas"] == []
    # Saíram os dois: um zero só.
    assert len(_posicao([_papel("BBBB11", 5, 50)], anteriores=[antes(False), antes(True)], negocios=VENDIDOS)["encerradas"]) == 1


def test_copias_do_mesmo_pagamento_casam_com_um_credito_so():
    """As telas somam as cópias uma vez: o segundo crédito igual tem de entrar."""
    creditos = [_credito(i, "2026-12-21", 5, "DIVIDENDOS DE CLIENTES AAAA3 S/ 10") for i in ("p1", "p2")]
    copias = [_linha("b3", "2026-12-21", 5, "AAAA3", "dividend"), _linha("xp", "2026-12-21", 5, "AAAA3F", "dividend")]
    r = _proventos(creditos, copias)
    assert [p["externalId"] for p in r["conhecidos"]] == ["p1"] and [p["externalId"] for p in r["novos"]] == ["p2"]
    # Uma das cópias já casou em outra noite: a que sobrou não é outro pagamento.
    for usada in ("b3", "xp"):
        r = _proventos(creditos, copias, vistos=[{"external_id": "p1", "dividend_id": usada}])
        assert r["conhecidos"] == [] and [p["externalId"] for p in r["novos"]] == ["p2"]
    # Créditos gravados pelo Open Finance são pagamentos distintos, não cópias.
    r = _proventos(creditos, [{**x, "proprio": True} for x in copias])
    assert len(r["conhecidos"]) == 2 and r["novos"] == []


def test_saida_de_papel_com_foto_mais_nova_que_a_dos_que_ficaram():
    antes = [{"asset_id": "a1", "ticker": "AAAA3", "tipo": "stock", "tomado": False,
              "data": "2026-12-21", "saida": None, "outra": None}]
    ficou = [_papel("BBBB11", 5, 50, data="2026-12-20")]
    vendido = {**_papel("AAAA3", 0, 0, data="2026-12-22"), "status": "TOTAL_WITHDRAWAL"}
    for lista in (ficou, [*ficou, vendido]):
        p = _posicao(lista, anteriores=antes, negocios=VENDIDOS, atualizado="2026-12-22T12:00:00Z")
        # O zero vai no dia em que a saída foi vista: em 21/12 as cotas existiam.
        assert p["data"] == "2026-12-22" and [x["assetId"] for x in p["encerradas"]] == ["a1"]
    # Mesmo dia dos que ficaram: também não apaga a última foto com cotas.
    p = _posicao([_papel("BBBB11", 5, 50, data="2026-12-21")], anteriores=antes, negocios=VENDIDOS, atualizado="2026-12-22T12:00:00Z")
    assert p["data"] == "2026-12-22" and len(p["encerradas"]) == 1
    # Nas cargas seguintes o zero também não volta para o dia em que as cotas existiam.
    p = _posicao([_papel("BBBB11", 5, 50, data="2026-12-21")], anteriores=[{**antes[0], "saida": "2026-12-22"}], negocios=VENDIDOS,
                 atualizado="2026-12-22T20:00:00Z")
    assert p["data"] == "2026-12-22" and len(p["encerradas"]) == 1
    # O papel que volta passa por cima do último zero, e não fica atrás dele.
    voltou = [_papel("AAAA3", 10, 100, data="2026-12-21"), *ficou]
    zerado = [{**antes[0], "saida": "2026-12-22", "coberto": "2026-12-23"}]
    p = _posicao(voltou, anteriores=zerado, atualizado="2026-12-23T12:00:00Z")
    assert p["data"] == "2026-12-23" and p["encerradas"] == [] and len(p["linhas"]) == 2
    # Vale igual para a linha mantida, que não deixa zero (`saida` vazia).
    p = _posicao(voltou, anteriores=[{**antes[0], "coberto": "2026-12-22"}], atualizado="2026-12-23T12:00:00Z")
    assert p["data"] == "2026-12-23" and p["mantidas"] == [] and len(p["linhas"]) == 2
    p = _posicao(voltou, anteriores=antes, negocios=VENDIDOS, atualizado="2026-12-23T12:00:00Z")
    assert p["data"] == "2026-12-21"
    # Dado da corretora mais velho que a última foto não prova venda.
    p = _posicao(ficou, anteriores=antes, negocios=VENDIDOS, atualizado="2026-12-20T12:00:00Z")
    assert p["data"] == "2026-12-20" and p["encerradas"] == []


def _sumiu(ticker="AAAA3", tipo="stock", **mais):
    return {"asset_id": "a1", "ticker": ticker, "tipo": tipo, "tomado": False, "data": "2026-12-21",
            "quantidade": "100", "valor": "1500.00", "saida": None, "outra": None, **mais}


def _sem_a1(negocios=None, **mais):
    p = _posicao([_papel("BBBB11", 5, 50, data="2026-12-22")], negocios={} if negocios is None else {"a1": negocios},
                 anteriores=[mais.pop("antes", None) or _sumiu()], **mais)
    return [x["codigo"] for x in p["encerradas"]], [(x["quantidade"], x["valor"], x["preco"]) for x in p["mantidas"]]


def _negocios(*pares):
    return [{"data": f"2026-12-{d:02d}", "quantidade": q} for d, q in pares]


def _fotos(*pares):
    return _sumiu(fotos=_negocios(*pares), quantidade=str(pares[-1][1]), valor=str(pares[-1][1] * 15))


MANTIDO, SAIU = ([], [(100, 1500, 15)]), (["AAAA3"], [])


def test_papel_que_some_sem_venda_e_mantido():
    assert _sem_a1() == _sem_a1([]) == MANTIDO
    # O zero gravado antes, sem prova, não vira prova.
    assert _sem_a1(antes=_sumiu(saida="2026-12-22", coberto="2026-12-22")) == MANTIDO
    # Venda antiga ou menor que as cotas não explica a saída.
    assert _sem_a1([{"data": "2026-10-02", "quantidade": -500}]) == MANTIDO
    assert _sem_a1(_negocios((22, -40))) == MANTIDO
    assert _sem_a1(_negocios((22, -100))) == SAIU
    # Título e direito de subscrição somem sem venda.
    assert _sem_a1(antes=_sumiu("CDB1", "fixed_income"))[0] == ["CDB1"]
    assert _sem_a1(antes=_sumiu("AAAA12", "fii"))[0] == ["AAAA12"]
    assert _sem_a1(antes=_sumiu("AAAA11", "etf"))[0] == []


@pytest.mark.parametrize("fotos, negocios, saiu", [
    # A foto ainda mostrava as cotas depois da venda: liquidação.
    ([(17, 100), (21, 100)], [(18, -100)], True),
    # Vendeu e recomprou antes da última foto.
    ([(17, 100), (21, 100)], [(18, -100), (19, 100)], False),
    # Venda em partes, com e sem uma compra no meio.
    ([(17, 100), (20, 40)], [(18, -60), (22, -40)], True),
    ([(16, 100), (21, 50)], [(17, -60), (18, 10), (20, -50)], True),
    # Vendeu 60 de 100, a foto já mostrou 40, e só então o resto sumiu.
    ([(10, 100), (19, 40)], [(15, -60)], False),
    ([(16, 40), (21, 40)], [(16, -60)], False),
    # Comprou dentro da folga e vendeu tudo.
    ([(20, 100)], [(18, 100), (22, -100)], True),
    # Uma foto que ainda não mostrava a compra não basta para fechar o papel.
    ([(18, 50), (21, 150)], [(17, 100), (22, -50)], False),
    # Comprou no dia da foto, que não mostrou a compra, e vendeu só uma parte.
    ([(17, 100), (21, 100)], [(17, 100), (18, -100)], False),
    ([(17, 100), (21, 100)], [(17, 100), (18, -200)], True),
    # O mesmo com a compra de dias antes: a foto anterior mostra que ela faltava.
    ([(15, 100), (17, 100), (21, 100)], [(16, 100), (18, -100)], False),
    # A foto mais velha não tem outra antes dela que tire a dúvida.
    ([(14, 100), (21, 100)], [(13, 100), (18, -100)], False),
    # Recebeu 100 por transferência entre as fotos e vendeu 100: sobram 100.
    ([(17, 100), (21, 100)], [(18, 100), (19, -100)], False),
    # A foto já trazia a compra: a venda total fecha o papel.
    ([(15, 100), (17, 200)], [(17, 100), (18, -200)], True),
    ([(16, 100), (17, 100), (18, 200)], [(17, 100), (19, -200)], True),
])
def test_compras_e_vendas_em_volta_da_ultima_foto(fotos, negocios, saiu):
    encerradas, mantidas = _sem_a1(_negocios(*negocios), antes=_fotos(*fotos))
    assert (bool(encerradas), bool(mantidas)) == (saiu, not saiu)


def test_saida_ja_provada_resiste_a_leitura_que_falha():
    zero = {"saida": "2026-12-22", "coberto": "2026-12-22"}
    antes = [_sumiu(**zero, vendida=True)]
    p = _posicao([_papel("BBBB11", 5, 50, data="2026-12-23")], anteriores=antes)
    assert p["mantidas"] == [] and [x["vendida"] for x in p["encerradas"]] == [True]
    assert _sem_a1(antes=_sumiu(**zero, encerrada=True)) == SAIU
    # Sem ler os negócios, o papel é mantido e o zero antigo fica onde está.
    for negocios, lido in (({}, False), ({"a1": []}, True)):
        p = _posicao([_papel("BBBB11", 5, 50, data="2026-12-23")], anteriores=[_sumiu(**zero)], negocios=negocios)
        assert [m["lido"] for m in p["mantidas"]] == [lido]
    fonte = (PASTA / "index.ts").read_text(encoding="utf-8")
    assert "posicao.mantidas.filter((x: any) => x.lido)" in fonte


def test_foto_mais_nova_da_b3_decide_o_papel_sem_venda():
    def b3(dia, papeis=(), tipos=("stock",)):
        return {"data": f"2026-12-{dia}", "papeis": list(papeis), "tipos": list(tipos)}

    assert _sem_a1(b3=b3(22)) == SAIU
    assert _sem_a1(b3=b3(22, ["a1"])) == ([], [])
    assert _sem_a1(b3=b3(22, ["a9"]), iguais={"a9": ["a1", "a9"]}) == ([], [])
    # Foto da B3 de antes, ou sem nenhuma ação, não diz nada sobre a saída.
    assert _sem_a1(b3=b3(19)) == MANTIDO
    assert _sem_a1(b3=b3(22, ["t1"], ["tesouro"])) == MANTIDO
    # O zero que veio da falta na B3 cede quando ela volta a mostrar o papel; o da venda, não.
    assert _sem_a1(b3=b3(22, ["a1"]), antes=_sumiu(encerrada=True)) == ([], [])
    assert _sem_a1(b3=b3(22, ["a1"]), antes=_sumiu(vendida=True)) == SAIU


def test_papel_que_a_b3_mostra_tira_o_que_a_carga_gravou_no_lugar():
    foto = {"data": "2026-12-22", "papeis": ["a1"], "tipos": ["stock"]}
    fechado = _papel("AAAA3", 0, 0)
    # Mesmo sem mais nada para gravar. Sem ler os negócios, só o zero que veio da B3 sai.
    for negocios, encerrada, apaga in (({"a1": []}, False, True), ({}, True, True), ({}, False, False)):
        p = _posicao([fechado], anteriores=[_sumiu(encerrada=encerrada)], negocios=negocios, b3=foto,
                     atualizado="2026-12-25T10:00:00Z")
        assert p["linhas"] == p["encerradas"] == p["mantidas"] == []
        assert [(x["assetId"], x["dataB3"], x["apagaZero"]) for x in p["cedidas"]] == [("a1", "2026-12-22", apaga)]
    # O aluguel tomado na foto de hoje esconderia a linha da B3: as cotas ficam aqui.
    p = _posicao([_papel("AAAA3", -5, 50, data="2026-12-23")], anteriores=[_sumiu()], b3=foto)
    assert p["cedidas"] == [] and [m["quantidade"] for m in p["mantidas"]] == [100]


def test_negocios_lidos_da_pluggy():
    papeis = _node("return m.papeisAConferir(e)", {
        "investimentos": [{**_papel("AAAA3", 0, 0), "id": "i1", "status": "TOTAL_WITHDRAWAL"},
                          {**_papel("BBBB11", 0, 0), "id": "i2"}, {**_papel("BBBB11", 5, 50), "id": "i3"},
                          {**_papel("CCCC3", 0, 0), "id": "i4"}],
        "ativos": {"AAAA3": "a1", "BBBB11": "b1", "CCCC3": "c1"}, "comCotas": ["a1", "b1"]}, "custodia.mjs")
    assert papeis == [{"id": "i1", "asset_id": "a1"}]
    # Quem ainda deve o papel em aluguel pode ter vendido as cotas.
    fechado = {**_papel("AAAA3", 0, 0), "id": "i1"}
    e = {"investimentos": [fechado, {**_papel("AAAA3", -5, 50), "id": "i5"}], "ativos": {"AAAA3": "a1"}, "comCotas": ["a1"]}
    assert _node("return m.papeisAConferir(e)", e, "custodia.mjs") == [{"id": "i1", "asset_id": "a1"}]
    # O fundo identificado pelo mapa também tem os negócios lidos.
    e = {"investimentos": [{**_papel("11222333000144", 0, 0, "REAL_ESTATE_FUND"), "id": "i6"}],
         "ativos": {}, "mapa": {"11222333000144": "f1"}, "comCotas": ["f1"]}
    assert _node("return m.papeisAConferir(e)", e, "custodia.mjs") == [{"id": "i6", "asset_id": "f1"}]
    assert "papeisAConferir({ investimentos, mapa: c.mapa," in (PASTA / "index.ts").read_text(encoding="utf-8")
    movimentos = [{"id": "1", "type": "BUY", "quantity": 9, "date": "2026-12-01T03:00:00Z"},
                  {"id": "2", "type": "SELL", "quantity": 5, "date": "2026-12-23T03:00:00Z", "tradeDate": "2026-12-21T03:00:00Z"},
                  {"id": "3", "type": "TRANSFER", "movementType": "DEBIT", "quantity": 5, "date": "2026-12-21T03:00:00Z"}]
    assert _node("return m.negociosDe(e)", movimentos, "custodia.mjs") == _negocios((1, 9), (21, -5))
    # Transferência recebida soma cotas: vender só o que já havia não fecha o papel.
    recebida = [{"id": "4", "type": "TRANSFER", "movementType": "CREDIT", "quantity": 100, "date": "2026-12-18T03:00:00Z"},
                {"id": "5", "type": "TRANSFER", "quantity": 7, "date": "2026-12-18T03:00:00Z"},
                {"id": "6", "type": "TAX", "movementType": "CREDIT", "quantity": 3, "date": "2026-12-18T03:00:00Z"}]
    assert _node("return m.negociosDe(e)", recebida, "custodia.mjs") == _negocios((18, 100), (18, 7))


def test_linha_mantida_nao_conta_como_papel_visto():
    """Se contasse, a venda que chega atrasada ficaria velha demais para fechar o papel."""
    fonte = (PASTA / "index.ts").read_text(encoding="utf-8")
    trecho = fonte[fonte.index("const anteriores = "):fonte.index("const posicao = planejarPosicao")]
    assert trecho.count("not like '%-mantida'") == 2
    # No próprio dia em que foi visto, a linha segue como vista.
    assert 'l.mantida && l.vistoEm !== data ? "-mantida"' in fonte


def test_provento_casa_pelo_ticker_base_do_app():
    from core.investimentos import _base_ticker
    from core.mesmo_ativo import CODIGO_NA_B3

    codigos = ["AAAA3", "aaaa3f ", "BBBB11F", "BBBB11", "ABCF", "TREFF", "", *CODIGO_NA_B3, *CODIGO_NA_B3.values()]
    pares = [*((t, None) for t in codigos), ("CFF", "4606422una - Fundo Teste"), ("CFF", None),
             ("CFF", "5082123CA1 - OUTRO"), ("CFF", "9999999XX1 - OUTRO"), ("ABCD11", "FUNDO QUE CITA 4606422UNA - X")]
    assert _node("return e.map(([t, n]) => m.tickerBase(t, n))", pares, "custodia.mjs") == [
        _base_ticker(t, n) for t, n in pares]
    # O app já tem o provento no cadastro do fracionário: não entra de novo.
    p = _proventos([_credito("x", "2026-12-21", 5, "DIVIDENDOS DE CLIENTES AAAA3 S/ 50")],
                   [_linha("d1", "2026-12-21", 5, "AAAA3F", "dividend")])
    assert p["novos"] == [] and len(p["conhecidos"]) == 1
    # Nem quando a B3 o gravou no ticker genérico do fundo, com o código só no nome.
    credito = [_credito("x", "2026-12-21", 5, "RENDIMENTO FUNDO FECHADO BALCAO PIER11 - FUNDO TESTE")]
    for nome, novos in (("4606422UNA - FUNDO TESTE", 0), ("OUTRO FUNDO", 1)):
        p = _proventos(credito, [{**_linha("d1", "2026-12-21", 5, "CFF"), "nome": nome}], ativos={"PIER11": "p1"})
        assert (len(p["novos"]), len(p["conhecidos"])) == (novos, 1 - novos)


def test_valor_ausente_nao_vira_zero_nem_venda():
    antes = [{"asset_id": "a1", "ticker": "AAAA3", "tipo": "stock", "data": "2026-12-19"}]
    p = _posicao([_papel("AAAA3", 10, 100) | {"amount": None, "balance": None}], anteriores=antes)
    assert p["linhas"] == [] and [x["codigo"] for x in p["semValor"]] == ["AAAA3"]
    fonte = (PASTA / "index.ts").read_text(encoding="utf-8")
    assert "foto.length && !posicao.semValor.length" in fonte


def test_creditos_iguais_do_open_finance_somam_nas_telas():
    """O carregador já casou cada crédito uma vez; as consultas não juntam de novo."""
    import sqlite3

    from core import investimentos, irpf_declaracao, proventos
    from core.proventos import SQL_CREDITO_PROPRIO
    for sql in (proventos._SQL_PROVENTOS, investimentos._SQL_EVOLUCAO_DIV,
                investimentos._SQL_RENTAB_PROVENTOS_B3,
                irpf_declaracao._SQL_PROVENTOS.format(base="a.ticker", credito=SQL_CREDITO_PROPRIO)):
        assert SQL_CREDITO_PROPRIO in sql

    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE d (external_id TEXT)")
    con.executemany("INSERT INTO d VALUES (?)", [
        ("b3mov-1",), ("xpcsl-1",), (None,), ("open_finance_x-1",), ("open_finance_x-2",)])
    n = con.execute(f"SELECT COUNT(*) FROM (SELECT ROW_NUMBER() OVER (PARTITION BY {SQL_CREDITO_PROPRIO}) rn"
                    " FROM d) WHERE rn = 1").fetchone()[0]
    assert n == 3  # B3, XP e sem origem são o mesmo pagamento; os dois créditos, dois


def test_migration_nao_traz_nada_pessoal():
    sql = (RAIZ / "supabase_unificado/schema/093_open_finance_custodias.sql").read_text(encoding="utf-8")
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", sql)
    for tabela in ("custodias", "proventos"):
        assert f"ALTER TABLE open_finance.{tabela} ENABLE ROW LEVEL SECURITY" in sql


def test_registro_repetido_entre_paginas_vale_uma_vez():
    texto = "DIVIDENDOS DE CLIENTES AAAA3 S/ 50"
    x, y = _credito("x", "2026-12-21", 5, texto), _credito("y", "2026-12-21", 5, texto)
    p = _proventos([x, y, x])
    # Pagamentos iguais com ids diferentes são dois.
    assert [n["externalId"] for n in p["novos"]] == ["x", "y"] and p["lidos"] == 2
    papel = _papel("AAAA3", 10, 100, id="i1")
    [linha] = _posicao([papel, papel])["linhas"]
    assert (linha["quantidade"], linha["valor"]) == (10, 100)


def test_correcao_so_mexe_na_linha_com_todos_os_numeros_de_antes():
    fonte = (PASTA / "index.ts").read_text(encoding="utf-8")
    trecho = fonte[fonte.index("for (const r of proventos.corrigir)"):fonte.index("update open_finance.proventos\n                set data")]
    for campo in ("d.payment_date =", "d.total_amount =", "d.quantity is not distinct from",
                  "round(d.amount_per_unit, 6) is not distinct from"):
        assert campo in trecho
