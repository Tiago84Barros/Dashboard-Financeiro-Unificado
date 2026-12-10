"""O app web mostra os mesmos números da aba Cartão de Crédito do Streamlit.

Mesma fatura sintética; de um lado ``montar_cartao``, do outro as funções de
``core.cartao_credito`` que ``views.controle_financeiro._tab_cartao`` chama, usadas do
jeito que a tela as usa. Os cartões de resumo são lidos da própria ``_render_summary_cards``
(com o ``streamlit`` trocado por um gravador): texto e cor saem do código da view.
Não roda Streamlit.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

import api.controle_financeiro_payload as cf
import core.cartao_credito as cc
import views.controle_financeiro as view
from core.utils import fmt_moeda
from tests.test_api_controle_financeiro_cartao_payload import ABR, MAI, _txs
from tests.test_cartao_credito_core import _tx

JUN = date(2026, 6, 10)


def _fatura():
    """Três meses, dois cartões, parceladas, recorrência, tarifa, estorno e pagamento."""
    return _txs() + [
        _tx(20, "ASSINATURA TESTE", 30, ABR, categoria="Assinaturas", final="1111"),
        _tx(21, "ASSINATURA TESTE", 30, MAI, categoria="Assinaturas", final="1111"),
        _tx(22, "ASSINATURA TESTE", 30, JUN, categoria="Assinaturas", final="1111"),
        _tx(23, "SOFA TESTE", 400, JUN, categoria="Casa", final="2222", parcela_atual=1,
            total_parcelas=4),
        _tx(24, "JUROS TESTE", 12, JUN, categoria="Tarifas", final="1111"),
    ]


@pytest.fixture
def leitor(monkeypatch):
    estado = {"txs": _fatura()}
    monkeypatch.setattr(cf, "get_transacoes_cartao_credito_estrito", lambda: estado["txs"])
    monkeypatch.setattr(cf.settings, "MOCK_MODE", False)
    return estado


ESCOLHAS = [
    # ano, mes, final, categoria, tipo, texto, parceladas, valor_minimo
    (None, None, "Todos", "Todas", "Todos", "", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "", False, 0.0),
    (2026, 5, "Todos", "Todas", "Todos", "", False, 0.0),
    (2026, 6, "2222", "Todas", "Todos", "", False, 0.0),
    ("todos", "todos", "Todos", "Mercado", "compra", "", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "assinatura", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "", True, 0.0),
    (2026, "todos", "Todos", "Todas", "tarifa", "", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "", False, 100.0),
    (2026, 6, "Todos", "Todas", "estorno", "", False, 0.0),
]


def _como_a_view(txs, ano, mes, final, categoria, tipo, texto, parceladas, valor_minimo,
                 ref=(2026, 12)):
    """O que ``_tab_cartao`` faz até o quadro filtrado, para as escolhas do usuário."""
    df_all = cc.card_rows_dataframe(txs)
    opcoes = cc.opcoes_filtros_cartao(df_all)
    ano_padrao, mes_padrao = cc.padrao_ano_mes(df_all, *ref)
    if ano == "todos":
        year = "Todos"
    else:
        year = ano if ano in opcoes["anos"] else (ano_padrao if ano_padrao is not None else "Todos")
    month = None if mes == "todos" else (mes if mes is not None else mes_padrao)
    return df_all, cc.apply_card_filters(df_all, {
        "year": year, "month": month, "card": final, "category": categoria, "movement": tipo,
        "search": texto, "only_installments": parceladas, "min_value": valor_minimo})


def test_a_view_usa_as_mesmas_funcoes_de_core_que_a_api():
    """Nenhuma cópia local: o nome importado na view e na API é a função de core."""
    pares = {
        "_apply_card_filters": "apply_card_filters", "_card_rows_dataframe": "card_rows_dataframe",
        "_prepare_category_analysis": "prepare_category_analysis",
        "_prepare_future_invoice_projection": "prepare_future_invoice_projection",
        "_prepare_installment_analysis": "prepare_installment_analysis",
        "_prepare_merchant_analysis": "prepare_merchant_analysis",
        "_prepare_non_consumption": "prepare_non_consumption",
        "_summary_credit_card": "summary_credit_card",
        "insights_cartao": "insights_cartao", "padrao_ano_mes": "padrao_ano_mes",
        "opcoes_filtros_cartao": "opcoes_filtros_cartao",
    }
    for nome_view, nome_core in pares.items():
        assert getattr(view, nome_view) is getattr(cc, nome_core), nome_view
        if hasattr(cf, nome_core):
            assert getattr(cf, nome_core) is getattr(cc, nome_core), nome_core
    assert cf.TIPOS_LANCAMENTO is cc.TIPOS_LANCAMENTO


@pytest.mark.parametrize("ano,mes,final,categoria,tipo,texto,parceladas,minimo", ESCOLHAS)
def test_secoes_da_api_batem_com_o_que_a_view_calcula(leitor, ano, mes, final, categoria, tipo,
                                                      texto, parceladas, minimo):
    r = cf.montar_cartao(2026, 12, ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    df_all, df = _como_a_view(leitor["txs"], ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    assert r["opcoes"]["anos"] == cc.opcoes_filtros_cartao(df_all)["anos"]
    if df.empty:
        assert r["sem_resultado"] is True and r["kpis"] is None
        return
    assert r["sem_resultado"] is False

    cat = cc.prepare_category_analysis(df)
    assert [(c["categoria"], c["total"], c["transacoes"], c["ticket_medio"], c["pct"])
            for c in r["categorias"]] == list(cat.itertuples(index=False, name=None))

    est = cc.prepare_merchant_analysis(df).head(10)
    assert [(e["estabelecimento"], e["categoria"], e["total"], e["transacoes"], e["maior"], e["pct"],
             e["meses_recorrentes"]) for e in r["estabelecimentos"]] == [
        (x["Estabelecimento"], x["Categoria principal"], x["Total (R$)"], x["Transações"],
         x["Maior compra"], x["% compras"], x["Meses recorrentes"]) for _, x in est.iterrows()]

    parc = cc.prepare_installment_analysis(df)
    assert [(p["estabelecimento"], p["categoria"], p["final"], p["parcela_atual"],
             p["total_parcelas"], p["valor_mes"], p["restantes"], p["pendente"])
            for p in r["parcelas"]["linhas"]] == list(parc.head(12).itertuples(index=False, name=None))
    assert [(p["estabelecimento"], p["pendente"]) for p in r["parcelas"]["grafico"]] == [
        (x["Estabelecimento"], x["Pendente estimado"]) for _, x in parc.head(10).iterrows()]

    proj = cc.prepare_future_invoice_projection(df)
    assert [(p["mes"], p["valor"], p["parcelas"]) for p in r["parcelas"]["projecao"]] == list(
        proj.itertuples(index=False, name=None))
    assert [p["ano_mes"] for p in r["parcelas"]["projecao"]] == sorted(
        p["ano_mes"] for p in r["parcelas"]["projecao"])

    nao = cc.prepare_non_consumption(df)
    assert [(x["tipo"], x["descricao"], x["categoria"], x["valor"]) for x in r["fora_do_consumo"]["linhas"]] == [
        (x["Tipo"], x["Descrição"], x["Categoria"], x["Valor (R$)"]) for _, x in nao.head(20).iterrows()]
    por_tipo = (df[df["tipo_lancamento"].isin(["tarifa", "estorno", "pagamento", "ajuste"])]
                .groupby("tipo_lancamento", as_index=False).agg(total=("valor_abs", "sum"))
                .sort_values("total", ascending=True))
    assert [(x["tipo"], x["total"]) for x in r["fora_do_consumo"]["por_tipo"]] == list(
        por_tipo.itertuples(index=False, name=None))

    compras = df[df["tipo_lancamento"] == "compra"]
    if compras["ano_mes"].nunique() < 2:
        assert r["evolucao"] == []
    else:
        # A mesma série que a view manda ao chat (``_evolucao_compras_mensal``), em dois formatos.
        assert [(x["rotulo"], round(x["total"], 2)) for x in r["evolucao"]] == [
            (x["label"], x["total"]) for x in view._evolucao_compras_mensal(df)]

    esperados = cc.insights_cartao(df, proj)
    assert [(i["tom"], i["texto"]) for i in r["insights"]] == [
        ({"warning": "alerta", "success": "positivo", "info": "info"}[n], t) for n, t in esperados]
    assert r["lancamentos"]["total"] == len(df)


# ── KPIs: texto e cor lidos da própria view ──────────────────────────────────

class _Coluna:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _cartoes_da_view(df):
    """Roda ``_render_summary_cards`` com o ``st`` gravando os ``_kpi_card`` que ela monta."""
    gravados: list[tuple[str, str, str, str]] = []

    class _St:
        @staticmethod
        def columns(n, **_k):
            return [_Coluna() for _ in range(n)]

        @staticmethod
        def markdown(html, **_k):
            gravados.append(html)

    original_st, original_card = view.st, view._kpi_card
    view.st = _St
    view._kpi_card = lambda titulo, valor, descricao, cor: (titulo, valor, descricao, cor)
    try:
        view._render_summary_cards(df)
    finally:
        view.st, view._kpi_card = original_st, original_card
    return gravados


COR_TOM = {view._COR_DESPESA: "negativo", view._COR_RECEITA: "positivo", view._COR_INVEST: "info",
           view._COR_NEUTRO: "info", "#F6C90E": "alerta"}
ORDEM = ["total_compras", "total_liquido", "ticket_medio", "maior_compra", "parceladas", "tarifas",
         "estornos", "categoria_dominante"]


@pytest.mark.parametrize("ano,mes,final,categoria,tipo,texto,parceladas,minimo", ESCOLHAS)
def test_kpis_da_api_tem_o_texto_o_valor_e_o_tom_dos_cartoes_da_view(
        leitor, ano, mes, final, categoria, tipo, texto, parceladas, minimo):
    r = cf.montar_cartao(2026, 12, ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    _, df = _como_a_view(leitor["txs"], ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    if df.empty:
        pytest.skip("filtro sem resultado: a view não desenha os cartões")
    cartoes = _cartoes_da_view(df)
    assert len(cartoes) == 8
    for chave, (_titulo, valor_txt, descricao, cor) in zip(ORDEM, cartoes, strict=True):
        k = r["kpis"][chave]
        assert k["descricao"] == descricao, chave
        assert k["tom"] == COR_TOM[cor], chave
        if chave == "categoria_dominante":
            assert k["valor"] == valor_txt
        else:
            assert fmt_moeda(k["valor"]) == valor_txt, chave


# ── tabela detalhada ─────────────────────────────────────────────────────────

def _tabela_como_a_view(df):
    """O ramo "só leitura" do expander "Tabela detalhada de lançamentos" de ``_tab_cartao``."""
    detail = df.sort_values(["data_vencimento", "data_compra"], ascending=[False, False]).copy()
    detail["Vencimento"] = detail["data_vencimento"].dt.strftime("%d/%m/%Y")
    detail["Compra"] = detail["data_compra"].dt.strftime("%d/%m/%Y")
    detail["Tipo"] = detail["tipo_lancamento"].str.title()
    detail["Valor fatura"] = detail["valor_fatura"]
    detail["Recorrência"] = detail["recorrencia_status"].map(
        {"recorrente": "Recorrente", "possivel": "Possível"}).fillna("—")
    cols = ["Vencimento", "Compra", "final_cartao", "Tipo", "estabelecimento", "categoria",
            "installment_label", "Recorrência", "Valor fatura", "source"]
    return detail[cols].rename(columns={
        "final_cartao": "Final", "estabelecimento": "Descrição", "categoria": "Categoria",
        "installment_label": "Parcela", "source": "Origem"})


def _br(iso: str | None) -> str | None:
    return None if iso is None else pd.Timestamp(iso).strftime("%d/%m/%Y")


@pytest.mark.parametrize("ano,mes", [(None, None), ("todos", "todos"), (2026, 6)])
def test_tabela_detalhada_tem_as_colunas_e_a_ordem_da_view(leitor, ano, mes):
    r = cf.montar_cartao(2026, 12, ano, mes)
    _, df = _como_a_view(leitor["txs"], ano, mes, "Todos", "Todas", "Todos", "", False, 0.0)
    esperado = _tabela_como_a_view(df)
    linhas = r["lancamentos"]["linhas"]
    assert r["lancamentos"]["total"] == len(esperado) == len(linhas)
    assert [(_br(x["vencimento"]), _br(x["compra"]), x["final"], x["tipo"], x["descricao"],
             x["categoria"], x["parcela"], x["recorrencia"], x["valor_fatura"], x["origem"])
            for x in linhas] == list(esperado.itertuples(index=False, name=None))


def test_a_view_chama_o_leitor_comum_e_a_api_o_estrito():
    """O leitor comum só engole o erro do estrito: as duas leituras são a mesma consulta."""
    import inspect

    import core.controle as controle
    assert "get_transacoes_cartao_credito_estrito" in inspect.getsource(
        controle.get_transacoes_cartao_credito)
    assert cf.get_transacoes_cartao_credito_estrito is controle.get_transacoes_cartao_credito_estrito


def test_a_revisar_bate_com_o_painel_da_view(leitor):
    from core.card_categorization import REVIEW_SENTINEL

    leitor["txs"] = _fatura() + [_tx(30, "LOJA NOVA", 40, ABR, categoria=REVIEW_SENTINEL),
                                 _tx(31, "OUTRA NOVA", 60, MAI, categoria=REVIEW_SENTINEL)]
    df_all = cc.card_rows_dataframe(leitor["txs"])
    esperado = len(df_all[df_all["categoria"] == REVIEW_SENTINEL])
    assert cf.montar_cartao(2026, 5, final="2222")["a_revisar"] == esperado == 2


def test_mock_nao_e_dado_real(leitor, monkeypatch):
    monkeypatch.setattr(cf.settings, "MOCK_MODE", True)
    leitor["txs"] = []
    r = cf.montar_cartao(2026, 5)
    assert r["vazio"] is True and r["meta"]["fonte_rotulo"] == "Modo mock"
