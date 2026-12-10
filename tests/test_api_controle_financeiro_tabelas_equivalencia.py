"""O app web mostra os mesmos números e opções do Streamlit na aba Tabelas.

Mesma entrada sintética; de um lado os montadores da API, do outro as funções de
``core`` que ``views.controle_financeiro`` (``_tab_tabelas``, ``_render_conciliacao`` e
``_render_bank_statement_section``) chama, usadas do jeito que a tela as usa. Não roda Streamlit.
"""
# ruff: noqa: F811  (as fixtures importadas são usadas como argumento)
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

import api.controle_financeiro_payload as cf
import core.controle_financeiro_painel as painel
import views.controle_financeiro as view
from core import orcamento as orc
from core.controle import _MESES_PT, _filtrar_transacoes
from tests.test_api_controle_financeiro_payload import _controle
from tests.test_api_controle_financeiro_tabelas_payload import (  # dados sintéticos compartilhados
    _lanc,
    _lancamentos,
    _mov,
    _par,
    base,  # noqa: F401  (fixture)
    extratos,  # noqa: F401  (fixture)
    lancamentos,  # noqa: F401  (fixture)
)


def test_a_view_usa_as_mesmas_funcoes_de_core_que_a_api():
    """Nenhuma cópia local: o nome importado na view é a função de core."""
    for nome in ("opcoes_consulta", "dias_disponiveis", "resumo_consulta", "rotulo_categoria_extrato",
                 "opcoes_extratos", "filtrar_extratos"):
        assert getattr(view, nome) is getattr(painel, nome), nome
        assert getattr(cf, nome) is getattr(painel, nome), nome
    assert view.TIPOS_CONSULTA is painel.TIPOS_CONSULTA
    assert view.LIMITE_TABELA is painel.LIMITE_TABELA is cf.LIMITE_TABELA
    assert cf.duplicatas_provaveis is orc.duplicatas_provaveis
    assert cf.TOLERANCIA_DIAS == orc.TOLERANCIA_DIAS


def _como_a_view(txs, tipo, categoria_pedida, ano_pedido, mes_pedido, dia_pedido, texto, fatura):
    """O que ``_tab_tabelas`` faz, passo a passo, para um conjunto de escolhas do usuário."""
    def leitor(**k):
        return _filtrar_transacoes(txs, k.get("tipo", "Todos"), k.get("categoria", "Todas"),
                                   k.get("ano"), k.get("mes"), k.get("dia"), k.get("texto", ""),
                                   k.get("incluir_fatura_cartao", False))

    todos = leitor(incluir_fatura_cartao=True)
    opcoes = painel.opcoes_consulta(todos)
    f_cat = categoria_pedida if categoria_pedida in ["Todas"] + opcoes["categorias"] else "Todas"
    anos = opcoes["anos"]
    # selectbox do ano: "Todos" + anos, índice 1 (o mais recente) por padrão.
    if ano_pedido == "todos":
        f_ano = None
    else:
        f_ano = ano_pedido if ano_pedido in anos else (anos[0] if anos else None)
    f_mes = mes_pedido if mes_pedido in range(1, 13) else None
    dias = painel.dias_disponiveis(todos, f_ano, f_mes)
    f_dia = dia_pedido if dia_pedido in dias else None
    periodo = leitor(tipo="Todos", categoria=f_cat, ano=f_ano, mes=f_mes, dia=f_dia,
                     texto=texto, incluir_fatura_cartao=fatura)
    return todos, opcoes, dias, painel.resumo_consulta(periodo, tipo)


ESCOLHAS = [
    # tipo, categoria, ano, mes, dia, texto, fatura
    ("Todos", "Todas", None, None, None, "", False),
    ("Todos", "Todas", "todos", None, None, "", False),
    ("Despesas", "Todas", 2026, 12, None, "", False),
    ("Despesas", "Todas", 2026, 12, None, "", True),
    ("Receitas", "Salário", "todos", None, None, "", False),
    ("Investimentos", "Todas", 2026, 12, 10, "", False),
    ("Todos", "Mercado", 2026, 12, 3, "mercado", False),
    ("Todos", "Inexistente", 1999, 13, 99, "", False),
    ("Despesas", "Moradia", 2025, 12, 3, "aluguel", True),
]


@pytest.mark.parametrize("tipo,cat,ano,mes,dia,texto,fatura", ESCOLHAS)
def test_consulta_da_api_bate_com_o_que_a_view_calcula(lancamentos, tipo, cat, ano, mes, dia,
                                                       texto, fatura):
    r = cf.montar_tabelas(tipo, cat, ano, mes, dia, texto, fatura)
    todos, opcoes, dias, resumo = _como_a_view(lancamentos["txs"], tipo, cat, ano, mes, dia,
                                               texto, fatura)
    assert r["opcoes"] == {**opcoes, "dias": dias}
    k = r["kpis"]
    assert k["total_filtrado"] == {"valor": resumo["total_filtrado"],
                                   "quantidade": len(resumo["linhas"])}
    assert (k["entradas"], k["saidas"], k["investimentos"]) == (
        resumo["entradas"], resumo["saidas"], resumo["investimentos"])
    # Mesmas linhas, na mesma ordem, cortadas no mesmo teto.
    esperadas = resumo["linhas"][:painel.LIMITE_TABELA]
    assert [x["id"] for x in r["linhas"]] == [t["id"] for t in esperadas]
    assert [x["valor"] for x in r["linhas"]] == [t["valor"] for t in esperadas]
    assert [x["data"] for x in r["linhas"]] == [t["data"].isoformat() for t in esperadas]
    assert r["total"] == len(resumo["linhas"])


def test_tipo_e_a_cor_da_linha_seguem_a_regra_da_tela(lancamentos):
    """O rótulo de tipo e o tom da linha vêm das mesmas funções que a view usa."""
    r = cf.montar_tabelas(ano=2026, mes=12)
    por_id = {t["id"]: t for t in lancamentos["txs"]}
    for linha in r["linhas"]:
        tx = por_id[linha["id"]]
        assert linha["tipo"] == painel.rotulo_tipo(tx) == tx["tipo_label"]
        assert linha["tom"] == painel.tom_lancamento(tx)


def test_legenda_de_corte_da_tela_bate_com_total_e_limite(lancamentos):
    """A view diz "Exibindo 200 de N" quando ``len(txs_f) >= 200``: a API entrega os dois números."""
    lancamentos["txs"] = [_lanc(i, "expense", -10.0, date(2026, 12, 3)) for i in range(230)]
    r = cf.montar_tabelas()
    assert r["total"] == 230 and r["limite"] == view.LIMITE_TABELA == 200
    assert len(r["linhas"]) == 200


def test_ano_padrao_e_o_primeiro_da_lista_de_opcoes_como_o_selectbox(lancamentos):
    r = cf.montar_tabelas()
    assert r["filtros"]["ano"] == r["opcoes"]["anos"][0]


def test_mes_do_filtro_usa_os_mesmos_numeros_da_lista_da_view(lancamentos):
    """A view lista "01 - Janeiro" a "12 - Dezembro": o número é o mês que a API aceita."""
    for m in range(1, 13):
        rotulo = f"{m:02d} - {_MESES_PT[m]}"
        assert int(rotulo.split(" - ")[0]) == m
        assert cf.montar_tabelas(ano="todos", mes=m)["filtros"]["mes"] == m


# ── conciliação ──────────────────────────────────────────────────────────────

def test_conciliacao_da_api_bate_com_duplicatas_provaveis_da_view(base):
    txs = (_par(1, valor=-250.0) + _par(2, manual=date(2026, 12, 7), importado=date(2026, 12, 9),
                                        valor=-80.25, conta="Conta B") + _lancamentos())
    base["controle"] = _controle(transacoes=txs)
    esperado = orc.duplicatas_provaveis(txs)  # o que ``_render_conciliacao`` recebe
    r = cf.montar_conciliacao(2026, 12)
    assert len(esperado) == len(r["pares"]) == 2
    assert r["total"] == sum(p["valor"] for p in esperado)  # o total do título do expander
    assert r["tolerancia_dias"] == orc.TOLERANCIA_DIAS
    for p, api in zip(esperado, r["pares"], strict=True):
        assert api["valor"] == p["valor"] and api["dias"] == p["dias"]
        assert api["conta"] == p["manual"]["conta"]
        assert api["manual"] == {"data": p["manual"]["data"].isoformat(),
                                 "descricao": p["manual"]["descricao"]}
        assert api["importado"] == {"data": p["importado"]["data"].isoformat(),
                                    "descricao": p["importado"]["descricao"]}


def test_conciliacao_sem_pares_bate_com_a_view_que_nao_desenha_nada(base):
    txs = _lancamentos()
    base["controle"] = _controle(transacoes=txs)
    assert orc.duplicatas_provaveis(txs) == []
    assert cf.montar_conciliacao(2026, 12)["pares"] == []


# ── extratos ─────────────────────────────────────────────────────────────────

ROWS = [
    _mov(1, banco="Banco A", direcao="saida", nome="Moradia", status="confirmada"),
    _mov(2, banco="Banco B", direcao="saida", sugerida="Mercado", status="sugerida"),
    _mov(3, banco="Banco A", direcao="entrada", valor=Decimal("900.00"), confirmada="Salário",
         status="confirmada"),
    _mov(4, banco="Banco B", direcao="entrada", status="pendente"),
]


@pytest.mark.parametrize("banco,direcao,categoria", [
    ("Todos", "Todos", "Todas"), ("Banco A", "Todos", "Todas"), ("Todos", "entrada", "Todas"),
    ("Todos", "Todos", "Pendente"), ("Banco B", "saida", "Mercado"), ("Banco A", "saida", "Salário"),
])
def test_extratos_da_api_batem_com_opcoes_e_filtro_da_view(extratos, banco, direcao, categoria):
    extratos["rows"] = ROWS
    r = cf.montar_extratos(banco=banco, direcao=direcao, categoria=categoria)
    esperado = painel.filtrar_extratos(ROWS, banco, direcao, categoria)
    assert r["opcoes"] == painel.opcoes_extratos(ROWS)
    assert [x["id"] for x in r["linhas"]] == [row["id"] for row in esperado]
    assert [x["categoria"] for x in r["linhas"]] == [painel.rotulo_categoria_extrato(x) for x in esperado]
    assert [x["valor"] for x in r["linhas"]] == [float(x["valor"]) for x in esperado]
    assert r["total"] == len(esperado)


def test_extratos_a_api_pede_o_mesmo_que_a_view(extratos):
    """A view chama ``get_bank_statement_review_rows(status=, ano=, mes=, limit=400)``."""
    cf.montar_extratos(status="pendente", ano=2026, mes=12)
    assert extratos["pedidos"] == [{"status": "pendente", "ano": 2026, "mes": 12, "banco": None,
                                    "limit": 400}]
    assert cf.LIMITE_EXTRATOS == 400


def test_leitor_real_de_extratos_aceita_os_argumentos_que_a_api_passa():
    """Contra a assinatura real: nenhum argumento inventado."""
    import inspect

    from core.bank_statement_import import get_bank_statement_review_rows
    params = inspect.signature(get_bank_statement_review_rows).parameters
    assert {"status", "ano", "mes", "limit", "criar_tabelas"} <= set(params)
    assert params["criar_tabelas"].default is True  # a view do Streamlit segue criando as tabelas
    leitor = cf._leitor_extratos()
    assert leitor.func is get_bank_statement_review_rows
    assert leitor.keywords == {"criar_tabelas": False}  # a API só lê: nada de DDL
