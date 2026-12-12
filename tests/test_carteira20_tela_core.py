"""Regras da aba Carteira 20 sem Streamlit (core/carteira20_tela.py).

Tudo em registros sintéticos gravados em ``tmp_path`` com ``c20.anexar``:
tickers ``TCK{i:02d}3``, valores redondos. A tela do Streamlit e a API web
chamam estas mesmas funções; ``test_carteira20_b3_ui.py`` cobre o Streamlit.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest

import core.carteira20 as c20
import core.carteira20_desempenho as cd
import core.carteira20_tela as tela

QUANDO = datetime(2026, 10, 25, 12, 0, tzinfo=c20.FUSO_B3)

PROTOCOLO = {
    "versao_receita": "teste-1",
    "calendario": {"planejado": [
        {"data_formacao": "2026-09-30", "pregao_execucao": "2026-10-26"},
        {"data_formacao": "2027-04-30", "pregao_execucao": "2027-05-03"}]},
    "criterio": {"minimo": "12 meses", "veredito": "24 meses.", "mudanca": "Só por correção"},
    "expectativa": {"resumo": "Excesso modesto", "contra_o_indice": "Sem garantia",
                    "fora_da_amostra": [
                        {"periodo": "2015-2020", "ic": 0.05, "excesso_aa": 0.02, "t": 1.5,
                         "leitura": "Positivo"},
                        {"periodo": "2021-2024", "ic": None, "excesso_aa": "n/d", "t": None,
                         "pior_ano": "2022"}]},
    "medicao": {"comparacoes": {"etf": "Contra o BOVA11", "cdi": "Contra o CDI."},
                "ir": "15% sobre o ganho"},
}


def _carteira(n=c20.N_ACOES):
    return [{"id": f"a{i}", "ticker": f"TCK{i:02d}3", "peso_alvo": round(1 / n, 6),
             "pontuacao": round(1 - i / 100, 3)} for i in range(n)]


def _revisao(**muda):
    corpo = {"data_formacao": "2026-09-30", "pregao_execucao": "2026-10-26",
             "carteira": _carteira(), "universo": {"n": 100}}
    corpo.update(muda)
    return corpo


def _registros(tmp_path, *extras, protocolo=PROTOCOLO):
    caminho = tmp_path / "registro.jsonl"
    c20.anexar("protocolo", protocolo, caminho=caminho, registrado_em=QUANDO - timedelta(days=30))
    for i, (tipo, corpo) in enumerate(extras, start=1):
        c20.anexar(tipo, corpo, caminho=caminho, registrado_em=QUANDO + timedelta(minutes=i))
    return c20.ler(caminho)


def _desempenho(regs, dados_ate="2026-10-30", hash_=None):
    atual = c20.vigente(regs)
    datas = ["2026-10-26", "2026-10-27", "2026-10-28", "2026-10-29", dados_ate]
    return {
        "schema": 2, "pregoes": 4, "dados_ate": dados_ate, "datas": datas,
        "revisao": {"seq": atual["registro"]["seq"], "pregao_execucao": "2026-10-26",
                    "hash": hash_ or atual["registro"]["hash"],
                    "corpo_sha256": cd.impressao_corpo(atual["corpo"])},
        "curvas": {"carteira20": [1000.0, 1010.0, 1020.0, 1030.0, 1050.0],
                   "carteira20_fracoes": [1000.0, 1010.0, 1020.0, 1030.0, 1060.0],
                   "pesos_iguais": [1000.0, 1000.0, 1010.0, 1020.0, 1030.0],
                   "bova11": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0],
                   "cdi": [1000.0, 1001.0, 1002.0, 1003.0, 1004.0]},
        "caixa": {"carteira20": 100.0, "bova11": 50.0}, "cotas_bova11": 4,
        "ativos": [{"id": c["id"], "ticker": c["ticker"],
                    "retorno": 0.05 if i == 0 else -0.01 if i == 1 else 0.0,
                    "peso_atual": 0.05, "quantidade": 0 if i == 0 else 1 if i == 1 else 3,
                    "preco_compra": 10.0} for i, c in enumerate(atual["corpo"]["carteira"])],
        "avisos": ["cdi sem a taxa de 29/10/2026."]}


def _bloco(liquido, aportado=1000.0):
    return {"aportado": aportado, "aportado_real": aportado / 1.01,
            "carteira20": {"liquido": liquido, "caixa": 20.0, "ir_pago": 5.0, "custos": 3.0},
            "pesos_iguais": {"liquido": 1000.0}, "bova11": {"liquido": None},
            "cdi": {"liquido": 1010.0}}


def _medicao(regs, meses=None):
    rv = c20.revisoes(regs)
    return {
        "protocolo": {"hash": regs[0]["hash"]},
        "revisoes": [{"seq": r["registro"]["seq"], "hash": r["registro"]["hash"],
                      "corpo_sha256": cd.impressao_corpo(r["corpo"])} for r in rv],
        "meses": meses if meses is not None else [
            {"fechamento": "2026-11-30", "ipca_fator": 1.01,
             "aportes": _bloco(1010.0), "teorica": _bloco(1020.0)},
            {"fechamento": "2026-12-30", "ipca_fator": None,
             "aportes": _bloco(1515.0, 1500.0), "teorica": _bloco(1030.0)}],
        "posicoes_aportes": [{"ticker": "TCK00", "quantidade": 2, "valor": 40.0}],
        "avisos": ["ipca de dezembro pendente"]}


# -- Formatação -----------------------------------------------------------------

def test_formatadores():
    assert tela.pct(0.1234) == "12,3%"
    assert tela.pct(0.05, sinal=True) == "+5,0%"
    assert tela.pct(None) == "—"
    assert tela.reais(1234.5) == "R$ 1.234,50"
    assert tela.data_br("2026-10-26") == "26/10/2026"
    assert tela.data_br(None) == "—"
    assert tela.data_br("xx") == "inválida (xx)"
    assert tela.momento("ruim") == "inválido (ruim)"
    assert tela.curto("abcdef0123456789") == "abcdef012345…"
    assert tela.frase("Texto. ") == "Texto."
    assert tela.texto_aviso("cdi parado") == "⚠️ Cdi parado."


def test_ler_arquivo_ausente_ou_ilegivel(tmp_path):
    assert tela.ler_arquivo(tmp_path / "nao.json") is None
    ruim = tmp_path / "ruim.json"
    ruim.write_text("{", encoding="utf-8")
    assert tela.ler_arquivo(ruim) is None
    assert tela.ler_registro(tmp_path / "nao.jsonl") is None


# -- A aba inteira, por estado ----------------------------------------------------

def test_sem_registro():
    out = tela.montar(None, None, None, date(2026, 10, 25), {})
    assert out["estado"] == "sem_registro"
    assert out["mensagem"] == tela.TEXTO_SEM_REGISTRO
    assert [lc["codigo"] for lc in out["lacunas"]] == [tela.LACUNA_REGISTRO]


def test_so_protocolo(tmp_path):
    regs = _registros(tmp_path)
    out = tela.montar(regs, None, None, date(2026, 10, 1), {})
    assert out["estado"] == "ok" and out["carteira"] is None
    assert out["cadeia"]["integra"] and out["cadeia"]["texto"].startswith(
        "Cadeia íntegra: 1 registros")
    vigente, proxima, contagem = out["cards"]
    assert (vigente["valor"], vigente["delta"], vigente["ajuda"]) == ("Nenhuma", None, None)
    assert proxima["valor"] == "Formação 30/09/2026"
    assert proxima["delta"] == "Registro antes da abertura de 26/10/2026"
    assert contagem["valor"] == "0"
    assert out["desempenho"]["estado"] == "sem_revisao"
    assert out["medicao"]["estado"] == "vazio"
    assert out["medicao"]["vazio"] == "Nenhum mês fechado ainda."
    assert out["lacunas"] == []


def test_proxima_revisao_atrasada(tmp_path):
    regs = _registros(tmp_path)
    proxima = tela.cards_topo(regs, date(2026, 10, 27))[1]
    assert proxima["delta"] == "ATRASADA: o prazo era a abertura de 26/10/2026"


def test_antes_da_execucao(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    out = tela.montar(regs, None, None, date(2026, 10, 26), {})
    assert out["desempenho"]["estado"] == "antes_da_execucao"
    assert "fechamento de 26/10/2026" in out["desempenho"]["vazio"]
    assert out["medicao"]["vazio"] == ("Nenhum mês fechado ainda: o primeiro fecha em "
                                       "30/11/2026.")
    assert out["cards"][1]["valor"] == "Formação 30/04/2027"
    assert out["lacunas"] == []


def test_desempenho_ausente_e_medicao_pendente_na_ordem(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    out = tela.montar(regs, None, None, date(2026, 12, 10), {})
    assert out["desempenho"]["estado"] == "ausente"
    assert out["medicao"]["estado"] == "pendente"
    assert out["medicao"]["alerta"].startswith("O primeiro mês fechou em 30/11/2026")
    assert [lc["codigo"] for lc in out["lacunas"]] == [
        tela.LACUNA_DESEMPENHO_AUSENTE, tela.LACUNA_MEDICAO_PENDENTE]


def test_desempenho_de_outra_revisao_e_descartado(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    assert tela.desempenho_da_vigente(regs, _desempenho(regs, hash_="0" * 64)) is None
    out = tela.montar(regs, _desempenho(regs, hash_="0" * 64), None, date(2026, 11, 2), {})
    assert out["desempenho"]["estado"] == "ausente"


def test_desempenho_publicado(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    out = tela.montar(regs, _desempenho(regs), None, date(2026, 11, 2), {})
    des = out["desempenho"]
    assert des["estado"] == "publicado" and des["alerta"] is None
    cards = {c["chave"]: c for c in des["cards"]}
    assert cards["carteira20"]["valor"] == "+5,0%"
    assert cards["carteira20"]["delta"] is None
    assert "Inclui R$ 100,00 de troco" in cards["carteira20"]["ajuda"]
    assert cards["bova11"]["delta"] == "Carteira 20 +5,0 p.p."
    assert cards["bova11"]["positivo"] is True
    assert cards["carteira20_fracoes"]["positivo"] is False
    assert "4 cotas inteiras e R$ 50,00" in cards["bova11"]["ajuda"]
    graf = des["grafico"]
    assert graf["marcadores"] is True and len(graf["datas"]) == 5
    assert graf["series"][0]["valores"][-1] == pytest.approx(0.05)
    assert des["legenda"].startswith("4 pregão(ões) desde o fechamento de 26/10/2026")
    assert "R$ 1.000 aplicados" in des["legenda"]
    assert des["avisos"] == ["⚠️ Cdi sem a taxa de 29/10/2026."]


def test_desempenho_parado(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    out = tela.montar(regs, _desempenho(regs), None, date(2026, 11, 5), {})
    assert out["desempenho"]["alerta"].startswith("Dados até 30/10/2026")
    assert [lc["codigo"] for lc in out["lacunas"]] == [tela.LACUNA_DESEMPENHO_PARADO]


def test_desempenho_schema_1_chama_a_curva_de_fracoes(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    des = {**_desempenho(regs), "schema": 1}
    rotulos = [s[1] for s in tela.series(des)]
    assert rotulos[0] == "Carteira 20 em frações"
    assert len(rotulos) == 4
    assert "Publicado antes da compra em ações inteiras" in tela.legenda_desempenho(des, None)


# -- Carteira vigente ---------------------------------------------------------------

def test_cards_ativos(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    cadastro = tela.cadastro_por_ticker([
        {"ticker": "tck00.sa", "nome_empresa": " Alfa Energia SA ", "SETOR": "Energia",
         "SUBSETOR": "nan"},
        {"ticker": "TCK013", "nome_empresa": "Beta SA", "SETOR": "Saúde",
         "SUBSETOR": "Hospitais"}])
    assert cadastro["TCK00"] == {"nome": "Alfa Energia SA", "setor": "Energia"}
    corpo = c20.vigente(regs)["corpo"]
    cards = tela.cards_ativos(corpo, cadastro, _desempenho(regs))
    assert len(cards) == 20 and cards[0]["rank"] == 1
    assert cards[1]["setor"] == "Saúde · Hospitais"
    assert cards[2]["nome"] == "—" and cards[2]["setor"] == "Setor não cadastrado"
    assert cards[0]["logo"].endswith("/TCK003.png")
    m0 = {m["rotulo"]: m for m in cards[0]["metricas"]}
    assert m0["Pontuação"]["valor"] == "1,000"
    assert m0["Peso-alvo"]["valor"] == "5,0%"
    assert m0["Peso em 30/10"]["valor"] == "5,0%"
    assert (m0["Desde a execução"]["valor"], m0["Desde a execução"]["tom"]) == ("+5,0%", "pos")
    assert (m0["Ações compradas"]["valor"], m0["Ações compradas"]["tom"]) == ("0 ações", "nd")
    m1 = {m["rotulo"]: m for m in cards[1]["metricas"]}
    assert m1["Desde a execução"]["tom"] == "neg"
    assert m1["Ações compradas"]["valor"] == "1 ação"
    assert m1["Preço na compra"]["valor"] == "R$ 10,00"
    sem = {m["rotulo"]: m for m in tela.cards_ativos(corpo, {}, None)[0]["metricas"]}
    assert (sem["Peso atual"]["valor"], sem["Peso atual"]["tom"]) == ("aguardando", "nd")


def test_legenda_e_correcao(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    corpo = c20.vigente(regs)["corpo"]
    assert "entre 100 ações líquidas" in tela.legenda_carteira(corpo, None)
    assert "Ações compradas é quantas" in tela.legenda_carteira(corpo, _desempenho(regs))
    assert tela.nota_correcoes(c20.vigente(regs)) is None


# -- Medição mensal -----------------------------------------------------------------

def test_medicao_nominal_e_real(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    med = _medicao(regs)
    assert tela.medicao_do_registro(regs, med) is med
    nominal = tela.linhas_medicao(med, "aportes", False)
    assert list(nominal[0]) == list(tela.COLUNAS_MEDICAO)
    assert nominal[0] == {"Fechamento": "30/11/2026", "Aportado": "R$ 1.000,00",
                          "Carteira 20": "R$ 1.010,00", "Pesos iguais": "R$ 1.000,00",
                          "BOVA11": "—", "CDI": "R$ 1.010,00"}
    real = tela.linhas_medicao(med, "aportes", True)
    assert real[0]["Carteira 20"] == "R$ 1.000,00"
    assert real[1]["Carteira 20"] == "—"  # IPCA não divulgado: nunca o nominal no lugar
    assert tela.ipca_pendente(med)
    assert tela.legenda_medicao(med, "aportes").startswith("Cada valor")
    assert "Os R$ 500 entram" in tela.legenda_medicao(med, "aportes")
    assert "Sem aporte" in tela.legenda_medicao(med, "teorica")
    assert "R$ 20,00 em caixa" in tela.legenda_medicao(med, "aportes")


def test_medicao_de_outro_protocolo_e_descartada(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    med = {**_medicao(regs), "protocolo": {"hash": "0" * 64}}
    assert tela.medicao_do_registro(regs, med) is None


def test_medicao_publicada_no_montar(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    out = tela.montar(regs, None, _medicao(regs), date(2027, 1, 4), {})
    med = out["medicao"]
    assert med["estado"] == "publicada" and med["lacuna"] is None
    assert [c["chave"] for c in med["curvas"]] == ["aportes", "teorica"]
    assert med["curvas"][0]["nominal"]["colunas"] == list(tela.COLUNAS_MEDICAO)
    assert med["curvas"][0]["nominal"]["linhas"][0][2] == "R$ 1.010,00"
    assert med["rotulo_real"] == "Em reais de 26/10/2026 (IPCA)"
    assert med["ipca_pendente"] == tela.TEXTO_IPCA_PENDENTE
    assert med["posicoes"]["titulo"].endswith("aporte de 30/12/2026")
    assert med["posicoes"]["linhas"] == [["TCK00", 2, "R$ 40,00"]]
    assert med["avisos"] == ["⚠️ Ipca de dezembro pendente."]
    assert med["regras"] == ["Contra o ETF: Contra o BOVA11.", "Contra o CDI: Contra o CDI.",
                             "Imposto: 15% sobre o ganho."]


def test_medicao_atrasada(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    med = _medicao(regs, meses=_medicao(regs)["meses"][:1])
    out = tela.montar(regs, None, med, date(2027, 1, 10), {})
    assert out["medicao"]["alerta"] == ("O fechamento de 30/12/2026 ainda não foi medido; "
                                        "a medição publicada vai até 30/11/2026")
    assert [lc["codigo"] for lc in out["lacunas"]] == [
        tela.LACUNA_DESEMPENHO_AUSENTE, tela.LACUNA_MEDICAO_ATRASADA]


# -- Expectativa e histórico ----------------------------------------------------------

def test_expectativa(tmp_path):
    regs = _registros(tmp_path)
    exp = tela.expectativa(regs)
    assert exp["resumo"] == "Expectativa: Excesso modesto."
    assert exp["linhas"][0] == {"Período": "2015-2020", "Rank-IC": "0,050",
                                "Excesso a.a. sobre pesos iguais": "2,00%", "t": "1,50",
                                "Leitura": "Positivo"}
    assert exp["linhas"][1]["Rank-IC"] == "—"
    assert exp["linhas"][1]["Excesso a.a. sobre pesos iguais"] == "n/d"
    assert exp["linhas"][1]["Leitura"] == "2022"
    assert exp["contra_o_indice"] == "Contra o índice: Sem garantia."
    assert exp["criterio"] == ["Mínimo: 12 meses.", "Veredito: 24 meses.",
                               "Mudanças: Só por correção."]
    assert exp["nota_rank_ic"] == tela.NOTA_RANK_IC
    assert tela.linhas_expectativa(regs)[0]["Rank-IC"] == 0.05
    assert tela.expectativa(_registros(tmp_path / "b", protocolo={})) is None
    # Na tela montada a expectativa leva só a tabela, sem a cópia das linhas em dicionário.
    montada = tela.montar(regs, None, None, date(2026, 10, 1), {})["expectativa"]
    assert "linhas" not in montada
    assert montada["tabela"]["colunas"][0] == "Período"
    assert montada["tabela"]["linhas"][0][0] == "2015-2020"


def test_historico(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao(atrasada=True)))
    linhas = tela.linhas_historico(regs)
    assert linhas[0]["Resumo"] == "Receita teste-1 congelada"
    assert linhas[0]["Hash anterior"] == "—"
    assert linhas[1]["Resumo"] == "Formação 30/09/2026 · execução 26/10/2026 · atrasada"
    assert linhas[1]["Registrado em"] == "25/10/2026 12:01"
    out = tela.montar(regs, None, None, date(2026, 10, 1), {})
    assert out["historico"]["colunas"] == list(tela.COLUNAS_HISTORICO)
    assert out["historico"]["linhas"][1][0] == 1


def test_cadeia_quebrada(tmp_path):
    regs = _registros(tmp_path, ("revisao", _revisao()))
    regs[1]["corpo"]["carteira"][0]["ticker"] = "TCK993"
    cad = tela.cadeia(c20.verificar_cadeia(regs))
    assert not cad["integra"] and cad["texto"].startswith("Cadeia QUEBRADA")
    assert any("hash não confere" in e for e in cad["erros"])


def test_montar_e_serializavel(tmp_path):
    import json
    regs = _registros(tmp_path, ("revisao", _revisao()))
    out = tela.montar(regs, _desempenho(regs), _medicao(regs), date(2027, 1, 4), {})
    json.dumps(out, allow_nan=False)
