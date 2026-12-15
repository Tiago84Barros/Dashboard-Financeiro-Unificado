"""Montador da aba Cartão de Crédito do Controle Financeiro (``montar_cartao``).

Só dado sintético. O leitor estrito de lançamentos do cartão, no módulo da API, é
trocado; nada toca banco nem rede. As contas em si moram em ``core.cartao_credito``
(testadas lá); aqui se confere o que o montador junta, o tom dos KPIs e o contrato.
"""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

import api.controle_financeiro_payload as cf
from api.comum import TelaIndisponivel
from core.card_categorization import REVIEW_SENTINEL
from tests.test_cartao_credito_core import _tx

ABR, MAI = date(2026, 4, 10), date(2026, 5, 10)


def _txs() -> list[dict]:
    """Dois cartões, dois meses, os cinco tipos de lançamento."""
    return [
        _tx(1, "MERCADO TESTE", 200, ABR, categoria="Mercado", final="1111"),
        _tx(2, "MERCADO TESTE", 100, MAI, categoria="Mercado", final="1111"),
        _tx(3, "NOTEBOOK TESTE", 500, MAI, categoria="Compras", final="2222",
            parcela_atual=3, total_parcelas=10),
        _tx(4, "ANUIDADE TESTE", 90, MAI, categoria="Tarifas", final="2222"),
        _tx(5, "ESTORNO LOJA TESTE", 50, MAI, categoria="Compras", final="2222",
            tipo_fluxo="income"),
        _tx(6, "PAGAMENTO FATURA", 300, MAI, categoria="Pagamento de Cartão", final="1111",
            tipo_fluxo="transfer"),
    ]


@pytest.fixture
def leitor(monkeypatch):
    estado = {"txs": _txs(), "chamadas": 0}

    def ler():
        estado["chamadas"] += 1
        if isinstance(estado["txs"], Exception):
            raise estado["txs"]
        return estado["txs"]

    monkeypatch.setattr(cf, "get_transacoes_cartao_credito_estrito", ler)
    monkeypatch.setattr(cf.settings, "MOCK_MODE", False)
    return estado


CHAVES = {"meta", "vazio", "a_revisar", "a_revisar_linhas", "filtros", "padroes", "opcoes", "sem_resultado", "kpis", "categorias",
          "estabelecimentos", "parcelas", "fora_do_consumo", "evolucao", "lancamentos",
          "insights", "comparativo", "compromisso", "avisos"}


# ── caminho feliz ────────────────────────────────────────────────────────────

def test_caminho_feliz_traz_todas_as_secoes(leitor):
    r = cf.montar_cartao(2026, 5)
    assert set(r) == CHAVES
    assert r["vazio"] is False and r["sem_resultado"] is False
    assert r["a_revisar"] == 0
    assert r["filtros"] == {"ano": 2026, "mes": 5, "final": "Todos", "categoria": "Todas",
                            "tipo": "Todos", "texto": "", "parceladas": False, "valor_minimo": 0.0}
    assert r["opcoes"]["anos"] == [2026]
    assert r["opcoes"]["finais"] == ["1111", "2222"]
    assert r["opcoes"]["categorias"] == ["Compras", "Mercado", "Pagamento de Cartão", "Tarifas"]
    assert r["opcoes"]["tipos"] == ["Todos", "compra", "tarifa", "estorno", "pagamento", "ajuste"]
    assert r["opcoes"]["meses"][0] == {"valor": 1, "rotulo": "01 - Jan"}
    assert r["opcoes"]["meses"][11] == {"valor": 12, "rotulo": "12 - Dez"}
    assert len(r["opcoes"]["meses"]) == 12
    assert r["meta"] == {"fonte_rotulo": "Dados reais", "fonte_tom": "positivo"}
    assert r["avisos"] == []
    json.dumps(r, allow_nan=False)


def test_meta_diz_modo_mock_e_dados_reais(leitor, monkeypatch):
    real = cf.montar_cartao(2026, 5)["meta"]
    monkeypatch.setattr(cf.settings, "MOCK_MODE", True)
    leitor["txs"] = []
    mock = cf.montar_cartao(2026, 5)["meta"]
    assert real["fonte_rotulo"] == "Dados reais"
    assert mock["fonte_rotulo"] == "Modo mock"
    assert real != mock


def test_o_montador_so_le_uma_vez(leitor):
    cf.montar_cartao(2026, 5)
    assert leitor["chamadas"] == 1


# ── ano e mês ────────────────────────────────────────────────────────────────

def test_padrao_usa_o_mes_de_referencia_quando_ha_lancamento(leitor):
    f = cf.montar_cartao(2026, 4)["filtros"]
    assert (f["ano"], f["mes"]) == (2026, 4)


def test_padrao_cai_no_ultimo_mes_com_lancamento_se_o_de_referencia_nao_tem(leitor):
    f = cf.montar_cartao(2026, 12)["filtros"]
    assert (f["ano"], f["mes"]) == (2026, 5)


def test_padrao_cai_no_ano_mais_recente_se_o_de_referencia_nao_tem(leitor):
    f = cf.montar_cartao(2030, 7)["filtros"]
    assert (f["ano"], f["mes"]) == (2026, 5)


def test_padroes_sao_o_ano_e_o_mes_que_os_filtros_abrem(leitor):
    r = cf.montar_cartao(2026, 12)
    assert r["padroes"] == {"ano": 2026, "mes": 5}


def test_padroes_nao_mudam_quando_o_usuario_filtra_outro_periodo(leitor):
    r = cf.montar_cartao(2026, 5, ano=2026, mes=4)
    assert r["padroes"] == {"ano": 2026, "mes": 5}
    assert (r["filtros"]["ano"], r["filtros"]["mes"]) == (2026, 4)


def test_padroes_sem_fatura_nao_inventam_periodo(leitor):
    leitor["txs"] = []
    r = cf.montar_cartao(2026, 5)
    assert r["padroes"]["ano"] is None
    json.dumps(r["padroes"], allow_nan=False)


def test_ano_e_mes_todos_nao_filtram(leitor):
    r = cf.montar_cartao(2026, 5, ano="todos", mes="todos")
    assert r["filtros"]["ano"] is None and r["filtros"]["mes"] is None
    assert r["lancamentos"]["total"] == 6
    assert [p["ano_mes"] for p in r["evolucao"]] == ["2026-04", "2026-05"]


def test_ano_e_mes_inteiros_valem(leitor):
    r = cf.montar_cartao(2026, 5, ano=2026, mes=4)
    assert (r["filtros"]["ano"], r["filtros"]["mes"]) == (2026, 4)
    assert r["lancamentos"]["total"] == 1


def test_ano_sem_lancamento_cai_no_padrao(leitor):
    r = cf.montar_cartao(2026, 5, ano=1999)
    assert r["filtros"]["ano"] == 2026


def test_mes_todos_com_ano_padrao(leitor):
    r = cf.montar_cartao(2026, 5, mes="todos")
    assert r["filtros"]["ano"] == 2026 and r["filtros"]["mes"] is None
    assert r["lancamentos"]["total"] == 6


# ── filtros ──────────────────────────────────────────────────────────────────

def test_final_e_categoria_fora_das_opcoes_voltam_para_todos(leitor):
    r = cf.montar_cartao(2026, 5, final="9999", categoria="Inexistente", tipo="outro")
    f = r["filtros"]
    assert (f["final"], f["categoria"], f["tipo"]) == ("Todos", "Todas", "Todos")
    assert r["lancamentos"]["total"] == 5


def test_filtros_aplicados_recortam_o_resultado(leitor):
    r = cf.montar_cartao(2026, 5, final="2222", tipo="compra")
    assert r["filtros"]["final"] == "2222" and r["filtros"]["tipo"] == "compra"
    assert [x["descricao"] for x in r["lancamentos"]["linhas"]] == ["NOTEBOOK TESTE"]
    assert r["kpis"]["total_compras"]["valor"] == 500.0


def test_texto_parceladas_e_valor_minimo(leitor):
    assert cf.montar_cartao(2026, 5, texto="mercado")["lancamentos"]["total"] == 1
    assert cf.montar_cartao(2026, 5, parceladas=True)["lancamentos"]["total"] == 1
    r = cf.montar_cartao(2026, 5, valor_minimo=150.0)
    assert r["lancamentos"]["total"] == 2 and r["filtros"]["valor_minimo"] == 150.0
    assert cf.montar_cartao(2026, 5, valor_minimo=-5)["filtros"]["valor_minimo"] == 0.0


def test_opcoes_vem_de_todos_os_lancamentos_nao_do_filtro(leitor):
    r = cf.montar_cartao(2026, 5, final="2222")
    assert r["opcoes"]["finais"] == ["1111", "2222"]


# ── vazio, sem resultado, a revisar ──────────────────────────────────────────

def test_sem_fatura_importada_e_vazio_e_nao_e_falha(leitor):
    leitor["txs"] = []
    r = cf.montar_cartao(2026, 5)
    assert set(r) == CHAVES
    assert r["vazio"] is True and r["sem_resultado"] is False
    assert r["kpis"] is None and r["categorias"] == [] and r["estabelecimentos"] == []
    assert r["parcelas"] == {"linhas": [], "grafico": [], "projecao": []}
    assert r["fora_do_consumo"] == {"por_tipo": [], "linhas": []}
    assert r["evolucao"] == [] and r["insights"] == [] and r["a_revisar"] == 0
    assert r["lancamentos"] == {"linhas": [], "total": 0, "limite": 500}
    assert r["comparativo"] is None and r["compromisso"] is None
    assert r["opcoes"]["anos"] == [] and len(r["opcoes"]["meses"]) == 12
    json.dumps(r, allow_nan=False)


def test_so_lancamentos_que_nao_sao_de_fatura_tambem_e_vazio(leitor):
    leitor["txs"] = [_tx(1, "X", 10, MAI, source="manual")]
    assert cf.montar_cartao(2026, 5)["vazio"] is True


def test_filtro_sem_resultado(leitor):
    r = cf.montar_cartao(2026, 5, texto="nada disso existe")
    assert r["sem_resultado"] is True and r["vazio"] is False
    assert r["kpis"] is None and r["categorias"] == [] and r["lancamentos"]["total"] == 0
    assert r["insights"] == [] and r["evolucao"] == []
    assert len(r["opcoes"]["finais"]) == 2  # as opções seguem, para o usuário desfazer o filtro
    json.dumps(r, allow_nan=False)


def test_a_revisar_conta_sobre_todos_os_lancamentos(leitor):
    leitor["txs"] = _txs() + [
        _tx(7, "LOJA NOVA", 40, ABR, categoria=REVIEW_SENTINEL),
        _tx(8, "OUTRA LOJA", 60, MAI, categoria=REVIEW_SENTINEL, final="2222"),
    ]
    r = cf.montar_cartao(2026, 5, ano=2026, mes=5, final="1111", texto="mercado")
    assert r["a_revisar"] == 2  # um é de abril e o outro é de outro cartão: ainda contam


# ── KPIs ─────────────────────────────────────────────────────────────────────

def test_kpis_com_texto_e_tom_da_view(leitor):
    k = cf.montar_cartao(2026, 5)["kpis"]
    assert list(k) == ["total_compras", "total_liquido", "ticket_medio", "maior_compra",
                       "parceladas", "tarifas", "estornos", "categoria_dominante"]
    assert k["total_compras"] == {"valor": 600.0, "descricao": "2 compra(s) no filtro.",
                                  "tom": "negativo"}
    # compras 600 + tarifa 90 - estorno 50 - pagamento 300
    assert k["total_liquido"] == {"valor": 340.0,
                                  "descricao": "Compras + tarifas - estornos - pagamentos.",
                                  "tom": "negativo"}
    assert k["ticket_medio"] == {"valor": 300.0,
                                 "descricao": "Exclui pagamentos, estornos e tarifas.", "tom": "info"}
    assert k["maior_compra"] == {"valor": 500.0, "descricao": "NOTEBOOK TESTE", "tom": "alerta",
                                 "estabelecimento": "NOTEBOOK TESTE"}
    assert k["parceladas"] == {"valor": 500.0, "descricao": "1 lançamento(s) parcelado(s).",
                               "tom": "info"}
    assert k["tarifas"] == {"valor": 90.0, "descricao": "Anuidade, IOF, juros, multa e tarifas.",
                            "tom": "alerta"}
    assert k["estornos"] == {"valor": 50.0, "descricao": "Créditos abatidos na fatura.",
                             "tom": "positivo"}
    assert k["categoria_dominante"] == {"valor": "Compras", "descricao": "83.3% das compras reais.",
                                        "tom": "info"}


def test_total_liquido_negativo_tem_tom_positivo(leitor):
    leitor["txs"] = [_tx(1, "LOJA", 50, MAI), _tx(2, "PAGAMENTO FATURA", 300, MAI,
                                                  tipo_fluxo="transfer")]
    k = cf.montar_cartao(2026, 5)["kpis"]
    assert k["total_liquido"]["valor"] == -250.0 and k["total_liquido"]["tom"] == "positivo"


def test_maior_compra_corta_a_descricao_em_42_e_categoria_em_24(leitor):
    nome = "ESTABELECIMENTO COM NOME MUITO MAIS LONGO QUE QUARENTA E DOIS"
    cat = "Categoria com nome bem comprido demais"
    leitor["txs"] = [_tx(1, nome, 80, MAI, categoria=cat)]
    k = cf.montar_cartao(2026, 5)["kpis"]
    assert k["maior_compra"]["descricao"] == nome[:42]
    assert k["maior_compra"]["estabelecimento"] == nome
    assert k["categoria_dominante"]["valor"] == cat[:24]


def test_sem_compras_o_kpi_e_zero_com_traco(leitor):
    leitor["txs"] = [_tx(1, "PAGAMENTO FATURA", 300, MAI, tipo_fluxo="transfer")]
    k = cf.montar_cartao(2026, 5)["kpis"]
    assert k["total_compras"]["valor"] == 0.0 and k["ticket_medio"]["valor"] == 0.0
    assert k["maior_compra"]["descricao"] == "-"
    assert k["categoria_dominante"]["valor"] == "-"


# ── seções ───────────────────────────────────────────────────────────────────

def test_categorias_estabelecimentos_e_parcelas(leitor):
    r = cf.montar_cartao(2026, 5)
    assert r["categorias"] == [
        {"categoria": "Compras", "total": 500.0, "transacoes": 1, "ticket_medio": 500.0, "pct": pytest.approx(83.3333, abs=1e-3),
         "media_12m": 0.0, "dif_pct": None},
        {"categoria": "Mercado", "total": 100.0, "transacoes": 1, "ticket_medio": 100.0, "pct": pytest.approx(16.6667, abs=1e-3),
         "media_12m": 200.0, "dif_pct": -50.0},
    ]
    assert [e["estabelecimento"] for e in r["estabelecimentos"]] == ["NOTEBOOK TESTE", "MERCADO TESTE"]
    assert set(r["estabelecimentos"][0]) == {"estabelecimento", "categoria", "total", "transacoes",
                                             "maior", "pct", "recorrencia", "meses_recorrentes"}
    p = r["parcelas"]
    assert p["linhas"] == [{"estabelecimento": "NOTEBOOK TESTE", "categoria": "Compras",
                            "final": "2222", "parcela_atual": 3, "total_parcelas": 10,
                            "valor_mes": 500.0, "restantes": 7, "pendente": 3500.0}]
    assert p["grafico"] == [{"estabelecimento": "NOTEBOOK TESTE", "pendente": 3500.0}]
    assert [x["ano_mes"] for x in p["projecao"]] == [
        "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    assert p["projecao"][0] == {"mes": "Jun/2026", "ano_mes": "2026-06", "valor": 500.0, "parcelas": 1}


def test_estabelecimentos_corta_em_10_e_parcelas_em_12_e_10(leitor):
    leitor["txs"] = ([_tx(i, f"LOJA {chr(65 + i)}{chr(75 + i)}", 10 + i, MAI) for i in range(14)]
                     + [_tx(100 + i, f"PARCELADO {chr(65 + i)}{chr(75 + i)}", 50 + i, MAI,
                            parcela_atual=1, total_parcelas=3) for i in range(14)])
    r = cf.montar_cartao(2026, 5)
    assert len(r["estabelecimentos"]) == 10
    assert len(r["parcelas"]["linhas"]) == 12 and len(r["parcelas"]["grafico"]) == 10


def test_fora_do_consumo(leitor):
    f = cf.montar_cartao(2026, 5)["fora_do_consumo"]
    # ordem crescente de total, como o gráfico da view
    assert f["por_tipo"] == [{"tipo": "Estorno", "total": 50.0}, {"tipo": "Tarifa", "total": 90.0},
                             {"tipo": "Pagamento", "total": 300.0}]
    assert [x["tipo"] for x in f["linhas"]] == ["Pagamento", "Tarifa", "Estorno"]
    assert f["linhas"][0] == {"data": "2026-05-05", "tipo": "Pagamento", "descricao": "PAGAMENTO FATURA",
                              "categoria": "Pagamento de Cartão", "valor": 300.0}


def test_fora_do_consumo_corta_em_20_linhas(leitor):
    leitor["txs"] = [_tx(i, f"TARIFA {i}", 5 + i, MAI, categoria="Tarifas") for i in range(1, 26)]
    f = cf.montar_cartao(2026, 5)["fora_do_consumo"]
    assert len(f["linhas"]) == 20
    assert f["por_tipo"][0]["tipo"] == "Tarifa"  # as 25 somam num tipo só


def test_evolucao_so_com_dois_meses_ou_mais(leitor):
    um = cf.montar_cartao(2026, 5)
    assert um["evolucao"] == []
    dois = cf.montar_cartao(2026, 5, mes="todos")["evolucao"]
    assert dois == [{"ano_mes": "2026-04", "rotulo": "Abr/2026", "total": 200.0},
                    {"ano_mes": "2026-05", "rotulo": "Mai/2026", "total": 600.0}]


def test_lancamentos_ordem_colunas_e_rotulos(leitor):
    leitor["txs"] = _txs() + [_tx(9, "ASSINATURA TESTE", 30, ABR), _tx(10, "ASSINATURA TESTE", 30, MAI),
                              _tx(11, "ASSINATURA TESTE", 30, date(2026, 6, 10))]
    linhas = cf.montar_cartao(2026, 5, mes="todos")["lancamentos"]["linhas"]
    assert set(linhas[0]) == {"id", "vencimento", "compra", "final", "tipo", "descricao", "categoria",
                              "parcela", "recorrencia", "valor_fatura", "origem", "edicao"}
    venc = [x["vencimento"] for x in linhas]
    assert venc == sorted(venc, reverse=True)
    assert linhas[0]["vencimento"] == "2026-06-10" and linhas[0]["compra"] == "2026-06-05"
    nb = next(x for x in linhas if x["descricao"] == "NOTEBOOK TESTE")
    assert nb["parcela"] == "3/10" and nb["tipo"] == "Compra" and nb["final"] == "2222"
    assert nb["recorrencia"] == "—" and nb["origem"] == "csv" and nb["valor_fatura"] == 500.0
    assert {x["recorrencia"] for x in linhas if x["descricao"] == "ASSINATURA TESTE"} == {"Recorrente"}
    pg = next(x for x in linhas if x["descricao"] == "PAGAMENTO FATURA")
    assert pg["tipo"] == "Pagamento" and pg["valor_fatura"] == -300.0 and pg["parcela"] == "Unica"


def test_lancamentos_corta_em_500_e_total_e_o_real(leitor):
    leitor["txs"] = [_tx(i, f"LOJA {i}", 10, MAI) for i in range(600)]
    r = cf.montar_cartao(2026, 5)
    assert r["lancamentos"]["total"] == 600 and r["lancamentos"]["limite"] == 500
    assert len(r["lancamentos"]["linhas"]) == 500


# ── insights ─────────────────────────────────────────────────────────────────

def test_insights_mapeia_os_niveis(leitor):
    r = cf.montar_cartao(2026, 5)
    assert {i["tom"] for i in r["insights"]} <= {"info", "alerta", "positivo"}
    assert set(r["insights"][0]) == {"tom", "texto"}
    assert any(i["tom"] == "alerta" and "concentra" in i["texto"] for i in r["insights"])
    assert any(i["tom"] == "info" and "projetam" in i["texto"] for i in r["insights"])
    assert len(r["insights"]) <= 5


def test_insight_sem_alerta_e_positivo(leitor):
    leitor["txs"] = [_tx(1, "LOJA A", 50, MAI, categoria="Cat A"),
                     _tx(2, "LOJA B", 50, MAI, categoria="Cat B"),
                     _tx(3, "LOJA C", 50, MAI, categoria="Cat C")]
    insights = cf.montar_cartao(2026, 5)["insights"]
    assert [i["tom"] for i in insights] == ["positivo"]
    assert "Nenhum alerta relevante" in insights[0]["texto"]


# ── falhas ───────────────────────────────────────────────────────────────────

def test_leitor_falhando_vira_tela_indisponivel_nunca_vazio(leitor):
    leitor["txs"] = RuntimeError("senha=segredo host=db.interno")
    with pytest.raises(TelaIndisponivel) as e:
        cf.montar_cartao(2026, 5)
    assert str(e.value) == cf.CARTAO_INDISPONIVEL
    assert "segredo" not in str(e.value)


def test_falha_da_projecao_vira_aviso_e_secao_vazia(leitor, monkeypatch):
    def quebra(df, months=6):
        raise ValueError("falha")

    monkeypatch.setattr(cf, "prepare_future_invoice_projection", quebra)
    r = cf.montar_cartao(2026, 5)
    assert r["parcelas"]["projecao"] == []
    assert r["parcelas"]["linhas"] != []
    assert any("projeção" in a for a in r["avisos"])
    assert r["kpis"] is not None


def test_falha_dos_insights_vira_aviso_e_lista_vazia(leitor, monkeypatch):
    def quebra(*a, **k):
        raise ValueError("falha")

    monkeypatch.setattr(cf, "insights_cartao", quebra)
    r = cf.montar_cartao(2026, 5)
    assert r["insights"] == []
    assert any("insights" in a for a in r["avisos"])


# ── JSON ─────────────────────────────────────────────────────────────────────

def test_decimal_date_timestamp_e_nan_nao_quebram_o_json(leitor):
    sujo = _tx(1, "LOJA DECIMAL", 10, MAI)
    sujo["valor"] = Decimal("-123.45")
    sujo["id"] = Decimal("7")
    sujo["data"] = pd.Timestamp("2026-05-10")
    sujo["data_compra"] = pd.Timestamp("2026-05-02 13:00")
    sem_compra = _tx(2, "LOJA SEM COMPRA", 20, MAI)
    sem_compra["data_compra"] = None
    sem_compra["payment_date"] = None
    sem_compra["valor"] = float("nan")
    leitor["txs"] = [sujo, sem_compra, _tx(3, "LOJA CERTA", 30, MAI)]
    r = cf.montar_cartao(2026, 5, mes="todos")
    texto = json.dumps(r, allow_nan=False)  # NaN, Decimal, Timestamp: qualquer um quebraria
    assert "NaN" not in texto
    ids = {x["id"] for x in r["lancamentos"]["linhas"]}
    assert "7" in ids or 7 in ids
    linha = next(x for x in r["lancamentos"]["linhas"] if x["descricao"] == "LOJA DECIMAL")
    assert linha["compra"] == "2026-05-02" and linha["vencimento"] == "2026-05-10"


# ── edição da fatura e categorização (campos que os editores da web leem) ────

def test_edicao_traz_campos_gravados_com_magnitude_e_ids(leitor):
    txs = _txs()
    txs[2] = {**txs[2], "categoria_id": "cat-compras", "conta_id": "conta-cc"}
    leitor["txs"] = txs
    linhas = cf.montar_cartao(2026, 5, mes="todos")["lancamentos"]["linhas"]
    nb = next(x for x in linhas if x["descricao"] == "NOTEBOOK TESTE")
    assert nb["edicao"] == {
        "descricao": txs[2]["descricao"], "categoria_id": "cat-compras", "conta_id": "conta-cc",
        "conta": "Cartao Teste", "valor": 500.0, "parcela_atual": 3, "parcela_total": 10,
        "status": "settled",
    }
    pg = next(x for x in linhas if x["descricao"] == "PAGAMENTO FATURA")
    # Sem id no leitor (categoria ausente no banco), o campo sai None, nunca "nan".
    assert pg["edicao"]["categoria_id"] is None and pg["edicao"]["conta_id"] is None
    assert pg["edicao"]["valor"] == 300.0
    json.dumps(linhas)


def test_a_revisar_linhas_maior_valor_primeiro_e_ignora_filtro(leitor):
    leitor["txs"] = _txs() + [
        _tx(20, "LOJA TESTE PEQUENA", 15, ABR, categoria=REVIEW_SENTINEL),
        _tx(21, "LOJA TESTE GRANDE", 80, ABR, categoria=REVIEW_SENTINEL),
    ]
    # O filtro de maio não esconde os pendentes de abril: a lista é de toda a base.
    r = cf.montar_cartao(2026, 5, mes=5)
    assert r["a_revisar"] == 2
    assert r["a_revisar_linhas"] == [
        {"id": "21", "compra": "2026-04-05", "descricao": "LOJA TESTE GRANDE", "valor": 80.0},
        {"id": "20", "compra": "2026-04-05", "descricao": "LOJA TESTE PEQUENA", "valor": 15.0},
    ]


def test_a_revisar_linhas_vazia_sem_lancamento(leitor):
    leitor["txs"] = []
    assert cf.montar_cartao(2026, 5)["a_revisar_linhas"] == []


# ── fatura em foco: comparação e compromisso ─────────────────────────────────

def test_comparativo_do_mes_contra_o_anterior_e_a_media(leitor):
    r = cf.montar_cartao(2026, 5)
    c = r["comparativo"]
    assert "por_categoria" not in c
    assert (c["ano_mes"], c["rotulo"], c["total"]) == ("2026-05", "Mai/2026", 600.0)
    assert (c["anterior_ano_mes"], c["anterior_rotulo"], c["anterior"]) == ("2026-04", "Abr/2026", 200.0)
    assert c["variacao_anterior_pct"] == 200.0
    assert (c["media"], c["meses_media"], c["janela"], c["dif_media_pct"]) == (200.0, 1, 12, 200.0)
    assert (c["compras_novas"], c["parcelas_antigas"]) == (100.0, 500.0)
    assert r["compromisso"] == {"pendente": 3500.0, "compras": 1}
    json.dumps(r, allow_nan=False)


def test_comparativo_some_sem_mes_escolhido(leitor):
    r = cf.montar_cartao(2026, 5, mes="todos")
    assert r["comparativo"] is None
    assert all(c["media_12m"] is None and c["dif_pct"] is None for c in r["categorias"])
    assert r["compromisso"] == {"pendente": 3500.0, "compras": 1}


def test_falha_no_comparativo_vira_aviso_e_nao_derruba_a_tela(leitor, monkeypatch):
    def quebra(*_a, **_k):
        raise RuntimeError("detalhe interno")
    monkeypatch.setattr(cf, "comparativo_fatura", quebra)
    r = cf.montar_cartao(2026, 5)
    assert r["comparativo"] is None and r["kpis"] is not None
    assert r["avisos"] == ["Fonte indisponível: comparação com meses anteriores (RuntimeError)."]
