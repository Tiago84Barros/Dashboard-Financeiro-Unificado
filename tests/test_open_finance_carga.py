"""Carga do Open Finance que roda no Supabase: regras puras, executadas no Node.

Todos os dados são inventados. O repositório é público.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from core.card_categorization import (
    CATEGORY_MAP,
    CATEGORY_TYPE,
    MERCHANT_RULES,
    NOMES_LEGADOS,
    classify,
)
from scripts.gerar_regras_open_finance import DESTINO, conteudo

PASTA = DESTINO.parent
pytestmark = pytest.mark.skipif(
    shutil.which("node") is None and not os.environ.get("CI"), reason="sem Node nesta máquina"
)
CONFIG = {"corte": "2026-11-28", "conferido_ate": None, "dia_corte_fatura": 3, "dia_vencimento": 10, "max_novos": 15}


def _node(corpo: str, entrada, modulo: str = "nucleo.mjs"):
    codigo = (
        f"import * as m from {json.dumps((PASTA / modulo).as_uri())};"
        "import {readFileSync} from 'node:fs';"
        f"const e=JSON.parse(readFileSync(0,'utf8'));const r=await(async()=>{{{corpo}}})();"
        "process.stdout.write(JSON.stringify(r));"
    )
    p = subprocess.run(
        ["node", "--input-type=module", "-e", codigo],
        input=json.dumps(entrada), capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def _plano(corrente=(), cartao=(), linhas=(), vinculos=(), regras=(), corretoras=(), **cfg):
    return _node("return m.planejar(e)", {
        "corrente": list(corrente), "cartao": list(cartao), "linhas": list(linhas),
        "vinculos": list(vinculos), "regrasUsuario": list(regras), "corretoras": list(corretoras),
        "config": {**CONFIG, **cfg},
    })


def _tx(id_, data, valor, desc, tipo="DEBIT", cat="", **meta):
    return {"id": id_, "date": data, "amount": valor, "description": desc, "type": tipo, "category": cat,
            "currencyCode": "BRL", "creditCardMetadata": meta or None}


def _linha(id_, conta, valor, due, desc, pay=None, cat="Mercado", tipo="expense", source="open_banking", parcela=None, **mais):
    return {"id": id_, "conta": conta, "valor": str(valor), "due_date": due, "payment_date": pay,
            "descricao": desc, "categoria": cat, "tipo": tipo, "source": source, "parcela": parcela, **mais}


def _vinc(ext, tid, data, valor, conta="corrente", nome=""):
    return {"external_id": ext, "transaction_id": tid, "conta": conta, "data": data, "valor": str(valor), "nome": nome}


# ── categoria: Python e JavaScript dão a mesma resposta ─────────────────────
def test_regras_geradas_estao_em_dia():
    assert DESTINO.read_text(encoding="utf-8") == conteudo(), "rode scripts/gerar_regras_open_finance.py"


def test_classificacao_igual_nas_duas_linguagens():
    regras = [("loja azul", "Transporte & Combustível"), ("posto", "Transporte & Combustível"),
              ("padaria do zé", "Alimentação"), ("invalida", "Não existe")]
    textos = [k for k, _ in MERCHANT_RULES] + [
        "Loja Azul Centro", "POSTO CENTRAL", "Padaria do Ze", "invalida ltda", "Pag Fatura Boleto",
        "Inclusão de Pagamento", "Estorno Tarifa", "Anuidade Diferenciada", "coisa qualquer", "", "AÇAÍ  da   Praça"]
    brutas = ["", "-", "desconhecida", *CATEGORY_MAP, *NOMES_LEGADOS, *CATEGORY_TYPE]
    casos = [("", t, 10) for t in textos] + [(b, "coisa qualquer", 10) for b in brutas]
    casos += [(b, "auto posto xis", 10) for b in NOMES_LEGADOS] + [("", "coisa qualquer", -5)]
    esperado = [classify(b, t, v, user_rules=regras)[0] for b, t, v in casos]
    obtido = _node("return e.casos.map(([b,t,v])=>m.classificarCartao(b,t,v,e.regras))", {"casos": casos, "regras": regras})
    assert [c for c in zip(casos, esperado, obtido) if c[1] != c[2]] == []


# ── datas ───────────────────────────────────────────────────────────────────
def test_dia_do_brasil_e_vencimento():
    dias = _node("return e.map(m.dia)", ["2026-12-20", "2026-12-20T00:00:00.000Z", "2026-12-20T03:00:00.000Z",
                                         "2026-12-21T01:15:00.000Z", None])
    assert dias == ["2026-12-20"] * 4 + [""]
    venc = _node("return e.map(d=>m.vencimento(d,{dia_corte_fatura:3,dia_vencimento:10}))",
                 ["2026-12-02", "2026-12-03", "2026-12-31"])
    assert venc == ["2026-12-10", "2027-01-10", "2027-01-10"]


# ── casamento ───────────────────────────────────────────────────────────────
def test_o_que_ja_esta_no_app_nao_entra_de_novo():
    p = _plano(
        corrente=[_tx("a", "2026-12-05", -50, "Pix enviado para FULANA")],
        cartao=[_tx("b", "2026-12-06", 30, "LOJA X        CIDADE   BRA")],
        linhas=[_linha("1", "corrente", -50, "2026-12-04", "Diarista", source="manual"),
                _linha("2", "cartao", -30, "2027-01-10", "LOJA X | Compra 06/12/2026 | Parcela Única", pay="2026-12-06")])
    assert p["inserir"] == []
    assert {(v["externalId"], v["transactionId"]) for v in p["vincular"]} == {("a", "1"), ("b", "2")}


def test_dois_iguais_no_mesmo_dia_casam_um_a_um():
    p = _plano(corrente=[_tx("a", "2026-12-05", -9, "Pix enviado para BAR"), _tx("b", "2026-12-05", -9, "Pix enviado para BAR")],
               linhas=[_linha("1", "corrente", -9, "2026-12-05", "Pix enviado para BAR")])
    assert len(p["vincular"]) == 1 and len(p["inserir"]) == 1


def test_automatico_de_outro_dia_e_outra_compra():
    p = _plano(corrente=[_tx("a", "2026-12-05", -9, "Pix enviado para BAR")],
               linhas=[_linha("1", "corrente", -9, "2026-12-04", "Pix enviado para BAR")])
    assert len(p["inserir"]) == 1


def test_parcela_datada_pelo_ciclo_casa_com_a_data_da_compra():
    p = _plano(cartao=[_tx("a", "2026-12-10", 80, "LOJA Y", installmentNumber=2, totalInstallments=4)],
               linhas=[_linha("1", "cartao", -80, "2027-01-10", "LOJA Y | Compra 10/11/2026 | Parcela 2/4",
                              pay="2026-11-10", parcela=2)])
    assert p["inserir"] == [] and p["vincular"][0]["transactionId"] == "1"


def test_segunda_carga_nao_repete_e_apagado_nao_volta():
    p = _plano(corrente=[_tx("a", "2026-12-05", -50, "X"), _tx("b", "2026-12-06", -60, "Y")],
               vinculos=[_vinc("a", "1", "2026-12-05", -50), _vinc("b", None, "2026-12-06", -60)],
               linhas=[_linha("1", "corrente", -50, "2026-12-05", "X")])
    assert not any(p[k] for k in ("inserir", "vincular", "ignorar", "revincular", "atualizar"))


def test_id_trocado_pelo_banco_e_valor_ajustado():
    p = _plano(cartao=[_tx("novo", "2026-12-07", 101, "SITE")],
               vinculos=[_vinc("velho", "1", "2026-12-06", -100, "cartao", "SITE")],
               linhas=[_linha("1", "cartao", -100, "2027-01-10", "SITE | Compra", pay="2026-12-06")])
    assert p["inserir"] == []
    assert p["revincular"] == [{"de": "velho", "para": "novo", "data": "2026-12-07", "nome": "SITE"}]
    assert p["atualizar"] == [{"externalId": "novo", "transactionId": "1", "valor": -101, "data": "2026-12-07",
                               "campos": {"amount": -101, "payment_date": "2026-12-07"}}]


def test_valor_editado_pelo_usuario_nao_e_sobrescrito():
    p = _plano(cartao=[_tx("a", "2026-12-06", 101, "SITE")], vinculos=[_vinc("a", "1", "2026-12-06", -100, "cartao")],
               linhas=[_linha("1", "cartao", -70, "2027-01-10", "SITE", pay="2026-12-06")])
    assert p["atualizar"] == [{"externalId": "a", "transactionId": None, "valor": -101, "data": "2026-12-06", "campos": {}}]


# ── o que não é gasto nem renda ─────────────────────────────────────────────
def test_pagamento_da_fatura_no_cartao_e_ignorado_e_estorno_entra():
    p = _plano(cartao=[_tx("p", "2026-12-04", -900, "Inclusao de Pagamento Ciclo Corrente", "CREDIT"),
                       _tx("q", "2026-12-04", -900, "Pagamento de Fatura Boleto", "CREDIT", "Credit card payment"),
                       _tx("e", "2026-12-04", -98, "Estorno Tarifa", "CREDIT")])
    assert {i["externalId"] for i in p["ignorar"]} == {"p", "q"}
    (e,) = p["inserir"]
    assert (e["valor"], e["tipo"], e["categoria"]) == (98, "transfer", "Créditos e Estornos")


def test_pix_devolvido_se_anula_so_com_a_mesma_pessoa():
    ida = _tx("i", "2026-12-05", -70, "Pix enviado para FULANO DE TAL")
    p = _plano(corrente=[ida, _tx("v", "2026-12-05", 70, "Devol recebida pix c de FULANO DE TAL", "CREDIT")])
    assert p["inserir"] == [] and {i["motivo"] for i in p["ignorar"]} == {"devolvido"}
    p = _plano(corrente=[ida, _tx("v", "2026-12-05", 70, "Devol recebida pix c de OUTRO", "CREDIT")])
    assert len(p["inserir"]) == 2


def test_devolucao_de_quem_so_divide_o_sobrenome_nao_anula():
    ida = _tx("i", "2026-12-05", -70, "Pix enviado para FULANA DE TAL")
    p = _plano(corrente=[ida, _tx("v", "2026-12-06", 70, "Devol recebida pix c de BELTRANO DE TAL", "CREDIT")])
    assert len(p["inserir"]) == 2 and p["ignorar"] == []


def test_pendente_espera_na_conta_e_entra_no_cartao():
    p = _plano(corrente=[{**_tx("a", "2026-12-05", -50, "X"), "status": "PENDING"}],
               cartao=[{**_tx("b", "2026-12-05", 30, "LOJA"), "status": "PENDING"}])
    assert [x["externalId"] for x in p["inserir"]] == ["b"]
    assert p["contagens"]["pendentes"] == 1 and p["ignorar"] == []


def test_gravada_que_o_banco_deixou_de_mandar_e_contada():
    p = _plano(vinculos=[_vinc("a", "1", "2026-12-05", -50, "cartao"), _vinc("b", None, "2026-12-05", -9)],
               linhas=[_linha("1", "cartao", -50, "2027-01-10", "LOJA", pay="2026-12-05")])
    assert p["contagens"]["sumidas"] == 1


_B1, _B2 = ({"id": i, "type": "BANK", "subtype": "CHECKING_ACCOUNT"} for i in ("b1", "b2"))
_POUP = {"id": "p", "type": "BANK", "subtype": "SAVINGS_ACCOUNT"}
_CARTAO = {"id": "c", "type": "CREDIT", "subtype": "CREDIT_CARD"}


@pytest.mark.parametrize(("contas", "config", "esperado"), [
    ([_B1, _POUP, _CARTAO], {}, (None, "b1", "c")),
    ([_B1, _B2, _CARTAO], {}, ("conta_ambigua_corrente", None, "c")),
    ([_B1, _B2, _CARTAO], {"pluggy_corrente": "b2"}, (None, "b2", "c")),
    ([_B1, _CARTAO, {**_CARTAO, "id": "c2"}], {}, ("conta_ambigua_cartao", "b1", None)),
    ([_B1], {"pluggy_cartao": "c"}, ("conta_nao_encontrada_cartao", "b1", None)),
    ([_POUP], {}, ("nenhuma_conta", None, None)),
])
def test_uma_conta_do_banco_para_cada_conta_do_app(contas, config, esperado):
    r = _node("return m.escolherContas(e.contas,e.config)", {"contas": contas, "config": config})
    assert (r["erro"], r["corrente"], r["cartao"]) == esperado


def test_transferencia_propria_aplicacao_e_salario():
    renda = _linha("1", "corrente", 5000, "2026-11-20", "Salário", cat="Salário", tipo="income", source="manual")
    p = _plano(corrente=[
        _tx("s", "2026-12-20", 5000, "PIX RECEBIDO", "CREDIT", "Same person transfer"),
        _tx("t", "2026-12-20", 65, "PIX RECEBIDO", "CREDIT", "Same person transfer"),
        _tx("c", "2026-12-20", -1000, "Aplicação CDB", "DEBIT")], linhas=[renda])
    r = {x["externalId"]: (x["tipo"], x["categoria"]) for x in p["inserir"]}
    assert r == {"s": ("income", "Salário"), "t": ("transfer", "Transferência entre Contas"),
                 "c": ("investment", "Aporte em Investimento")}


# ── transferência para corretora ────────────────────────────────────────────
PROPRIA = "Same person transfer"


def _saida(id_, data, valor, desc="Pix enviado para FULANO DE TAL", cat=PROPRIA):
    return _tx(id_, data, -valor, desc, "DEBIT", cat)


def _entrada(data, valor, cat="Transfers"):
    return _tx(f"e{data}{valor}", data, valor, "Pix recebido de FULANO DE TAL", "CREDIT", cat)


def _corretora(nome, *contas):
    return {"nome": nome, "contas": [list(c) for c in contas]}


def _destinos(corrente, *corretoras):
    return {x["externalId"]: x["descricao"] for x in _plano(corrente=corrente, corretoras=corretoras)["inserir"]
            if (x["tipo"], x["categoria"]) == ("investment", "Aporte em Investimento")}


def test_transferencia_para_corretora_vira_investimento_com_o_nome():
    p = _plano(corrente=[_saida("a", "2026-12-07", 300)], corretoras=[_corretora("Alfa Investimentos", [_entrada("2026-12-07", 300)])])
    (r,) = p["inserir"]
    assert (r["tipo"], r["categoria"], r["descricao"]) == (
        "investment", "Aporte em Investimento", "Transferência para Alfa Investimentos")
    # O vínculo guarda o texto do banco: é ele que reconhece a transação se o id mudar.
    assert r["nome"] == "PIX ENVIADO PARA FULANO DE TAL"
    assert p["contagens"]["para_corretora"] == 1


@pytest.mark.parametrize("entrada", [
    [], [_entrada("2026-12-06", 300)], [_entrada("2026-12-13", 300)], [_entrada("2026-12-07", 300.01)],
    [_entrada("2026-12-07", 300, "Proceeds interests and dividends")], [_saida("x", "2026-12-07", 300)]])
def test_sem_entrada_que_prove_continua_transferencia(entrada):
    (r,) = _plano(corrente=[_saida("a", "2026-12-07", 300)], corretoras=[_corretora("Alfa", entrada)])["inserir"]
    assert (r["tipo"], r["categoria"], r["descricao"]) == (
        "transfer", "Transferência entre Contas", "Pix enviado para FULANO DE TAL")


def test_entrada_depois_do_fim_de_semana_conta():
    assert _destinos([_saida("a", "2026-12-05", 300)], _corretora("Alfa", [_entrada("2026-12-07", 300)])) == {
        "a": "Transferência para Alfa"}


def test_um_credito_prova_uma_saida_so_mesmo_repetido_em_duas_contas():
    saidas = [_saida("a", "2026-12-07", 300), _saida("b", "2026-12-09", 300)]
    digital, extrato = [_entrada("2026-12-07", 300)], [_entrada("2026-12-09", 300)]
    # Uma entrada só, vista em dois dias: a segunda saída foi para outro lugar.
    assert list(_destinos(saidas, _corretora("Alfa", digital, extrato))) == ["a"]
    assert list(_destinos(saidas, _corretora("Alfa", extrato))) == ["b"]
    assert sorted(_destinos(saidas, _corretora("Alfa", digital + extrato, extrato))) == ["a", "b"]


def test_duas_corretoras_e_pagamento_a_terceiro():
    saidas = [_saida("a", "2026-12-07", 300), _saida("b", "2026-12-07", 400),
              _saida("c", "2026-12-07", 500, "Pix enviado para BELTRANA", "Transfer - PIX"),
              _saida("d", "2026-12-07", 600, "TED para BETA CORRETORA", "Transfer - TED")]
    alfa = _corretora("Alfa Investimentos", [_entrada("2026-12-07", 300), _entrada("2026-12-07", 500)])
    beta = _corretora("BETA CCTVM", [_entrada("2026-12-07", 400), _entrada("2026-12-07", 600)])
    assert _destinos(saidas, alfa, beta) == {
        "a": "Transferência para Alfa Investimentos", "b": "Transferência para BETA CCTVM", "d": "Transferência para BETA CCTVM"}


def test_mesmo_valor_repetido_casa_o_maior_numero_de_saidas():
    saidas = [_saida("a", "2026-12-01", 300), _saida("b", "2026-12-05", 300)]
    alfa = _corretora("Alfa", [_entrada("2026-12-05", 300), _entrada("2026-12-07", 300)])
    assert sorted(_destinos(saidas, alfa)) == ["a", "b"]


def test_duas_corretoras_casam_o_maior_numero_de_saidas():
    saidas = [_saida("a", "2026-12-01", 300), _saida("b", "2026-12-05", 300)]
    alfa, beta = _corretora("Alfa", [_entrada("2026-12-05", 300)]), _corretora("Beta", [_entrada("2026-12-07", 300)])
    for ordem in ((alfa, beta), (beta, alfa)):
        assert _destinos(saidas, *ordem) == {"a": "Transferência para Alfa", "b": "Transferência para Beta"}


def test_destino_citado_vale_e_empate_entre_corretoras_fica_sem_destino():
    alfa, beta = (_corretora(n, [_entrada("2026-12-07", 300)]) for n in ("Alfa", "Beta"))
    citada = _saida("a", "2026-12-07", 300, "TED para BETA CORRETORA")
    generica = _saida("b", "2026-12-07", 300)
    for ordem in ((alfa, beta), (beta, alfa)):
        assert _destinos([citada], *ordem) == {"a": "Transferência para Beta"}
        assert _destinos([generica], *ordem) == {}
    # Um crédito só na Beta: fica com a saída que cita a Beta.
    assert list(_destinos([generica, citada], beta)) == ["a"]
    # Citou a Beta, que não respondeu nesta carga: não vai para a Alfa.
    assert _destinos([citada], alfa, _corretora("Beta")) == {}


def test_corretora_de_credito_mais_proximo_e_a_seguinte_para_quem_sobra():
    alfa = _corretora("Alfa", [_entrada("2026-12-05", 300)])
    beta = _corretora("Beta", [_entrada("2026-12-07", 300)])
    saidas = [_saida("a", "2026-12-04", 300), _saida("b", "2026-12-05", 300)]
    for ordem in ((alfa, beta), (beta, alfa)):
        assert _destinos(saidas[1:], *ordem) == {"b": "Transferência para Alfa"}
        assert _destinos(saidas, *ordem) == {"a": "Transferência para Beta", "b": "Transferência para Alfa"}


@pytest.mark.parametrize("desc,cat", [
    ("TARIFA DE TRANSFERENCIA ALFA CORRETORA", "Banking fees"), ("TED ALFA CORRETORA", "Banking fees"),
    ("PAGAMENTO FATURA CARTAO ALFA", "Transfers"), ("Pagamento ALFA", "Credit card payment")])
def test_gasto_que_cita_a_corretora_nao_vira_aporte(desc, cat):
    assert _destinos([_saida("a", "2026-12-07", 30, desc, cat)], _corretora("Alfa", [_entrada("2026-12-07", 30)])) == {}


def test_saida_devolvida_nao_gasta_o_credito_da_corretora():
    corrente = [_saida("a", "2026-12-07", 300), _saida("b", "2026-12-09", 300, "Pix enviado para BELTRANO"),
                _tx("v", "2026-12-09", 300, "Devol recebida pix c de BELTRANO", "CREDIT")]
    alfa = _corretora("Alfa", [_entrada("2026-12-09", 300)])
    assert _destinos(corrente, alfa) == {"a": "Transferência para Alfa"}
    # Na carga seguinte, a devolução já conhecida continua valendo.
    antigas = [_vinc("b", None, "2026-12-09", -300), _vinc("v", None, "2026-12-09", 300)]
    p = _plano(corrente=corrente, corretoras=[alfa], vinculos=antigas)
    assert [x["descricao"] for x in p["inserir"]] == ["Transferência para Alfa"]


@pytest.mark.parametrize("nome,texto,cita", [
    ("Banco Alfa", "TED PARA BANCO TERCEIRO", False), ("Banco Alfa", "TED PARA BANCO ALFA S.A.", True),
    ("Nova Beta Investimentos", "TED PARA NOVA LOJA", False), ("Nova Beta Investimentos", "TED PARA NOVA BETA CTVM", True),
    ("Alfa Investimentos", "TED PARA ALFA CORRETORA", True), ("GAMA INVESTIMENTOS CCTVM S/A", "TED PARA GAMA S/A", True),
    ("Banco do Brasil", "TED PARA LOJA BRASIL", False),
])
def test_so_o_nome_proprio_da_corretora_vale_como_citacao(nome, texto, cita):
    achou = _destinos([_saida("a", "2026-12-07", 300, texto, "Transfer - TED")], _corretora(nome, [_entrada("2026-12-07", 300)]))
    assert achou == ({"a": f"Transferência para {nome}"} if cita else {})


def test_credito_repetido_entre_paginas_vale_uma_vez():
    saidas = [_saida("a", "2026-12-09", 300), _saida("b", "2026-12-09", 300)]
    assert len(_destinos(saidas, _corretora("Alfa", [_entrada("2026-12-09", 300)] * 2))) == 1


@pytest.mark.parametrize("texto,cat", [("TED para ALFA CORRETORA", "Transfer - TED"),
                                       ("APLICACAO ALFA CORRETORA", "Investments"),
                                       ("Pix enviado para FULANO DE TAL", PROPRIA)])
def test_saida_gravada_sem_prova_e_corrigida_na_carga_seguinte(texto, cat):
    saida = _saida("a", "2026-12-07", 300, texto, cat)
    (x,) = _plano(corrente=[saida])["inserir"]
    def segunda(**mais):
        linha = {**_linha("1", "corrente", -300, "2026-12-07", x["descricao"], cat=x["categoria"], tipo=x["tipo"]), **mais}
        return _plano(corrente=[saida], linhas=[linha], vinculos=[_vinc("a", "1", "2026-12-07", -300, nome=x["nome"])],
                      corretoras=[_corretora("Alfa", [_entrada("2026-12-09", 300)])])["reclassificar"]
    (r,) = segunda()
    assert (r["tipo"], r["categoria"], r["descricao"]) == ("investment", "Aporte em Investimento", "Transferência para Alfa")
    assert r["antes"]["tipo"] == x["tipo"]
    for mudou in ({"categoria": "Lazer", "tipo": "expense"}, {"conta": "cartao"}, {"status": "cancelled"}):
        assert segunda(**mudou) == []


def test_carga_trava_as_linhas_antes_de_ler():
    """Sem a trava, a edição feita na tela entre a leitura e a gravação era sobrescrita."""
    fonte = (PASTA / "index.ts").read_text(encoding="utf-8")
    carga = fonte[fonte.index("async function carregar("):fonte.index("async function carregarCustodia(")]
    assert 0 < carga.find("for no key update") < carga.index("const linhas = await tx`")


def test_categoria_do_usuario_igual_a_do_historico_nao_e_desfeita():
    saida = _saida("a", "2026-12-07", 300, "Pix enviado para ALFA", "Transfer - PIX")
    linhas = [_linha("1", "corrente", -300, "2026-12-07", saida["description"]),
              _linha("2", "corrente", -50, "2026-11-20", saida["description"], source="manual")]
    p = _plano(corrente=[saida], linhas=linhas, vinculos=[_vinc("a", "1", "2026-12-07", -300, nome="PIX ENVIADO PARA ALFA")],
               corretoras=[_corretora("Alfa", [_entrada("2026-12-09", 300)])])
    assert p["reclassificar"] == []


def test_aporte_gravado_e_depois_devolvido_segura_o_credito():
    ida = _saida("a", "2026-12-07", 300, "Pix enviado para FULANO DE TAL")
    volta = _tx("v", "2026-12-09", 300, "Devol recebida pix c de FULANO DE TAL", "CREDIT", PROPRIA)
    def outra(tipo, cat, desc):
        p = _plano(corrente=[ida, volta, _saida("b", "2026-12-09", 300, "Pix enviado para BELTRANO")],
                   linhas=[_linha("1", "corrente", -300, "2026-12-07", desc, cat=cat, tipo=tipo)],
                   vinculos=[_vinc("a", "1", "2026-12-07", -300, nome="PIX ENVIADO PARA FULANO DE TAL")],
                   corretoras=[_corretora("Alfa", [_entrada("2026-12-09", 300)])])
        assert p["reclassificar"] == []
        return next(x["tipo"] for x in p["inserir"] if x["externalId"] == "b")
    assert outra("investment", "Aporte em Investimento", "Transferência para Alfa") == "transfer"
    assert outra("transfer", "Transferência entre Contas", ida["description"]) == "investment"


def test_credito_que_provou_um_aporte_nao_serve_para_outra_saida():
    beta = _corretora("Beta", [])
    alfa = _corretora("Alfa", [_entrada("2026-12-09", 300)])
    a, b = _saida("a", "2026-12-07", 300), _saida("b", "2026-12-09", 300)
    gravada = _linha("1", "corrente", -300, "2026-12-07", "Transferência para Alfa", cat="Aporte em Investimento", tipo="investment")
    vinc = [_vinc("a", "1", "2026-12-07", -300, nome="PIX ENVIADO PARA FULANO DE TAL")]
    def tipos(corrente, linha=gravada, vinculos=vinc, corretoras=(beta, alfa), **cfg):
        p = _plano(corrente=corrente, linhas=[linha], vinculos=vinculos, corretoras=corretoras, **cfg)
        return [(x["externalId"], x["tipo"]) for x in p["inserir"]]
    # "b" chegou numa carga posterior e está mais perto do crédito, que já é de "a".
    assert tipos([a, b]) == [("b", "transfer")]
    # Vale também para o lançamento do usuário, para o id trocado pelo banco e
    # para a saída que já saiu da janela lida.
    assert tipos([a, b], {**gravada, "source": "manual", "descricao": "Aporte"}) == [("b", "transfer")]
    assert tipos([{**a, "id": "a2"}, b]) == [("b", "transfer")]
    assert tipos([b], corte="2026-12-08") == [("b", "transfer")]
    # Com um segundo crédito, as duas têm prova.
    dois = _corretora("Alfa", [_entrada("2026-12-09", 300), {**_entrada("2026-12-09", 300), "id": "e2"}])
    assert tipos([a, b], corretoras=(dois,)) == [("b", "investment")]


def test_saida_ja_gravada_e_corrigida_quando_a_corretora_mostra_a_entrada():
    texto = "Pix enviado para FULANO DE TAL"
    def rodar(**mais):
        linha = {**_linha("1", "corrente", -300, "2026-12-07", texto, cat="Transferência entre Contas", tipo="transfer"), **mais}
        return _plano(corrente=[_saida("a", "2026-12-07", 300)], linhas=[linha],
                      vinculos=[_vinc("a", "1", "2026-12-07", -300, nome=texto.upper())],
                      corretoras=[_corretora("Alfa", [_entrada("2026-12-07", 300)])])
    p = rodar()
    assert p["inserir"] == [] and p["contagens"]["reclassificadas"] == 1
    (r,) = p["reclassificar"]
    assert (r["transactionId"], r["tipo"], r["categoria"], r["descricao"]) == (
        "1", "investment", "Aporte em Investimento", "Transferência para Alfa")
    # O banco passou a escrever em minúsculas o que a carga gravou em maiúsculas.
    assert len(rodar(descricao=texto.upper())["reclassificar"]) == 1
    # O que o usuário lançou ou editou fica como está.
    for mais in ({"source": "manual"}, {"descricao": "Empréstimo"}, {"categoria": "Outros"}, {"tipo": "expense"},
                 {"valor": -999}, {"due_date": "2026-12-08"}, {"payment_date": "2026-12-09"}):
        assert rodar(**mais)["reclassificar"] == [], mais


# ── o que entra ─────────────────────────────────────────────────────────────
def test_formato_da_linha_do_cartao():
    p = _plano(cartao=[_tx("a", "2026-12-10", 80, "LOJA Y      CIDADE  BRA", purchaseDate="2026-11-10T03:00:00.000Z",
                           installmentNumber=2, totalInstallments=4)])
    (r,) = p["inserir"]
    assert r["descricao"] == "LOJA Y | Compra 10/11/2026 | Parcela 2/4"
    assert (r["valor"], r["due_date"], r["payment_date"], r["parcela"], r["parcelas"]) == (-80, "2027-01-10", "2026-11-10", 2, 4)
    assert r["categoria"] == "A revisar"


def test_historico_ensina_mas_texto_generico_nao():
    linhas = [_linha("1", "corrente", -10, "2026-11-01", "Pix enviado para FULANA", cat="Despesas Domésticas"),
              _linha("2", "corrente", -10, "2026-11-01", "DEBITO DE CARTAO", cat="Mercado")]
    p = _plano(corrente=[_tx("a", "2026-12-05", -50, "Pix enviado para FULANA •••.123.456-••"),
                         _tx("b", "2026-12-05", -51, "DEBITO DE CARTAO")], linhas=linhas)
    r = {x["externalId"]: x for x in p["inserir"]}
    assert r["a"]["categoria"] == "Despesas Domésticas" and r["a"]["descricao"] == "Pix enviado para FULANA"
    assert r["b"]["categoria"] == "A revisar"


def test_moeda_estrangeira_usa_o_valor_em_reais():
    t = {**_tx("a", "2026-12-05", 10, "SITE"), "currencyCode": "USD", "amountInAccountCurrency": 55.5}
    assert _plano(cartao=[t])["inserir"][0]["valor"] == -55.5
    p = _plano(cartao=[{**t, "amountInAccountCurrency": None}])
    assert p["inserir"] == [] and p["contagens"]["invalidas"] == 1


def test_trava_corte_e_periodo_conferido():
    muitas = [_tx(str(i), "2026-12-05", -i - 1, f"Pix enviado para N{i}") for i in range(16)]
    assert _plano(corrente=muitas)["travado"] is True
    assert _plano(corrente=muitas[:15])["travado"] is False
    p = _plano(corrente=[_tx("v", "2026-11-27", -1, "X"), _tx("c", "2026-12-21", -2, "Y"), _tx("n", "2026-12-22", -3, "Z")],
               conferido_ate="2026-12-21")
    assert [x["externalId"] for x in p["inserir"]] == ["n"]
    assert [(x["externalId"], x["motivo"]) for x in p["ignorar"]] == [("c", "conferido_antes")]


# ── cliente da Pluggy ───────────────────────────────────────────────────────
_CLIENTE = """
const pedidos=[]; const fila=[...e.fila];
const fetch=async(u,i)=>{pedidos.push(u);const [s,b]=fila.shift();return new Response(JSON.stringify(b),{status:s})};
const c=m.clientePluggy({clientId:'x',clientSecret:'segredo-falso',fetch,dormir:async()=>{}});
try{return {r:await c.transacoes('conta','2026-12-01','2026-12-02'),pedidos}}catch(x){return {erro:x.message,pedidos}}
"""


@pytest.mark.parametrize("fila, esperado", [
    ([[200, {"apiKey": "k"}], [503, {}], [200, {"results": [1], "next": "after=z"}], [200, {"results": [2]}]], [1, 2]),
    ([[200, {"apiKey": "k"}], [401, {}], [200, {"apiKey": "k2"}], [200, {"results": [3]}]], [3]),
])
def test_cliente_repete_renova_e_pagina(fila, esperado):
    assert _node(_CLIENTE, {"fila": fila}, "pluggy.mjs")["r"] == esperado


@pytest.mark.parametrize("fila, erro", [
    ([[401, {}]], "pluggy_credencial_recusada"),
    ([[200, {"apiKey": "k"}], [200, {}]], "pluggy_formato"),
    ([[200, {"apiKey": "k"}], [200, {"results": [], "next": "?a"}], [200, {"results": [], "next": "?a"}]], "pluggy_paginacao"),
    ([[200, {"apiKey": "k"}]] + [[500, {}]] * 4, "pluggy_http_500"),
])
def test_cliente_falha_com_codigo_sem_segredo(fila, erro):
    assert _node(_CLIENTE, {"fila": fila}, "pluggy.mjs")["erro"] == erro


def test_migration_nao_traz_dado_pessoal():
    sql = (Path(DESTINO).parents[2] / "schema/092_open_finance_carga.sql").read_text(encoding="utf-8")
    assert "INSERT INTO open_finance.config" not in sql
    assert "ENABLE ROW LEVEL SECURITY" in sql and "REVOKE ALL ON SCHEMA open_finance" in sql


# ── fatura, parcelas, previstos e páginas de contas ─────────────────────────
@pytest.mark.parametrize("data,corte,venc,esperado", [
    ("2026-12-02", 3, 10, "2026-12-10"), ("2026-12-03", 3, 10, "2027-01-10"),
    ("2026-12-24", 25, 5, "2027-01-05"), ("2026-12-25", 25, 5, "2027-02-05"),
])
def test_vencimento_da_fatura(data, corte, venc, esperado):
    r = _node("return m.vencimento(e.d, e.c)", {"d": data, "c": {"dia_corte_fatura": corte, "dia_vencimento": venc}})
    assert r == esperado


def test_grupo_da_parcela_e_o_mesmo_da_fatura_csv():
    from core.controle import _invoice_group_uuid

    casos = [("1234", "LOJA_Y - Açaí  Sul", "2026-11-10", 4), ("", "TAL*LOJA", "2026-02-05", 12), ("1", "X", "2026-01-01", 1)]
    js = _node("return e.map((c)=>m.grupoDaCompra(...c))", casos)
    assert js == [_invoice_group_uuid(f, d, date.fromisoformat(c), n) for f, d, c, n in casos]


def _parcela(id_, data, n, **meta):
    return _tx(id_, data, 80, "LOJA Y      CIDADE  BRA", installmentNumber=n, totalInstallments=4, **meta)


@pytest.mark.parametrize("meta", [{"purchaseDate": "2026-10-10"}, {}])
def test_parcelas_novas_da_mesma_compra_dividem_o_grupo(meta):
    p = _plano(cartao=[_parcela("a", "2026-12-10", 2, **meta), _parcela("b", "2027-01-10", 3, **meta)])
    a, b = p["inserir"]
    assert a["grupo"] and a["grupo"] == b["grupo"]


def test_parcela_entra_no_grupo_que_o_app_ja_tem():
    antiga = _linha("1", "cartao", -80.02, "2026-12-10", "LOJA Y | Compra 10/10/2026", pay="2026-10-10",
                    parcela=1, parcelas=4, grupo="g-antigo")
    p = _plano(cartao=[_parcela("a", "2026-12-10", 2, purchaseDate="2026-10-10"),
                       _parcela("b", "2026-12-11", 2, purchaseDate="2026-10-11")], linhas=[antiga])
    g = {x["externalId"]: x["grupo"] for x in p["inserir"]}
    assert g["a"] == "g-antigo" and g["b"] not in (None, "g-antigo")


@pytest.mark.parametrize("due,desc,baixa", [
    ("2026-12-10", "Conta qualquer", True), ("2026-12-09", "Conta qualquer", True),
    ("2026-12-07", "Escola Azul", True), ("2026-12-07", "Conta qualquer", None), ("2026-12-06", "Escola Azul", None),
])
def test_conta_a_pagar_recebe_baixa_quando_o_banco_lanca(due, desc, baixa):
    prevista = _linha("1", "corrente", -500, due, desc, source="manual", status="pending")
    p = _plano(corrente=[_tx("a", "2026-12-10", -500, "PIX ENVIADO PARA ESCOLA AZUL")], linhas=[prevista])
    assert [x["baixa"] for x in p["vincular"]] == ([True] if baixa else [])
    assert p["contagens"]["baixadas"] == bool(baixa) and len(p["inserir"]) == (0 if baixa else 1)


def test_lancamento_ja_pago_nao_recebe_baixa():
    paga = _linha("1", "corrente", -500, "2026-12-10", "Escola", source="manual", status="settled")
    p = _plano(corrente=[_tx("a", "2026-12-10", -500, "ESCOLA")], linhas=[paga])
    assert p["vincular"][0]["baixa"] is False


def test_contas_le_todas_as_paginas_e_recusa_formato_estranho():
    corpo = """const ok=(x)=>new Response(JSON.stringify(x));
    const api=(contas)=>m.clientePluggy({clientId:"a",clientSecret:"b",dormir:async()=>{},
      fetch:async(u)=>u.endsWith("/auth")?ok({apiKey:"k"}):ok(contas(new URL(u).searchParams.get("page")))});
    const boa=await api((p)=>({results:[{id:"c"+p}],totalPages:2})).contas("i");
    const ruim=await api(()=>({})).contas("i").catch((x)=>x.codigo);
    return [boa.map((c)=>c.id),ruim]"""
    assert _node(corpo, None, "pluggy.mjs") == [["c1", "c2"], "pluggy_formato"]


@pytest.mark.parametrize("conta", ["corrente", "cartao"])
def test_lancamento_cancelado_nao_segura_o_do_banco(conta):
    velha = _linha("1", conta, -80, "2026-12-10", "LOJA Y", pay="2026-12-10", source="manual", status="cancelled")
    p = _plano(**{conta: [_tx("a", "2026-12-10", 80 if conta == "cartao" else -80, "LOJA Y", "DEBIT")]}, linhas=[velha])
    assert not p["vincular"] and len(p["inserir"]) == 1


def test_descricao_do_cartao_e_a_da_fatura_csv():
    from core.cartao_credito import extract_card_final
    from core.controle import _invoice_description

    r = _plano(cartao=[_parcela("a", "2026-12-10", 2, purchaseDate="2026-11-10", cardNumber="**** 1234")])["inserir"][0]
    assert r["descricao"] == _invoice_description("LOJA Y", date(2026, 11, 10), "1234", "2/4")
    assert extract_card_final(r["descricao"]) == "1234"


def test_descricao_cabe_na_coluna():
    p = _plano(corrente=[_tx("b", "2026-12-22", -9, "PIX " + "Z" * 300, "DEBIT")],
               cartao=[_tx("a", "2026-12-10", 80, "L" * 300, "DEBIT", cardNumber="1234")])
    d = {x["externalId"]: x["descricao"] for x in p["inserir"]}
    assert len(d["a"]) == len(d["b"]) == 255
    assert d["a"].endswith("| Compra 10/12/2026 | Cartão 1234 | Parcela Única")


@pytest.mark.parametrize("texto,valor,tipo,categoria", [
    ("IOF sobre resgate", -2, "expense", "Impostos e Taxas"),
    ("IR sobre resgate CDB", -2, "expense", "Impostos e Taxas"),
    ("Rendimento de aplicação", 2, "income", "Outros Rendimentos"),
    ("Aplicação CDB", -2, "investment", "Aporte em Investimento"),
    ("Resgate de CDB", 2, "transfer", "Resgate de Investimento"),
])
def test_imposto_e_rendimento_nao_sao_aporte_nem_resgate(texto, valor, tipo, categoria):
    tx = _tx("a", "2026-12-22", valor, texto, "DEBIT" if valor < 0 else "CREDIT", "Fixed income")
    r = _plano(corrente=[tx])["inserir"][0]
    assert (r["tipo"], r["categoria"]) == (tipo, categoria)


# ── id trocado, data corrigida e final do cartão ────────────────────────────
def test_mesmo_valor_com_outro_nome_nao_e_id_trocado():
    p = _plano(cartao=[_tx("novo", "2026-12-07", 80, "MERCEARIA Z")],
               vinculos=[_vinc("velho", "1", "2026-12-06", -80, "cartao", "HOTEL Y")],
               linhas=[_linha("1", "cartao", -80, "2027-01-10", "HOTEL Y | Compra 06/12/2026", pay="2026-12-06")])
    assert p["revincular"] == [] and [x["externalId"] for x in p["inserir"]] == ["novo"]
    assert p["contagens"]["sumidas"] == 1


def _redatada(**linha):
    base = {"due": "2026-12-10", "pay": "2026-12-02", "desc": "SITE | Compra 02/12/2026 | Parcela Única", **linha}
    return _plano(cartao=[_tx("a", "2026-12-04", 80, "SITE")],
                  vinculos=[_vinc("a", "1", "2026-12-02", -80, "cartao", "SITE")],
                  linhas=[_linha("1", "cartao", -80, base["due"], base["desc"], pay=base["pay"], source=base.get("source", "open_banking"))])


def test_compra_redatada_muda_de_fatura():
    p = _redatada()
    assert p["inserir"] == []
    assert p["atualizar"] == [{"externalId": "a", "transactionId": "1", "valor": -80, "data": "2026-12-04", "campos": {
        "due_date": "2027-01-10", "payment_date": "2026-12-04", "description": "SITE | Compra 04/12/2026 | Parcela Única"}}]


def test_redatada_respeita_o_que_o_usuario_editou():
    assert "due_date" not in _redatada(due="2027-02-10")["atualizar"][0]["campos"]
    manual = _redatada(source="manual")["atualizar"][0]
    assert manual["transactionId"] is None and manual["campos"] == {}


def test_parcela_de_outro_cartao_nao_herda_o_grupo():
    def grupo(final):
        p = _plano(
            cartao=[_tx("n", "2026-12-06", 50, "LOJA P", installmentNumber=2, totalInstallments=4,
                        purchaseDate="2026-11-06", cardNumber="2222")],
            linhas=[_linha("1", "cartao", -50, "2026-12-10", f"LOJA P | Compra 06/11/2026 | Cartão {final} | Parcela 1/4",
                           pay="2026-11-06", parcela=1, parcelas=4, grupo="g-1")])
        return p["inserir"][0]["grupo"]
    assert grupo("2222") == "g-1"
    assert grupo("1111") != "g-1"


def test_final_do_cartao_desempata_compras_iguais():
    linhas = [_linha(i, "cartao", -50, "2027-01-10", f"LOJA P | Compra 06/12/2026 | Cartão {f} | Parcela Única", pay="2026-12-06")
              for i, f in (("1", "1111"), ("2", "2222"))]
    p = _plano(cartao=[_tx("n", "2026-12-06", 50, "LOJA P", cardNumber="2222")], linhas=linhas)
    assert [v["transactionId"] for v in p["vincular"]] == ["2"]


def test_resumo_da_conexao_traz_o_pior_estado_e_o_primeiro_vencimento():
    r = _node("return [m.resumoConexao(e), m.resumoConexao([{}]), m.resumoConexao([])]", [
        {"status": "UPDATED", "consentExpiresAt": "2027-05-01T00:00:00Z"},
        {"status": "LOGIN_ERROR", "consentExpiresAt": "2027-02-01T00:00:00Z"},
    ], "pluggy.mjs")
    vazio = {"status": None, "consentimento_ate": None}
    assert r == [{"status": "LOGIN_ERROR", "consentimento_ate": "2027-02-01T00:00:00Z"}, vazio, vazio]


@pytest.mark.parametrize("estados, pior", [
    (["UPDATING", "LOGIN_ERROR"], "LOGIN_ERROR"),
    (["LOGIN_ERROR", "UPDATING"], "LOGIN_ERROR"),
    (["OUTDATED", "WAITING_USER_INPUT"], "WAITING_USER_INPUT"),
    (["UPDATING", "OUTDATED"], "OUTDATED"),
    (["UPDATED", "UPDATING"], "UPDATING"),
    (["UPDATED", "UPDATED"], "UPDATED"),
])
def test_conexao_parada_nao_some_atras_de_outra_atualizando(estados, pior):
    r = _node("return m.resumoConexao(e)", [{"status": s} for s in estados], "pluggy.mjs")
    assert r["status"] == pior
