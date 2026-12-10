"""Controle Financeiro para o app web: o que a aba Dashboard mostra, em JSON.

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

from api.comum import TelaIndisponivel, ler_fonte
from core.config import settings
from core.controle import (
    _MESES_PT,
    get_controle,
    get_gastos_cartao_mensal_estrito,
    get_gastos_categoria_anual_estrito,
    get_historico_anual,
    get_transacoes_filtradas_estrito,
)
from core.controle_financeiro_painel import (
    DESCRICAO_SALDO_ANALISES,
    LIMITE_TABELA,
    LIMITE_ULTIMOS,
    TIPOS_CONSULTA,
    agrupar_categorias_pequenas,
    aporte_do_mes,
    descricao_despesa_dia,
    descricao_poupanca,
    descricao_saldo,
    despesa_media_dia,
    dias_disponiveis,
    filtrar_extratos,
    indice_periodo_com_dados,
    lancamentos_manuais,
    maior_categoria,
    normalizar_consulta,
    opcoes_consulta,
    opcoes_extratos,
    opcoes_mes,
    patrimonio_investido,
    pct_da_renda,
    resumo_consulta,
    rotulo_categoria_extrato,
    rotulo_fonte,
    rotulo_tipo,
    serie_cartao_mensal,
    texto_periodo_sem_lancamentos,
    tom_comprometido,
    tom_lancamento,
    tom_poupanca,
    ultimos_seis,
)
from core.controle_indicadores import indicadores_caixa
from core.dashboard_geral_calc import tom_saldo
from core.investimentos import get_cashflow_mensal_estrito
from core.orcamento import TOLERANCIA_DIAS, duplicatas_provaveis

_log = logging.getLogger("api")

N_OPCOES_MES = 12
#: As seções do app web, na ordem do Streamlit. "A pagar e receber" e o "IPCA Pessoal" (a v1) ficam de fora por decisão do usuário
#: (09/12/2026): não serão migrados; do IPCA fica só a v2. Dashboard, Análises e Tabelas já existem no app web.
SECOES = [
    ("dashboard", "📊 Dashboard", True),
    ("analises", "📈 Análises", True),
    ("tabelas", "🧾 Tabelas", True),
    ("cartao_credito", "💳 Cartão de Crédito", False),
    ("ipca_pessoal_v2", "🧺 IPCA Pessoal v2", False),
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
    manuais = lancamentos_manuais(d.get("transacoes") or [])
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
        "historico_6m": [
            {"ano": h["ano"], "mes": h["mes"],
             "rotulo": h.get("label") or f"{_MESES_PT[h['mes']]}/{str(h['ano'])[-2:]}",
             "receitas": _f_ou_none(h.get("receitas")), "despesas": _f_ou_none(h.get("despesas")),
             "investimentos": _f_ou_none(h.get("investimentos"))}
            for h in ultimos_seis(historico or [])
        ],
        "lancamentos": {"linhas": [_linha_lancamento(t) for t in manuais[:LIMITE_ULTIMOS]],
                        "total": len(manuais), "limite": LIMITE_ULTIMOS},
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
    return {"ano": escolhido, "anos_disponiveis": disponiveis,
            "indisponivel": lidos is None,  # a leitura do ano EXIBIDO falhou
            "meses": serie_cartao_mensal(lidos or [], escolhido, hoje)}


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
        "cartao": _cartao_do_ano(ano_cartao, anos, hoje, avisos),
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
        "linhas": [_linha_lancamento(t) for t in linhas[:LIMITE_TABELA]],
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


def _linha_extrato(row: dict) -> dict:
    return {"id": row.get("id"), "data": _iso(row.get("data_movimento")), "banco": row.get("banco"),
            "descricao": row.get("descricao_original"), "direcao": row.get("direcao"),
            "categoria": rotulo_categoria_extrato(row), "status": row.get("status_classificacao"),
            "valor": _f_ou_none(row.get("valor"))}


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
