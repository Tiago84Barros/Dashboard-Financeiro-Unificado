"""O app web mostra os mesmos números da aba Cartão de Crédito do Streamlit.

Duas provas, sem cópia do código da view dentro do teste:
- as contas moram em ``core.cartao_credito`` e a view e a API importam a MESMA função
  (``is``): não há como divergirem;
- o que a API devolve bate com a saída real da view (``_fig_non_consumption``,
  ``_fig_monthly_evolution``, ``_evolucao_compras_mensal`` e ``_render_summary_cards``,
  esta com o ``streamlit`` trocado por um gravador, de onde saem texto e cor dos cartões).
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


# ano, mes, final, categoria, tipo, texto, parceladas, valor_minimo
ESCOLHAS = [
    (None, None, "Todos", "Todas", "Todos", "", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "", False, 0.0),
    (2026, 5, "Todos", "Todas", "Todos", "", False, 0.0),
    (2026, 6, "2222", "Todas", "Todos", "", False, 0.0),
    ("todos", "todos", "Todos", "Mercado", "compra", "", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "assinatura", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "", True, 0.0),
    (2026, "todos", "Todos", "Todas", "tarifa", "", False, 0.0),
    ("todos", "todos", "Todos", "Todas", "Todos", "", False, 100.0),
    ("todos", "todos", "Todos", "Todas", "estorno", "", False, 0.0),
]
# Filtro que não casa com nada: a tela diz "sem resultado" e não desenha os cartões.
ESCOLHA_VAZIA = ("todos", "todos", "Todos", "Todas", "Todos", "texto-que-nao-existe", False, 0.0)


def _filtrado(txs, ano, mes, final, categoria, tipo, texto, parceladas, valor_minimo, ref=(2026, 12)):
    """Os filtros da tela aplicados pela função de core (o mapeamento dos selectbox é o da view)."""
    df_all = cc.card_rows_dataframe(txs)
    opcoes = cc.opcoes_filtros_cartao(df_all)
    ano_padrao, mes_padrao = cc.padrao_filtros_cartao(df_all, *ref)
    year = "Todos" if ano == "todos" else (ano if ano in opcoes["anos"] else ano_padrao)
    month = None if mes == "todos" else (mes if mes is not None else mes_padrao)
    return df_all, cc.apply_card_filters(df_all, {
        "year": year, "month": month, "card": final, "category": categoria, "movement": tipo,
        "search": texto, "only_installments": parceladas, "min_value": valor_minimo})


# ── uma só função: a view e a API não têm cópia ──────────────────────────────

NOMES_COMPARTILHADOS = {
    # nome na view -> nome em core
    "_apply_card_filters": "apply_card_filters", "_card_rows_dataframe": "card_rows_dataframe",
    "_prepare_category_analysis": "prepare_category_analysis",
    "_prepare_future_invoice_projection": "prepare_future_invoice_projection",
    "_prepare_installment_analysis": "prepare_installment_analysis",
    "_prepare_merchant_analysis": "prepare_merchant_analysis",
    "_prepare_non_consumption": "prepare_non_consumption",
    "_summary_credit_card": "summary_credit_card",
    "insights_cartao": "insights_cartao", "padrao_filtros_cartao": "padrao_filtros_cartao",
    "opcoes_filtros_cartao": "opcoes_filtros_cartao",
    "totais_fora_do_consumo": "totais_fora_do_consumo",
    "evolucao_mensal_compras": "evolucao_mensal_compras",
    "ordenar_lancamentos_cartao": "ordenar_lancamentos_cartao",
    "tabela_detalhada_cartao": "tabela_detalhada_cartao",
}


@pytest.mark.parametrize("nome_view,nome_core", NOMES_COMPARTILHADOS.items())
def test_a_view_importa_de_core_a_mesma_funcao(nome_view, nome_core):
    assert getattr(view, nome_view) is getattr(cc, nome_core)


@pytest.mark.parametrize("nome", [
    "TIPOS_LANCAMENTO", "ROTULO_RECORRENCIA", "apply_card_filters", "card_rows_dataframe",
    "evolucao_mensal_compras", "insights_cartao", "opcoes_filtros_cartao",
    "ordenar_lancamentos_cartao", "padrao_filtros_cartao", "prepare_category_analysis",
    "prepare_future_invoice_projection", "prepare_installment_analysis",
    "prepare_merchant_analysis", "prepare_non_consumption", "summary_credit_card",
    "tabela_detalhada_cartao", "totais_fora_do_consumo",
])
def test_a_api_importa_de_core_a_mesma_funcao(nome):
    assert getattr(cf, nome) is getattr(cc, nome)


def test_a_view_nao_guarda_copia_das_contas_movidas():
    """As funções de desenho só desenham: nenhuma agregação de pandas sobrou nelas."""
    import inspect

    for nome in ("_fig_monthly_evolution", "_fig_non_consumption", "_evolucao_compras_mensal"):
        assert "groupby" not in inspect.getsource(getattr(view, nome)), nome
    assert "strftime" not in inspect.getsource(view._tab_cartao)


# ── a API contra a saída real da view ────────────────────────────────────────

@pytest.mark.parametrize("ano,mes,final,categoria,tipo,texto,parceladas,minimo", ESCOLHAS)
def test_secoes_da_api_batem_com_o_que_a_view_calcula(leitor, ano, mes, final, categoria, tipo,
                                                      texto, parceladas, minimo):
    r = cf.montar_cartao(2026, 12, ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    df_all, df = _filtrado(leitor["txs"], ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    assert r["opcoes"]["anos"] == cc.opcoes_filtros_cartao(df_all)["anos"]
    assert r["sem_resultado"] is False and not df.empty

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

    proj = cc.prepare_future_invoice_projection(df)
    assert [(p["mes"], p["valor"], p["parcelas"]) for p in r["parcelas"]["projecao"]] == list(
        proj.itertuples(index=False, name=None))

    nao = cc.prepare_non_consumption(df)
    assert [(x["tipo"], x["descricao"], x["categoria"], x["valor"])
            for x in r["fora_do_consumo"]["linhas"]] == [
        (x["Tipo"], x["Descrição"], x["Categoria"], x["Valor (R$)"])
        for _, x in nao.head(20).iterrows()]

    esperados = cc.insights_cartao(df, proj)
    assert [(i["tom"], i["texto"]) for i in r["insights"]] == [
        ({"warning": "alerta", "success": "positivo", "info": "info"}[n], t) for n, t in esperados]
    assert r["lancamentos"]["total"] == len(df)


def test_filtro_sem_resultado_nao_desenha_secoes(leitor):
    r = cf.montar_cartao(2026, 12, *ESCOLHA_VAZIA)
    _, df = _filtrado(leitor["txs"], *ESCOLHA_VAZIA)
    assert df.empty and r["sem_resultado"] is True and r["kpis"] is None
    assert r["categorias"] == [] and r["lancamentos"]["linhas"] == []


@pytest.mark.parametrize("ano,mes,final,categoria,tipo,texto,parceladas,minimo", ESCOLHAS)
def test_fora_do_consumo_bate_com_o_grafico_da_view(leitor, ano, mes, final, categoria, tipo,
                                                    texto, parceladas, minimo):
    """``por_tipo`` é o que o gráfico de barras da view plota (``_fig_non_consumption``)."""
    r = cf.montar_cartao(2026, 12, ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    _, df = _filtrado(leitor["txs"], ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    barras = view._fig_non_consumption(df).data[0]
    assert [x["total"] for x in r["fora_do_consumo"]["por_tipo"]] == list(barras.x)
    assert [x["tipo"].title() for x in r["fora_do_consumo"]["por_tipo"]] == list(barras.y)


@pytest.mark.parametrize("ano,mes,final,categoria,tipo,texto,parceladas,minimo", ESCOLHAS)
def test_evolucao_bate_com_o_grafico_e_com_a_serie_do_chat_da_view(
        leitor, ano, mes, final, categoria, tipo, texto, parceladas, minimo):
    r = cf.montar_cartao(2026, 12, ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    _, df = _filtrado(leitor["txs"], ano, mes, final, categoria, tipo, texto, parceladas, minimo)
    if df[df["tipo_lancamento"] == "compra"]["ano_mes"].nunique() < 2:
        # A view troca o gráfico pela legenda "Ainda não há meses suficientes".
        assert r["evolucao"] == []
        return
    linha = view._fig_monthly_evolution(df).data[0]
    assert [x["rotulo"] for x in r["evolucao"]] == list(linha.x)
    assert [x["total"] for x in r["evolucao"]] == list(linha.y)
    assert [(x["rotulo"], round(x["total"], 2)) for x in r["evolucao"]] == [
        (x["label"], x["total"]) for x in view._evolucao_compras_mensal(df)]
    assert [x["ano_mes"] for x in r["evolucao"]] == sorted(x["ano_mes"] for x in r["evolucao"])


def test_evolucao_com_um_mes_so_e_vazia_como_a_legenda_da_view(leitor):
    r = cf.montar_cartao(2026, 12, 2026, 5)
    assert r["evolucao"] == []


# ── KPIs: texto e cor lidos da própria view ──────────────────────────────────

class _Coluna:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


def _cartoes_da_view(df):
    """Roda ``_render_summary_cards`` com o ``st`` e o ``_kpi_card`` gravando o que ela monta."""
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
    _, df = _filtrado(leitor["txs"], ano, mes, final, categoria, tipo, texto, parceladas, minimo)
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

def _br(iso: str | None) -> str | None:
    return None if iso is None else pd.Timestamp(iso).strftime("%d/%m/%Y")


@pytest.mark.parametrize("ano,mes", [(None, None), ("todos", "todos"), (2026, 6)])
def test_tabela_detalhada_da_api_e_o_quadro_que_a_view_desenha(leitor, ano, mes):
    """A view desenha ``tabela_detalhada_cartao(ordenar_lancamentos_cartao(df))``: a API entrega as mesmas células."""
    r = cf.montar_cartao(2026, 12, ano, mes)
    _, df = _filtrado(leitor["txs"], ano, mes, "Todos", "Todas", "Todos", "", False, 0.0)
    esperado = cc.tabela_detalhada_cartao(cc.ordenar_lancamentos_cartao(df))
    assert list(esperado.columns) == cc.COLUNAS_TABELA_DETALHADA
    linhas = r["lancamentos"]["linhas"]
    assert r["lancamentos"]["total"] == len(esperado) == len(linhas)
    assert [(_br(x["vencimento"]), _br(x["compra"]), x["final"], x["tipo"], x["descricao"],
             x["categoria"], x["parcela"], x["recorrencia"], x["valor_fatura"], x["origem"])
            for x in linhas] == list(esperado.itertuples(index=False, name=None))


def test_tabela_detalhada_nao_altera_o_quadro_recebido(leitor):
    df = cc.card_rows_dataframe(leitor["txs"])
    antes = df.copy()
    cc.tabela_detalhada_cartao(cc.ordenar_lancamentos_cartao(df))
    pd.testing.assert_frame_equal(df, antes)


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


def test_filtros_padrao_da_api_sao_os_que_a_view_abre(leitor):
    df_all = cc.card_rows_dataframe(leitor["txs"])
    ano, mes = cc.padrao_filtros_cartao(df_all, 2026, 12)
    f = cf.montar_cartao(2026, 12)["filtros"]
    assert (f["ano"], f["mes"]) == (ano, mes)


def test_mock_nao_e_dado_real(leitor, monkeypatch):
    monkeypatch.setattr(cf.settings, "MOCK_MODE", True)
    leitor["txs"] = []
    r = cf.montar_cartao(2026, 5)
    assert r["vazio"] is True and r["meta"]["fonte_rotulo"] == "Modo mock"
