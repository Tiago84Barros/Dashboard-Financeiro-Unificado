"""Controle Financeiro para o app web: o que as abas Dashboard, Análises, Tabelas e Cartão mostram, em JSON.

Os montadores não desenham nada e não gravam nada. As regras moram em
``core.controle_financeiro_painel`` e ``core.controle_indicadores`` (a view do
Streamlit chama as mesmas); aqui só se junta o resultado, se decide o tom de
cada número e se copia o texto que a tela mostra.

Regras do contrato:
- número vai cru e data vai em ISO; formatar é com o front;
- dado sem fonte é ``None``, nunca zero;
- fonte secundária que falha vira uma linha em ``avisos`` e a tela segue;
- falha da fonte base (``get_controle``) levanta ``TelaIndisponivel`` (503),
  sem o detalhe do erro.
"""
from __future__ import annotations

import functools
import logging
from datetime import date
from typing import Any

import pandas as pd

from api.comum import TelaIndisponivel, ler_fonte
from core.card_categorization import REVIEW_SENTINEL
from core.cartao_credito import (
    ROTULO_RECORRENCIA,
    TIPOS_LANCAMENTO,
    apply_card_filters,
    card_rows_dataframe,
    comparativo_fatura,
    compromisso_parcelas,
    evolucao_mensal_compras,
    insights_cartao,
    opcoes_filtros_cartao,
    ordenar_lancamentos_cartao,
    padrao_filtros_cartao,
    prepare_category_analysis,
    prepare_future_invoice_projection,
    prepare_installment_analysis,
    prepare_merchant_analysis,
    prepare_non_consumption,
    summary_credit_card,
    tabela_detalhada_cartao,
    totais_fora_do_consumo,
)
from core.config import settings
from core.controle import (
    _MESES_PT,
    get_controle,
    get_gastos_cartao_mensal_estrito,
    get_gastos_categoria_anual_estrito,
    get_historico_anual,
    get_transacoes_cartao_credito_estrito,
    get_transacoes_filtradas_estrito,
)
from core.controle_financeiro_painel import (
    ANO_TODOS,
    DESCRICAO_DESPESA_12M,
    DESCRICAO_DESPESA_DIA_12M,
    DESCRICAO_INVESTIMENTOS_12M,
    DESCRICAO_RENDA_12M,
    DESCRICAO_SALDO_ANALISES,
    LIMITE_TABELA,
    LIMITE_ULTIMOS,
    MESES_HISTORICO_CONTROLE,
    TIPOS_CONSULTA,
    agrupar_categorias_pequenas,
    aporte_do_mes,
    descricao_despesa_dia,
    descricao_poupanca,
    descricao_saldo,
    despesa_media_dia,
    dias_disponiveis,
    editavel_no_painel,
    filtrar_extratos,
    indice_periodo_com_dados,
    lancamentos_do_caixa,
    maior_categoria,
    media_simples,
    normalizar_consulta,
    opcoes_consulta,
    opcoes_extratos,
    opcoes_mes,
    patrimonio_investido,
    pct_da_renda,
    resumo_consulta,
    rotulo_categoria_extrato,
    rotulo_fonte,
    rotulo_origem,
    rotulo_tipo,
    serie_cartao_mensal,
    serie_despesa_dia,
    serie_despesa_mensal,
    serie_investimentos_mensal,
    serie_renda_mensal,
    texto_periodo_sem_lancamentos,
    tom_comprometido,
    tom_lancamento,
    tom_poupanca,
    ultimos_meses,
)
from core.controle_indicadores import indicadores_caixa
from core.dashboard_geral_calc import MESES_PT, tom_saldo
from core.investimentos import get_cashflow_mensal_estrito
from core.ipca_pessoal_v2 import PREREGISTRO_IDENTIDADE, calcular_laspeyres
from core.ipca_pessoal_v2.painel import (
    AVISO_BETA,
    EXPLICACAO_3_DEGRAUS,
    catalogo_do_calculo,
    catalogo_publicado_estrito,
    cesta_mais_recente,
    cestas_do_dono_estrito,
    resumo_do_resultado,
    serie_variacoes,
)
from core.orcamento import TOLERANCIA_DIAS, duplicatas_provaveis

_log = logging.getLogger("api")

N_OPCOES_MES = 12
#: As seções do app web, na ordem do Streamlit. "A pagar e receber" e o "IPCA Pessoal" (a v1) ficam de fora por decisão do usuário
#: (09/12/2026): não serão migrados; do IPCA fica só a v2. Dashboard, Análises, Tabelas, Cartão e Inflação pessoal já existem no app web.
#: "Casa financiada" só existe no app web e tem rota própria (``api/telas/casa_financiada.py``).
SECOES = [
    ("dashboard", "📊 Dashboard", True),
    ("analises", "📈 Análises", True),
    ("tabelas", "🧾 Tabelas", True),
    ("cartao_credito", "💳 Cartão de Crédito", True),
    ("ipca_pessoal_v2", "🧺 Inflação pessoal", True),
    ("casa_financiada", "🏠 Casa financiada", True),
]

DESCRICAO_RENDA = "Somatório de todas as entradas no período selecionado."
DESCRICAO_DESPESAS = "Despesas de caixa no período, sem aportes em investimentos."
DESCRICAO_COMPROMETIDO = "Despesas de caixa / renda do mês; exclui investimentos."
DESCRICAO_SEM_RENDA = "Sem renda positiva para calcular a porcentagem."
FONTE_BASE_INDISPONIVEL = "Não foi possível carregar os lançamentos do mês."
AVISO_HISTORICO_ANUAL = "O histórico anual não está disponível no momento."
AVISO_HISTORICO_CURTO = "Comparativo ano a ano sem histórico: só há 1 ano de dados."
AVISO_SEM_HISTORICO = "Sem dados históricos disponíveis."
LANCAMENTOS_INDISPONIVEIS = "Não foi possível carregar os lançamentos."
EXTRATOS_INDISPONIVEIS = "Não foi possível carregar os extratos bancários."
AVISO_EXTRATOS_INDISPONIVEL = "Os extratos bancários não estão disponíveis no momento."
#: Quantos movimentos de extrato a tela lê (o Streamlit também passa ``limit=400``).
LIMITE_EXTRATOS = 400
STATUS_EXTRATO = ("Todos", "pendente", "sugerida", "confirmada")
CARTAO_INDISPONIVEL = "Não foi possível carregar os lançamentos do cartão de crédito."
#: Quantos lançamentos a tabela detalhada do cartão devolve (``total`` traz a contagem inteira).
LIMITE_LANCAMENTOS_CARTAO = 500


def _rotulo_mes(ano: int, mes: int) -> str:
    return f"{_MESES_PT[mes]}/{ano}"


def _iso(d: Any) -> str | None:
    return d.isoformat() if hasattr(d, "isoformat") else None


def _f_ou_none(valor: Any) -> float | None:
    """``float()`` que preserva ``None`` (ausência não é zero). O banco pode mandar ``Decimal``."""
    return None if valor is None else float(valor)


def _meta_fonte(fonte: str) -> dict:
    """Selo de procedência: dado de demonstração nunca passa por dado real."""
    rotulo, tom = rotulo_fonte(fonte)
    return {"fonte_rotulo": rotulo, "fonte_tom": tom}


def _historico(avisos: list[str]) -> list[dict] | None:
    """Histórico mensal. ``None`` = a consulta falhou; ``[]`` seria "sem movimento"."""
    return ler_fonte("fluxo de caixa mensal", get_cashflow_mensal_estrito, None, avisos)


# ─────────────────────────────────────────────────────────────────────────────
# /base
# ─────────────────────────────────────────────────────────────────────────────

def montar_base(hoje: date | None = None) -> dict:
    hoje = hoje or date.today()
    avisos: list[str] = []
    opcoes = opcoes_mes(N_OPCOES_MES, hoje)
    historico = _historico(avisos)
    # Sem histórico, o padrão é o mês atual (índice 0), como a tela do Streamlit.
    padrao = opcoes[indice_periodo_com_dados(opcoes, historico or [])]
    return {
        "opcoes_mes": [{"ano": o["ano"], "mes": o["mes"], "rotulo": o["label"]} for o in opcoes],
        "mes_padrao": {"ano": padrao["ano"], "mes": padrao["mes"]},
        "secoes": [{"id": i, "rotulo": r, "disponivel": ok} for i, r, ok in SECOES],
        "avisos": avisos,
    }


# ─────────────────────────────────────────────────────────────────────────────
# /dashboard
# ─────────────────────────────────────────────────────────────────────────────

def _fonte_base(ano: int, mes: int) -> dict:
    try:
        return get_controle(ano, mes)
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("Controle Financeiro: fonte base indisponível", exc_info=True)
        raise TelaIndisponivel(FONTE_BASE_INDISPONIVEL) from exc


def _aviso_periodo(fonte: str, historico: list[dict] | None, ano: int, mes: int) -> str | None:
    """Mês sem lançamento liquidado, afirmado só com fonte real e histórico lido."""
    if fonte != "real" or historico is None:
        return None
    if any(h.get("ano") == ano and h.get("mes") == mes for h in historico):
        return None
    return texto_periodo_sem_lancamentos(_rotulo_mes(ano, mes))


def _indicadores(receitas: float, despesas: float, aportes: float | None) -> tuple[dict, str | None]:
    """Indicadores de caixa e o status do saldo (``None`` se não dá para afirmá-lo).

    Sem os aportes não se sabe se eles passaram da sobra: só o déficit continua certo.
    Totais inválidos do mês são falha da fonte base.
    """
    try:
        ind = indicadores_caixa(receitas, despesas, aportes or 0.0)
    except ValueError as exc:
        _log.warning("Controle Financeiro: totais do mês inválidos", exc_info=True)
        raise TelaIndisponivel(FONTE_BASE_INDISPONIVEL) from exc
    status = ind["status"] if aportes is not None or ind["status"] == "deficit" else None
    return ind, status


def _linha_lancamento(tx: dict) -> dict:
    return {"id": tx.get("id"), "data": _iso(tx.get("data")), "descricao": tx.get("descricao"),
            "categoria": tx.get("categoria"), "tipo": rotulo_tipo(tx), "tom": tom_lancamento(tx),
            "valor": _f_ou_none(tx.get("valor")), "conta": tx.get("conta")}


def _linha_tabela(tx: dict) -> dict:
    """Linha da aba Tabelas: a do painel mais os ids que o editor usa.

    Nomes de categoria se repetem (os "Outros" de receita, despesa e
    investimento) e o de conta pode se repetir: o editor parte do id, não do nome.
    """
    return {**_linha_lancamento(tx), "categoria_id": tx.get("categoria_id"),
            "conta_id": tx.get("conta_id")}


def _linha_painel(tx: dict) -> dict:
    """Linha da lista do Dashboard: a da aba Tabelas mais a origem."""
    return {**_linha_tabela(tx), "origem": rotulo_origem(tx),
            "editavel": editavel_no_painel(tx)}


def montar_dashboard(ano: int, mes: int) -> dict:
    avisos: list[str] = []
    d = _fonte_base(ano, mes)
    historico = _historico(avisos)

    receitas, despesas = d["receitas"], d["despesas"]
    # Mês que a tabela do histórico não traz soma aporte zero, como a tela. Histórico que
    # falhou é outra coisa: aporte desconhecido (None), nunca zero.
    if historico is None:
        aportes = None
    else:
        aportes = aporte_do_mes(historico, ano, mes)
    ind, status = _indicadores(receitas, despesas, aportes)
    comprometido = ind["comprometido_pct"]
    fonte = d.get("data_source", "mock")
    fonte_rotulo, fonte_tom = rotulo_fonte(fonte)

    cats = d.get("categorias") or []
    do_caixa = lancamentos_do_caixa(d.get("transacoes") or [])
    return {
        "meta": {
            "fonte_rotulo": fonte_rotulo,
            "fonte_tom": fonte_tom,
            "aviso_periodo": _aviso_periodo(fonte, historico, ano, mes),
        },
        "kpis": {
            "renda": {"valor": float(receitas), "descricao": DESCRICAO_RENDA},
            "despesas": {"valor": float(despesas), "descricao": DESCRICAO_DESPESAS},
            "saldo": {
                "valor": ind["saldo"],
                "status": status,
                "tom": tom_saldo(status) if status else "info",
                "descricao": descricao_saldo(status or "", aportes),
            },
            "comprometido": {
                "valor": comprometido,
                "tom": tom_comprometido(comprometido),
                "descricao": DESCRICAO_COMPROMETIDO if comprometido is not None
                else DESCRICAO_SEM_RENDA,
            },
        },
        "categorias": {
            "mostrar_pct_renda": pct_da_renda(1, receitas) is not None,
            "itens": [{"nome": str(c["nome"]), "gasto": float(c["gasto"]),
                       "pct_renda": pct_da_renda(float(c["gasto"]), receitas)} for c in cats],
        },
        "historico_12m": [
            {"ano": h["ano"], "mes": h["mes"],
             "rotulo": h.get("label") or f"{_MESES_PT[h['mes']]}/{str(h['ano'])[-2:]}",
             "receitas": _f_ou_none(h.get("receitas")), "despesas": _f_ou_none(h.get("despesas")),
             "investimentos": _f_ou_none(h.get("investimentos"))}
            for h in ultimos_meses(historico or [], MESES_HISTORICO_CONTROLE)
        ],
        # Com os ids de categoria e conta: o Dashboard abre o mesmo editor da aba Tabelas.
        "lancamentos": {"linhas": [_linha_painel(t) for t in do_caixa[:LIMITE_ULTIMOS]],
                        "total": len(do_caixa), "limite": LIMITE_ULTIMOS},
        "avisos": avisos,
    }


# ─────────────────────────────────────────────────────────────────────────────
# /analises
# ─────────────────────────────────────────────────────────────────────────────

def _kpis_analises(d: dict, aportes: float | None) -> dict:
    receitas, despesas = d["receitas"], d["despesas"]
    ind, status = _indicadores(receitas, despesas, aportes)

    if aportes is None:
        # Sem o aporte do mês a taxa de poupança alocada não existe: nunca vira zero.
        poupanca = {"valor": None, "tom": "info",
                    "descricao": "Aportes do mês indisponíveis: taxa não calculada."}
    else:
        taxa = ind["poupanca_alocada_pct"]
        anterior = ind["poupanca_de_caixa_anterior"]
        poupanca = {
            "valor": taxa,
            "tom": tom_poupanca(taxa, anterior),
            "descricao": descricao_poupanca(taxa, ind["saldo"], aportes,
                                            ind["poupanca_no_teto"], anterior),
        }

    cats = [{**c, "gasto": float(c["gasto"])} for c in d.get("categorias") or []]  # Decimal do banco
    maior = maior_categoria(cats)
    return {
        "poupanca": poupanca,
        "despesa_dia": {"valor": despesa_media_dia(float(despesas)),
                        "descricao": descricao_despesa_dia(d.get("num_transacoes"))},
        "maior_categoria": {"nome": str(maior["nome"]) if cats else None,
                            "valor": _f_ou_none(maior["gasto"]),
                            "descricao": maior["descricao"], "tom": maior["tom"]},
        "saldo": {"valor": ind["saldo"], "status": status,
                  "tom": tom_saldo(status) if status else "info",
                  "descricao": DESCRICAO_SALDO_ANALISES},
    }


def _historico_anual(avisos: list[str]) -> dict | None:
    """Histórico anual. ``None`` = falhou (``data_source == "real_error"`` ou erro na leitura)."""
    h = ler_fonte("histórico anual", get_historico_anual, None, avisos)
    if h is None:
        return None
    if h.get("data_source") == "real_error":
        _log.warning("Controle Financeiro: histórico anual indisponível (real_error)")
        avisos.append("Fonte indisponível: histórico anual.")
        return None
    return h


def _categorias_do_ano(ano: int, anos: list[int], avisos: list[str]) -> dict:
    lidas = ler_fonte(f"gastos por categoria de {ano}",
                      lambda: get_gastos_categoria_anual_estrito(ano), None, avisos)
    # Fonte que falhou já tem aviso; o bloco vem vazio e ``indisponivel``, nunca "sem despesas".
    cats = lidas or []
    total = sum(float(c["gasto"]) for c in cats)
    return {
        "ano": ano,
        "anos_disponiveis": sorted(anos, reverse=True),
        "indisponivel": lidas is None,
        "itens": [{"nome": str(c["nome"]), "gasto": float(c["gasto"]),
                   "pct_total": float(c["gasto"]) / total * 100 if total > 0 else None}
                  for c in cats],
        "grafico": [{"nome": str(c["nome"]), "gasto": float(c["gasto"])}
                    for c in agrupar_categorias_pequenas(cats)],
    }


def _comparativo(hist: dict | None, anos: list[int]) -> dict:
    por_ano = (hist or {}).get("por_ano", {})
    linhas = [{"ano": a, "receitas": _f_ou_none(por_ano[a].get("receitas")),
               "investimentos": _f_ou_none(por_ano[a].get("investimentos")),
               "despesas": _f_ou_none(por_ano[a].get("despesas"))} for a in anos]
    if hist is None:
        aviso = AVISO_HISTORICO_ANUAL
    elif len(anos) == 1:
        aviso = AVISO_HISTORICO_CURTO
    elif not anos:
        aviso = AVISO_SEM_HISTORICO
    else:
        aviso = None
    return {"anos": linhas, "aviso": aviso}


def _cartao_do_ano(ano: int | None, anos: list[int], hoje: date, avisos: list[str]) -> dict:
    por_ano: dict[int, list | None] = {}

    def ler(a: int) -> list | None:
        if a not in por_ano:
            por_ano[a] = ler_fonte(f"gastos de cartão de {a}",
                                   lambda: get_gastos_cartao_mensal_estrito(a), None, avisos)
        return por_ano[a]

    for a in anos:
        ler(a)
    # Como o seletor da tela: anos com lançamento; sem nenhum, os anos do histórico.
    disponiveis = (sorted((a for a in anos if por_ano[a]), reverse=True)
                   or sorted(anos, reverse=True))
    escolhido = ano if ano is not None else (disponiveis[0] if disponiveis else hoje.year)
    lidos = ler(escolhido)
    meses = serie_cartao_mensal(lidos or [], escolhido, hoje)
    return {"ano": escolhido, "anos_disponiveis": disponiveis,
            "indisponivel": lidos is None,  # a leitura do ano EXIBIDO falhou
            "meses": meses,
            # Média dos meses mostrados, os de zero inclusive: é a linha do gráfico.
            "media": media_simples([m["total"] for m in meses])}


def _despesa_dia_12m(historico: list[dict] | None) -> dict:
    """Despesa média por dia de cada mês; histórico que falhou fica ``indisponivel``."""
    serie = serie_despesa_dia(historico or [])
    return {**serie, "indisponivel": historico is None,
            "descricao": DESCRICAO_DESPESA_DIA_12M}


def _renda_12m(historico: list[dict] | None) -> dict:
    """Renda de cada mês; histórico que falhou fica ``indisponivel``."""
    serie = serie_renda_mensal(historico or [])
    return {**serie, "indisponivel": historico is None, "descricao": DESCRICAO_RENDA_12M}


def _despesa_12m(historico: list[dict] | None) -> dict:
    """Despesa de cada mês; histórico que falhou fica ``indisponivel``."""
    serie = serie_despesa_mensal(historico or [])
    return {**serie, "indisponivel": historico is None, "descricao": DESCRICAO_DESPESA_12M}


def _investimentos_12m(historico: list[dict] | None) -> dict:
    """Transferido para investimentos em cada mês; histórico que falhou fica ``indisponivel``."""
    serie = serie_investimentos_mensal(historico or [])
    return {**serie, "indisponivel": historico is None,
            "descricao": DESCRICAO_INVESTIMENTOS_12M}


def montar_analises(
    ano: int, mes: int,
    ano_categorias: int | None = None, ano_cartao: int | None = None,
    hoje: date | None = None,
) -> dict:
    hoje = hoje or date.today()
    avisos: list[str] = []
    d = _fonte_base(ano, mes)
    historico = _historico(avisos)
    aportes = None if historico is None else aporte_do_mes(historico, ano, mes)

    hist = _historico_anual(avisos)
    anos = sorted(hist["anos"]) if hist else []
    por_ano = hist["por_ano"] if hist else {}
    if ano_categorias is None:
        ano_categorias = max(anos) if anos else hoje.year

    fonte_rotulo, fonte_tom = rotulo_fonte(d.get("data_source", "mock"))
    return {
        "meta": {"fonte_rotulo": fonte_rotulo, "fonte_tom": fonte_tom},
        "kpis": _kpis_analises(d, aportes),
        "categorias_ano": _categorias_do_ano(ano_categorias, anos, avisos),
        "comparativo": _comparativo(hist, anos),
        "renda_12m": _renda_12m(historico),
        "despesa_12m": _despesa_12m(historico),
        "investimentos_12m": _investimentos_12m(historico),
        "cartao": _cartao_do_ano(ano_cartao, anos, hoje, avisos),
        "despesa_dia_12m": _despesa_dia_12m(historico),
        "patrimonio": [{"ano": i["ano"], "investido": float(i["investido"]),
                        "acumulado": float(i["acumulado"])}
                       for i in patrimonio_investido(por_ano, anos)],
        "avisos": avisos,
    }


# ─────────────────────────────────────────────────────────────────────────────
# /tabelas
# ─────────────────────────────────────────────────────────────────────────────

def _ler_lancamentos(**filtros: Any) -> list[dict]:
    """Lê os lançamentos da consulta. Falha vira ``TelaIndisponivel``: nunca "tabela vazia"."""
    try:
        return get_transacoes_filtradas_estrito(**filtros)
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("Controle Financeiro: lançamentos da consulta indisponíveis", exc_info=True)
        raise TelaIndisponivel(LANCAMENTOS_INDISPONIVEIS) from exc


def montar_tabelas(
    tipo: str = "Todos", categoria: str = "Todas",
    ano: int | str | None = None, mes: int | None = None, dia: int | None = None,
    texto: str = "", incluir_fatura: bool = False,
) -> dict:
    """Consulta de lançamentos, como ``views.controle_financeiro._tab_tabelas``.

    ``ano``: inteiro, ``ANO_TODOS`` ("todos") ou ``None`` (= o mais recente com lançamento).
    ``mes`` e ``dia`` ``None`` = Todos. O JSON devolve em ``filtros`` o que foi aplicado.
    """
    if tipo not in TIPOS_CONSULTA:
        tipo = "Todos"
    # As opções vêm de todos os lançamentos, fatura de cartão incluída (como a view).
    todos = _ler_lancamentos(incluir_fatura_cartao=True)
    aplicado = normalizar_consulta(todos, categoria, ano, mes, dia)
    # O tipo recorta só a tabela: os cartões somam o período inteiro (ver ``resumo_consulta``).
    periodo = _ler_lancamentos(
        tipo="Todos", categoria=aplicado["categoria"], ano=aplicado["ano"], mes=aplicado["mes"],
        dia=aplicado["dia"], texto=texto, incluir_fatura_cartao=incluir_fatura)
    resumo = resumo_consulta(periodo, tipo)
    linhas = resumo["linhas"]
    opcoes = opcoes_consulta(todos)
    return {
        "filtros": {"tipo": tipo, **aplicado, "texto": texto, "incluir_fatura": incluir_fatura},
        "opcoes": {**opcoes, "dias": dias_disponiveis(todos, aplicado["ano"], aplicado["mes"])},
        "kpis": {
            "total_filtrado": {"valor": float(resumo["total_filtrado"]), "quantidade": len(linhas)},
            "entradas": float(resumo["entradas"]),
            "saidas": float(resumo["saidas"]),
            "investimentos": float(resumo["investimentos"]),
        },
        "linhas": [_linha_tabela(t) for t in linhas[:LIMITE_TABELA]],
        "total": len(linhas),
        "limite": LIMITE_TABELA,
        "meta": _meta_fonte("mock" if settings.MOCK_MODE else "real"),
        "avisos": [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# /conciliacao
# ─────────────────────────────────────────────────────────────────────────────

def montar_conciliacao(ano: int, mes: int) -> dict:
    """Pares (lançamento manual, lançamento do extrato) que parecem a mesma movimentação.

    Mesma conta da view: ``orc.duplicatas_provaveis`` sobre os lançamentos do mês de
    ``get_controle`` (o leitor da tabela não traz ``source``). ``total`` é a soma dos
    valores dos pares, o número entre parênteses do título da tela.
    """
    d = _fonte_base(ano, mes)
    pares = duplicatas_provaveis(d.get("transacoes") or [])
    return {
        "pares": [{
            "valor": float(p["valor"]),
            "conta": p["manual"].get("conta"),
            "dias": p["dias"],
            "manual": {"data": _iso(p["manual"].get("data")),
                       "descricao": p["manual"].get("descricao")},
            "importado": {"data": _iso(p["importado"].get("data")),
                          "descricao": p["importado"].get("descricao")},
        } for p in pares],
        "total": float(sum(p["valor"] for p in pares)),
        "tolerancia_dias": TOLERANCIA_DIAS,
        "meta": _meta_fonte(d.get("data_source", "mock")),
        "avisos": [],
    }


# ─────────────────────────────────────────────────────────────────────────────
# /extratos
# ─────────────────────────────────────────────────────────────────────────────

def _leitor_extratos():
    """``get_bank_statement_review_rows``, ou ``None`` se o módulo de extratos não carrega."""
    try:
        from core.bank_statement_import import get_bank_statement_review_rows
    except Exception:  # noqa: BLE001 - módulo opcional: a tela avisa e segue
        _log.warning("Controle Financeiro: módulo de extratos não carregou", exc_info=True)
        return None
    # A API é só leitura: sem o DDL de ``_ensure_tables`` (CREATE/ALTER), só SELECT.
    return functools.partial(get_bank_statement_review_rows, criar_tabelas=False)


def _id_categoria_extrato(row: dict) -> str | None:
    for chave in ("categoria_confirmada_id", "categoria_id"):
        if row.get(chave):
            return str(row[chave])
    return None


def _linha_extrato(row: dict) -> dict:
    return {"id": row.get("id"), "data": _iso(row.get("data_movimento")), "banco": row.get("banco"),
            "descricao": row.get("descricao_original"), "direcao": row.get("direcao"),
            "categoria": rotulo_categoria_extrato(row), "status": row.get("status_classificacao"),
            "valor": _f_ou_none(row.get("valor")),
            # Categoria do editor, pelo id (a confirmada vale primeiro), como
            # ``rotulo_da_linha``; o rótulo acima é o da tabela, pelo nome.
            "categoria_id": _id_categoria_extrato(row)}


def montar_extratos(
    status: str = "Todos", ano: int | None = None, mes: int | None = None,
    banco: str = "Todos", direcao: str = "Todos", categoria: str = "Todas",
) -> dict:
    """Extratos bancários importados, como ``_render_bank_statement_section`` (só leitura).

    ``ano``/``mes`` são os da consulta (``None`` = sem filtro). Banco, direção e categoria
    fora das opções lidas caem em "Todos", como o ``selectbox``; ``filtros`` devolve o aplicado.
    """
    if status not in STATUS_EXTRATO:
        status = "Todos"
    leitor = _leitor_extratos()
    if leitor is None:
        return {"disponivel": False, "aviso": AVISO_EXTRATOS_INDISPONIVEL,
                "filtros": {"status": status, "banco": "Todos", "direcao": "Todos",
                            "categoria": "Todas"},
                "opcoes": {"bancos": [], "direcoes": [], "categorias": []},
                "linhas": [], "total": 0, "limite": LIMITE_EXTRATOS}
    try:
        rows = leitor(status=status, ano=ano, mes=mes, limit=LIMITE_EXTRATOS)
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("Controle Financeiro: extratos indisponíveis", exc_info=True)
        raise TelaIndisponivel(EXTRATOS_INDISPONIVEIS) from exc

    opcoes = opcoes_extratos(rows)
    if banco not in opcoes["bancos"]:
        banco = "Todos"
    if direcao not in opcoes["direcoes"]:
        direcao = "Todos"
    if categoria not in opcoes["categorias"]:
        categoria = "Todas"
    filtradas = filtrar_extratos(rows, banco, direcao, categoria)
    return {
        "disponivel": True,
        "aviso": None,
        "filtros": {"status": status, "banco": banco, "direcao": direcao, "categoria": categoria},
        "opcoes": opcoes,
        "linhas": [_linha_extrato(r) for r in filtradas[:LIMITE_EXTRATOS]],
        "total": len(filtradas),
        "limite": LIMITE_EXTRATOS,
    }


# ─────────────────────────────────────────────────────────────────────────────
# /cartao
# ─────────────────────────────────────────────────────────────────────────────

_TOM_INSIGHT = {"warning": "alerta", "success": "positivo", "info": "info"}


def _num(valor: Any) -> float | None:
    """``float`` que devolve ``None`` para ausência e NaN (N/D, nunca zero nem ``NaN`` no JSON)."""
    if valor is None or pd.isna(valor):
        return None
    return float(valor)


def _dia_iso(valor: Any) -> str | None:
    """Data ISO sem a hora (``Timestamp``/``date``); ``NaT`` e ``None`` viram ``None``."""
    if valor is None or pd.isna(valor):
        return None
    return valor.date().isoformat() if isinstance(valor, pd.Timestamp) else _iso(valor)


def _id_json(valor: Any) -> Any:
    """Identificador que o JSON aceita: número do pandas e ``Decimal``/``UUID`` não passam crus."""
    if valor is None or isinstance(valor, (str, int)):
        return valor
    if hasattr(valor, "item"):
        return valor.item()
    return str(valor)


def _rotulo_recorrencia(status: Any) -> str:
    return ROTULO_RECORRENCIA.get(status, "—")


def _opcoes_cartao(df_all: pd.DataFrame) -> dict:
    opcoes = opcoes_filtros_cartao(df_all)
    return {**opcoes, "meses": [{"valor": m, "rotulo": f"{m:02d} - {_MESES_PT[m]}"}
                                for m in range(1, 13)]}


def _padroes_cartao(df_all: pd.DataFrame, ref_ano: int, ref_mes: int) -> tuple[int | None, int | None]:
    """Ano e mês com que os filtros abrem (``None`` = "Todos"): o padrão de ``padrao_filtros_cartao``."""
    ano_padrao, mes_padrao = padrao_filtros_cartao(df_all, ref_ano, ref_mes)
    return (None if isinstance(ano_padrao, str) else ano_padrao), mes_padrao


def _filtros_cartao(
    df_all: pd.DataFrame, opcoes: dict, ref_ano: int, ref_mes: int, ano: int | str | None,
    mes: int | str | None, final: str, categoria: str, tipo: str, texto: str,
    parceladas: bool, valor_minimo: float,
) -> dict:
    """Filtros de fato aplicados. Valor fora das opções cai no padrão, como o ``selectbox``."""
    ano_padrao, mes_padrao = _padroes_cartao(df_all, ref_ano, ref_mes)
    if isinstance(ano, str) and ano.strip().lower() == ANO_TODOS:
        ano_ok = None
    else:
        ano_ok = ano if isinstance(ano, int) and ano in opcoes["anos"] else ano_padrao
    if isinstance(mes, str) and mes.strip().lower() == ANO_TODOS:
        mes_ok = None
    else:
        mes_ok = mes if isinstance(mes, int) and 1 <= mes <= 12 else mes_padrao
    return {
        "ano": ano_ok,
        "mes": mes_ok,
        "final": final if final in opcoes["finais"] else "Todos",
        "categoria": categoria if categoria in opcoes["categorias"] else "Todas",
        "tipo": tipo if tipo in TIPOS_LANCAMENTO else "Todos",
        "texto": texto,
        "parceladas": bool(parceladas),
        "valor_minimo": max(float(valor_minimo or 0.0), 0.0),
    }


def filtros_da_tela(f: dict) -> dict:
    """Os filtros aplicados no formato de ``views.controle_financeiro._render_card_filters``."""
    return {
        "year": "Todos" if f["ano"] is None else f["ano"], "month": f["mes"], "card": f["final"],
        "category": f["categoria"], "movement": f["tipo"], "search": f["texto"],
        "only_installments": f["parceladas"], "min_value": f["valor_minimo"]}


def aplicar_filtros_cartao(df_all: pd.DataFrame, f: dict) -> pd.DataFrame:
    """Lançamentos que passam nos filtros aplicados; a aba e o chat do cartão usam esta."""
    return apply_card_filters(df_all, filtros_da_tela(f))


def _kpis_cartao(df: pd.DataFrame) -> dict:
    """Os 8 cartões do resumo, com o texto e o tom que ``_render_summary_cards`` usa."""
    s = summary_credit_card(df)
    return {
        "total_compras": {"valor": _num(s["total_compras"]),
                          "descricao": f"{s['compras_qtd']} compra(s) no filtro.", "tom": "negativo"},
        "total_liquido": {"valor": _num(s["total_liquido"]),
                          "descricao": "Compras + tarifas - estornos - pagamentos.",
                          "tom": "negativo" if s["total_liquido"] >= 0 else "positivo"},
        "ticket_medio": {"valor": _num(s["ticket_medio"]),
                         "descricao": "Exclui pagamentos, estornos e tarifas.", "tom": "info"},
        "maior_compra": {"valor": _num(s["maior_valor"]), "descricao": s["maior_desc"][:42],
                         "tom": "alerta", "estabelecimento": s["maior_desc"]},
        "parceladas": {"valor": _num(s["parceladas_total"]),
                       "descricao": f"{s['parceladas_qtd']} lançamento(s) parcelado(s).",
                       "tom": "info"},
        "tarifas": {"valor": _num(s["tarifas"]),
                    "descricao": "Anuidade, IOF, juros, multa e tarifas.", "tom": "alerta"},
        "estornos": {"valor": _num(s["estornos"]),
                     "descricao": "Créditos abatidos na fatura.", "tom": "positivo"},
        "categoria_dominante": {"valor": s["categoria_dominante"][:24],
                                "descricao": f"{s['categoria_pct']:.1f}% das compras reais.",
                                "tom": "info"},
    }


def _projecao_cartao(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Projeção das parcelas restantes e a mesma lista em JSON, com o mês em ISO.

    ``prepare_future_invoice_projection`` já devolve as linhas por mês de vencimento
    crescente, só que com o rótulo ("Jun/2026"); o ``ano_mes`` ISO sai do rótulo sem
    refazer a conta.
    """
    proj = prepare_future_invoice_projection(df)
    mes_por_rotulo = {v: k for k, v in MESES_PT.items()}
    linhas = []
    for _, r in proj.iterrows():
        nome, ano = str(r["Mês"]).split("/")
        linhas.append({"mes": r["Mês"], "ano_mes": f"{int(ano):04d}-{mes_por_rotulo[nome]:02d}",
                       "valor": _num(r["Valor projetado"]), "parcelas": int(r["Parcelas futuras"])})
    return proj, linhas


def _parcelas_cartao(df: pd.DataFrame, avisos: list[str]) -> tuple[dict, pd.DataFrame | None]:
    parcelas = prepare_installment_analysis(df)
    resultado = ler_fonte("projeção de faturas futuras", lambda: _projecao_cartao(df), None, avisos)
    proj, linhas = resultado if resultado is not None else (None, [])
    return {
        "linhas": [{"estabelecimento": r["Estabelecimento"], "categoria": r["Categoria"],
                    "final": r["Final"], "parcela_atual": int(r["Parcela atual"]),
                    "total_parcelas": int(r["Total parcelas"]), "valor_mes": _num(r["Valor no mês"]),
                    "restantes": int(r["Restantes"]), "pendente": _num(r["Pendente estimado"])}
                   for _, r in parcelas.head(12).iterrows()],
        "grafico": [{"estabelecimento": r["Estabelecimento"], "pendente": _num(r["Pendente estimado"])}
                    for _, r in parcelas.head(10).iterrows()],
        "projecao": linhas,
    }, proj


def _fora_do_consumo(df: pd.DataFrame) -> dict:
    por_tipo = totais_fora_do_consumo(df)
    nao_consumo = prepare_non_consumption(df).head(20)
    return {
        "por_tipo": [{"tipo": str(r["tipo_lancamento"]).title(), "total": _num(r["total"])}
                     for _, r in por_tipo.iterrows()],
        # ``Data`` sai do quadro como texto dd/mm/aaaa: a data ISO vem da mesma linha de ``df``.
        "linhas": [{"data": _dia_iso(df.loc[i, "data_compra"]), "tipo": r["Tipo"],
                    "descricao": r["Descrição"], "categoria": r["Categoria"],
                    "valor": _num(r["Valor (R$)"])} for i, r in nao_consumo.iterrows()],
    }


def _evolucao_cartao(df: pd.DataFrame) -> list[dict]:
    """Compras por mês de vencimento (a série do gráfico da view); vazia com menos de 2 meses."""
    mensal = evolucao_mensal_compras(df)
    if mensal["ano_mes"].nunique() < 2:
        return []
    return [{"ano_mes": r["ano_mes"], "rotulo": r["mes_label"], "total": _num(r["total"])}
            for _, r in mensal.iterrows()]


def _id_ou_none(valor: Any) -> str | None:
    return None if valor is None or pd.isna(valor) else str(valor)


def _magnitude(valor: Any) -> float | None:
    """Módulo do valor com 2 casas; ausente ou NaN vira ``None`` (o editor pede o valor)."""
    numero = _num(valor)
    return None if numero is None else round(abs(numero), 2)


def _edicao_cartao(bruto: pd.Series) -> dict:
    """Os campos gravados que o editor da fatura mostra, como ``_editor_cartao_detalhado``.

    ``valor`` é a magnitude: o sinal original fica no banco e o servidor o preserva.
    """
    return {
        "descricao": str(bruto.get("descricao") or ""),
        "categoria_id": _id_ou_none(bruto.get("categoria_id")),
        "conta_id": _id_ou_none(bruto.get("conta_id")),
        "conta": str(bruto.get("conta") or "Sem cartão"),
        "valor": _magnitude(bruto.get("valor_original")),
        "parcela_atual": int(bruto.get("installment_current") or 1),
        "parcela_total": int(bruto.get("installment_total") or 1),
        "status": str(bruto.get("status") or "settled"),
    }


def _a_revisar_cartao(df_all: pd.DataFrame) -> list[dict]:
    """Lançamentos "A revisar", como o painel de categorização da view: maior valor primeiro."""
    if df_all.empty:
        return []
    pend = (df_all[df_all["categoria"] == REVIEW_SENTINEL]
            .sort_values("valor_abs", ascending=False)
            .head(LIMITE_LANCAMENTOS_CARTAO))
    return [{
        "id": _id_json(r["id"]), "compra": _dia_iso(r["data_compra"]),
        "descricao": str(r.get("estabelecimento") or r.get("descricao") or ""),
        "valor": _num(r["valor_abs"]),
    } for _, r in pend.iterrows()]


def _lancamentos_cartao(df: pd.DataFrame) -> dict:
    """Tabela detalhada: o quadro da view (modo leitura), mais ``id`` e as datas em ISO."""
    detalhe = ordenar_lancamentos_cartao(df)
    tabela = tabela_detalhada_cartao(detalhe)
    return {
        "linhas": [{
            "id": _id_json(bruto["id"]), "vencimento": _dia_iso(bruto["data_vencimento"]),
            "compra": _dia_iso(bruto["data_compra"]), "final": linha["Final"],
            "tipo": linha["Tipo"], "descricao": linha["Descrição"],
            "categoria": linha["Categoria"], "parcela": linha["Parcela"],
            "recorrencia": linha["Recorrência"], "valor_fatura": _num(linha["Valor fatura"]),
            "origem": linha["Origem"], "edicao": _edicao_cartao(bruto),
        } for (_, bruto), (_, linha) in zip(
            detalhe.head(LIMITE_LANCAMENTOS_CARTAO).iterrows(),
            tabela.head(LIMITE_LANCAMENTOS_CARTAO).iterrows(), strict=True)],
        "total": len(detalhe),
        "limite": LIMITE_LANCAMENTOS_CARTAO,
    }


def _insights_json(df: pd.DataFrame, proj: pd.DataFrame | None, avisos: list[str]) -> list[dict]:
    pares = ler_fonte("insights do cartão", lambda: insights_cartao(df, proj), [], avisos)
    return [{"tom": _TOM_INSIGHT.get(nivel, "info"), "texto": texto} for nivel, texto in pares]


def _cartao_sem_secoes() -> dict:
    return {
        "kpis": None, "categorias": [], "estabelecimentos": [],
        "parcelas": {"linhas": [], "grafico": [], "projecao": []},
        "fora_do_consumo": {"por_tipo": [], "linhas": []}, "evolucao": [],
        "lancamentos": {"linhas": [], "total": 0, "limite": LIMITE_LANCAMENTOS_CARTAO},
        "insights": [], "comparativo": None, "compromisso": None,
    }


def _comparativo_json(df_all: pd.DataFrame, f: dict, avisos: list[str]) -> dict | None:
    """Fatura do mês contra o mês anterior e a média de 12 meses (``core.comparativo_fatura``).

    ``None`` sem um mês escolhido. A média por categoria vai para a lista ``categorias``.
    """
    return ler_fonte("comparação com meses anteriores",
                     lambda: comparativo_fatura(df_all, filtros_da_tela(f), f["ano"], f["mes"]),
                     None, avisos)


def montar_cartao(
    ref_ano: int, ref_mes: int, ano: int | str | None = None, mes: int | str | None = None,
    final: str = "Todos", categoria: str = "Todas", tipo: str = "Todos", texto: str = "",
    parceladas: bool = False, valor_minimo: float = 0.0,
) -> dict:
    """Aba Cartão de Crédito, como ``views.controle_financeiro._tab_cartao`` (só leitura).

    ``ref_ano``/``ref_mes`` são o mês escolhido no topo da tela: só dão o ano e o mês
    padrão dos filtros. ``ano``/``mes``: inteiro, ``"todos"`` (sem filtro) ou ``None``
    (o padrão). ``final``/``categoria``/``tipo`` fora das opções caem em "Todos"/"Todas";
    ``filtros`` devolve o que foi aplicado.

    Fatura sem lançamento é ``vazio`` (a tela pede a importação); filtro sem resultado é
    ``sem_resultado``. Falha na leitura dos lançamentos levanta ``TelaIndisponivel``:
    nunca vira "vazio".
    """
    try:
        txs = get_transacoes_cartao_credito_estrito()
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("Controle Financeiro: lançamentos do cartão indisponíveis", exc_info=True)
        raise TelaIndisponivel(CARTAO_INDISPONIVEL) from exc

    df_all = card_rows_dataframe(txs)
    opcoes = _opcoes_cartao(df_all)
    f = _filtros_cartao(df_all, opcoes, ref_ano, ref_mes, ano, mes, final, categoria, tipo,
                        texto, parceladas, valor_minimo)
    resposta = {
        "meta": _meta_fonte("mock" if settings.MOCK_MODE else "real"),
        "vazio": df_all.empty,
        "a_revisar": 0 if df_all.empty else int((df_all["categoria"] == REVIEW_SENTINEL).sum()),
        "a_revisar_linhas": _a_revisar_cartao(df_all),
        "filtros": f,
        "padroes": dict(zip(("ano", "mes"), _padroes_cartao(df_all, ref_ano, ref_mes))),
        "opcoes": opcoes,
        "sem_resultado": False,
        **_cartao_sem_secoes(),
        "avisos": [],
    }
    if df_all.empty:
        return resposta

    df = aplicar_filtros_cartao(df_all, f)
    if df.empty:
        resposta["sem_resultado"] = True
        return resposta

    avisos: list[str] = []
    parcelas, proj = _parcelas_cartao(df, avisos)
    categorias = prepare_category_analysis(df)
    estabelecimentos = prepare_merchant_analysis(df).head(10)
    comparativo = _comparativo_json(df_all, f, avisos)
    por_categoria = comparativo.pop("por_categoria") if comparativo else {}
    resposta.update({
        "kpis": _kpis_cartao(df),
        "categorias": [{"categoria": r["Categoria"], "total": _num(r["Total (R$)"]),
                        "transacoes": int(r["Transações"]), "ticket_medio": _num(r["Ticket médio"]),
                        "pct": _num(r["% compras"]),
                        "media_12m": por_categoria.get(r["Categoria"], {}).get("media"),
                        "dif_pct": por_categoria.get(r["Categoria"], {}).get("dif_pct")}
                       for _, r in categorias.iterrows()],
        "estabelecimentos": [{
            "estabelecimento": r["Estabelecimento"], "categoria": r["Categoria principal"],
            "total": _num(r["Total (R$)"]), "transacoes": int(r["Transações"]),
            "maior": _num(r["Maior compra"]), "pct": _num(r["% compras"]),
            "recorrencia": _rotulo_recorrencia(r["Recorrência"]),
            "meses_recorrentes": int(r["Meses recorrentes"]),
        } for _, r in estabelecimentos.iterrows()],
        "parcelas": parcelas,
        "fora_do_consumo": _fora_do_consumo(df),
        "evolucao": _evolucao_cartao(df),
        "lancamentos": _lancamentos_cartao(df),
        "insights": _insights_json(df, proj, avisos),
        "comparativo": comparativo,
        "compromisso": ler_fonte("parcelas a vencer", lambda: compromisso_parcelas(df), None, avisos),
        "avisos": avisos,
    })
    return resposta


# ─────────────────────────────────────────────────────────────────────────────
# /ipca-pessoal-v2
# ─────────────────────────────────────────────────────────────────────────────

IPCA_V2_INDISPONIVEL = "Não foi possível carregar o Inflação pessoal."
MSG_IPCA_SEM_CESTA = (
    "Nenhuma cesta criada ainda. Crie a sua no formulário abaixo."
)
MSG_IPCA_CESTA_INDISPONIVEL = "Não foi possível consultar a sua cesta salva agora. Tente de novo em instantes."
MSG_IPCA_CATALOGO_DIFERENTE = "Snapshot refere catálogo diferente. Crie uma nova cesta."
MSG_IPCA_SEM_PONTOS = "Nenhum ponto calculado."


def _frac(x: Any) -> float | None:
    return None if x is None else float(x)


def _tom_diferenca(valor: float | None) -> str:
    if valor is None:
        return "info"
    return "alerta" if valor > 0 else "positivo"


def montar_ipca_pessoal_v2() -> dict:
    """Aba Inflação pessoal, só leitura: a cesta mais recente do dono contra o IPCA oficial.

    As contas são as de ``core.ipca_pessoal_v2`` (as mesmas da tela Streamlit). Falha do
    catálogo ou do motor vira ``TelaIndisponivel``; falha ao ler a cesta vira o estado
    ``cesta_indisponivel``, nunca "sem cesta". Os pesos da cesta não saem na resposta.
    """
    try:
        catalogo = catalogo_publicado_estrito()
        competencias = catalogo.competencias()
    except Exception as exc:  # noqa: BLE001 - a mensagem ao usuário não leva o detalhe
        _log.warning("Inflação pessoal: catálogo publicado indisponível", exc_info=True)
        raise TelaIndisponivel(IPCA_V2_INDISPONIVEL) from exc
    if not competencias:
        _log.warning("Inflação pessoal: catálogo sem competências")
        raise TelaIndisponivel(IPCA_V2_INDISPONIVEL)
    fim = max(competencias)

    resposta: dict[str, Any] = {
        "meta": _meta_fonte("mock" if settings.MOCK_MODE else "real"),
        "estado": "sem_cesta",
        "mensagem": None,
        "aviso_beta": AVISO_BETA,
        "explicacao": EXPLICACAO_3_DEGRAUS,
        "preregistro": dict(PREREGISTRO_IDENTIDADE),
        "ultimo_ibge": _iso(fim),
        "cesta": None,
        "janela": None,
        "kpis": None,
        "serie": [],
        "avisos": [],
    }

    def encerra(estado: str, texto: str, tom: str) -> dict:
        resposta["estado"] = estado
        resposta["mensagem"] = {"texto": texto, "tom": tom}
        return resposta

    if settings.MOCK_MODE:
        return encerra("sem_cesta", MSG_IPCA_SEM_CESTA, "info")
    try:
        cesta = cesta_mais_recente(cestas_do_dono_estrito(settings.OWNER_USER_ID))
    except Exception:  # noqa: BLE001
        _log.warning("Inflação pessoal: não foi possível ler a cesta do dono", exc_info=True)
        return encerra("cesta_indisponivel", MSG_IPCA_CESTA_INDISPONIVEL, "alerta")
    if cesta is None:
        return encerra("sem_cesta", MSG_IPCA_SEM_CESTA, "info")

    resposta["cesta"] = {
        "base": _iso(cesta.base),
        "valid_from": _iso(cesta.valid_from),
        "criada_em": cesta.created_at.isoformat(),
        "n_subitens": len(cesta.pesos),
    }
    catalogo_calculo = catalogo_do_calculo(catalogo, cesta)
    if catalogo_calculo is None:
        return encerra("catalogo_diferente", MSG_IPCA_CATALOGO_DIFERENTE, "alerta")
    if fim < cesta.valid_from:
        return encerra(
            "aguardando_ibge",
            f"Cesta criada. Ela vale a partir de {cesta.valid_from:%m/%Y}; o último mês publicado pelo IBGE "
            f"é {fim:%m/%Y}. O resultado aparece quando o IBGE publicar esse mês.",
            "info",
        )
    try:
        resultado = calcular_laspeyres(
            catalogo=catalogo_calculo, snapshot=cesta, serie_variacoes=serie_variacoes(catalogo), fim=fim)
        if not resultado.pontos:
            return encerra("sem_pontos", MSG_IPCA_SEM_PONTOS, "alerta")
        resumo = resumo_do_resultado(resultado, catalogo)  # mesma regra da tela Streamlit
    except Exception as exc:  # noqa: BLE001
        _log.warning("Inflação pessoal: erro no cálculo", exc_info=True)
        raise TelaIndisponivel(IPCA_V2_INDISPONIVEL) from exc

    diferenca = _frac(resumo.diferenca)
    resposta["estado"] = "ok"
    resposta["janela"] = {"inicio": _iso(resumo.inicio), "fim": _iso(resumo.fim)}
    resposta["kpis"] = {
        "pessoal": {"valor": _frac(resumo.pessoal), "tom": "info"},
        "oficial": {"valor": _frac(resumo.oficial), "tom": "info"},
        "diferenca": {"valor": diferenca, "tom": _tom_diferenca(diferenca)},
    }
    resposta["serie"] = [
        {"competencia": _iso(p.competencia), "pessoal": _frac(p.acumulado), "oficial": _frac(o)}
        for p, o in zip(resultado.pontos, resumo.serie_oficial)
    ]
    return resposta
