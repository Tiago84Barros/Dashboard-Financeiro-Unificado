"""Montador da aba Análises do Controle Financeiro, com as fontes trocadas por fakes.

Só dado sintético. As fontes do módulo da API são trocadas; nada toca banco nem rede.
"""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest

import api.controle_financeiro_payload as cf
from api.comum import TelaIndisponivel
from tests.test_api_controle_financeiro_payload import _controle, _hist

HOJE = date(2026, 12, 15)


def _ano(receitas, despesas, investimentos):
    return {"receitas": receitas, "despesas": despesas, "investimentos": investimentos,
            "saldo": round(receitas - despesas, 2)}


def _hist_anual(anos=(2024, 2025, 2026)):
    return {"anos": list(anos), "data_source": "real",
            "por_ano": {a: _ano(60000.0 + a, 36000.0, 12000.0) for a in anos}}


CATS_ANO = [{"nome": "Moradia", "gasto": 500.0}, {"nome": "Mercado", "gasto": 300.0},
            {"nome": "Lazer", "gasto": 150.0}, {"nome": "Café", "gasto": 20.0},
            {"nome": "Banca", "gasto": 20.0}, {"nome": "Chá", "gasto": 10.0}]


def _cartao(ano):
    return {2026: [{"mes": 3, "label": "03/2026", "total": 400.0},
                   {"mes": 5, "label": "05/2026", "total": 650.5}],
            2025: [{"mes": 12, "label": "12/2025", "total": 90.0}]}.get(ano, [])


@pytest.fixture
def fontes(monkeypatch):
    controle = _controle()
    controle["num_transacoes"] = 5  # o leitor real sempre traz a contagem
    estado = {"controle": controle, "hist": _hist(), "anual": _hist_anual(),
              "cats": CATS_ANO, "cartao": _cartao, "pedidos_cats": [], "pedidos_cartao": []}

    def _ou_levanta(valor):
        if isinstance(valor, Exception):
            raise valor
        return valor

    def get_controle(ano, mes):
        return _ou_levanta(estado["controle"])

    def hist():
        return _ou_levanta(estado["hist"])

    def anual():
        return _ou_levanta(estado["anual"])

    def cats(ano):
        estado["pedidos_cats"].append(ano)
        return _ou_levanta(estado["cats"])

    def cartao(ano):
        estado["pedidos_cartao"].append(ano)
        valor = estado["cartao"]
        if callable(valor):
            return valor(ano)
        return _ou_levanta(valor)

    monkeypatch.setattr(cf, "get_controle", get_controle)
    monkeypatch.setattr(cf, "get_cashflow_mensal_estrito", hist)
    monkeypatch.setattr(cf, "get_historico_anual", anual)
    monkeypatch.setattr(cf, "get_gastos_categoria_anual_estrito", cats)
    monkeypatch.setattr(cf, "get_gastos_cartao_mensal_estrito", cartao)
    return estado


def _montar(**kw):
    return cf.montar_analises(2026, 12, hoje=HOJE, **kw)


# ── caso feliz ───────────────────────────────────────────────────────────────

def test_caminho_feliz_devolve_todas_as_partes(fontes):
    r = _montar()
    assert set(r) == {"meta", "kpis", "categorias_ano", "comparativo", "cartao",
                      "renda_12m", "despesa_12m", "investimentos_12m", "despesa_dia_12m",
                      "patrimonio", "avisos"}
    assert r["avisos"] == []
    json.dumps(r)  # serializa sem Decimal nem date


@pytest.mark.parametrize("fonte", ["real", "mock", "mock_fallback"])
def test_meta_carrega_o_rotulo_da_fonte_base_igual_ao_dashboard(fontes, fonte):
    from core.controle_financeiro_painel import rotulo_fonte
    fontes["controle"]["data_source"] = fonte
    rotulo, tom = rotulo_fonte(fonte)
    meta = _montar()["meta"]
    assert meta == {"fonte_rotulo": rotulo, "fonte_tom": tom}
    assert cf.montar_dashboard(2026, 12)["meta"]["fonte_rotulo"] == rotulo


def test_kpis_com_titulos_valores_tons_e_textos_da_tela(fontes):
    k = _montar()["kpis"]
    # renda 5000, despesas 3000, aporte 1000: sobra 2000 + aporte 1000 = 60% da renda.
    assert k["poupanca"]["valor"] == pytest.approx(60.0)
    assert k["poupanca"]["tom"] == "positivo"
    assert k["poupanca"]["descricao"] == (
        "(Sobra do mês R$ 2.000,00 + aportes R$ 1.000,00) / renda, com teto na renda"
        " · meta de referência: 30%.")
    assert k["despesa_dia"] == {"valor": 100.0, "descricao": "Baseado em 30 dias · 5 lançamentos"}
    assert k["maior_categoria"] == {"nome": "Moradia", "valor": 1500.0,
                                    "descricao": "R$ 1.500,00 · sem orçamento cadastrado",
                                    "tom": "info"}
    s = k["saldo"]
    assert (s["valor"], s["status"], s["tom"]) == (2000.0, "superavit", "positivo")
    assert s["descricao"] == "Receitas − despesas no período; aportes não reduzem este saldo."


def test_sem_contagem_de_lancamentos_o_texto_nao_inventa_numero(fontes):
    del fontes["controle"]["num_transacoes"]
    assert _montar()["kpis"]["despesa_dia"]["descricao"] == "Baseado em 30 dias"


def test_maior_categoria_com_orcamento_leva_o_tom_do_uso(fontes):
    fontes["controle"] = _controle(categorias=[
        {"nome": "Moradia", "gasto": 1500.0, "pct_usado": 92.0}])
    m = _montar()["kpis"]["maior_categoria"]
    assert (m["tom"], m["descricao"]) == ("negativo", "R$ 1.500,00 (92% do orçamento)")


def test_sem_categorias_o_nome_e_null_e_nao_traco(fontes):
    fontes["controle"] = _controle(categorias=[])
    m = _montar()["kpis"]["maior_categoria"]
    assert m == {"nome": None, "valor": None, "descricao": "Sem dados.", "tom": "info"}


def test_sem_renda_poupanca_nula_e_tom_info(fontes):
    fontes["controle"] = _controle(receitas=0.0, despesas=400.0)
    p = _montar()["kpis"]["poupanca"]
    assert p == {"valor": None, "tom": "info",
                 "descricao": "Sem renda positiva para calcular a taxa."}


def test_deficit_com_aporte_marca_caixa_anterior_e_pede_atencao(fontes):
    fontes["controle"] = _controle(receitas=1000.0, despesas=1500.0)
    k = _montar()["kpis"]
    assert k["poupanca"]["tom"] == "alerta"
    assert "Mês em déficit: o aporte veio de caixa anterior." in k["poupanca"]["descricao"]
    assert (k["saldo"]["status"], k["saldo"]["tom"]) == ("deficit", "negativo")


# ── aporte e fluxo mensal ───────────────────────────────────────────────────

def test_mes_fora_do_historico_conta_aporte_zero_como_o_dashboard(fontes):
    fontes["hist"] = _hist(fim=(2026, 11))
    k = _montar()["kpis"]
    # sobra 2000 + aporte 0 = 40% da renda
    assert k["poupanca"]["valor"] == pytest.approx(40.0)
    assert k["saldo"]["status"] == "superavit"


def test_fluxo_mensal_falhando_nao_inventa_taxa_de_poupanca(fontes):
    fontes["hist"] = RuntimeError("falha")
    r = _montar()
    assert any("fluxo de caixa mensal" in a for a in r["avisos"])
    p = r["kpis"]["poupanca"]
    assert p["valor"] is None and p["tom"] == "info"
    # O saldo não depende do aporte; o status sem aporte só afirma o déficit.
    assert r["kpis"]["saldo"]["valor"] == 2000.0 and r["kpis"]["saldo"]["status"] is None
    # Status desconhecido não é "verde": tom neutro (info).
    assert r["kpis"]["saldo"]["tom"] == "info"
    # O resto da tela segue.
    assert r["categorias_ano"]["itens"]


# ── categorias do ano ───────────────────────────────────────────────────────

def test_categorias_do_ano_padrao_e_o_mais_recente_e_pct_do_total(fontes):
    c = _montar()["categorias_ano"]
    assert c["ano"] == 2026 and c["anos_disponiveis"] == [2026, 2025, 2024]
    assert fontes["pedidos_cats"] == [2026]
    assert [i["nome"] for i in c["itens"]] == ["Moradia", "Mercado", "Lazer", "Café", "Banca", "Chá"]
    assert c["itens"][0]["pct_total"] == pytest.approx(50.0)
    assert sum(i["pct_total"] for i in c["itens"]) == pytest.approx(100.0)


def test_grafico_agrupa_as_pequenas_em_outros_mas_itens_ficam_todos(fontes):
    c = _montar()["categorias_ano"]
    assert [g["nome"] for g in c["grafico"]] == ["Moradia", "Mercado", "Lazer", "Outros"]
    assert c["grafico"][-1]["gasto"] == pytest.approx(50.0)
    assert len(c["itens"]) == 6
    assert set(c["grafico"][0]) == {"nome", "gasto"}


def test_ano_de_categorias_pedido_e_repassado_mesmo_fora_dos_disponiveis(fontes):
    fontes["cats"] = []
    c = _montar(ano_categorias=2019)["categorias_ano"]
    assert fontes["pedidos_cats"] == [2019]
    assert c["ano"] == 2019 and c["itens"] == [] and c["grafico"] == []
    assert c["anos_disponiveis"] == [2026, 2025, 2024]


def test_categorias_do_ano_falhando_vira_aviso_e_nao_sem_despesas(fontes):
    fontes["cats"] = RuntimeError("falha")
    r = _montar()
    assert any("categoria" in a for a in r["avisos"])
    assert r["categorias_ano"]["itens"] == [] and r["categorias_ano"]["grafico"] == []
    assert r["categorias_ano"]["indisponivel"] is True
    # As outras partes não caem junto (e só o bloco que falhou fica indisponível).
    assert r["comparativo"]["anos"] and r["cartao"]["meses"]
    assert r["cartao"]["indisponivel"] is False


def test_ano_sem_gasto_vira_lista_vazia_sem_aviso(fontes):
    fontes["cats"] = []
    r = _montar()
    assert r["categorias_ano"]["itens"] == [] and r["avisos"] == []
    assert r["categorias_ano"]["indisponivel"] is False


def test_bloco_vazio_legitimo_nao_fica_indisponivel_quando_outra_fonte_falha(fontes):
    fontes["cats"] = []
    fontes["cartao"] = RuntimeError("falha")
    r = _montar()
    assert r["avisos"]  # o cartão falhou
    assert r["categorias_ano"]["itens"] == [] and r["categorias_ano"]["indisponivel"] is False
    assert r["cartao"]["indisponivel"] is True


def test_cartao_vazio_legitimo_nao_fica_indisponivel_quando_outra_fonte_falha(fontes):
    fontes["cats"] = RuntimeError("falha")
    r = _montar(ano_cartao=2024)
    assert r["cartao"]["meses"] == [] and r["cartao"]["indisponivel"] is False
    assert r["categorias_ano"]["indisponivel"] is True


# ── comparativo e patrimônio ────────────────────────────────────────────────

def test_comparativo_e_patrimonio_do_historico_anual(fontes):
    r = _montar()
    assert r["comparativo"]["aviso"] is None
    assert r["comparativo"]["anos"][0] == {"ano": 2024, "receitas": 62024.0,
                                           "investimentos": 12000.0, "despesas": 36000.0}
    assert [a["ano"] for a in r["comparativo"]["anos"]] == [2024, 2025, 2026]
    assert r["patrimonio"] == [{"ano": 2024, "investido": 12000.0, "acumulado": 12000.0},
                               {"ano": 2025, "investido": 12000.0, "acumulado": 24000.0},
                               {"ano": 2026, "investido": 12000.0, "acumulado": 36000.0}]


def test_patrimonio_cai_no_saldo_positivo_quando_nao_ha_investimento(fontes):
    fontes["anual"] = {"anos": [2025, 2026], "data_source": "real", "por_ano": {
        2025: _ano(1000.0, 400.0, 0.0), 2026: _ano(1000.0, 1500.0, 0.0)}}
    assert [p["investido"] for p in _montar()["patrimonio"]] == [600.0, 0.0]


def test_historico_anual_com_real_error_nao_inventa_nada(fontes):
    fontes["anual"] = {"anos": [], "por_ano": {}, "data_source": "real_error", "error": "x"}
    r = _montar()
    assert r["comparativo"] == {"anos": [], "aviso": "O histórico anual não está disponível no momento."}
    assert r["patrimonio"] == []
    assert r["categorias_ano"]["anos_disponiveis"] == [] and r["cartao"]["anos_disponiveis"] == []
    assert any("histórico anual" in a for a in r["avisos"])
    assert "real_error" not in json.dumps(r)  # sem detalhe técnico da falha


def test_historico_anual_levantando_tem_o_mesmo_efeito(fontes):
    fontes["anual"] = RuntimeError("segredo")
    r = _montar()
    assert r["comparativo"]["anos"] == [] and r["patrimonio"] == []
    assert any("histórico anual" in a for a in r["avisos"])
    assert "segredo" not in json.dumps(r)


def test_um_ano_so_leva_o_aviso_do_streamlit(fontes):
    fontes["anual"] = _hist_anual(anos=(2026,))
    r = _montar()
    assert r["comparativo"]["aviso"] == "Comparativo ano a ano sem histórico: só há 1 ano de dados."
    assert len(r["patrimonio"]) == 1  # o patrimônio já aparece com um ano


def test_sem_nenhum_ano_sem_erro_diz_sem_dados_historicos(fontes):
    fontes["anual"] = {"anos": [], "por_ano": {}, "data_source": "real"}
    r = _montar()
    assert r["comparativo"] == {"anos": [], "aviso": "Sem dados históricos disponíveis."}
    assert r["avisos"] == []
    # Padrão dos seletores sem anos: o ano de hoje.
    assert r["categorias_ano"]["ano"] == 2026 and r["cartao"]["ano"] == 2026


# ── cartão ──────────────────────────────────────────────────────────────────

def test_cartao_padrao_e_o_ano_mais_recente_com_lancamento_serie_densa(fontes):
    c = _montar()["cartao"]
    assert c["ano"] == 2026 and c["anos_disponiveis"] == [2026, 2025]
    assert [m["rotulo"] for m in c["meses"]][:2] == ["01/2026", "02/2026"]
    assert len(c["meses"]) == 12  # jan -> mês de hoje (dez)
    assert c["meses"][2] == {"mes": 3, "rotulo": "03/2026", "total": 400.0}
    assert c["meses"][0]["total"] == 0.0  # zero aqui é "sem lançamento", não "sem dado"
    # Média dos 12 meses mostrados, zeros inclusive: (400 + 650,5) / 12.
    assert c["media"] == round(1050.5 / 12, 2)


def test_cartao_sem_mes_nao_tem_media(fontes):
    assert _montar(ano_cartao=2024)["cartao"]["media"] is None


def test_despesa_12m_traz_a_despesa_de_cada_mes_e_a_media(fontes):
    fontes["hist"] = _hist(14)
    d = _montar()["despesa_12m"]
    assert len(d["meses"]) == 12 and d["indisponivel"] is False
    assert d["meses"][-1] == {"ano": 2026, "mes": 12, "rotulo": "M2026-12", "valor": 3000.0}
    assert d["media"] == 3000.0
    assert "cartão de crédito" in d["descricao"]


def test_despesa_12m_mes_sem_dado_sai_da_media_e_zero_entra(fontes):
    hist = _hist(3)
    hist[0]["despesas"] = None
    hist[1]["despesas"] = 0.0
    fontes["hist"] = hist
    d = _montar()["despesa_12m"]
    assert [m["valor"] for m in d["meses"]] == [None, 0.0, 3000.0]
    assert d["media"] == 1500.0


def test_despesa_12m_historico_falhando_fica_indisponivel(fontes):
    fontes["hist"] = RuntimeError("falha")
    d = _montar()["despesa_12m"]
    assert d["meses"] == [] and d["media"] is None and d["indisponivel"] is True


def test_despesa_12m_e_a_mesma_das_barras_do_dashboard_e_da_despesa_por_dia(fontes):
    """Três desenhos da mesma despesa: um mês não pode ter dois valores."""
    hist = _hist(12)
    for i, h in enumerate(hist):
        h["despesas"] = None if i == 4 else 300.0 * i
    fontes["hist"] = hist
    analises = _montar()
    meses = [(m["ano"], m["mes"], m["valor"]) for m in analises["despesa_12m"]["meses"]]
    dashboard = cf.montar_dashboard(2026, 12)["historico_12m"]
    assert meses == [(h["ano"], h["mes"], h["despesas"]) for h in dashboard]
    por_dia = [m["valor"] for m in analises["despesa_dia_12m"]["meses"]]
    assert [None if v is None else v / 30 for _, _, v in meses] == por_dia


def test_despesa_dia_12m_e_a_despesa_do_mes_sobre_30_dias(fontes):
    fontes["hist"] = _hist(14)
    d = _montar()["despesa_dia_12m"]
    assert len(d["meses"]) == 12 and d["indisponivel"] is False
    assert d["meses"][-1] == {"ano": 2026, "mes": 12, "rotulo": "M2026-12", "valor": 100.0}
    assert d["media"] == 100.0
    assert "30 dias" in d["descricao"]


def test_despesa_dia_12m_mes_sem_despesa_fica_fora_da_media(fontes):
    hist = _hist(3)
    hist[0]["despesas"] = None
    hist[1]["despesas"] = 6000.0
    fontes["hist"] = hist
    d = _montar()["despesa_dia_12m"]
    assert [m["valor"] for m in d["meses"]] == [None, 200.0, 100.0]
    assert d["media"] == 150.0


def test_despesa_dia_12m_historico_falhando_fica_indisponivel(fontes):
    fontes["hist"] = RuntimeError("falha")
    d = _montar()["despesa_dia_12m"]
    assert d["meses"] == [] and d["media"] is None and d["indisponivel"] is True


def test_renda_12m_sao_as_receitas_dos_ultimos_12_meses_e_a_media(fontes):
    fontes["hist"] = _hist(14)
    r = _montar()["renda_12m"]
    assert len(r["meses"]) == 12 and r["indisponivel"] is False
    assert r["meses"][-1] == {"ano": 2026, "mes": 12, "rotulo": "M2026-12", "valor": 5000.0}
    assert r["media"] == pytest.approx(5005.5)  # 5000..5011
    assert "investimento" in r["descricao"]


def test_renda_12m_zero_entra_na_media_e_mes_sem_dado_nao(fontes):
    hist = _hist(3)
    hist[0]["receitas"] = None
    hist[1]["receitas"] = 0.0
    fontes["hist"] = hist
    r = _montar()["renda_12m"]
    assert [m["valor"] for m in r["meses"]] == [None, 0.0, 5000.0]
    assert r["media"] == 2500.0


def test_renda_12m_historico_falhando_fica_indisponivel(fontes):
    fontes["hist"] = RuntimeError("falha")
    r = _montar()["renda_12m"]
    assert r["meses"] == [] and r["media"] is None and r["indisponivel"] is True


def test_investimentos_12m_sao_as_transferencias_dos_ultimos_12_meses_e_a_media(fontes):
    hist = _hist(14)
    for k, h in enumerate(reversed(hist)):
        h["investimentos"] = 1000.0 + k
    fontes["hist"] = hist
    r = _montar()["investimentos_12m"]
    assert len(r["meses"]) == 12 and r["indisponivel"] is False
    assert r["meses"][-1] == {"ano": 2026, "mes": 12, "rotulo": "M2026-12", "valor": 1000.0}
    assert r["media"] == pytest.approx(1005.5)  # 1000..1011
    assert "Resgates não são descontados" in r["descricao"]


def test_investimentos_12m_mes_sem_aporte_e_zero_e_mes_sem_dado_nao_entra(fontes):
    hist = _hist(3)
    hist[0]["investimentos"] = None
    hist[1]["investimentos"] = 0.0
    fontes["hist"] = hist
    r = _montar()["investimentos_12m"]
    assert [m["valor"] for m in r["meses"]] == [None, 0.0, 1000.0]
    assert r["media"] == 500.0


def test_investimentos_12m_historico_falhando_fica_indisponivel(fontes):
    fontes["hist"] = RuntimeError("falha")
    r = _montar()["investimentos_12m"]
    assert r["meses"] == [] and r["media"] is None and r["indisponivel"] is True


def test_investimentos_12m_batem_com_as_barras_do_dashboard(fontes):
    fontes["hist"] = _hist(14)
    barras = [h["investimentos"] for h in cf.montar_dashboard(2026, 12)["historico_12m"]]
    assert [m["valor"] for m in _montar()["investimentos_12m"]["meses"]] == barras


def test_cartao_do_ano_pedido(fontes):
    c = _montar(ano_cartao=2025)["cartao"]
    assert c["ano"] == 2025
    assert [m["rotulo"] for m in c["meses"]] == [f"{m:02d}/2025" for m in range(1, 13)]
    assert c["meses"][-1]["total"] == 90.0


def test_cartao_ano_sem_lancamento_e_lista_vazia(fontes):
    assert _montar(ano_cartao=2024)["cartao"]["meses"] == []
    assert _montar(ano_cartao=2019)["cartao"]["meses"] == []  # fora dos disponíveis: aceito


def test_cartao_sem_lancamento_em_nenhum_ano_cai_nos_anos_do_historico(fontes):
    fontes["cartao"] = lambda ano: []
    c = _montar()["cartao"]
    assert c["anos_disponiveis"] == [2026, 2025, 2024] and c["ano"] == 2026
    assert c["meses"] == []


def test_cartao_falhando_vira_aviso_e_nao_zero(fontes):
    fontes["cartao"] = RuntimeError("falha")
    r = _montar()
    assert any("cartão" in a for a in r["avisos"])
    assert r["cartao"]["meses"] == [] and r["cartao"]["indisponivel"] is True
    assert r["comparativo"]["anos"] and r["categorias_ano"]["itens"]
    assert r["categorias_ano"]["indisponivel"] is False


def test_cartao_de_um_ano_falhando_so_tira_aquele_ano(fontes):
    def cartao(ano):
        if ano == 2026:
            raise RuntimeError("falha")
        return _cartao(ano)

    fontes["cartao"] = cartao
    r = _montar()
    assert r["cartao"]["anos_disponiveis"] == [2025]
    assert r["cartao"]["ano"] == 2025 and r["cartao"]["meses"]
    assert r["cartao"]["indisponivel"] is False  # o ano exibido foi lido
    assert any("cartão de 2026" in a for a in r["avisos"])


def test_cartao_do_ano_pedido_que_falha_fica_indisponivel(fontes):
    def cartao(ano):
        if ano == 2026:
            raise RuntimeError("falha")
        return _cartao(ano)

    fontes["cartao"] = cartao
    c = _montar(ano_cartao=2026)["cartao"]
    assert c["ano"] == 2026 and c["meses"] == [] and c["indisponivel"] is True


# ── fonte base e tipos ──────────────────────────────────────────────────────

def test_fonte_base_falhando_vira_tela_indisponivel_sem_detalhe(fontes):
    fontes["controle"] = RuntimeError("senha=segredo postgres://x")
    with pytest.raises(TelaIndisponivel) as e:
        _montar()
    assert "segredo" not in str(e.value) and "postgres" not in str(e.value)
    assert "lançamentos" in str(e.value)


def test_totais_invalidos_da_fonte_base_viram_tela_indisponivel(fontes):
    fontes["controle"] = _controle(receitas=-1.0)
    with pytest.raises(TelaIndisponivel):
        _montar()


def test_decimal_do_banco_nao_quebra_o_json(fontes):
    fontes["controle"] = _controle(
        receitas=Decimal("5000.00"), despesas=Decimal("3000.00"),
        categorias=[{"nome": "Moradia", "gasto": Decimal("1500.00")}])
    fontes["hist"] = [{"label": "Dez/26", "ano": 2026, "mes": 12, "receitas": Decimal("5000"),
                       "despesas": Decimal("3000"), "saldo": Decimal("2000"),
                       "investimentos": Decimal("1000")}]
    fontes["anual"] = {"anos": [2026], "data_source": "real", "por_ano": {
        2026: {"receitas": Decimal("60000"), "despesas": Decimal("36000"),
               "investimentos": Decimal("12000"), "saldo": Decimal("24000")}}}
    fontes["cats"] = [{"nome": "Moradia", "gasto": Decimal("500.50")}]
    fontes["cartao"] = lambda ano: [{"mes": 1, "label": "01/2026", "total": Decimal("10.5")}]
    r = _montar()
    json.dumps(r)
    assert r["kpis"]["maior_categoria"]["valor"] == 1500.0
    assert r["categorias_ano"]["itens"][0]["gasto"] == 500.5


def test_base_marca_analises_como_disponivel(fontes):
    b = cf.montar_base(HOJE)
    assert [s["disponivel"] for s in b["secoes"]] == [True] * 5


def test_leitor_estrito_de_cartao_levanta_e_o_comum_segue_devolvendo_lista_vazia(monkeypatch):
    """O leitor comum mantém o contrato do Streamlit; o estrito deixa a falha subir.

    Anos distintos por teste: o leitor comum tem cache por argumento.
    """
    import core.controle as controle

    def quebra(*_a, **_k):
        raise RuntimeError("banco fora")

    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle, "_gastos_cartao_real", quebra)
    with pytest.raises(RuntimeError):
        controle.get_gastos_cartao_mensal_estrito(2091)
    assert controle.get_gastos_cartao_mensal(2091) == []


def test_leitor_estrito_de_cartao_devolve_o_mesmo_que_o_comum_quando_funciona(monkeypatch):
    import core.controle as controle

    dados = [{"mes": 1, "label": "01/2092", "total": 10.0}]
    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle, "_gastos_cartao_real", lambda ano: dados)
    assert controle.get_gastos_cartao_mensal_estrito(2092) == dados
    assert controle.get_gastos_cartao_mensal(2092) == dados
