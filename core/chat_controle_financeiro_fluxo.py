"""Chats do Controle Financeiro: "Analista Financeiro Pessoal" e "do Cartão".

Regra única dos dois chats, sem Streamlit: a tela do Streamlit
(``views.controle_financeiro``) e a API da web
(``api.chat_controle_financeiro``) montam o mesmo contexto, a mesma chave de
conversa e pedem a mesma resposta por aqui.

- Pessoal (aba Análises): mês selecionado, histórico mensal e anual,
  categorias do ano, cartão por mês, patrimônio, previstos e IPCA Pessoal.
- Cartão (aba Cartão): os lançamentos filtrados na tela, mais as assinaturas
  de todas as faturas (a lista tem de ser completa com qualquer filtro).

Os dois somam a conjuntura de ``core.contexto_mercado`` (premissa do app:
juro e inflação mudam a leitura do orçamento).
"""
from __future__ import annotations

import logging

import pandas as pd

from core.cartao_credito import (
    evolucao_compras_serie,
    prepare_category_analysis,
    prepare_future_invoice_projection,
    prepare_installment_analysis,
    prepare_merchant_analysis,
    prepare_non_consumption,
    prepare_recurring_analysis,
    prepare_subscriptions,
    summary_credit_card,
)
from core.chat_memory import conversation_key
from core.llm_grounding import aviso_ancoragem

_log = logging.getLogger(__name__)

# ── Analista Financeiro Pessoal (aba Análises) ───────────────────────────────

TITULO_PESSOAL = "🤖 Analista Financeiro Pessoal (IA)"
INTRO_PESSOAL = (
    "Converse em linguagem natural sobre suas receitas, despesas, investimentos, "
    "saldo e fluxo de caixa. A IA usa apenas os seus dados (mês selecionado, "
    "histórico mensal e anual, categorias e cartão), mostra os cálculos e sinaliza "
    "quando algo é estimativa ou projeção."
)
SUGESTOES_PESSOAL = [
    "Quais categorias mais comprometem minha renda?",
    "Onde posso reduzir gastos sem afetar despesas essenciais?",
    "Quanto posso investir mensalmente mantendo o orçamento equilibrado?",
    "Projete meu saldo para os próximos seis meses.",
    "Compare meus gastos dos últimos três meses.",
    "Simule o impacto de uma redução de 15% nas despesas não essenciais.",
]
PLACEHOLDER_PESSOAL = "Pergunte sobre suas finanças…"
ESPERA_PESSOAL = "Analisando seus dados financeiros…"
FALHA_PESSOAL = "chat do fluxo de caixa"

# ── Analista Financeiro do Cartão (aba Cartão) ───────────────────────────────

TITULO_CARTAO = "🤖 Analista Financeiro do Cartão (IA)"
INTRO_CARTAO = (
    "Converse sobre a sua fatura: categorias, estabelecimentos, assinaturas "
    "recorrentes, parcelas e projeções. A IA usa apenas os lançamentos do cartão "
    "(respeitando os filtros acima), mostra os cálculos e sinaliza quando algo é "
    "estimativa."
)
SUGESTOES_CARTAO = [
    "Quais assinaturas recorrentes eu tenho e quanto somam por mês?",
    "Onde posso cortar na fatura sem afetar o essencial?",
    "Quanto das minhas compras é essencial vs não essencial?",
    "Projete minhas próximas faturas pelas parcelas em aberto.",
    "Quais estabelecimentos mais pesaram na fatura?",
    "Simule o impacto de cortar 20% dos gastos não essenciais.",
]
PLACEHOLDER_CARTAO = "Pergunte sobre a sua fatura…"
ESPERA_CARTAO = "Analisando a sua fatura…"
FALHA_CARTAO = "chat do cartão de crédito"


# ── Chaves de conversa (Streamlit e web leem o mesmo histórico) ──────────────

def assinatura_pessoal(ano: int, mes: int, data_source: object) -> str:
    """Assinatura do contexto: a conversa recomeça quando o mês muda."""
    return f"{ano}-{mes}-{data_source}"


def chave_pessoal(ano: int, mes: int, data_source: object) -> str:
    return conversation_key("controle_financeiro", assinatura_pessoal(ano, mes, data_source))


def rotulo_filtro_cartao(df: pd.DataFrame, filters: dict) -> str:
    """Descrição do filtro ativo, que entra no contexto e na chave."""
    anos = sorted({int(a) for a in df["ano_vencimento"].dropna().unique()})
    return (f"{len(df)} lançamento(s)"
            + (f"; vencimentos {anos[0]}–{anos[-1]}" if anos else "")
            + (f"; cartão final {filters.get('card')}" if filters.get("card") else ""))


def assinatura_cartao(df: pd.DataFrame, filtro_label: str) -> str:
    """Assinatura do contexto: muda com o filtro e com o total da fatura."""
    return f"{filtro_label}|{round(float(df['valor_fatura'].sum()), 2)}"


def chave_cartao(df: pd.DataFrame, filtro_label: str) -> str:
    return conversation_key("cartao_credito", assinatura_cartao(df, filtro_label))


# ── Insumos do contexto pessoal ──────────────────────────────────────────────

def previstos_para_chat() -> list | None:
    """Previstos para o contexto do chat; ``None`` quando a leitura falha,
    para o contexto nomear a fonte que faltou em vez de dizer "nenhum"."""
    try:
        from core.previstos import listar_previstos
        return listar_previstos()
    except Exception:  # noqa: BLE001
        return None


def ipca_pessoal_para_chat(ano: int, mes: int):
    """IPCA Pessoal para o contexto do chat; ``None`` quando a leitura falha,
    para o contexto dizer que não calculou em vez de calar."""
    try:
        from core.ipca_pessoal_dados import ipca_pessoal_do_mes
        return ipca_pessoal_do_mes(ano, mes)
    except Exception:  # noqa: BLE001
        # O chat segue sem o bloco, mas a causa fica no log: um defeito da
        # conta não pode passar por simples falha de leitura.
        _log.exception("IPCA Pessoal para o chat falhou")
        return None


def historico_para_chat(historico: list | None) -> list | None:
    """Fluxo de caixa mensal para o contexto do chat; ``None`` quando a leitura falha.

    A tela do Streamlit lê ``get_cashflow_mensal()``, que devolve ``[]`` tanto
    para histórico vazio quanto para consulta que falhou. Com lista vazia o
    chat relê pela leitura estrita, que deixa a falha subir: aporte que não
    foi lido não pode virar "R$ 0,00" no contexto (achado do Codex no PR #905).
    """
    if historico:
        return historico
    try:
        from core.investimentos import get_cashflow_mensal_estrito
        return get_cashflow_mensal_estrito()
    except Exception as exc:  # noqa: BLE001 - o contexto diz que a fonte falhou
        _log.warning("Fluxo de caixa mensal indisponível para o chat (%s)",
                     type(exc).__name__)
        return None


def categorias_anuais_para_chat(ano: int) -> list | None:
    """Despesas anuais por categoria; ``None`` quando a leitura falha.

    A leitura tolerante da tela devolve ``[]`` também na falha, e o contexto
    diria "Sem despesas anuais por categoria." (achado do Codex no PR #905).
    """
    try:
        from core.controle import get_gastos_categoria_anual_estrito
        return get_gastos_categoria_anual_estrito(ano)
    except Exception as exc:  # noqa: BLE001 - o contexto diz que a fonte falhou
        _log.warning("Despesas anuais por categoria indisponíveis para o chat (%s)",
                     type(exc).__name__)
        return None


def cartao_para_chat(gastos_cartao: dict) -> dict:
    """Pagamentos de cartão por ano, com ``None`` no ano cuja leitura falhou.

    A tela lê ``get_gastos_cartao_mensal``, que devolve ``[]`` também na falha.
    O ano vazio é relido pela leitura estrita; se ela falha, o ano fica
    ``None`` e o contexto nomeia a falha.
    """
    from core.controle import get_gastos_cartao_mensal_estrito

    saida: dict = {}
    for chave, itens in (gastos_cartao or {}).items():
        if chave == "todos":
            continue
        if itens:
            saida[chave] = itens
            continue
        try:
            saida[chave] = get_gastos_cartao_mensal_estrito(int(chave))
        except Exception as exc:  # noqa: BLE001 - o contexto diz que a fonte falhou
            _log.warning("Pagamentos de cartão indisponíveis para o chat (%s)",
                         type(exc).__name__)
            saida[chave] = None
    saida["todos"] = [i for chave in sorted(saida) for i in (saida[chave] or [])]
    return saida


def aporte_para_chat(historico: list | None, ano: int, mes: int) -> float | None:
    """Aporte do mês; ``None`` se o fluxo de caixa não foi lido (nunca zero inventado)."""
    if historico is None:
        return None
    from core.controle_financeiro_painel import aporte_do_mes
    return aporte_do_mes(historico, ano, mes)


def _com_mercado(texto: str) -> str:
    # Premissa do app: macro e noticiário geral acompanham toda
    # conversa — juro e inflação mudam a leitura do orçamento.
    from core.contexto_mercado import bloco_contexto_mercado

    return texto + "\n\n" + bloco_contexto_mercado()


def contexto_pessoal(
    pergunta: str, *, dados_mes: dict, historico: list | None, hist_anual: dict | None,
    gastos_categoria_anual: list | None, gastos_cartao: dict | None,
    evolucao: dict | None,
    investido_mes: float | None, ano_ref: int, mes_ref: int,
) -> tuple[str, dict]:
    """(contexto completo, meta dos gráficos) de uma pergunta do chat pessoal."""
    from core.llm_context_financeiro import build_financas_chat_context

    texto, meta = build_financas_chat_context(
        user_question=pergunta,
        dados_mes=dados_mes,
        historico=historico,
        hist_anual=hist_anual,
        gastos_categoria_anual=gastos_categoria_anual,
        gastos_cartao=gastos_cartao,
        evolucao=evolucao,
        investido_mes=investido_mes,
        ano_ref=ano_ref,
        mes_ref=mes_ref,
        previstos=previstos_para_chat(),
        ipca_pessoal=ipca_pessoal_para_chat(ano_ref, mes_ref),
    )
    return _com_mercado(texto), meta


def contexto_cartao(pergunta: str, df: pd.DataFrame, df_all: pd.DataFrame,
                    filtro_label: str) -> tuple[str, dict]:
    """(contexto completo, meta dos gráficos) de uma pergunta do chat do cartão.

    ``df`` = lançamentos filtrados; ``df_all`` = todas as faturas, só para as
    assinaturas, que devem ser completas com qualquer filtro de mês/cartão."""
    from core.llm_context_financeiro import build_cartao_chat_context

    texto, meta = build_cartao_chat_context(
        user_question=pergunta,
        resumo=summary_credit_card(df),
        categorias=prepare_category_analysis(df).to_dict("records"),
        estabelecimentos=prepare_merchant_analysis(df).to_dict("records"),
        parcelas=prepare_installment_analysis(df).to_dict("records"),
        projecao=prepare_future_invoice_projection(df).to_dict("records"),
        nao_consumo=prepare_non_consumption(df).to_dict("records"),
        evolucao_mensal=evolucao_compras_serie(df),
        recorrentes=prepare_recurring_analysis(df).to_dict("records"),
        assinaturas=prepare_subscriptions(df_all),
        filtro_label=filtro_label,
    )
    return _com_mercado(texto), meta


# ── Resposta ─────────────────────────────────────────────────────────────────

def responder_pessoal(context: str, history: list[dict], pergunta: str
                      ) -> tuple[str, list[dict], str]:
    """(texto sem o bloco de gráficos, diretivas de gráfico, aviso de ancoragem)."""
    from core.llm_financeiro import chat_com_financas, parse_chart_directives

    resposta, diretivas = parse_chart_directives(chat_com_financas(context, history, pergunta))
    return resposta, diretivas, aviso_ancoragem(resposta, context, pergunta)


def responder_cartao(context: str, history: list[dict], pergunta: str
                     ) -> tuple[str, list[dict], str]:
    """(texto sem o bloco de gráficos, diretivas de gráfico, aviso de ancoragem)."""
    from core.llm_financeiro import chat_com_cartao, parse_chart_directives

    resposta, diretivas = parse_chart_directives(chat_com_cartao(context, history, pergunta))
    return resposta, diretivas, aviso_ancoragem(resposta, context, pergunta)
