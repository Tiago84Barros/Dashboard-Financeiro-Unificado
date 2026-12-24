"""Fichas do IRPF a partir da apuração (core/irpf_declaracao.py).

Dados sintéticos: nenhum valor aqui vem de carteira real.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from core.ir_renda_variavel import _classe_fiscal, apurar, tipo_fiscal
from core.irpf_declaracao import (
    _discriminacao_rf,
    _limpar,
    bens_posicao_consolidada,
    bens_renda_variavel,
    ficha_fii,
    ficha_renda_variavel,
    montar,
    rendimentos,
)

HOJE = date(2026, 9, 24)
CORTES = ("2024-12-31", "2025-12-31")
EMISSORES = {
    "PETR4": ["33.000.167/0001-01", "PETROLEO BRASILEIRO S.A. PETROBRAS"],
    "SAPR11": ["76.484.013/0001-45", "CIA SANEAMENTO DO PARANA - SANEPAR"],
    "ITUB4": ["60.872.504/0001-23", "ITAU UNIBANCO HOLDING S.A."],
}
MERCADO = {"HGLG11": ("11.728.688/0001-47", "CSHG LOGISTICA FII")}


def tx(dia, ticker, lado, qtd, preco, classe="stock", fees=0):
    return {"transaction_date": date.fromisoformat(dia), "ticker": ticker,
            "classe": classe, "type": lado, "quantity": qtd,
            "unit_price": preco, "fees": fees}


def ap(transacoes):
    return apurar(transacoes, hoje=HOJE, cortes=CORTES)


def prov(dia, ticker, tipo, valor, nome=None):
    return {"data": date.fromisoformat(dia), "ticker": ticker, "tipo": tipo,
            "valor": valor, "nome": nome}


# ── Renda variável ───────────────────────────────────────────────────────────

def test_ficha_rv_tem_12_meses_em_centavos_e_repete_o_prejuizo():
    r = ap([tx("2025-01-10", "PETR4", "buy", 3000, 10),
            tx("2025-03-10", "PETR4", "sell", 3000, 9)])       # -3.000 em 27.000 vendidos
    f = ficha_renda_variavel(r, 2025)
    assert [m["rotulo"] for m in f][:3] == ["JAN", "FEV", "MAR"] and len(f) == 12
    mar = f[2]["comum"]
    assert mar["mercado_vista_acoes"] == Decimal("-3000.00")
    assert mar["prejuizo_compensar"] == Decimal("3000.00")
    assert mar["aliquota"] == Decimal("0.15")
    # Mês sem operação carrega o prejuízo, como o programa
    assert f[3]["comum"]["resultado_negativo_anterior"] == Decimal("3000.00")
    assert f[11]["comum"]["prejuizo_compensar"] == Decimal("3000.00")
    # Nada de 0E-24: tudo com duas casas
    assert all(str(v).count(".") <= 1 and "E" not in str(v)
               for m in f for v in m["consolidacao"].values())
    # IRRF de 0,005% sobre 27.000 = 1,35 sem imposto para abater -> Pago/Retido 03
    assert f[2]["consolidacao"]["irrf_lei_mes"] == Decimal("1.35")
    d = montar(r, 2025, [], [], EMISSORES, MERCADO, set())
    assert d["pago_retido"]["codigo"] == "03"
    assert d["pago_retido"]["valor"] == Decimal("1.35")


def test_ganho_isento_vai_para_isentos_20_e_nao_para_a_ficha():
    r = ap([tx("2025-01-10", "PETR4", "buy", 1000, 10),
            tx("2025-02-10", "PETR4", "sell", 1000, 15)])
    d = montar(r, 2025, [], [], EMISSORES, MERCADO, set())
    assert d["renda_variavel"][1]["comum"]["mercado_vista_acoes"] == Decimal("0.00")
    assert d["isentos"]["acoes_ate_20mil"]["valor"] == Decimal("5000.00")
    assert d["isentos"]["acoes_ate_20mil"]["codigo"] == "20"


def test_ficha_fii_carrega_o_prejuizo_para_o_mes_seguinte():
    r = ap([tx("2025-01-10", "HGLG11", "buy", 100, 160, classe="reit"),
            tx("2025-04-10", "HGLG11", "sell", 100, 150, classe="reit")])
    f = ficha_fii(r, 2025)
    assert f[3]["linhas"]["resultado_liquido"] == Decimal("-1000.00")
    assert f[4]["linhas"]["resultado_negativo_anterior"] == Decimal("1000.00")
    assert f[3]["linhas"]["aliquota"] == Decimal("0.20")


# ── Rendimentos ──────────────────────────────────────────────────────────────

def test_rendimentos_por_ficha_e_fonte_pagadora():
    ps = [
        prov("2025-03-01", "PETR4", "dividend", 100),
        prov("2025-06-01", "PETR3", "dividend", 50),      # mesma empresa, outro código
        prov("2025-03-01", "ITUB4", "jcp", 85),
        prov("2025-05-15", "HGLG11", "reit_income", 110),
        prov("2025-05-15", "SAPR11", "reit_income", 40),   # unit: termina em 11, não é FII
        prov("2025-08-01", "4606422UNA", "other", 300,
             nome="4606422UNA - PATRIA INFRAESTRUTURA FUNDO DE INV EM PARTICIPACOES"),
        prov("2025-09-01", "HGLG11", "amortization", 20),
        prov("2024-12-30", "PETR4", "dividend", 999),      # outro ano
    ]
    r = rendimentos(ps, 2025, EMISSORES, MERCADO, set())
    div = r["dividendos"]["linhas"]
    assert len(div) == 1 and div[0]["valor"] == Decimal("150.00")
    assert div[0]["cnpj"] == "33.000.167/0001-01" and div[0]["tickers"] == ["PETR3", "PETR4"]
    assert r["jcp"]["total"] == Decimal("85.00")
    assert r["fii"]["linhas"][0]["cnpj"] == "11.728.688/0001-47"
    assert r["fii"]["total"] == Decimal("110.00")
    assert r["fip_ie"]["total"] == Decimal("300.00")
    assert r["fip_ie"]["linhas"][0]["nome"].startswith("PATRIA INFRAESTRUTURA")
    # "Rendimento" de ação não se adivinha
    assert [(x["tickers"], x["tipo"]) for x in r["a_classificar"]["linhas"]] == [
        (["SAPR11"], "reit_income")]
    assert r["fora"] == [{"ticker": "HGLG11", "tipo": "amortization", "valor": Decimal("20.00")}]


# ── Bens e Direitos ──────────────────────────────────────────────────────────

def test_bens_renda_variavel_custo_medio_e_vendido_no_ano():
    r = ap([tx("2024-05-10", "PETR4", "buy", 100, 30),
            tx("2025-02-10", "PETR4", "sell", 100, 35),
            tx("2025-03-10", "SAPR11", "buy", 10, 25)])
    bens = {b["ticker"]: b for b in bens_renda_variavel(r["fotos"], 2025, EMISSORES, MERCADO)}
    assert (bens["PETR4"]["grupo"], bens["PETR4"]["codigo"]) == ("03", "01")
    assert bens["PETR4"]["situacao_anterior"] == Decimal("3000.00")
    assert bens["PETR4"]["situacao_atual"] == Decimal("0.00")
    assert bens["SAPR11"]["situacao_atual"] == Decimal("250.00")
    assert "COM O TOTAL DE 10 ACOES" in bens["SAPR11"]["discriminacao"]
    assert bens["SAPR11"]["cnpj"] == "76.484.013/0001-45"


def test_conferencia_de_custodia_troca_de_codigo_e_ausencia():
    r = ap([tx("2024-05-10", "VELH3", "buy", 30, 10),
            tx("2024-05-10", "NOVO3", "buy", 5, 10),
            tx("2024-05-10", "SUMI3", "buy", 7, 10)])
    pos = [{"data": date(2025, 12, 31), "ticker": "NOVO3", "nome": "", "tipo": "stock",
            "quantidade": 35, "investido": 0, "instituicao": ""}]
    d = montar(r, 2025, [], pos, {}, {}, set())
    assert d["custodia_maior"] == [{"ticker": "NOVO3", "custodia": 35, "apurado": Decimal("5"),
                                    "troca_de_codigo": "VELH3"}]
    assert [c["ticker"] for c in d["custodia_menor"]] == ["SUMI3"]


def test_custodia_que_bate_tira_a_marca_de_sem_custo():
    # Venda sem custo em 2023, recompra em 2024: a foto de 2025 tem custo
    r = ap([tx("2023-03-10", "PETR4", "sell", 50, 30),
            tx("2024-05-10", "PETR4", "buy", 20, 30)])
    pos = [{"data": date(2025, 12, 31), "ticker": "PETR4", "nome": "", "tipo": "stock",
            "quantidade": 20, "investido": 0, "instituicao": ""}]
    sem = montar(r, 2025, [], [], EMISSORES, {}, set())
    com = montar(r, 2025, [], pos, EMISSORES, {}, set())
    assert sem["bens"][0]["sem_custo"] is True
    assert com["bens"][0]["sem_custo"] is False


def test_renda_fixa_pela_posicao_consolidada():
    pos = [
        {"data": date(2025, 12, 31), "ticker": "TIPCA2035", "nome": "Tesouro IPCA+ 2035",
         "tipo": "fixed_income", "quantidade": Decimal("1.5"), "investido": 4000,
         "instituicao": "XP INVESTIMENTOS CCTVM S/A"},
        {"data": date(2025, 12, 31), "ticker": "CDBXYZ", "nome": "CDB � BANCO PETRO S/A",
         "tipo": "fixed_income", "quantidade": 1, "investido": 1000, "instituicao": "XP"},
    ]
    emissores = {"BPET3": ["11.111.111/0001-11", "BANCO PETRO S.A."]}
    bens = {b["ticker"]: b for b in bens_posicao_consolidada(pos, 2025, emissores)}
    assert bens["TIPCA2035"]["discriminacao"] == "NTN-B PRINCIPAL 15/05/2035"
    assert bens["TIPCA2035"]["cnpj"] == "02.332.886/0001-04"
    assert (bens["TIPCA2035"]["grupo"], bens["TIPCA2035"]["codigo"]) == ("04", "02")
    assert bens["CDBXYZ"]["cnpj"] == "11.111.111/0001-11"
    assert bens["CDBXYZ"]["situacao_anterior"] == Decimal("0.00")


def test_limpar_e_discriminacao():
    assert _limpar("CDB � BANCO BMG S/A") == "CDB - BANCO BMG S/A"
    assert _limpar("Ações  Ordinárias") == "ACOES ORDINARIAS"
    assert _discriminacao_rf("TPRE2027", "") == "LTN 01/01/2027"
    assert _discriminacao_rf("TSELIC2029", "") == "LFT 01/03/2029"


# ── Classificação fiscal ─────────────────────────────────────────────────────

def test_codigo_fora_da_b3_nao_e_renda_variavel():
    assert tipo_fiscal("CDB123GD5SV", "stock") is None
    assert tipo_fiscal("PETR4", "stock") == "acao"


def test_classe_fiscal_unit_e_etf():
    assert _classe_fiscal("SAPR11", "reit", set(), {"SAPR11"}) == "stock"
    assert _classe_fiscal("BOVA11", "stock", {"BOVA11"}, set()) == "etf"
    assert _classe_fiscal("HGLG11", "reit", set(), {"SAPR11"}) == "reit"


def test_publicar_cnpj_emissores_monta_do_fca_e_do_cadastro():
    from scripts.publicar_cnpj_emissores import formatar_cnpj
    from scripts.publicar_cnpj_emissores import montar as montar_cnpj
    from tests.test_cvm_cadastro import _CAD, _FCA

    out = montar_cnpj(_CAD, {2026: _FCA})
    assert out["PETR4"] == ["33.000.167/0001-01", "PETROLEO BRASILEIRO S.A. PETROBRAS"]
    assert set(out) == {"PETR3", "PETR4", "ITUB4"}
    assert formatar_cnpj("191") == "00.000.000/0001-91"


# ── Tela ─────────────────────────────────────────────────────────────────────

def _insumos(transacoes, proventos=(), posicoes=()):
    return {"apuracao": apurar(transacoes, hoje=date.today(),
                               cortes=tuple(f"{a}-12-31" for a in range(2023, date.today().year + 1))),
            "transacoes": transacoes, "eventos": [], "proventos": list(proventos),
            "posicoes": list(posicoes), "emissores": EMISSORES, "mercado": MERCADO,
            "etfs": set(), "nomes_fii": {}, "falhas": []}


def test_tela_monta_as_fichas_com_os_rotulos_do_programa(monkeypatch):
    import views.ir_renda_variavel as tela

    ano = date.today().year - 1
    ins = _insumos([tx(f"{ano}-01-10", "PETR4", "buy", 3000, 10),
                    tx(f"{ano}-03-10", "PETR4", "sell", 3000, 12)],
                   [prov(f"{ano}-05-01", "SAPR11", "reit_income", 40)])
    monkeypatch.setattr(tela, "_dados", lambda: ins)
    tela.render()

    d = montar(ins["apuracao"], ano, ins["proventos"], [], EMISSORES, MERCADO, set())
    t = tela.ficha_rv_tabelas(d["renda_variavel"])
    linhas = list(t["comum"]["Linha da ficha"])
    assert linhas[0] == "✍️ Mercado à vista – ações"
    assert "Resultado negativo até o mês anterior (✍️ só em JAN)" in linhas
    assert t["comum"].loc[0, "MAR"] == "6.000,00"
    assert t["comum"].loc[5, "MAR"] == "15%"
    assert "✍️ Imposto pago" in list(t["consolidacao"]["Linha da ficha"])
    conferir = tela._conferencias(d)
    assert any("SAPR11" in c and "Rendimento" in c for c in conferir)
    # Comprado e vendido no mesmo ano: zero nas duas datas, nada a declarar em Bens
    assert d["bens"] == [] and tela.tabela_bens(d["bens"], ano).empty


# ── Revisão: o que o app não sabe fica sem número ────────────────────────────

def test_darf_calculado_nao_vira_imposto_pago():
    import views.ir_renda_variavel as tela

    r = ap([tx("2025-01-10", "PETR4", "buy", 3000, 10),
            tx("2025-03-10", "PETR4", "sell", 3000, 12)])     # 36.000 vendidos, +6.000
    d = montar(r, 2025, [], [], EMISSORES, MERCADO, set())
    mar = d["renda_variavel"][2]
    assert mar["consolidacao"]["imposto_pago"] is None
    assert mar["darf_calculado"] == mar["consolidacao"]["imposto_a_pagar"] > 0
    assert d["outras_informacoes"]["imposto_pago"] is None
    assert d["outras_informacoes"]["darf_calculado"] == mar["darf_calculado"]
    t = tela.ficha_rv_tabelas(d["renda_variavel"])["consolidacao"]
    pago = t[t["Linha da ficha"] == "✍️ Imposto pago"].iloc[0]
    assert pago["MAR"] == f"confirmar: DARF {tela._n(mar['darf_calculado'])}"
    assert pago["ABR"] == "—"
    assert any("MAR" in c and "não sabe se foi pago" in c for c in tela._conferencias(d))


def test_pago_retido_e_estimado():
    r = ap([tx("2025-01-10", "PETR4", "buy", 3000, 10),
            tx("2025-03-10", "PETR4", "sell", 3000, 9)])
    pr = montar(r, 2025, [], [], EMISSORES, MERCADO, set())["pago_retido"]
    assert pr["estimado"] is True and pr["conferir"] is True


def _pos(dia, ticker, investido, fonte=None, ativo=None, tipo="tesouro", qtd=1, nome=""):
    return {"data": date.fromisoformat(dia), "ticker": ticker, "nome": nome, "tipo": tipo,
            "quantidade": qtd, "investido": investido, "instituicao": "XP", "fonte": fonte,
            "ativo": ativo or ticker}


def test_posicao_de_cada_fonte_na_sua_ultima_data():
    from core.irpf_declaracao import _ultimo_ate

    pos = [
        # Tesouro só no extrato do Tesouro Direto, de 30/12
        _pos("2025-12-30", "TIPCA2035", 4000, "tesouro_direto"),
        # Consolidado de 31/12 sem o Tesouro, mas com um CDB
        _pos("2025-12-31", "CDBXYZ", 1000, "xp_consolidado", tipo="fixed_income"),
        # Mesmo ativo, mesma data, duas origens: vence a de maior autoridade
        _pos("2025-12-31", "TPRE2027", 900, "xp_consolidado"),
        _pos("2025-12-31", "TPRE2027", 950, "b3_posicao_detalhada"),
        # Data antiga da mesma fonte não volta
        _pos("2025-12-15", "CDBVELHO", 500, "xp_consolidado", tipo="fixed_income"),
    ]
    vigentes = {(p["ticker"], p["fonte"]) for p in _ultimo_ate(pos, "2025-12-31")}
    assert vigentes == {("TIPCA2035", "tesouro_direto"), ("CDBXYZ", "xp_consolidado"),
                        ("TPRE2027", "b3_posicao_detalhada")}


def test_prioridade_de_fonte_igual_a_da_carteira():
    import re

    from core.investimentos import _SQL_POSICOES_SNAPSHOT
    from core.irpf_declaracao import PRIORIDADE_FONTE

    case = dict((f, int(n)) for f, n in
                re.findall(r"WHEN '(\w+)' THEN (\d+)", _SQL_POSICOES_SNAPSHOT))
    assert PRIORIDADE_FONTE == case


def test_fundo_sem_participacoes_nao_vira_fip():
    pos = [_pos("2025-12-31", "FUNDORF", 2000, tipo="fundo_rf",
                nome="CFF XYZ FUNDO DE INVESTIMENTO RENDA FIXA"),
           _pos("2025-12-31", "FIPABC", 3000, tipo="fundo_rf",
                nome="ABC FUNDO DE INV EM PARTICIPACOES MULTIESTRATEGIA"),
           _pos("2025-12-31", "FIPIE", 3000, tipo="fundo_rf",
                nome="PATRIA INFRAESTRUTURA FUNDO DE INV EM PARTICIPACOES")]
    bens = {b["ticker"]: b for b in bens_posicao_consolidada(pos, 2025, {})}
    assert bens["FUNDORF"]["tipo"] == "fundo" and bens["FUNDORF"]["codigo"] is None
    assert bens["FUNDORF"]["conferir"] is True
    assert bens["FIPABC"]["tipo"] == "fip"
    assert bens["FIPIE"]["tipo"] == "fip_ie"


def test_investido_desconhecido_fica_sem_valor():
    import views.ir_renda_variavel as tela

    pos = [_pos("2025-12-31", "CDBXYZ", None, tipo="fixed_income")]
    d = montar(ap([]), 2025, [], pos, EMISSORES, MERCADO, set())
    b = d["bens"][0]
    assert b["situacao_atual"] is None and b["situacao_anterior"] == Decimal("0.00")
    linha = tela.tabela_bens(d["bens"], 2025).iloc[0]
    assert "—" in linha.astype(str).tolist()
    assert "custo não informado" in linha["Observação"]
    assert any("CDBXYZ" in c and "valor investido" in c for c in tela._conferencias(d))


def test_tesouro_da_b3_entra_em_bens():
    pos = [_pos("2025-12-31", "TIPCA2035", 4000, "b3_posicao_detalhada", tipo="tesouro")]
    d = montar(ap([]), 2025, [], pos, EMISSORES, MERCADO, set())
    assert [(b["ticker"], b["situacao_atual"]) for b in d["bens"]] == [
        ("TIPCA2035", Decimal("4000.00"))]


def test_anos_so_com_posicao_e_desde_o_minimo():
    from core.irpf_declaracao import ANO_MINIMO, anos_disponiveis

    pos = [_pos("2025-12-31", "TIPCA2035", 4000), _pos("2023-12-29", "TIPCA2035", 3000)]
    assert anos_disponiveis(ap([]), [], pos) == [2025]
    assert ANO_MINIMO == 2025


def test_amortizacao_e_marcada_no_bem_sem_mexer_no_custo():
    import views.ir_renda_variavel as tela

    r = ap([tx("2024-05-10", "HGLG11", "buy", 10, 160, classe="reit")])
    ps = [prov("2025-06-01", "HGLG11", "amortization", 30),
          prov("2026-02-01", "HGLG11", "amortization", 99)]      # depois do corte
    d = montar(r, 2025, ps, [], EMISSORES, MERCADO, set())
    b = d["bens"][0]
    assert b["amortizacao"] == Decimal("30.00")
    assert b["situacao_atual"] == Decimal("1600.00")
    assert "amortização" in tela.tabela_bens(d["bens"], 2025).iloc[0]["Observação"]
    assert any("HGLG11" in c and "amortização" in c for c in tela._conferencias(d))


def test_cnpj_faltante_conferido_tambem_fora_da_bolsa():
    import views.ir_renda_variavel as tela

    pos = [_pos("2025-12-31", "CDBDESCONHECIDO", 1000, tipo="fixed_income",
                nome="CDB BANCO QUE NAO EXISTE S/A")]
    d = montar(ap([]), 2025, [], pos, {}, {}, set())
    assert d["bens"][0]["cnpj"] is None
    assert any("CDBDESCONHECIDO" in c and "posição da corretora" in c
               for c in tela._conferencias(d))


def test_fip_ie_rotulado_dividendo_vai_para_fip_ie():
    ps = [prov("2025-08-01", "4606422UNA", "dividend", 300,
               nome="4606422UNA - PATRIA INFRAESTRUTURA FUNDO DE INV EM PARTICIPACOES")]
    r = rendimentos(ps, 2025, EMISSORES, MERCADO, set())
    assert r["fip_ie"]["total"] == Decimal("300.00")
    assert r["dividendos"]["total"] == Decimal("0.00")


def test_foto_do_open_finance_entra_com_o_custo_do_extrato():
    from core.irpf_declaracao import _ultimo_ate, completar_open_finance

    def dezembro(*posicoes):
        return {p["ticker"]: p for p in _ultimo_ate(completar_open_finance(list(posicoes)), "2026-12-31")}

    banco = {"fonte": "open_finance_rico", "investido": None}
    # Mesma quantidade: duas contas do extrato somam, e a leitura sem custo é pulada.
    p = dezembro(
        _pos("2026-12-10", "TIPCA2035", 1000, "xp_consolidado", qtd=1, nome="Tesouro"),
        _pos("2026-12-10", "TIPCA2035", 2000, "xp_consolidado", qtd=2, nome="Tesouro"),
        _pos("2026-12-19", "TIPCA2035", None, "b3_posicao", qtd=3, nome="Tesouro"),
        _pos("2026-12-22", "TIPCA2035", qtd=3, tipo="fixed_income", **banco))["TIPCA2035"]
    assert (p["fonte"], p["investido"], p["tipo"], p["nome"]) == (
        "open_finance_rico", 3000, "tesouro", "Tesouro")
    # Outra quantidade, mesmo que uma leitura mais velha bata: custo a informar.
    p = dezembro(
        _pos("2026-12-01", "TIPCA2035", 1000, "b3_posicao_detalhada", qtd=3),
        _pos("2026-12-19", "TIPCA2035", 1500, "b3_posicao_detalhada", qtd=4),
        _pos("2026-12-22", "TIPCA2035", qtd=3, **banco))
    assert p["TIPCA2035"]["investido"] is None
    # Extrato posterior à foto não a completa, e vence por ser mais novo.
    p = dezembro(_pos("2026-12-22", "TIPCA2035", qtd=3, **banco),
                 _pos("2026-12-31", "TIPCA2035", 900, "xp_consolidado", qtd=3))
    assert p["TIPCA2035"]["fonte"] == "xp_consolidado"
    # Zerado na corretora: foi vendido, e a foto antiga não volta.
    assert dezembro(_pos("2026-12-19", "TIPCA2035", 1000, "b3_posicao_detalhada", qtd=3),
                    _pos("2026-12-22", "TIPCA2035", qtd=0, **banco)) == {}


def test_custo_vem_do_extrato_de_novembro_e_nao_do_dezembro_anterior():
    from core.irpf_declaracao import posicoes_de_dezembro

    pos = posicoes_de_dezembro([
        _pos("2025-12-31", "TIPCA2035", 1000, "xp_consolidado", qtd=3),
        _pos("2026-11-30", "TIPCA2035", 2000, "xp_consolidado", qtd=3),
        _pos("2026-12-22", "TIPCA2035", None, "open_finance_rico", qtd=3)])
    # Novembro dá o custo, mas não é foto de 31/12.
    assert [(str(p["data"]), p["investido"]) for p in pos] == [("2025-12-31", 1000), ("2026-12-22", 2000)]


def test_fip_com_dois_codigos_sai_uma_vez_como_fip():
    from core.irpf_declaracao import _posicao, completar_open_finance

    pos = completar_open_finance([_posicao(tuple(p.values())) for p in (
        _pos("2025-12-31", "4606422UNA", 300, "xp_consolidado", ativo="b3", tipo="fundo_rf", qtd=3,
             nome="FUNDO DE INVESTIMENTO EM PARTICIPACOES EM INFRAESTRUTURA"),
        _pos("2026-12-19", "4606422UNA", 300, "b3_posicao", ativo="b3", tipo="fundo_rf", qtd=3,
             nome="FUNDO DE INVESTIMENTO EM PARTICIPACOES EM INFRAESTRUTURA"),
        _pos("2026-12-22", "PIER11", None, "open_finance_rico", ativo="rico", tipo="fii", qtd=3,
             nome="PIER11 - FIP INFRA"))])
    bens = bens_posicao_consolidada([p for p in pos if p["tipo"] == "fundo_rf"], 2026, {})
    assert len(pos) == 3 and [b["ticker"] for b in bens] == ["PIER11"]
    assert bens[0]["situacao_atual"] == Decimal("300.00")


def test_fip_ie_de_dois_codigos_e_uma_linha_so():
    """A B3 escreve o nome inteiro; a corretora, só o código, que parece FII."""
    b3 = "4606422UNA - FUNDO TESTE INFRAESTRUTURA FUNDO DE INV EM PARTICIPACOES"
    ps = [prov("2025-08-01", "CFF", "reit_income", 300, nome=b3),
          prov("2025-09-01", "PIER11", "reit_income", 200, nome="PIER11"),
          prov("2025-10-01", "CFF", "amortization", 50, nome=b3)]
    r = rendimentos(ps, 2025, EMISSORES, MERCADO, set())
    assert r["fii"]["linhas"] == []
    (linha,) = r["fip_ie"]["linhas"]
    assert linha["valor"] == Decimal("500.00") and linha["tickers"] == ["PIER11"]
    assert linha["nome"].startswith("FUNDO TESTE INFRAESTRUTURA")
    assert r["fora"] == [{"ticker": "PIER11", "tipo": "amortization",
                          "valor": Decimal("50.00")}]


def test_fip_ie_nao_vira_dois_bens_quando_muda_de_corretora():
    from core.irpf_declaracao import _posicao

    def foto(dia, ticker, nome, tipo, ativo):
        return _posicao((date.fromisoformat(dia), ticker, nome, tipo, 10, 1000,
                         "CORRETORA TESTE", "fonte", ativo))

    pos = [foto("2024-12-31", "4606422UNA", "CFF - FUNDO TESTE", "fundo_rf", "id-b3"),
           foto("2025-12-31", "PIER11", "PIER11 - Fundo Teste FIP INFRA", "fii", "id-rico")]
    amort = [prov("2025-10-01", "CFF", "amortization", 50,
                  nome="4606422UNA - FUNDO TESTE")]
    d = montar(ap([]), 2025, amort, pos, EMISSORES, MERCADO, set())
    (bem,) = d["bens"]
    assert (bem["ticker"], bem["tipo"]) == ("PIER11", "fip_ie")
    assert bem["situacao_anterior"] == bem["situacao_atual"] == Decimal("1000.00")
    assert "4606422UNA" not in str(bem) and "PIER11 - " not in bem["discriminacao"]
    assert bem.get("amortizacao")
