"""Montador do Dashboard do Controle Financeiro: o JSON de cada rota, com as fontes trocadas por fakes.

Só dado sintético. ``get_controle`` e ``get_cashflow_mensal_estrito`` do módulo da
API são trocados; nada toca banco nem rede.
"""
from __future__ import annotations

import json
from datetime import date

import pytest

import api.controle_financeiro_payload as cf
from api.comum import TelaIndisponivel
from core.controle_financeiro_painel import LIMITE_ULTIMOS

HOJE = date(2026, 12, 15)


def _tx(i, tipo_fluxo="expense", valor=-100.0, source="manual", data=date(2026, 12, 3),
        account_type=None):
    # A fatura importada (csv) é do cartão; o resto, da conta corrente, como no banco real.
    if account_type is None:
        account_type = "credit_card" if source == "csv" else "checking"
    return {"id": f"t{i}", "descricao": f"Lançamento {i}", "valor": valor, "data": data,
            "tipo_fluxo": tipo_fluxo, "tipo_label": {"income": "entrada", "expense": "saída",
                                                       "investment": "investimento",
                                                       "transfer": "transferência"}[tipo_fluxo],
            "source": source, "categoria": "Moradia", "conta": "Conta Corrente",
            "account_type": account_type, "eh_receita": tipo_fluxo == "income"}


def _controle(receitas=5000.0, despesas=3000.0, fonte="real", transacoes=None, categorias=None):
    return {
        "receitas": receitas, "despesas": despesas, "data_source": fonte,
        "categorias": categorias if categorias is not None else [
            {"nome": "Moradia", "gasto": 1500.0}, {"nome": "Mercado", "gasto": 750.0}],
        "transacoes": transacoes if transacoes is not None else [
            _tx(1, "income", 5000.0), _tx(2, "expense", -1500.0), _tx(3, "investment", -1000.0),
            _tx(4, "transfer", 200.0), _tx(5, "expense", -80.0, source="csv")],
    }


def _hist(n=8, fim=(2026, 12)):
    """``n`` meses terminando em ``fim``, do mais antigo ao mais novo, como o leitor devolve."""
    saida = []
    a, m = fim
    for k in range(n):
        saida.append({"label": f"M{a}-{m}", "ano": a, "mes": m, "receitas": 5000.0 + k,
                      "despesas": 3000.0, "saldo": 2000.0, "investimentos": 1000.0})
        m -= 1
        if m == 0:
            a, m = a - 1, 12
    return list(reversed(saida))


@pytest.fixture
def fontes(monkeypatch):
    """Fontes felizes por padrão; cada teste troca o que precisa."""
    estado = {"controle": _controle(), "hist": _hist()}

    def get_controle(ano, mes):
        valor = estado["controle"]
        if isinstance(valor, Exception):
            raise valor
        return valor

    def hist():
        valor = estado["hist"]
        if isinstance(valor, Exception):
            raise valor
        return valor

    monkeypatch.setattr(cf, "get_controle", get_controle)
    monkeypatch.setattr(cf, "get_cashflow_mensal_estrito", hist)
    return estado


# ── /dashboard: caminho feliz ────────────────────────────────────────────────

def test_caminho_feliz_devolve_numeros_tons_e_descricoes(fontes):
    r = cf.montar_dashboard(2026, 12)
    assert r["kpis"]["renda"] == {"valor": 5000.0,
                                  "descricao": "Somatório de todas as entradas no período selecionado."}
    assert r["kpis"]["despesas"] == {
        "valor": 3000.0, "descricao": "Despesas de caixa no período, sem aportes em investimentos."}
    s = r["kpis"]["saldo"]
    assert (s["valor"], s["status"], s["tom"]) == (2000.0, "superavit", "positivo")
    assert s["descricao"].startswith("Receitas − despesas; aportes não são despesas.")
    assert "Investido no mês: R$ 1.000,00" in s["descricao"]
    c = r["kpis"]["comprometido"]
    assert c["valor"] == pytest.approx(60.0)
    assert c["tom"] == "alerta"  # 60% já pede atenção
    assert c["descricao"] == "Despesas de caixa / renda do mês; exclui investimentos."
    assert r["avisos"] == []
    json.dumps(r)  # serializa sem Decimal nem date


def test_meta_traduz_a_fonte(fontes):
    assert cf.montar_dashboard(2026, 12)["meta"]["fonte_rotulo"] == "Dados reais"
    assert cf.montar_dashboard(2026, 12)["meta"]["fonte_tom"] == "positivo"
    fontes["controle"] = _controle(fonte="mock_fallback")
    meta = cf.montar_dashboard(2026, 12)["meta"]
    assert (meta["fonte_rotulo"], meta["fonte_tom"]) == ("Fallback (mock)", "negativo")
    fontes["controle"] = _controle(fonte="mock")
    meta = cf.montar_dashboard(2026, 12)["meta"]
    assert (meta["fonte_rotulo"], meta["fonte_tom"]) == ("Modo mock", "alerta")


def test_categorias_levam_pct_da_renda(fontes):
    cats = cf.montar_dashboard(2026, 12)["categorias"]
    assert cats["mostrar_pct_renda"] is True
    assert cats["itens"] == [{"nome": "Moradia", "gasto": 1500.0, "pct_renda": 30.0},
                             {"nome": "Mercado", "gasto": 750.0, "pct_renda": 15.0}]


def test_sem_renda_nao_mostra_pct_e_nao_inventa_zero(fontes):
    fontes["controle"] = _controle(receitas=0.0, despesas=400.0,
                                   categorias=[{"nome": "Moradia", "gasto": 400.0}])
    r = cf.montar_dashboard(2026, 12)
    assert r["categorias"] == {"mostrar_pct_renda": False,
                               "itens": [{"nome": "Moradia", "gasto": 400.0, "pct_renda": None}]}
    c = r["kpis"]["comprometido"]
    assert c["valor"] is None and c["tom"] == "info"
    assert c["descricao"] == "Sem renda positiva para calcular a porcentagem."


def test_historico_12m_so_os_ultimos_doze_com_o_campo_investimentos(fontes):
    fontes["hist"] = _hist(14)
    h = cf.montar_dashboard(2026, 12)["historico_12m"]
    assert len(h) == 12
    assert (h[0]["ano"], h[0]["mes"]) == (2026, 1)
    assert [(x["ano"], x["mes"]) for x in h][-1] == (2026, 12)
    assert set(h[0]) == {"ano", "mes", "rotulo", "receitas", "despesas", "investimentos"}
    assert h[-1]["investimentos"] == 1000.0


def test_status_de_aportes_excedem_sobra_vira_info(fontes):
    # renda 5000, despesas 3000, aporte 3000: sobra positiva, mas despesas + aportes passam da renda.
    fontes["hist"] = [{"label": "Dez/26", "ano": 2026, "mes": 12, "receitas": 5000.0,
                       "despesas": 3000.0, "saldo": 2000.0, "investimentos": 3000.0}]
    s = cf.montar_dashboard(2026, 12)["kpis"]["saldo"]
    assert (s["status"], s["tom"]) == ("aportes_excedem_sobra", "info")
    assert "Despesas + aportes superam a renda, sem déficit de consumo." in s["descricao"]


# ── lançamentos ──────────────────────────────────────────────────────────────

def test_lancamentos_do_caixa_com_tom_e_data_iso(fontes):
    lanc = cf.montar_dashboard(2026, 12)["lancamentos"]
    assert lanc["total"] == 4 and lanc["limite"] == LIMITE_ULTIMOS == 30
    assert [x["id"] for x in lanc["linhas"]] == ["t1", "t2", "t3", "t4"]  # o csv saiu
    assert [x["tom"] for x in lanc["linhas"]] == ["positivo", "negativo", "info", "neutro"]
    primeira = lanc["linhas"][0]
    assert {k: v for k, v in primeira.items() if k not in ("categoria_id", "conta_id")} == {
        "id": "t1", "data": "2026-12-03", "descricao": "Lançamento 1",
        "categoria": "Moradia", "tipo": "entrada", "tom": "positivo",
        "valor": 5000.0, "conta": "Conta Corrente", "origem": "Manual", "editavel": True}
    # Os ids levam o editor do Dashboard ao lançamento: a linha da aba Tabelas mais a origem.
    assert set(primeira) == set(cf._linha_tabela(_tx(1))) | {"origem", "editavel"}


def test_lancamento_do_banco_aparece_na_lista_e_se_edita(fontes):
    # O caso do 13º: a renda veio do banco (open_banking) e os cartões a somam;
    # a lista tem de mostrá-la. A compra no cartão segue fora: é da aba do cartão.
    txs = [_tx(1, "income", 7000.0, source="open_banking"),
           _tx(2, "expense", -300.0, source="open_banking"),
           _tx(3, "expense", -90.0, source="open_banking", account_type="credit_card"),
           _tx(4, "expense", -50.0),
           _tx(5, "income", 20.0, source="open_banking", account_type="credit_card")]
    fontes["controle"] = _controle(transacoes=txs)
    lanc = cf.montar_dashboard(2026, 12)["lancamentos"]
    por_id = {x["id"]: x for x in lanc["linhas"]}
    assert list(por_id) == ["t1", "t2", "t4", "t5"] and lanc["total"] == 4
    assert (por_id["t1"]["origem"], por_id["t1"]["editavel"]) == ("Banco", True)
    assert por_id["t2"]["editavel"] is True
    # Estorno na conta do cartão: soma na renda, mas se edita na aba do cartão.
    assert (por_id["t5"]["origem"], por_id["t5"]["editavel"]) == ("Banco", False)
    assert (por_id["t4"]["origem"], por_id["t4"]["editavel"]) == ("Manual", True)


def test_lista_soma_o_mesmo_que_os_cartoes_do_mes():
    # Renda: toda receita, de qualquer conta. Despesas: as que não são do cartão.
    # É a regra de _controle_real; a lista tem de bater com os dois totais.
    from core.controle_financeiro_painel import lancamentos_do_caixa
    txs = [_tx(1, "income", 7000.0, source="open_banking"),
           _tx(2, "income", 40.0, source="open_banking", account_type="credit_card"),
           _tx(3, "expense", -300.0, source="open_banking"),
           _tx(4, "expense", -90.0, source="csv"),
           _tx(5, "expense", -50.0),
           _tx(6, "investment", -1000.0)]
    for t in txs:
        t["eh_despesa"] = t["tipo_fluxo"] == "expense"
    receitas = sum(t["valor"] for t in txs if t["tipo_fluxo"] == "income")
    despesas = sum(abs(t["valor"]) for t in txs
                   if t["tipo_fluxo"] == "expense" and t["account_type"] != "credit_card")
    lista = lancamentos_do_caixa(txs)
    assert sum(t["valor"] for t in lista if t["eh_receita"]) == receitas
    assert sum(abs(t["valor"]) for t in lista if t["eh_despesa"]) == despesas


def test_quarenta_manuais_e_cinco_csv_dao_trinta_linhas_e_total_quarenta(fontes):
    txs = [_tx(i) for i in range(40)] + [_tx(100 + i, source="csv") for i in range(5)]
    fontes["controle"] = _controle(transacoes=txs)
    lanc = cf.montar_dashboard(2026, 12)["lancamentos"]
    assert len(lanc["linhas"]) == 30
    assert lanc["total"] == 40


def test_lancamento_sem_data_vai_como_null(fontes):
    fontes["controle"] = _controle(transacoes=[_tx(1, data=None)])
    assert cf.montar_dashboard(2026, 12)["lancamentos"]["linhas"][0]["data"] is None


# ── fonte base e secundárias ─────────────────────────────────────────────────

def test_get_controle_levantando_vira_tela_indisponivel_sem_detalhe(fontes):
    fontes["controle"] = RuntimeError("senha=segredo postgres://x")
    with pytest.raises(TelaIndisponivel) as e:
        cf.montar_dashboard(2026, 12)
    assert "segredo" not in str(e.value) and "postgres" not in str(e.value)
    assert "lançamentos" in str(e.value)


def test_historico_falhando_vira_aviso_e_nao_inventa_zero(fontes):
    fontes["hist"] = RuntimeError("falha")
    r = cf.montar_dashboard(2026, 12)
    assert any("fluxo de caixa mensal" in a for a in r["avisos"])
    assert r["historico_12m"] == []
    # Aportes não lidos e sem déficit: sem status, sem texto de aporte.
    s = r["kpis"]["saldo"]
    assert s["status"] is None and s["tom"] == "info"
    assert "Investido no mês" not in s["descricao"]
    assert r["kpis"]["saldo"]["valor"] == 2000.0
    # Sem histórico não dá para afirmar que o mês está fora dele.
    assert r["meta"]["aviso_periodo"] is None


def test_historico_falhando_com_deficit_mantem_o_status_deficit(fontes):
    fontes["controle"] = _controle(receitas=1000.0, despesas=3000.0)
    fontes["hist"] = RuntimeError("falha")
    s = cf.montar_dashboard(2026, 12)["kpis"]["saldo"]
    assert (s["status"], s["tom"]) == ("deficit", "negativo")


def test_mes_sem_linha_no_historico_lido_conta_aporte_zero_como_a_tela(fontes):
    fontes["hist"] = _hist(fim=(2026, 11))  # dezembro fora do histórico
    r = cf.montar_dashboard(2026, 12)
    assert r["kpis"]["saldo"]["status"] == "superavit"
    assert "Investido no mês" not in r["kpis"]["saldo"]["descricao"]


# ── aviso de período ─────────────────────────────────────────────────────────

AVISO = ("Não há lançamentos liquidados em Dez/2026. Os indicadores permanecem zerados até "
         "existirem movimentações nesse período.")


def test_aviso_de_periodo_so_com_fonte_real_e_historico_lido_sem_o_mes(fontes):
    fontes["hist"] = _hist(fim=(2026, 11))
    assert cf.montar_dashboard(2026, 12)["meta"]["aviso_periodo"] == AVISO
    assert cf.montar_dashboard(2026, 11)["meta"]["aviso_periodo"] is None  # o mês está no histórico
    fontes["controle"] = _controle(fonte="mock_fallback")
    assert cf.montar_dashboard(2026, 12)["meta"]["aviso_periodo"] is None  # fonte não real


# ── /base ────────────────────────────────────────────────────────────────────

def test_base_traz_12_meses_padrao_e_as_seis_secoes(fontes):
    b = cf.montar_base(HOJE)
    assert len(b["opcoes_mes"]) == 12
    assert b["opcoes_mes"][0] == {"ano": 2026, "mes": 12, "rotulo": "Dez/2026"}
    assert b["opcoes_mes"][-1] == {"ano": 2026, "mes": 1, "rotulo": "Jan/2026"}
    assert b["mes_padrao"] == {"ano": 2026, "mes": 12}
    assert [s["id"] for s in b["secoes"]] == [
        "dashboard", "analises", "tabelas", "cartao_credito", "ipca_pessoal_v2", "casa_financiada"]
    assert [s["disponivel"] for s in b["secoes"]] == [True] * 6
    assert all(s["rotulo"] for s in b["secoes"])
    assert b["avisos"] == []


def test_base_mes_padrao_e_o_mais_recente_com_dados(fontes):
    fontes["hist"] = _hist(n=3, fim=(2026, 10))
    assert cf.montar_base(HOJE)["mes_padrao"] == {"ano": 2026, "mes": 10}


def test_base_com_historico_falhando_avisa_e_cai_no_mes_atual(fontes):
    fontes["hist"] = RuntimeError("falha")
    b = cf.montar_base(HOJE)
    assert b["mes_padrao"] == {"ano": 2026, "mes": 12}
    assert any("fluxo de caixa mensal" in a for a in b["avisos"])
    assert len(b["opcoes_mes"]) == 12
