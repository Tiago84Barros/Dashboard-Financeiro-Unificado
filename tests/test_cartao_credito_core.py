"""Regras da aba Cartão de Crédito que moram em ``core/cartao_credito.py``.

Dados 100% sintéticos. As funções pandas foram movidas da view sem mudar o
corpo; aqui ficam presas as três funções novas (``padrao_ano_mes``,
``opcoes_filtros_cartao`` e ``insights_cartao``), o leitor estrito e a prova de
que a view usa o mesmo objeto do core (nada de cópia).
"""
from __future__ import annotations

import ast
import inspect
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest

import core.cartao_credito as cc
import core.controle as controle
from core.utils import fmt_moeda


def _tx(
    idx: int,
    descricao: str,
    valor: float,
    vencimento: date,
    *,
    categoria: str = "Compras",
    final: str = "1111",
    parcela_atual: int = 1,
    total_parcelas: int = 1,
    tipo_fluxo: str = "expense",
    source: str = "csv",
) -> dict:
    sufixo = (
        f"Parcela {parcela_atual}/{total_parcelas}"
        if total_parcelas > 1
        else "Parcela Unica"
    )
    compra = vencimento.replace(day=5)
    return {
        "id": str(idx),
        "descricao": f"{descricao} | Compra {compra:%d/%m/%Y} | Cartao {final} | {sufixo}",
        "valor": valor if tipo_fluxo == "income" else -abs(valor),
        "data": vencimento,
        "tipo": tipo_fluxo,
        "tipo_fluxo": tipo_fluxo,
        "status": "settled",
        "source": source,
        "categoria": categoria,
        "conta": "Cartao Teste",
        "account_type": "credit_card",
        "payment_date": compra,
        "data_compra": compra,
        "installment_current": parcela_atual,
        "installment_total": total_parcelas,
        "installment_group": f"grupo-{idx}" if total_parcelas > 1 else None,
    }


def _df(*txs: dict) -> pd.DataFrame:
    return cc.card_rows_dataframe(list(txs))


def _fatura_completa() -> pd.DataFrame:
    """Dois cartões, dois meses, os cinco tipos de lançamento."""
    abr, mai = date(2026, 4, 10), date(2026, 5, 10)
    return _df(
        _tx(1, "MERCADO TESTE", 200, abr, categoria="Mercado", final="1111"),
        _tx(2, "MERCADO TESTE", 100, mai, categoria="Mercado", final="1111"),
        _tx(3, "NOTEBOOK TESTE", 500, mai, categoria="Compras", final="2222",
            parcela_atual=3, total_parcelas=10),
        _tx(4, "ANUIDADE TESTE", 90, mai, categoria="Tarifas", final="2222"),
        _tx(5, "ESTORNO LOJA TESTE", 50, mai, categoria="Compras",
            final="2222", tipo_fluxo="income"),
        _tx(6, "PAGAMENTO FATURA", 300, mai, categoria="Pagamento de Cartão",
            final="1111", tipo_fluxo="transfer"),
    )


# ── a view usa o mesmo objeto do core ─────────────────────────────────────────

_NOMES_MOVIDOS = [
    "is_credit_card_invoice_source", "norm_ui_text", "to_timestamp",
    "extract_card_final", "clean_card_description", "normalize_merchant_name",
    "best_merchant_label", "classify_card_movement", "movement_invoice_value",
    "annotate_card_recurrence", "card_rows_dataframe", "apply_card_filters",
    "prepare_category_analysis", "prepare_merchant_analysis",
    "prepare_recurring_analysis", "prepare_future_invoice_projection",
    "prepare_installment_analysis", "prepare_non_consumption",
    "summary_credit_card",
]


@pytest.mark.parametrize("nome", _NOMES_MOVIDOS)
def test_a_view_usa_o_mesmo_objeto_do_core(nome):
    import views.controle_financeiro as cf

    assert getattr(cf, f"_{nome}") is getattr(cc, nome)


@pytest.mark.parametrize("nome", [
    "CC_IMPORTED_SOURCES", "CC_FEE_TERMS", "CC_PAYMENT_TERMS",
    "CC_REFUND_TERMS", "CC_MERCHANT_PREFIXES", "CC_MERCHANT_SUFFIXES",
])
def test_a_view_usa_as_mesmas_constantes_do_core(nome):
    import views.controle_financeiro as cf

    assert getattr(cf, f"_{nome}") is getattr(cc, nome)


def test_o_core_do_cartao_nao_importa_streamlit():
    arvore = ast.parse(inspect.getsource(cc))
    importados = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            importados.update(a.name.split(".")[0] for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            importados.add(no.module.split(".")[0])
    assert "streamlit" not in importados


def test_os_meses_do_core_sao_os_mesmos_da_view():
    import views.controle_financeiro as cf

    assert cf._MESES_PT == cc.MESES_PT


# ── padrao_ano_mes ────────────────────────────────────────────────────────────

def test_padrao_usa_a_referencia_quando_ela_existe_nos_dados():
    assert cc.padrao_ano_mes(_fatura_completa(), 2026, 4) == (2026, 4)


def test_padrao_cai_no_ano_mais_recente_e_no_ultimo_mes_quando_a_referencia_nao_existe():
    df = _df(
        _tx(1, "MERCADO TESTE", 10, date(2025, 11, 10)),
        _tx(2, "MERCADO TESTE", 10, date(2026, 4, 10)),
        _tx(3, "MERCADO TESTE", 10, date(2026, 5, 10)),
    )
    # ano da referência fora dos dados: pega o mais recente e o último mês dele
    assert cc.padrao_ano_mes(df, 2030, 3) == (2026, 5)
    # ano existe, mês não: mantém o ano e cai no último mês disponível nele
    assert cc.padrao_ano_mes(df, 2026, 7) == (2026, 5)
    # os meses só contam dentro do ano escolhido
    assert cc.padrao_ano_mes(df, 2025, 4) == (2025, 11)


def test_padrao_sem_ano_nos_dados_devolve_none_e_o_mes_de_referencia():
    assert cc.padrao_ano_mes(cc.card_rows_dataframe([]), 2026, 6) == (None, 6)
    sem_ano = pd.DataFrame({"ano_vencimento": [None], "mes_vencimento": [None]})
    assert cc.padrao_ano_mes(sem_ano, 2026, 6) == (None, 6)


# ── opcoes_filtros_cartao ─────────────────────────────────────────────────────

def test_opcoes_dos_filtros_saem_ordenadas_e_sem_vazios():
    opcoes = cc.opcoes_filtros_cartao(_fatura_completa())
    assert opcoes["anos"] == [2026]
    assert opcoes["finais"] == ["1111", "2222"]
    assert opcoes["categorias"] == [
        "Compras", "Mercado", "Pagamento de Cartão", "Tarifas",
    ]
    assert opcoes["tipos"] == [
        "Todos", "compra", "tarifa", "estorno", "pagamento", "ajuste",
    ]
    assert all(isinstance(a, int) for a in opcoes["anos"])


def test_opcoes_trazem_anos_em_ordem_decrescente():
    df = _df(
        _tx(1, "MERCADO TESTE", 10, date(2025, 11, 10)),
        _tx(2, "MERCADO TESTE", 10, date(2026, 4, 10)),
    )
    assert cc.opcoes_filtros_cartao(df)["anos"] == [2026, 2025]


def test_opcoes_de_df_vazio_nao_quebram():
    opcoes = cc.opcoes_filtros_cartao(cc.card_rows_dataframe([]))
    assert opcoes["anos"] == []
    assert opcoes["finais"] == []
    assert opcoes["categorias"] == []
    assert opcoes["tipos"][0] == "Todos"


# ── insights_cartao ───────────────────────────────────────────────────────────

def test_insights_de_df_vazio_devolve_lista_vazia():
    assert cc.insights_cartao(cc.card_rows_dataframe([]), None) == []


def test_insights_mais_abatimentos_do_que_consumo():
    df = _df(
        _tx(1, "PAGAMENTO FATURA", 300, date(2026, 5, 10),
            categoria="Pagamento de Cartão", tipo_fluxo="transfer"),
    )
    assert cc.insights_cartao(df, None) == [
        ("info", "O filtro atual mostra mais abatimentos/pagamentos do que consumo real."),
    ]


def test_insights_categoria_concentrada_aplica_escapar():
    df = _df(_tx(1, "LOJA TESTE", 100, date(2026, 5, 10), categoria="Casa <b>"))
    niveis = dict(cc.insights_cartao(df, None, escapar=lambda v: f"[{v}]"))
    texto = niveis["warning"]
    assert "[Casa <b>]" in texto
    assert "concentra 100.0% das compras reais" in texto


def test_insights_categoria_abaixo_de_40_por_cento_nao_alerta():
    df = _df(
        _tx(1, "LOJA UM", 100, date(2026, 5, 10), categoria="Casa"),
        _tx(2, "LOJA DOIS", 100, date(2026, 5, 10), categoria="Lazer"),
        _tx(3, "LOJA TRES", 100, date(2026, 5, 10), categoria="Saúde"),
    )
    assert cc.summary_credit_card(df)["categoria_pct"] < 40
    assert cc.insights_cartao(df, None) == [(
        "success",
        "Nenhum alerta relevante no filtro atual. A fatura está bem "
        "segmentada entre consumo, ajustes e parcelas.",
    )]


def test_insights_tarifas_citam_o_valor_formatado():
    df = _df(
        _tx(1, "LOJA UM", 100, date(2026, 5, 10), categoria="Casa"),
        _tx(2, "LOJA DOIS", 100, date(2026, 5, 10), categoria="Lazer"),
        _tx(3, "LOJA TRES", 100, date(2026, 5, 10), categoria="Saúde"),
        _tx(4, "ANUIDADE TESTE", 90, date(2026, 5, 10), categoria="Tarifas"),
    )
    assert cc.insights_cartao(df, None) == [(
        "warning",
        f"Foram identificados {fmt_moeda(90.0)} em tarifas/encargos. "
        "Vale conferir anuidade, IOF ou juros.",
    )]


def test_insights_parceladas_a_partir_de_30_por_cento():
    parcelada = _tx(1, "NOTEBOOK TESTE", 300, date(2026, 5, 10),
                    categoria="Compras", parcela_atual=1, total_parcelas=10)
    avista = _tx(2, "LOJA TESTE", 700, date(2026, 5, 10), categoria="Casa")
    # 300 / 1000 = 30% exatos: a regra é ">=", então alerta
    df = _df(parcelada, avista)
    textos = [t for n, t in cc.insights_cartao(df, None) if n == "warning"]
    assert any("Compras parceladas representam 30.0% das compras reais do filtro." == t
               for t in textos)

    # 10%: não alerta
    pouca = _df(
        _tx(1, "NOTEBOOK TESTE", 100, date(2026, 5, 10),
            categoria="Compras", parcela_atual=1, total_parcelas=10),
        _tx(2, "LOJA TESTE", 900, date(2026, 5, 10), categoria="Casa"),
        _tx(3, "OUTRA LOJA", 900, date(2026, 5, 10), categoria="Lazer"),
        _tx(4, "TERCEIRA LOJA", 900, date(2026, 5, 10), categoria="Saúde"),
    )
    assert not [t for _, t in cc.insights_cartao(pouca, None)
                if "parceladas" in t]


def test_insights_pico_da_projecao_vem_da_tabela_passada():
    df = _df(
        _tx(1, "LOJA UM", 100, date(2026, 5, 10), categoria="Casa"),
        _tx(2, "LOJA DOIS", 100, date(2026, 5, 10), categoria="Lazer"),
        _tx(3, "LOJA TRES", 100, date(2026, 5, 10), categoria="Saúde"),
    )
    projecao = pd.DataFrame({
        "Mês": ["Jun/2026", "Jul/2026"],
        "Valor projetado": [120.0, 480.0],
        "Parcelas futuras": [1, 2],
    })
    assert cc.insights_cartao(df, projecao) == [(
        "info",
        f"Parcelas já contratadas projetam {fmt_moeda(480.0)} para Jul/2026.",
    )]
    # projeção vazia ou ausente não gera linha
    assert cc.insights_cartao(df, projecao.iloc[0:0])[0][0] == "success"


def test_insights_recorrente_aplica_escapar_ao_estabelecimento():
    df = _df(
        _tx(1, "STREAMING PREMIUM", 60, date(2026, 3, 10), categoria="Assinaturas"),
        _tx(2, "STREAMING PREMIUM", 60, date(2026, 4, 10), categoria="Assinaturas"),
        _tx(3, "STREAMING PREMIUM", 60, date(2026, 5, 10), categoria="Assinaturas"),
        _tx(4, "LOJA UM", 100, date(2026, 5, 10), categoria="Casa"),
        _tx(5, "LOJA DOIS", 100, date(2026, 5, 10), categoria="Lazer"),
        _tx(6, "LOJA TRES", 100, date(2026, 5, 10), categoria="Saúde"),
    )
    resultado = cc.insights_cartao(df, None, escapar=lambda v: f"<{v}>")
    assert resultado == [(
        "info",
        "Gasto recorrente detectado: <STREAMING PREMIUM> aparece em 3 "
        f"mês(es), somando {fmt_moeda(180.0)}.",
    )]


def test_insights_corta_em_cinco_e_mantem_a_ordem_das_regras():
    df = _df(
        _tx(1, "STREAMING PREMIUM", 60, date(2026, 3, 10), categoria="Assinaturas"),
        _tx(2, "STREAMING PREMIUM", 60, date(2026, 4, 10), categoria="Assinaturas"),
        _tx(3, "STREAMING PREMIUM", 60, date(2026, 5, 10), categoria="Assinaturas"),
        _tx(4, "NOTEBOOK TESTE", 500, date(2026, 5, 10), categoria="Compras",
            parcela_atual=3, total_parcelas=10),
        _tx(5, "ANUIDADE TESTE", 90, date(2026, 5, 10), categoria="Tarifas"),
    )
    projecao = cc.prepare_future_invoice_projection(df)
    resultado = cc.insights_cartao(df, projecao)
    assert len(resultado) == 5
    assert [n for n, _ in resultado] == ["warning", "warning", "warning", "info", "info"]
    assert "concentra" in resultado[0][1]
    assert "tarifas/encargos" in resultado[1][1]
    assert "parceladas" in resultado[2][1]
    assert "Parcelas já contratadas" in resultado[3][1]
    assert "Gasto recorrente" in resultado[4][1]


# ── leitor estrito de lançamentos do cartão ──────────────────────────────────

def _sem_cache_do_leitor():
    controle.get_transacoes_cartao_credito.clear()


def test_leitor_estrito_do_cartao_sobe_a_falha_e_o_comum_devolve_lista_vazia(monkeypatch):
    _sem_cache_do_leitor()
    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle.settings, "OWNER_USER_ID", "usuario-teste-falha")
    monkeypatch.setattr("core.database.get_engine", lambda: None)

    with pytest.raises(RuntimeError):
        controle.get_transacoes_cartao_credito_estrito()
    assert controle.get_transacoes_cartao_credito() == []
    _sem_cache_do_leitor()


def test_leitor_do_cartao_em_modo_mock_devolve_lista_vazia_nos_dois(monkeypatch):
    _sem_cache_do_leitor()
    monkeypatch.setattr(controle.settings, "MOCK_MODE", True)

    assert controle.get_transacoes_cartao_credito_estrito() == []
    assert controle.get_transacoes_cartao_credito() == []
    _sem_cache_do_leitor()


def test_leitor_comum_do_cartao_devolve_o_mesmo_que_o_estrito_quando_funciona(monkeypatch):
    _sem_cache_do_leitor()
    linha = SimpleNamespace(
        id="1", description="MERCADO TESTE | Cartao 1111", amount=-42.5,
        due_date=date(2026, 5, 10), payment_date=date(2026, 5, 5),
        type="expense", status="settled", source="csv",
        installment_current=1, installment_total=1, installment_group=None,
        category_name="Mercado", account_name="Cartao Teste",
        account_type="credit_card",
    )

    class Resultado:
        def fetchall(self):
            return [linha]

    class Conexao:
        def execute(self, statement, params=None):
            assert "FROM   transactions t" in str(statement)
            return Resultado()

    class Motor:
        @contextmanager
        def connect(self):
            yield Conexao()

    monkeypatch.setattr(controle.settings, "MOCK_MODE", False)
    monkeypatch.setattr(controle.settings, "OWNER_USER_ID", "usuario-teste-ok")
    monkeypatch.setattr("core.database.get_engine", lambda: Motor())

    estrito = controle.get_transacoes_cartao_credito_estrito()
    assert len(estrito) == 1
    assert estrito[0]["categoria"] == "Mercado"
    assert estrito[0]["account_type"] == "credit_card"
    assert estrito[0]["data_compra"] == date(2026, 5, 5)
    assert controle.get_transacoes_cartao_credito() == estrito
    _sem_cache_do_leitor()


# ── comparativo da fatura (tela "Fatura em foco") ─────────────────────────────

_SEM_FILTRO = {"year": "Todos", "month": None, "card": "Todos", "category": "Todas",
               "movement": "Todos", "search": "", "only_installments": False, "min_value": 0.0}


def _historico() -> pd.DataFrame:
    """Jan a abr de 2026; fevereiro só tem pagamento (fatura sem compra no filtro)."""
    return _df(
        _tx(1, "MERCADO TESTE", 100, date(2026, 1, 10), categoria="Mercado"),
        _tx(2, "LOJA TESTE", 50, date(2026, 1, 10), categoria="Compras", final="2222"),
        _tx(3, "PAGAMENTO FATURA", 150, date(2026, 2, 10), categoria="Pagamento de Cartão",
            tipo_fluxo="transfer"),
        _tx(4, "MERCADO TESTE", 200, date(2026, 3, 10), categoria="Mercado"),
        _tx(5, "MERCADO TESTE", 300, date(2026, 4, 10), categoria="Mercado"),
        _tx(6, "NOTEBOOK TESTE", 60, date(2026, 4, 10), categoria="Compras",
            parcela_atual=3, total_parcelas=10),
    )


def test_comparativo_sem_mes_escolhido_devolve_none():
    df = _historico()
    assert cc.comparativo_fatura(df, _SEM_FILTRO, None, None) is None
    assert cc.comparativo_fatura(df, _SEM_FILTRO, 2026, None) is None
    assert cc.comparativo_fatura(cc.card_rows_dataframe([]), _SEM_FILTRO, 2026, 4) is None


def test_comparativo_contra_o_mes_anterior_e_a_media_das_faturas_importadas():
    c = cc.comparativo_fatura(_historico(), _SEM_FILTRO, 2026, 4)
    assert c["ano_mes"] == "2026-04"
    assert c["total"] == 360.0
    assert c["anterior_ano_mes"] == "2026-03"
    assert c["anterior"] == 200.0
    assert c["variacao_anterior_pct"] == 80.0
    # Jan (150), fev (0: fatura sem compra) e mar (200): a média divide por 3, não por 12.
    assert c["meses_media"] == 3
    assert c["media"] == round(350 / 3, 2)
    assert c["dif_media_pct"] == round((360 / round(350 / 3, 2) - 1) * 100, 1)


def test_comparativo_separa_parcelas_de_compras_antigas():
    c = cc.comparativo_fatura(_historico(), _SEM_FILTRO, 2026, 4)
    assert c["parcelas_antigas"] == 60.0
    assert c["compras_novas"] == 300.0


def test_comparativo_por_categoria_usa_a_media_da_janela():
    cats = cc.comparativo_fatura(_historico(), _SEM_FILTRO, 2026, 4)["por_categoria"]
    assert cats["Mercado"]["media"] == 100.0  # (100 + 0 + 200) / 3
    assert cats["Mercado"]["dif_pct"] == 200.0
    assert cats["Compras"]["media"] == round(50 / 3, 2)


def test_comparativo_respeita_os_outros_filtros():
    so_1111 = {**_SEM_FILTRO, "card": "1111", "year": 2026, "month": 4}
    c = cc.comparativo_fatura(_historico(), so_1111, 2026, 4)
    assert c["total"] == 360.0  # o notebook é do 1111 (final padrão)
    so_2222 = {**_SEM_FILTRO, "card": "2222"}
    c2 = cc.comparativo_fatura(_historico(), so_2222, 2026, 4)
    assert c2["total"] == 0.0
    # O 2222 só tem fatura em janeiro: fevereiro e março são do 1111 e não viram zero.
    assert c2["meses_media"] == 1
    assert c2["media"] == 50.0
    assert c2["anterior"] is None


def test_comparativo_nao_conta_fatura_de_outro_cartao_como_zero():
    df = _df(_tx(1, "MERCADO TESTE", 100, date(2026, 1, 10), final="1111"),
             _tx(2, "LOJA TESTE", 70, date(2026, 2, 10), final="2222"),
             _tx(3, "MERCADO TESTE", 100, date(2026, 3, 10), final="1111"))
    c = cc.comparativo_fatura(df, {**_SEM_FILTRO, "card": "1111"}, 2026, 3)
    assert c["anterior"] is None and c["variacao_anterior_pct"] is None
    assert c["meses_media"] == 1
    assert c["media"] == 100.0
    assert c["dif_media_pct"] == 0.0
    assert c["por_categoria"]["Compras"]["media"] == 100.0
    # Sem final escolhido, fevereiro é fatura importada e entra com os 70 do 2222.
    todos = cc.comparativo_fatura(df, _SEM_FILTRO, 2026, 3)
    assert todos["meses_media"] == 2 and todos["anterior"] == 70.0


def test_comparativo_sem_fatura_anterior_nem_historico():
    c = cc.comparativo_fatura(_historico(), _SEM_FILTRO, 2026, 1)
    assert c["anterior"] is None and c["variacao_anterior_pct"] is None
    assert c["media"] is None and c["dif_media_pct"] is None and c["meses_media"] == 0
    assert c["por_categoria"] == {}


def test_comparativo_vira_o_ano_no_mes_anterior():
    df = _df(_tx(1, "MERCADO TESTE", 100, date(2025, 12, 10), categoria="Mercado"),
             _tx(2, "MERCADO TESTE", 50, date(2026, 1, 10), categoria="Mercado"))
    c = cc.comparativo_fatura(df, _SEM_FILTRO, 2026, 1)
    assert c["anterior_ano_mes"] == "2025-12"
    assert c["anterior"] == 100.0
    assert c["variacao_anterior_pct"] == -50.0


def test_compromisso_soma_o_pendente_das_parcelas_abertas():
    df = _historico()
    abr = df[df["ano_mes"] == "2026-04"]
    comp = cc.compromisso_parcelas(abr)
    esperado = round(float(cc.prepare_installment_analysis(abr)["Pendente estimado"].sum()), 2)
    assert comp == {"pendente": esperado, "compras": 1}
    assert esperado > 0
    assert cc.compromisso_parcelas(abr[abr["is_parcelada"] == False]) == {"pendente": 0.0, "compras": 0}  # noqa: E712


def _mesma_compra_em_tres_faturas() -> pd.DataFrame:
    """Uma compra de 3 x R$ 100: as parcelas 1/3, 2/3 e 3/3, cada uma na sua fatura."""
    linhas = [_tx(10 + k, "NOTEBOOK TESTE", 100, date(2026, k, 10),
                  parcela_atual=k, total_parcelas=3) for k in (1, 2, 3)]
    for linha in linhas:
        linha["installment_group"] = "grupo-notebook"
    return _df(*linhas)


def test_compromisso_com_varias_faturas_le_so_a_parcela_mais_recente():
    """Achado do Codex no #964: com o mês "Todos", 1/3 e 2/3 somavam pendente já pago."""
    df = _mesma_compra_em_tres_faturas()
    assert cc.compromisso_parcelas(df) == {"pendente": 0.0, "compras": 0}
    ate_fev = df[df["ano_mes"] <= "2026-02"]
    assert cc.compromisso_parcelas(ate_fev) == {"pendente": 100.0, "compras": 1}
    # Equivalência: ver só a última fatura dá o mesmo que ver o histórico inteiro.
    assert cc.compromisso_parcelas(ate_fev) == cc.compromisso_parcelas(
        ate_fev[ate_fev["ano_mes"] == "2026-02"])


def test_tabela_de_parcelas_e_projecao_tambem_leem_a_parcela_mais_recente():
    df = _mesma_compra_em_tres_faturas()
    ate_fev = df[df["ano_mes"] <= "2026-02"]
    analise = cc.prepare_installment_analysis(ate_fev)
    assert len(analise) == 1
    assert analise.iloc[0]["Restantes"] == 1
    assert analise.iloc[0]["Pendente estimado"] == 100.0
    projecao = cc.prepare_future_invoice_projection(ate_fev)
    assert projecao["Parcelas futuras"].sum() == 1
    assert projecao["Valor projetado"].sum() == 100.0
    assert projecao.equals(cc.prepare_future_invoice_projection(
        ate_fev[ate_fev["ano_mes"] == "2026-02"]))
    assert cc.prepare_future_invoice_projection(df)["Parcelas futuras"].sum() == 0


def test_duas_compras_iguais_no_mesmo_grupo_continuam_duas():
    """Achado do Codex no #964: mesma loja, dia, final e parcelas dão o mesmo grupo."""
    linhas = [_tx(30, "LOJA TESTE", 100, date(2026, 1, 10), parcela_atual=1, total_parcelas=3),
              _tx(31, "LOJA TESTE", 200, date(2026, 1, 10), parcela_atual=1, total_parcelas=3)]
    for linha in linhas:
        linha["installment_group"] = "grupo-gemeo"
    df = _df(*linhas)
    assert cc.compromisso_parcelas(df) == {"pendente": 600.0, "compras": 2}
    analise = cc.prepare_installment_analysis(df)
    assert analise["Pendente estimado"].sum() == 600.0
    projecao = cc.prepare_future_invoice_projection(df)
    assert projecao["Valor projetado"].sum() == 600.0
    assert projecao["Parcelas futuras"].sum() == 4
