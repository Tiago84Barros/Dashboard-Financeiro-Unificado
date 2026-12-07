"""
views/controle_financeiro.py

Seções da tela Controle Financeiro:
  Sidebar  — Filtros (mês de referência) + Novo Lançamento de conta
               (Tipo: entrada|saída|investimento, Categoria, Data, Valor,
                Descrição, Salvar)
  Tabs     — Dashboard | Análises | Tabelas | Cartão de Crédito

Recursos adicionais:
  - Pizza de despesas na aba Análises
  - Orçamento por categoria: a aba saiu da navegação em 30/09/2026; os limites
    se editam em Configurações → Geral e seguem valendo para alertas e Dashboard
  - Conciliação lançamento manual × extrato importado (aba Tabelas)
  - Barras de progresso por categoria
  - (Taxa de poupança mensal histórica removida)

Novas funcionalidades implementadas na Fase 5.1:
  - Dashboard: seção "Últimos Lançamentos" com modo leitura + edição
  - Análises: Comparativo Ano a Ano (YOY)
  - Análises: Evolução do Patrimônio Investido (ano a ano)
  - Tabelas: filtros por Tipo/Categoria/Ano/Mês/Dia/texto + totais
  - Cartão: filtro por payment_type quando dados disponíveis

Dados: core/controle + core/investimentos.get_cashflow_mensal()
"""
import html
import re
import unicodedata
from datetime import date as _date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import orcamento as orc
from core.card_categorization import (
    REVIEW_SENTINEL,
    categorias_disponiveis,
    nome_unificado,
)
from core.categorias import listar as listar_categorias
from core.chat_memory import (
    clear_chat_history,
    conversation_key,
    load_chat_history,
    save_chat_history,
    visible_chat_history,
)
from core.controle import (
    add_card_category_rule,
    atualizar_transacao,
    atualizar_transacao_cartao,
    definir_categoria_transacao_cartao,
    get_contas_cartao_credito,
    get_controle,
    get_gastos_cartao_mensal,
    get_gastos_categoria_anual,
    get_historico_anual,
    get_opcoes_formulario,
    get_orcamentos_vigentes,
    get_transacoes_cartao_credito,
    get_transacoes_filtradas,
    inserir_transacao,
    is_investment_category,
    salvar_orcamentos,
)
from core.controle_indicadores import indicadores_caixa
from core.investimentos import get_cashflow_mensal, get_evolucao_patrimonial
from core.previstos import MAX_REPETICOES, criar_previstos, listar_previstos
from core.utils import escapar_cifrao, fmt_moeda, fmt_percentual
from design.componentes import (
    abas_secao,
    badge_status,
    container_pagina,
    cor_token,
)
from design.lacunas import aviso_lacuna, detalhe_tecnico, falha_de_acao
from design.tema_canvas import no_claro
from views.controle_ipca_pessoal import render_ipca_pessoal
from views.controle_ipca_pessoal_v2 import render_ipca_pessoal_v2
from views.controle_previstos import render_previstos

# Chat "Analista Financeiro Pessoal" (aba Análises) — importado localmente na
# função de render para não pesar no carregamento das demais abas/reruns.

# ── Paleta ────────────────────────────────────────────────────────────────────
# As quatro cores semanticas ficam literais porque tambem entram no Plotly,
# que nao resolve `var(--…)`. Ao virarem HTML passam por `cor_token`, que
# devolve o token equivalente — e dai acompanham a troca de tema.
_COR_RECEITA = "#00C896"
_COR_DESPESA = "#FC5C7D"
_COR_INVEST  = "#4A9EFF"
_COR_NEUTRO  = "#9CA3AF"

_MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr",
    5: "Mai", 6: "Jun", 7: "Jul", 8: "Ago",
    9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}

_MESES_NOMES = {v: k for k, v in _MESES_PT.items()}

_FORMAS_PGTO_SAIDA = ["Conta"]
_FORMAS_PGTO_TODOS = ["Conta"]
_MANUAL_CARD_TERMS = ("cartao", "credito", "fatura")
# Categoria de transferência permitida no lançamento manual (pagamento mensal da
# fatura a partir da conta) — não é consumo de cartão, então é isenta do bloqueio.
_MANUAL_CARD_ALLOWED = {"pagamento de cartao"}
_CC_IMPORTED_SOURCES = {"csv"}

_CORES_CAT = [
    "#FC5C7D", "#F6C90E", "#4A9EFF", "#00C896", "#9B59B6",
    "#FF6B35", "#1ABC9C", "#E67E22", "#3498DB", "#E91E63",
]


def _cor_saldo_caixa(status: str) -> str:
    """Cor do saldo pelo estado do caixa, não pelo sinal do número.

    Vermelho só quando o consumo supera a renda (déficit de verdade). Azul
    quando despesas + aportes passam da renda sem déficit de consumo: é
    alocação, não gasto. Verde no restante.
    """
    if status == "deficit":
        return _COR_DESPESA
    if status == "aportes_excedem_sobra":
        return _COR_INVEST
    return _COR_RECEITA


def _tipo_tx_label(tx: dict) -> str:
    return tx.get("tipo_label") or ("entrada" if tx.get("eh_receita") else "saída")


def _cor_tx(tx: dict) -> str:
    tipo = tx.get("tipo_fluxo")
    if tipo == "income":
        return _COR_RECEITA
    if tipo == "investment":
        return _COR_INVEST
    if tipo == "transfer":
        return _COR_NEUTRO
    return _COR_DESPESA


def _norm_ascii(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    return text.encode("ascii", "ignore").decode("ascii").casefold()


def _is_manual_card_related_text(value: object) -> bool:
    """True para texto relacionado a cartao/fatura no lancamento manual.

    A categoria de pagamento mensal da fatura ("Pagamento de Cartão") é permitida:
    representa a transferência da conta que quita a fatura, não o consumo do cartão.
    """
    text = _norm_ascii(value)
    if text in _MANUAL_CARD_ALLOWED:
        return False
    return any(term in text for term in _MANUAL_CARD_TERMS)


def _is_credit_card_invoice_source(value: object) -> bool:
    return str(value or "").strip().casefold() in _CC_IMPORTED_SOURCES


# ══════════════════════════════════════════════════════════════════════════════
# HELPERS — Cards e gráficos
# ══════════════════════════════════════════════════════════════════════════════

def _kpi_card(titulo: str, valor: str, descricao: str, cor: str) -> str:
    return (
        f'<div style="background:var(--app-surface);border:1px solid var(--app-border);'
        f'border-radius:10px;padding:20px 18px 16px;height:100%;">'
        f'<div style="font-size:0.62rem;font-weight:800;text-transform:uppercase;'
        f'letter-spacing:0.14em;color:var(--app-muted);margin-bottom:10px;">{titulo}</div>'
        f'<div style="font-size:clamp(1.10rem,2.2vw,1.70rem);font-weight:800;color:{cor_token(cor)};'
        f'letter-spacing:-0.02em;line-height:1.1;margin-bottom:8px;'
        f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{valor}</div>'
        f'<div style="font-size:0.73rem;color:var(--app-subtle);line-height:1.35;">{descricao}</div>'
        f'</div>'
    )


def _falha_gravacao(erros: list[str], frase: str) -> None:
    """Erro de gravação: a tela recebe só a frase amigável; o texto cru que o
    núcleo devolveu (pode trazer SQL ou valores) não é exibido nem registrado."""
    falha_de_acao(frase, RuntimeError("falha de gravação"))


def _secao_titulo(icone: str, titulo: str) -> None:
    rotulo = f"{icone} {titulo}" if icone else titulo
    st.markdown(
        f'<div style="font-size:0.90rem;font-weight:700;color:var(--app-text);'
        f'margin-bottom:8px;">{rotulo}</div>',
        unsafe_allow_html=True,
    )


def _fig_cat_horizontal(cats: list) -> go.Figure:
    nomes  = [c["nome"]  for c in cats]
    gastos = [c["gasto"] for c in cats]
    fig = go.Figure(go.Bar(
        x=gastos, y=nomes, orientation="h",
        marker_color=_COR_DESPESA, opacity=0.85,
        hovertemplate="<b>%{y}</b><br>R$ %{x:,.2f}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 10, "b": 0, "l": 0, "r": 8}, height=300,
        xaxis={"showgrid": True, "gridcolor": "#1E2533",
               "tickformat": ",.0f", "tickprefix": "R$ "},
        yaxis={"showgrid": False, "autorange": "reversed"},
    )
    return fig


def _fig_historico(historico: list, fluxo_inv: dict | None = None) -> go.Figure:
    h6 = historico[-6:] if len(historico) >= 6 else historico
    meses         = [h["label"]    for h in h6]
    receitas      = [h["receitas"] for h in h6]
    despesas      = [h["despesas"] for h in h6]
    investimentos = [h.get("investimentos", 0.0) for h in h6]

    fig = go.Figure()
    for nome, vals, cor, dash in [
        ("Receitas",      receitas,      _COR_RECEITA, "solid"),
        ("Despesas",      despesas,      _COR_DESPESA, "solid"),
        ("Investimentos", investimentos, _COR_INVEST,  "solid"),
    ]:
        fig.add_trace(go.Scatter(
            name=nome, x=meses, y=vals, mode="lines+markers",
            line={"color": cor, "width": 2.5, "dash": dash},
            marker={"size": 7},
            hovertemplate=f"<b>{nome} %{{x}}</b><br>R$ %{{y:,.2f}}<extra></extra>",
        ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        legend={"orientation": "h", "y": -0.22, "font": {"size": 11},
                "bgcolor": "rgba(0,0,0,0)"},
        margin={"t": 10, "b": 10, "l": 0, "r": 0}, height=310,
        yaxis={"showgrid": True, "gridcolor": "#1E2533",
               "tickformat": ",.0f", "tickprefix": "R$ "},
        xaxis={"showgrid": False},
    )
    return fig


_COR_OUTROS = "#6B7280"


def _agrupar_categorias_pequenas(
    cats: list, min_pct: float = 3.0, max_itens: int = 7,
) -> list:
    """Mantém as maiores categorias e junta as pequenas em um único "Outros".

    Fica de fora do "Outros": quem tem ao menos ``min_pct`` % do total, até
    ``max_itens`` categorias. A categoria "Outros" que já existe nos dados
    entra na soma. Devolve ordem decrescente, com "Outros" por último.
    """
    total = sum(c["gasto"] for c in cats)
    if total <= 0:
        return list(cats)
    ordenadas = sorted(
        (c for c in cats if str(c["nome"]).strip().lower() != "outros"),
        key=lambda c: c["gasto"], reverse=True,
    )
    grandes = [c for c in ordenadas[:max_itens]
               if c["gasto"] / total * 100 >= min_pct]
    nomes_grandes = {c["nome"] for c in grandes}
    resto = [c for c in cats if c["nome"] not in nomes_grandes]
    resultado = [dict(c) for c in grandes]
    soma_resto = sum(c["gasto"] for c in resto)
    if resto and soma_resto > 0:
        # Só uma categoria pequena e nenhuma "Outros" antes: mantém o nome dela.
        if len(resto) == 1:
            resultado.append(dict(resto[0]))
        else:
            resultado.append({"nome": "Outros", "gasto": soma_resto,
                              "orcamento": 0.0, "pct_usado": 0.0,
                              "tipo_badge": ""})
    return resultado


def _cores_categorias(cats: list) -> list:
    """Uma cor por categoria; o grupo "Outros" sempre em cinza."""
    cores = []
    i = 0
    for c in cats:
        if c["nome"] == "Outros":
            cores.append(_COR_OUTROS)
        else:
            cores.append(_CORES_CAT[i % len(_CORES_CAT)])
            i += 1
    return cores


def _fig_pizza_cats(cats: list) -> go.Figure:
    nomes  = [c["nome"]  for c in cats]
    gastos = [c["gasto"] for c in cats]
    cores  = _cores_categorias(cats)
    fig = go.Figure(go.Pie(
        labels=nomes, values=gastos, hole=0.55, sort=False,
        marker={"colors": cores, "line": {"color": "#0E1117", "width": 2}},
        textinfo="percent", textposition="inside", insidetextorientation="horizontal",
        textfont={"size": 12, "color": "#FFFFFF"},
        hovertemplate="<b>%{label}</b><br>R$ %{value:,.2f}<br>%{percent}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", font_color=_COR_NEUTRO,
        showlegend=True,
        legend={"orientation": "h", "y": -0.05, "x": 0.5, "xanchor": "center",
                "yanchor": "top", "font": {"size": 11}, "bgcolor": "rgba(0,0,0,0)"},
        margin={"t": 10, "b": 60, "l": 0, "r": 0}, height=360,
    )
    return fig


def _fig_yoy(por_ano: dict, anos: list) -> go.Figure:
    """Bar chart agrupado: Receitas × Despesas × Investimentos por ano."""
    rec   = [por_ano[a]["receitas"]      for a in anos]
    desp  = [por_ano[a]["despesas"]      for a in anos]
    inv   = [por_ano[a].get("investimentos", 0.0) for a in anos]
    anos_str = [str(a) for a in anos]

    fig = go.Figure()
    for nome, vals, cor in [
        ("Receitas",       rec,  _COR_RECEITA),
        ("Despesas",       desp, _COR_DESPESA),
        ("Investimentos",  inv,  _COR_INVEST),
    ]:
        fig.add_trace(go.Bar(
            name=nome, x=anos_str, y=vals, marker_color=cor, opacity=0.85,
            hovertemplate=f"<b>{nome} %{{x}}</b><br>R$ %{{y:,.2f}}<extra></extra>",
        ))
    fig.update_layout(
        barmode="group",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        legend={"orientation": "h", "y": -0.22, "font": {"size": 11},
                "bgcolor": "rgba(0,0,0,0)"},
        margin={"t": 10, "b": 10, "l": 0, "r": 0}, height=320,
        xaxis={"showgrid": False},
        yaxis={"showgrid": True, "gridcolor": "#1E2533",
               "tickformat": ",.0f", "tickprefix": "R$ "},
    )
    return fig


def _fig_patrimonio_investido(por_ano: dict, anos: list) -> go.Figure:
    """Barras anuais de investimentos + linha acumulada."""
    # Usa investimentos reais se disponíveis; fallback para saldo positivo
    vals  = [por_ano[a].get("investimentos") or max(0.0, por_ano[a]["saldo"]) for a in anos]
    acum  = []
    total = 0.0
    for v in vals:
        total += v
        acum.append(round(total, 2))
    anos_str = [str(a) for a in anos]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Investido no ano", x=anos_str, y=vals,
        marker_color="#87CEEB", opacity=0.90,
        hovertemplate="<b>Ano %{x}</b><br>Investido no ano: R$ %{y:,.2f}<extra></extra>",
        yaxis="y",
    ))
    fig.add_trace(go.Scatter(
        name="Acumulado investido", x=anos_str, y=acum, mode="lines+markers",
        line={"color": "#4A9EFF", "width": 2.5}, marker={"size": 7},
        hovertemplate="<b>Ano %{x}</b><br>Acumulado até o ano: R$ %{y:,.2f}<extra></extra>",
        yaxis="y2",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        legend={"orientation": "h", "y": -0.22, "font": {"size": 11},
                "bgcolor": "rgba(0,0,0,0)"},
        margin={"t": 10, "b": 10, "l": 0, "r": 0}, height=320,
        xaxis={"showgrid": False, "title": {"text": "Ano", "font": {"size": 10}}},
        yaxis={"showgrid": True, "gridcolor": "#1E2533",
               "tickformat": ",.0f", "tickprefix": "R$ ",
               "title": {"text": "Investido no ano (R$)", "font": {"size": 10}}},
        yaxis2={"overlaying": "y", "side": "right",
                "showgrid": False,
                "tickformat": ",.0f", "tickprefix": "R$ ",
                "title": {"text": "Acumulado (R$)", "font": {"size": 10}}},
    )
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# SIDEBAR — Filtros + Formulário
# ══════════════════════════════════════════════════════════════════════════════

def _sidebar_render(ano: int, mes: int) -> None:
    """Sidebar completo: Filtros + Novo Lançamento."""

    # ── Filtros ───────────────────────────────────────────────────────────────
    st.sidebar.markdown(
        '<div style="font-size:0.68rem;font-weight:800;text-transform:uppercase;'
        'letter-spacing:0.12em;color:var(--app-muted);margin-bottom:8px;margin-top:4px;">'
        'Filtros</div>',
        unsafe_allow_html=True,
    )
    st.sidebar.caption(f"Mês de referência: **{_MESES_PT[mes]}/{ano}**")

    st.sidebar.divider()

    # ── Novo lançamento ───────────────────────────────────────────────────────
    st.sidebar.markdown(
        '<div style="font-size:0.68rem;font-weight:800;text-transform:uppercase;'
        'letter-spacing:0.12em;color:var(--app-info);margin-bottom:10px;">'
        'Novo lançamento</div>',
        unsafe_allow_html=True,
    )

    # 1) Tipo (reativo — fora do form para filtrar categorias e forma pgto)
    t_type = st.sidebar.radio(
        "Tipo",
        ["entrada", "saida", "investimento"],
        format_func=lambda x: {"entrada": "entrada", "saida": "saída", "investimento": "investimento"}[x],
        key="cf_sb_tipo",
        horizontal=True,
    )

    st.sidebar.markdown("<hr style='margin-top:0;margin-bottom:10px;opacity:0.25;'>", unsafe_allow_html=True)

    # 2) Forma de pagamento fixa: lançamentos manuais são sempre de conta.
    if st.session_state.get("cf_sb_forma") != "Conta":
        st.session_state["cf_sb_forma"] = "Conta"
    st.sidebar.selectbox(
        "Forma de pagamento",
        _FORMAS_PGTO_SAIDA,
        key="cf_sb_forma",
        disabled=True,
        help="Compras de cartão de crédito entram somente pelo upload da fatura CSV.",
    )

    # 3) FORMULÁRIO (limpa após salvar)
    with st.sidebar.form("form_nova_tx", clear_on_submit=True):

        # As categorias vêm do BANCO, filtradas pelo tipo escolhido. Eram um
        # literal aqui, e o literal não batia com o banco: `Dividendos`,
        # `Restaurante` e `Reserva de Despesa` não existiam como categoria, e
        # escolher um deles gravava o lançamento SEM categoria — o
        # `next(...)` lá embaixo devolvia `None` e o insert seguia feliz.
        # `Outros` existia só como despesa, e a busca por nome ignorava o
        # tipo: uma ENTRADA em "Outros" recebia a categoria de DESPESA.
        # Criar categoria nova é em Configurações → Geral.
        cat_opcoes = listar_categorias(t_type)
        cat_idx = st.selectbox(
            "Categoria",
            range(len(cat_opcoes)),
            format_func=lambda i: cat_opcoes[i]["nome"],
            key="cf_sb_cat",
        )
        cat_escolhida_dict = cat_opcoes[cat_idx] if cat_opcoes else {"id": None, "nome": ""}
        cat_escolhida = cat_escolhida_dict["nome"]
        if cat_escolhida_dict["id"] is None and cat_escolhida:
            # Nome que o seletor oferece mas o banco não tem: a migration 072
            # ainda não rodou. Dizer isto é o ponto — o comportamento antigo
            # era gravar sem categoria e não avisar ninguém.
            aviso_lacuna(
                "Categoria oferecida no lançamento manual não existe no banco; "
                "o lançamento é gravado sem categoria (migration 072 pendente).",
                codigo="tela.controle.categoria_sem_id",
            )
            st.caption("⚠️ A categoria escolhida ainda não está disponível; o lançamento ficará sem categoria.")

        data_tx = st.date_input(
            "Data",
            value=_date(ano, mes, min(
                _date.today().day
                if (ano == _date.today().year and mes == _date.today().month)
                else 28, 28
            )),
            format="DD/MM/YYYY",
            key="cf_sb_data",
        )

        valor = st.number_input(
            "Valor (R$)",
            min_value=0.0, step=0.01, format="%.2f",
            key="cf_sb_valor",
        )

        descricao = st.text_area(
            "Descrição (opcional)", height=60, key="cf_sb_desc",
        )

        # Previsto = conta a pagar/receber: não entra no saldo nem nos totais
        # do mês até a baixa (aba A pagar e receber, ou o extrato importado).
        situacao_tx = st.radio(
            "Situação", ["Pago", "Previsto"], horizontal=True, key="cf_sb_situacao",
            help="Pago: o dinheiro já saiu ou entrou nesta data. Previsto: conta a pagar "
                 "ou a receber, com a data como vencimento.",
        )
        repeticoes = st.number_input(
            "Repetir todo mês (vezes)", min_value=1, max_value=MAX_REPETICOES, value=1,
            step=1, key="cf_sb_repetir",
            help="Só para previsto: cria a série mensal (aluguel, escola, salário).",
        )

        submitted = st.form_submit_button("Salvar lançamento", width="stretch")

    if submitted:
        if valor <= 0:
            st.sidebar.error("Informe um valor maior que zero.")
            return

        categoria_final = cat_escolhida
        if not categoria_final:
            st.sidebar.error("Informe a categoria.")
            return
        if _is_manual_card_related_text(categoria_final) or _is_manual_card_related_text(descricao):
            st.sidebar.error("Cartão de crédito deve ser lançado somente por upload da fatura CSV.")
            return

        # Resolve conta de movimentação (fluxo de caixa). Exclui cartão e prioriza
        # a conta corrente (checking): sem isso, cai na 1ª conta em ordem alfabética
        # — que pode ser uma conta de investimento (ex.: "B3 - Carteira Consolidada")
        # e não tem nada a ver com o fluxo de caixa manual.
        opcoes  = get_opcoes_formulario()
        def _tipo_conta(c: dict) -> str:
            return (c.get("tipo") or c.get("type") or "").strip().lower()
        contas   = [c for c in opcoes.get("contas", []) if _tipo_conta(c) != "credit_card"]
        conta_id = next(
            (c["id"] for c in contas if _tipo_conta(c) == "checking"),
            contas[0]["id"] if contas else None,
        )
        if not conta_id:
            st.sidebar.warning("Nenhuma conta de movimentação configurada.")
            return

        # O id vem do próprio item escolhido: buscar de novo pelo NOME, na
        # lista de todos os tipos, era o que fazia uma entrada em "Outros"
        # pegar a categoria de despesa de mesmo nome.
        cat_id = cat_escolhida_dict["id"]

        # Tipo para o banco (investimento preservado como tipo próprio)
        _MAP_TIPO = {"entrada": "income", "saida": "expense", "investimento": "investment"}
        tipo_insert = _MAP_TIPO.get(t_type, "expense")

        desc_final = descricao.strip() or categoria_final

        if situacao_tx == "Previsto":
            # A conta do previsto é escolhida em core.previstos (movimentação
            # e ativa, corrente primeiro): a lista desta tela não traz `active`
            # e pode cair em conta de investimento.
            ok, msg = criar_previstos(
                descricao=desc_final,
                valor=valor,
                tipo=tipo_insert,
                vencimento=data_tx,
                categoria_id=cat_id,
                repeticoes=int(repeticoes),
            )
            if ok:
                st.sidebar.success(
                    f"✅ {int(repeticoes)} previsto(s) salvo(s) — veja em A pagar e receber.")
                st.rerun()
            st.sidebar.error(f"Erro: {msg}")
            return
        if int(repeticoes) > 1:
            st.sidebar.error("Repetir vale só para previsto. Mude a Situação ou deixe 1.")
            return

        ok, msg = inserir_transacao(
            descricao=desc_final,
            valor=valor,
            tipo=tipo_insert,
            data=data_tx,
            categoria_id=cat_id,
            conta_id=conta_id,
        )
        if ok:
            st.sidebar.success("✅ Lançamento salvo!")
            st.rerun()
        else:
            st.sidebar.error(f"Erro: {msg}")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Dashboard
# ══════════════════════════════════════════════════════════════════════════════

_LANC_COLS = [1.3, 2.3, 1.15, 1.2, 1.4, 1.5]
_LANC_POR_PAGINA = 10


def _pagina_lancamentos(total: int, prefixo: str = "dash_lanc") -> range:
    """Faixa de linhas visível no editor claro dos Últimos Lançamentos.

    Cada lançamento custa seis widgets nativos, e trinta de uma vez deixam a
    tela lenta. O seletor fica FORA do form de propósito: dentro dele o
    Streamlit só leria a troca de página no submit.

    O ``prefixo`` existe porque as abas do Streamlit desenham todas no mesmo
    run: dois editores com a mesma chave de widget colidiriam.
    """
    if total <= _LANC_POR_PAGINA:
        return range(total)
    paginas = (total + _LANC_POR_PAGINA - 1) // _LANC_POR_PAGINA
    rotulos = [
        f"{p * _LANC_POR_PAGINA + 1}–"
        f"{min((p + 1) * _LANC_POR_PAGINA, total)} de {total}"
        for p in range(paginas)
    ]
    escolhida = st.selectbox(
        "Linhas", rotulos, key=f"{prefixo}_pagina",
        help="A gravação salva o que você alterou nesta página.",
    )
    p = rotulos.index(escolhida)
    return range(p * _LANC_POR_PAGINA, min((p + 1) * _LANC_POR_PAGINA, total))


def _editor_lancamentos_claro(
    df_edit: pd.DataFrame, fatia: range,
    tipo_opcoes: list, cat_nomes: list, conta_nomes: list,
    prefixo: str = "dash_lanc",
) -> pd.DataFrame:
    """Últimos Lançamentos desenhados com widgets nativos, para o tema claro.

    Mesmo motivo dos outros dois editores desta tela: o ``st.data_editor`` pinta
    a grade num canvas cujas cores o Streamlit monta em JS a partir do tema do
    config (escuro), e CSS não alcança — medido injetando as ``--gdg-*`` no
    container do grid, que passam a valer sem que o canvas mude de cor
    (`memoria: canvas-do-data-editor-ignora-css`). Aqui cada campo vira widget
    nativo, que obedece à camada clara.

    Devolve o quadro INTEIRO, não só a página visível: as linhas de fora voltam
    idênticas às de entrada, e o laço de gravação — que grava apenas o que
    diverge da entrada — simplesmente não as vê.

    O ``prefixo`` separa as chaves de widget entre as telas que usam este mesmo
    editor: as abas do Streamlit desenham todas no mesmo run.
    """
    # Mesmo recuo da grade escura: lista vazia deixaria o selectbox sem valor.
    cat_nomes = cat_nomes or ["Sem categoria"]
    conta_nomes = conta_nomes or ["Sem conta"]

    cabecalho = st.columns(_LANC_COLS, gap="small")
    for coluna, titulo in zip(cabecalho, ("Data", "Descrição", "Valor (R$)",
                                          "Tipo", "Categoria", "Conta")):
        coluna.markdown(
            f'<div style="font-size:0.68rem;font-weight:700;letter-spacing:0.05em;'
            f'text-transform:uppercase;color:var(--app-muted);padding-bottom:4px;'
            f'border-bottom:1px solid var(--app-border);">{html.escape(titulo)}</div>',
            unsafe_allow_html=True,
        )

    edited = df_edit.copy()
    for i in fatia:
        r = df_edit.iloc[i]
        tx_id = str(r["ID"])
        c_data, c_desc, c_valor, c_tipo, c_cat, c_conta = st.columns(_LANC_COLS, gap="small")
        data_valor = pd.to_datetime(r["Data"]).date() if pd.notna(r["Data"]) else None
        edited.at[i, "Data"] = c_data.date_input(
            "Data", value=data_valor, format="DD/MM/YYYY",
            key=f"{prefixo}_data_{tx_id}", label_visibility="collapsed")
        edited.at[i, "Descrição"] = c_desc.text_input(
            "Descrição", value=str(r["Descrição"]),
            key=f"{prefixo}_desc_{tx_id}", label_visibility="collapsed")
        edited.at[i, "Valor"] = c_valor.number_input(
            "Valor (R$)", value=float(r["Valor"]), min_value=0.0, step=0.01,
            format="%.2f", key=f"{prefixo}_valor_{tx_id}",
            label_visibility="collapsed")
        edited.at[i, "Tipo"] = c_tipo.selectbox(
            "Tipo", tipo_opcoes, index=_indice_opcao(tipo_opcoes, r["Tipo"]),
            key=f"{prefixo}_tipo_{tx_id}", label_visibility="collapsed")
        edited.at[i, "Categoria"] = c_cat.selectbox(
            "Categoria", cat_nomes, index=_indice_opcao(cat_nomes, r["Categoria"]),
            key=f"{prefixo}_cat_{tx_id}", label_visibility="collapsed")
        edited.at[i, "Conta"] = c_conta.selectbox(
            "Conta", conta_nomes, index=_indice_opcao(conta_nomes, r["Conta"]),
            key=f"{prefixo}_conta_{tx_id}", label_visibility="collapsed")
    return edited


def _tab_dashboard(d: dict, historico: list, fluxo_inv: dict,
                   investido_mes: float = 0.0) -> None:
    receitas     = d["receitas"]
    despesas     = d["despesas"]
    indicadores = indicadores_caixa(receitas, despesas, investido_mes)
    saldo = indicadores["saldo"]
    comprometido = indicadores["comprometido_pct"]
    cor_saldo = _cor_saldo_caixa(indicadores["status"])
    cor_comp     = (
        _COR_NEUTRO if comprometido is None else
        _COR_RECEITA if comprometido < 60 else
        "#F6C90E"    if comprometido < 80 else
        _COR_DESPESA
    )

    desc_saldo = "Receitas − despesas; aportes não são despesas."
    if indicadores["status"] == "aportes_excedem_sobra":
        desc_saldo += " Despesas + aportes superam a renda, sem déficit de consumo."
    if investido_mes > 0:
        desc_saldo += f" Investido no mês: {fmt_moeda(investido_mes)}"

    # 4 KPI cards
    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        st.markdown(_kpi_card(
            "Renda do Mês", fmt_moeda(receitas),
            "Somatório de todas as entradas no período selecionado.",
            _COR_RECEITA,
        ), unsafe_allow_html=True)
    with c2:
        st.markdown(_kpi_card(
            "Despesas do Mês", fmt_moeda(despesas),
            "Despesas de caixa no período, sem aportes em investimentos.",
            _COR_DESPESA,
        ), unsafe_allow_html=True)
    with c3:
        st.markdown(_kpi_card(
            "Saldo Líquido do Mês", fmt_moeda(saldo),
            desc_saldo,
            cor_saldo,
        ), unsafe_allow_html=True)
    with c4:
        st.markdown(_kpi_card(
            "Renda Comprometida",
            fmt_percentual(comprometido, sinal=False),
            "Despesas de caixa / renda do mês; exclui investimentos."
            if comprometido is not None else "Sem renda positiva para calcular a porcentagem.",
            cor_comp,
        ), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Gráficos
    col_cat, col_hist = st.columns(2, gap="medium")

    with col_cat:
        _secao_titulo("📊", "Gastos por categoria (mês)")
        cats = d["categorias"]
        if cats:
            st.plotly_chart(_fig_cat_horizontal(cats),
                            width="stretch",
                            config={"displayModeBar": False})
            # Tabela com % da renda
            if receitas > 0:
                st.markdown(
                    '<div style="display:grid;grid-template-columns:1fr 110px 90px;'
                    'gap:4px;padding:5px 10px;background:var(--app-bg);border-radius:4px 4px 0 0;'
                    'font-size:0.63rem;font-weight:700;text-transform:uppercase;'
                    'letter-spacing:0.1em;color:var(--app-subtle);">'
                    '<span>Categoria</span>'
                    '<span style="text-align:right">Valor</span>'
                    '<span style="text-align:right">% renda</span>'
                    '</div>',
                    unsafe_allow_html=True,
                )
                for cat in cats:
                    pct_r = round(cat["gasto"] / receitas * 100, 1)
                    st.markdown(
                        f'<div style="display:grid;grid-template-columns:1fr 110px 90px;'
                        f'gap:4px;padding:5px 10px;background:var(--app-surface);'
                        f'border-bottom:1px solid var(--app-border);font-size:0.80rem;">'
                        f'<span style="color:var(--app-text)">{cat["nome"]}</span>'
                        f'<span style="text-align:right;color:{cor_token(_COR_DESPESA)};font-weight:700">'
                        f'{fmt_moeda(cat["gasto"])}</span>'
                        f'<span style="text-align:right;color:var(--app-muted)">{pct_r:.1f}%</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
        else:
            st.caption("Sem despesas registradas neste mês.")

    with col_hist:
        _secao_titulo("📈", "Histórico de 6 meses (Receitas × Despesas × Investimentos)")
        if historico:
            st.plotly_chart(_fig_historico(historico, fluxo_inv),
                            width="stretch",
                            config={"displayModeBar": False})
        else:
            st.caption("Histórico não disponível.")

        # ── Tabela resumo 6 meses ─────────────────────────────────────────────
        ultimos6 = historico[-6:] if len(historico) >= 6 else historico
        if ultimos6:
            import pandas as pd
            rows_t = []
            for h in ultimos6:
                inv = h.get("investimentos", 0.0)
                rows_t.append({
                    "Mês":           h["label"],
                    "Receitas":      fmt_moeda(h["receitas"]),
                    "Despesas":      fmt_moeda(h["despesas"]),
                    "Investimentos": fmt_moeda(inv),
                })
            df_hist = pd.DataFrame(rows_t)
            st.dataframe(
                df_hist,
                column_config={
                    "Mês":           st.column_config.TextColumn("Mês",           width="small"),
                    "Receitas":      st.column_config.TextColumn("Receitas"),
                    "Despesas":      st.column_config.TextColumn("Despesas"),
                    "Investimentos": st.column_config.TextColumn("Investimentos"),
                },
                hide_index=True,
                width="stretch",
            )

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<hr style='border-color:var(--app-border);'>", unsafe_allow_html=True)

    # ── Últimos Lançamentos ───────────────────────────────
    _secao_titulo("📋", "Últimos Lançamentos")

    # Apenas lançamentos inseridos manualmente (source='manual'). Faturas do
    # cartão (source='csv') e extrato bancário (source='import') não entram aqui —
    # vivem nas suas próprias abas e não são fluxo de caixa manual do mês.
    txs = [t for t in d["transacoes"] if (t.get("source") or "manual") == "manual"]
    if not txs:
        st.caption("Nenhum lançamento manual cadastrado ainda.")
        return

    edit_mode = st.checkbox("Habilitar edição dos lançamentos", key="dash_edit_mode")

    if not edit_mode:
        # Modo leitura
        st.markdown(
            '<div style="display:grid;'
            'grid-template-columns:80px 1fr 150px 80px 130px 100px;'
            'gap:4px;padding:5px 10px;background:var(--app-bg);border-radius:4px 4px 0 0;'
            'font-size:0.63rem;font-weight:700;text-transform:uppercase;'
            'letter-spacing:0.1em;color:var(--app-subtle);">'
            '<span>Data</span><span>Descrição</span>'
            '<span style="text-align:center">Categoria</span>'
            '<span style="text-align:center">Tipo</span>'
            '<span style="text-align:right">Valor</span>'
            '<span style="text-align:center">Conta</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        for tx in txs[:30]:
            cor = _cor_tx(tx)
            tipo_label = _tipo_tx_label(tx)
            st.markdown(
                f'<div style="display:grid;'
                f'grid-template-columns:80px 1fr 150px 80px 130px 100px;'
                f'gap:4px;padding:6px 10px;background:var(--app-surface);'
                f'border-bottom:1px solid var(--app-border);font-size:0.81rem;align-items:center;">'
                f'<span style="color:var(--app-muted)">{tx["data_fmt"]}</span>'
                f'<span style="color:var(--app-text)" title="{tx["descricao"]}">'
                f'{tx["descricao"][:38]}</span>'
                f'<span style="text-align:center;background:var(--app-surface-raised);border-radius:4px;'
                f'padding:2px 6px;font-size:0.70rem;color:{cor_token(_COR_NEUTRO)}">'
                f'{tx["categoria"]}</span>'
                f'<span style="text-align:center;font-size:0.72rem;font-weight:700;color:{cor_token(cor)}">'
                f'{tipo_label}</span>'
                f'<span style="text-align:right;font-weight:700;color:{cor_token(cor)}">'
                f'{tx["valor_fmt"]}</span>'
                f'<span style="text-align:center;font-size:0.72rem;color:var(--app-subtle)">'
                f'{tx["conta"]}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        if len(txs) > 30:
            st.caption(f"Exibindo 30 de {len(txs)} lançamentos.")

    else:
        st.info("Edite os campos desejados e clique **Salvar alterações** para gravar no banco.")

        opcoes    = get_opcoes_formulario()
        cats_db   = opcoes.get("categorias", [])
        contas_db = opcoes.get("contas", [])
        cat_nomes = [c["nome"] for c in cats_db]
        conta_nomes = [c["nome"] for c in contas_db]

        # Prepara DataFrame para edição
        import pandas as pd
        rows_edit = []
        for tx in txs[:30]:
            rows_edit.append({
                "ID":        tx["id"],
                "Tipo":      _tipo_tx_label(tx),
                "Categoria": tx["categoria"],
                "Data":      tx["data"],
                "Valor":     abs(tx["valor"]),
                "Descrição": tx["descricao"],
                "Conta":     tx["conta"],
            })
        df_edit = pd.DataFrame(rows_edit)
        tipo_opcoes = ["entrada", "saída", "investimento", "transferência"]

        # O seletor de página fica fora do form: dentro dele a troca só seria
        # lida no submit.
        fatia = _pagina_lancamentos(len(df_edit)) if no_claro() else range(len(df_edit))

        with st.form("form_editor_lancamentos", clear_on_submit=False):
            if no_claro():
                edited = _editor_lancamentos_claro(
                    df_edit, fatia, tipo_opcoes, cat_nomes, conta_nomes)
            else:
                edited = st.data_editor(
                    df_edit,
                    num_rows="fixed",
                    hide_index=True,
                    key="editor_lancamentos",
                    column_config={
                        "ID":      None,   # oculto na edição (preservado para o save)
                        "Tipo": st.column_config.SelectboxColumn(
                            "Tipo",
                            options=tipo_opcoes,
                        ),
                        "Conta": st.column_config.SelectboxColumn(
                            "Conta",
                            options=conta_nomes if conta_nomes else ["Sem conta"],
                        ),
                        "Categoria": st.column_config.SelectboxColumn(
                            "Categoria",
                            options=cat_nomes if cat_nomes else ["Sem categoria"],
                        ),
                        "Data":    st.column_config.DateColumn("Data"),
                        "Valor":   st.column_config.NumberColumn("Valor (R$)", format="%.2f", step=0.01),
                        "Descrição": st.column_config.TextColumn("Descrição"),
                    },
                )
            salvar_edicoes = st.form_submit_button("Salvar alterações", type="primary")

        if salvar_edicoes:
            erros = []
            ok_count = 0
            for i, row in edited.iterrows():
                orig = df_edit.iloc[i]
                row_data = pd.to_datetime(row["Data"]).date() if pd.notna(row["Data"]) else None
                orig_data = pd.to_datetime(orig["Data"]).date() if pd.notna(orig["Data"]) else None
                campos_mudaram = (
                    row["Descrição"] != orig["Descrição"]
                    or row["Categoria"] != orig["Categoria"]
                    or row["Tipo"] != orig["Tipo"]
                    or row["Conta"] != orig["Conta"]
                    or abs(row["Valor"] - orig["Valor"]) > 0.001
                    or row_data != orig_data
                )
                if campos_mudaram:
                    # Resolve category_id
                    cat_m = next((c for c in cats_db if c["nome"] == row["Categoria"]), None)
                    cat_id = cat_m["id"] if cat_m else None
                    conta_m = next((c for c in contas_db if c["nome"] == row["Conta"]), None)
                    if not conta_m:
                        erros.append(f"ID {row['ID']}: conta inválida ou não encontrada.")
                        continue
                    tipo_tx = {
                        "entrada": "income",
                        "saída": "expense",
                        "investimento": "investment",
                        "transferência": "transfer",
                    }.get(row["Tipo"], "expense")
                    sinal = 1.0 if tipo_tx in ("income", "transfer") else -1.0
                    ok, msg = atualizar_transacao(
                        tx_id=str(row["ID"]),
                        descricao=str(row["Descrição"]),
                        valor=sinal * abs(float(row["Valor"])),
                        data=row_data,
                        categoria_id=cat_id,
                        conta_id=conta_m["id"],
                        tipo=tipo_tx,
                    )
                    if ok:
                        ok_count += 1
                    else:
                        erros.append(f"ID {row['ID']}: {msg}")
            if ok_count > 0:
                st.success(f"✅ {ok_count} lançamento(s) atualizado(s).")
                st.rerun()
            if erros:
                _falha_gravacao(erros, "Não foi possível atualizar alguns lançamentos.")
            if ok_count == 0 and not erros:
                st.info("Nenhuma alteração detectada.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Análises
# ══════════════════════════════════════════════════════════════════════════════

def _fig_barras_categoria_anual(cats: list) -> go.Figure:
    """Barras horizontais de gastos anuais por categoria (ordem decrescente)."""
    # Ordem recebida (já agrupada: maiores primeiro, "Outros" por último),
    # com as mesmas cores da pizza.
    cats_ord = list(cats)
    nomes  = [c["nome"]  for c in cats_ord]
    gastos = [c["gasto"] for c in cats_ord]
    total  = sum(gastos) or 1
    pcts   = [round(g / total * 100, 1) for g in gastos]
    cores  = _cores_categorias(cats_ord)
    textos = [f"R$ {g:,.0f}".replace(",", ".") + f"  ({p:.0f}%)"
              for g, p in zip(gastos, pcts)]
    fig = go.Figure(go.Bar(
        x=gastos, y=nomes, orientation="h",
        marker_color=cores, opacity=0.9,
        text=textos, textposition="outside", cliponaxis=False,
        textfont={"size": 11},
        hovertemplate=(
            "<b>%{y}</b><br>R$ %{x:,.2f}"
            "<br>%{customdata:.1f}% do total<extra></extra>"
        ),
        customdata=pcts,
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 10, "b": 10, "l": 0, "r": 110}, height=360,
        xaxis={"showgrid": False, "showticklabels": False, "zeroline": False},
        yaxis={"showgrid": False, "autorange": "reversed"},
        bargap=0.35,
    )
    return fig


def _tab_analises(
    d: dict, historico: list, hist_anual: dict,
    gastos_cartao: dict, investido_mes: float = 0.0,
    evolucao: dict | None = None, ano_ref: int | None = None,
    mes_ref: int | None = None,
) -> None:
    receitas = d["receitas"]
    despesas = d["despesas"]
    cats     = d["categorias"]

    indicadores = indicadores_caixa(receitas, despesas, investido_mes)
    saldo = indicadores["saldo"]
    taxa_poupanca = indicadores["poupanca_alocada_pct"]
    maior_cat     = cats[0] if cats else None

    col_m1, col_m2, col_m3, col_m4 = st.columns(4, gap="small")
    with col_m1:
        st.markdown(_kpi_card(
            "Taxa de Poupança",
            fmt_percentual(taxa_poupanca, sinal=False),
            (f"(Sobra do mês {fmt_moeda(saldo)} + aportes {fmt_moeda(investido_mes)})"
             " / renda, com teto na renda"
             + (" · no teto" if indicadores["poupanca_no_teto"] else "")
             + " · meta de referência: 30%."
             + (" Mês em déficit: o aporte veio de caixa anterior."
                if indicadores["poupanca_de_caixa_anterior"] else ""))
            if taxa_poupanca is not None else "Sem renda positiva para calcular a taxa.",
            _COR_NEUTRO if taxa_poupanca is None else
            "#F6C90E"    if indicadores["poupanca_de_caixa_anterior"] else
            _COR_RECEITA if taxa_poupanca >= 30 else
            "#F6C90E"    if taxa_poupanca >= 15 else _COR_DESPESA,
        ), unsafe_allow_html=True)
    with col_m2:
        st.markdown(_kpi_card(
            "Despesa Média / Dia",
            fmt_moeda(despesas / 30),
            f"Baseado em 30 dias · {d['num_transacoes']} lançamentos",
            _COR_NEUTRO,
        ), unsafe_allow_html=True)
    with col_m3:
        # Sem orçamento cadastrado não há "% do orçamento" a mostrar: o
        # antigo limite implícito (gasto × 1,2) dava 83% para qualquer um.
        maior_pct = maior_cat.get("pct_usado") if maior_cat else None
        if not maior_cat:
            desc_maior, cor_maior = "Sem dados.", _COR_NEUTRO
        elif maior_pct is None:
            desc_maior = f"{fmt_moeda(maior_cat['gasto'])} · sem orçamento cadastrado"
            cor_maior = _COR_NEUTRO
        else:
            desc_maior = f"{fmt_moeda(maior_cat['gasto'])} ({maior_pct:.0f}% do orçamento)"
            cor_maior = (_COR_DESPESA if maior_pct >= 90 else
                         "#F6C90E" if maior_pct >= 70 else _COR_RECEITA)
        st.markdown(_kpi_card(
            "Maior Categoria",
            maior_cat["nome"] if maior_cat else "—",
            desc_maior,
            cor_maior,
        ), unsafe_allow_html=True)
    with col_m4:
        st.markdown(_kpi_card(
            "Saldo Acumulado",
            fmt_moeda(saldo),
            "Receitas − despesas no período; aportes não reduzem este saldo.",
            _cor_saldo_caixa(indicadores["status"]),
        ), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Distribuição de despesas anual ────────────────────────────────────────
    _secao_titulo("🍕", "Distribuição de despesas por categoria (anual)")
    anos_disp = hist_anual.get("anos", [_date.today().year])
    _ano_dist = st.selectbox(
        "Ano de referência",
        sorted(anos_disp, reverse=True),
        key="cf_dist_ano_sel",
    )
    cats_anuais = get_gastos_categoria_anual(_ano_dist)
    if cats_anuais:
        # Nos gráficos, categorias pequenas viram um único "Outros".
        # A tabela abaixo continua com todas, em detalhe.
        _cats_graf = _agrupar_categorias_pequenas(cats_anuais)
        col_pizza, col_barras = st.columns([4, 5], gap="medium")
        with col_pizza:
            st.plotly_chart(_fig_pizza_cats(_cats_graf), width="stretch",
                            config={"displayModeBar": False})
        with col_barras:
            st.plotly_chart(_fig_barras_categoria_anual(_cats_graf),
                            width="stretch", config={"displayModeBar": False})

        import pandas as pd
        total_anual = sum(c["gasto"] for c in cats_anuais)
        rows_dist = [
            {
                "Categoria": c["nome"],
                "Gasto (R$)": f"R$ {c['gasto']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                "% do total": f"{c['gasto'] / total_anual * 100:.1f}%",
            }
            for c in cats_anuais
        ]
        st.dataframe(pd.DataFrame(rows_dist), width="stretch", hide_index=True)
    else:
        st.caption(f"Sem despesas registradas em {_ano_dist}.")

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<hr style='border-color:var(--app-border);'>", unsafe_allow_html=True)

    # ── Comparativo Ano a Ano (YOY) ────────────────────────────────────────────
    _secao_titulo("📅", "Comparativo Ano a Ano")
    if hist_anual.get("data_source") == "real_error":
        st.warning("O histórico anual não está disponível no momento.")
        aviso_lacuna(
            "Histórico anual real não carregou do banco; demonstração desativada.",
            codigo="tela.controle.historico_anual_indisponivel",
        )
        detalhe_tecnico(
            "Falha ao carregar histórico anual (data_source=real_error).",
            codigo="controle.historico_anual_erro",
        )
    anos     = hist_anual.get("anos", [])
    por_ano  = hist_anual.get("por_ano", {})

    if len(anos) >= 2:
        st.plotly_chart(_fig_yoy(por_ano, anos), width="stretch",
                        config={"displayModeBar": False})

        # Tabela resumo (Ano | Receitas | Investimentos | Despesas)
        import pandas as pd
        rows_yoy = []
        for a in anos:
            inv = por_ano[a].get("investimentos", 0.0)
            rows_yoy.append({
                "Ano":            str(a),
                "Receitas":       f"R$ {por_ano[a]['receitas']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                "Investimentos":  f"R$ {inv:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                "Despesas":       f"R$ {por_ano[a]['despesas']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
            })
        st.dataframe(pd.DataFrame(rows_yoy), width="stretch", hide_index=True)
    elif len(anos) == 1:
        aviso_lacuna(
            "Comparativo ano a ano sem histórico: só há 1 ano de dados.",
            codigo="tela.controle.historico_anual_curto",
        )
    else:
        st.caption("Sem dados históricos disponíveis.")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Gastos com pagamento de cartão (mensal) — lançamentos manuais ─────────
    _secao_titulo("💳", "Gastos com pagamento de cartão (mensal)")
    # anos disponíveis = anos que têm dados de cartão; fallback = anos do YOY
    _anos_cartao = sorted(
        {str(a) for a in anos if gastos_cartao.get(str(a))},
        reverse=True,
    ) or [str(a) for a in sorted(anos, reverse=True)]
    _ano_sel_str = st.selectbox(
        "Ano de referência", _anos_cartao,
        key="cf_cartao_ano_sel",
    ) if _anos_cartao else str(_date.today().year)
    dados_cartao = gastos_cartao.get(_ano_sel_str, [])
    if dados_cartao:
        import pandas as pd
        # Densifica o eixo: mostra todos os meses do ano (jan → dez, ou jan → mês
        # atual no ano corrente) com R$ 0 onde não houve lançamento manual, dando
        # continuidade visual sem puxar dados do CSV (fluxo futuro).
        _por_mes = {int(item["mes"]): float(item["total"]) for item in dados_cartao}
        _ano_int = int(_ano_sel_str)
        _mes_fim = (_date.today().month
                    if _ano_int == _date.today().year else 12)
        _mes_fim = max(_mes_fim, max(_por_mes) if _por_mes else 1)
        dados_cartao = [
            {"mes": m, "label": f"{m:02d}/{_ano_int}", "total": round(_por_mes.get(m, 0.0), 2)}
            for m in range(1, _mes_fim + 1)
        ]
        labels = [item["label"] for item in dados_cartao]
        totais = [item["total"] for item in dados_cartao]

        fig_cartao = go.Figure()
        fig_cartao.add_trace(go.Bar(
            x=labels, y=totais,
            marker_color="#87CEEB", opacity=0.9,
            hovertemplate="<b>%{x}</b><br>R$ %{y:,.2f}<extra></extra>",
        ))
        fig_cartao.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font_color=_COR_NEUTRO,
            margin={"t": 10, "b": 10, "l": 0, "r": 0}, height=300,
            xaxis={"showgrid": False, "title": {"text": "Mês", "font": {"size": 10}}},
            yaxis={"showgrid": True, "gridcolor": "#1E2533",
                   "tickformat": ",.0f", "tickprefix": "R$ ",
                   "title": {"text": "Total relacionado a cartão (R$)", "font": {"size": 10}}},
        )
        st.plotly_chart(fig_cartao, width="stretch", config={"displayModeBar": False})

        rows_cart = [{"Mês": item["label"],
                      "Total (R$)": f"R$ {item['total']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")}
                     for item in dados_cartao]
        st.dataframe(pd.DataFrame(rows_cart), width="stretch", hide_index=False)
    else:
        st.caption(f"Sem lançamentos de 'Pagamento de Cartão' para {_ano_sel_str}.")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Evolução do Patrimônio Investido ──────────────────
    _secao_titulo("📈", "Evolução do patrimônio investido (ano a ano)")
    if len(anos) >= 1:
        st.plotly_chart(_fig_patrimonio_investido(por_ano, anos), width="stretch",
                        config={"displayModeBar": False})

        import pandas as pd
        acum = 0.0
        rows_pat = []
        for a in anos:
            inv  = por_ano[a].get("investimentos") or max(0.0, por_ano[a]["saldo"])
            acum += inv
            rows_pat.append({
                "Ano":                str(a),
                "Investido no ano (R$)":   f"R$ {inv:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                "Acumulado investido (R$)": f"R$ {acum:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
            })
        st.dataframe(pd.DataFrame(rows_pat), width="stretch", hide_index=True)
    else:
        st.caption("Sem dados históricos disponíveis.")

    # ── Analista Financeiro Pessoal (chat com IA) ─────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<hr style='border-color:var(--app-border);'>", unsafe_allow_html=True)
    _render_chat_financeiro(
        d, historico, hist_anual, gastos_cartao, investido_mes,
        evolucao or {}, ano_ref or _date.today().year, mes_ref or _date.today().month,
    )


def _aviso_ancoragem(resposta: str, contexto: str,
                     pergunta: str = "") -> str:
    """Alerta quando a IA cita número que não se ancora nos dados enviados.

    Auditoria 2026-07 (§12.8): os prompts proíbem inventar valores, mas nada
    verificava a saída. Desde a auditoria app4 (LLM-A9) a regra mora em
    :func:`core.llm_grounding.aviso_ancoragem`, a mesma de todos os chats --
    número que só existe numa manchete não conta mais como lastro.
    """
    from core.llm_grounding import aviso_ancoragem
    return aviso_ancoragem(resposta, contexto, pergunta)


def _previstos_para_chat() -> list | None:
    """Previstos para o contexto do chat; ``None`` quando a leitura falha,
    para o contexto nomear a fonte que faltou em vez de dizer "nenhum"."""
    try:
        return listar_previstos()
    except Exception:  # noqa: BLE001
        return None


def _ipca_pessoal_para_chat(ano: int, mes: int):
    """IPCA Pessoal para o contexto do chat; ``None`` quando a leitura falha,
    para o contexto dizer que não calculou em vez de calar."""
    try:
        from core.ipca_pessoal_dados import ipca_pessoal_do_mes
        return ipca_pessoal_do_mes(ano, mes)
    except Exception:  # noqa: BLE001
        # O chat segue sem o bloco, mas a causa fica no log: um defeito da
        # conta não pode passar por simples falha de leitura.
        import logging

        logging.getLogger(__name__).exception("IPCA Pessoal para o chat falhou")
        return None


def _render_chat_financeiro(
    d: dict, historico: list, hist_anual: dict, gastos_cartao: dict,
    investido_mes: float, evolucao: dict, ano_ref: int, mes_ref: int,
) -> None:
    """
    Chat "Analista Financeiro Pessoal": conversa em linguagem natural sobre os
    dados REAIS do usuário (mesmas funções filtradas por OWNER_USER_ID). Mantém
    o histórico da sessão e pode gerar gráficos a partir das séries reais.
    """
    from core.financeiro_chat_charts import (
        infer_financas_chart_directives,
        render_financas_charts,
    )
    from core.llm_b3 import llm_disponivel, provedores_disponiveis
    from core.llm_context_financeiro import build_financas_chat_context
    from core.llm_financeiro import chat_com_financas, parse_chart_directives

    _secao_titulo("🤖", "Analista Financeiro Pessoal (IA)")
    st.markdown(
        '<p style="color:var(--app-muted);font-size:0.82rem;margin-top:2px;margin-bottom:12px;">'
        'Converse em linguagem natural sobre suas receitas, despesas, investimentos, '
        'saldo e fluxo de caixa. A IA usa <b style="color:var(--app-text)">apenas os seus dados</b> '
        '(mês selecionado, histórico mensal e anual, categorias e cartão), mostra os '
        'cálculos e sinaliza quando algo é estimativa ou projeção.</p>',
        unsafe_allow_html=True,
    )

    if not llm_disponivel():
        st.info("A análise não está disponível no momento.")
        aviso_lacuna(
            "IA indisponível: nenhum provedor LLM configurado.",
            codigo="tela.controle.llm_indisponivel",
        )
        return

    provider_labels = {"anthropic": "Claude", "openai": "OpenAI", "gemini": "Gemini"}
    detalhe_tecnico(
        "Provedor(es) LLM: " + ", ".join(
            provider_labels.get(p, p) for p in provedores_disponiveis()),
        codigo="controle.provedores_llm",
    )

    # Reinicia o histórico quando o mês selecionado muda (o contexto muda junto).
    _ctx_sig = f"{ano_ref}-{mes_ref}-{d.get('data_source')}"
    _memory_key = conversation_key("controle_financeiro", _ctx_sig)
    if st.session_state.get("cf_chat_ctx_sig") not in (None, _ctx_sig):
        st.session_state.pop("cf_chat_history", None)
    st.session_state["cf_chat_ctx_sig"] = _ctx_sig

    # Sugestões de perguntas iniciais
    suggestions = [
        "Quais categorias mais comprometem minha renda?",
        "Onde posso reduzir gastos sem afetar despesas essenciais?",
        "Quanto posso investir mensalmente mantendo o orçamento equilibrado?",
        "Projete meu saldo para os próximos seis meses.",
        "Compare meus gastos dos últimos três meses.",
        "Simule o impacto de uma redução de 15% nas despesas não essenciais.",
    ]
    suggested_input = None
    _sug_cols = st.columns(3)
    for i, q in enumerate(suggestions):
        with _sug_cols[i % 3]:
            if st.button(q, key=f"cf_chat_sug_{i}", width="stretch"):
                suggested_input = q

    _, _clr = st.columns([5, 1])
    with _clr:
        if st.button("🗑️ Limpar", key="cf_chat_clear", width="stretch"):
            clear_chat_history(_memory_key, session_key="cf_chat_history")
            st.rerun()

    # A conversa mora num container aberto antes do st.chat_input. Dentro de
    # aba ou coluna a barra aparece onde é chamada; a pergunta nova e a
    # resposta escritas aqui ficam acima dela, e a barra fica no fim do chat.
    conversa = st.container()
    history = load_chat_history(_memory_key, session_key="cf_chat_history")
    for msg in visible_chat_history(history, "cf_chat_history"):
        with conversa.chat_message(msg["role"]):
            st.markdown(escapar_cifrao(msg["content"]))
            for direc in msg.get("_charts", []) or []:
                try:
                    render_financas_charts([direc], msg.get("_chart_meta", {}))
                except Exception:
                    pass

    # O st.chat_input é SEMPRE renderizado (nunca em short-circuit): se ficasse
    # atrás de `suggested_input or ...`, clicar numa sugestão pulava a renderização
    # do campo e a caixa de digitar sumia até o próximo rerun.
    typed_input = st.chat_input("Pergunte sobre suas finanças…", key="cf_chat_input")
    user_input = suggested_input or typed_input
    if not user_input:
        return

    history.append({"role": "user", "content": user_input})
    with conversa.chat_message("user"):
        st.markdown(escapar_cifrao(user_input))

    with conversa.chat_message("assistant"):
        chart_directives: list[dict] = []
        chart_meta: dict = {}
        aviso_ancoragem = ""
        with st.spinner("Analisando seus dados financeiros…"):
            try:
                cats_anual = get_gastos_categoria_anual(ano_ref)
                context, chart_meta = build_financas_chat_context(
                    user_question=user_input,
                    dados_mes=d,
                    historico=historico,
                    hist_anual=hist_anual,
                    gastos_categoria_anual=cats_anual,
                    gastos_cartao=gastos_cartao,
                    evolucao=evolucao,
                    investido_mes=investido_mes,
                    ano_ref=ano_ref,
                    mes_ref=mes_ref,
                    previstos=_previstos_para_chat(),
                    ipca_pessoal=_ipca_pessoal_para_chat(ano_ref, mes_ref),
                )
                # Premissa do app: macro e noticiário geral acompanham toda
                # conversa — juro e inflação mudam a leitura do orçamento.
                from core.contexto_mercado import bloco_contexto_mercado

                context = context + "\n\n" + bloco_contexto_mercado()
                resposta_raw = chat_com_financas(context, history[:-1], user_input)
                resposta, chart_directives = parse_chart_directives(resposta_raw)
                if not chart_directives:
                    chart_directives = infer_financas_chart_directives(user_input, chart_meta)
                aviso_ancoragem = _aviso_ancoragem(resposta, context, user_input)
            except Exception as exc:
                from core.llm_falha import mensagem_falha_llm
                resposta = None
                falha = mensagem_falha_llm(exc, "chat do fluxo de caixa")
        if resposta is None:
            # A falha é aviso, não fala do assistente: gravada, voltava no
            # contexto do turno seguinte como resposta dele (LLM-A11).
            st.warning(falha)
            history.pop()  # pergunta sem resposta não vai ao histórico
            return
        st.markdown(escapar_cifrao(resposta))
        if aviso_ancoragem:
            st.caption(aviso_ancoragem)
        desenhados = 0
        if chart_directives:
            try:
                desenhados = render_financas_charts(chart_directives, chart_meta)
            except Exception as exc:
                falha_de_acao("Não foi possível gerar os gráficos.", exc)

    msg_assistant = {"role": "assistant", "content": resposta}
    if desenhados and chart_directives:
        msg_assistant["_charts"] = chart_directives[:2]
        msg_assistant["_chart_meta"] = chart_meta
    history.append(msg_assistant)
    save_chat_history(_memory_key, history, session_key="cf_chat_history")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Tabelas
# ══════════════════════════════════════════════════════════════════════════════

def _editor_lancamentos(txs: list, form_key: str, editor_key: str, limit: int = 200) -> None:
    """Editor in-place de lançamentos: data_editor + gravação via atualizar_transacao.
    Grava apenas as linhas alteradas. Mesmo padrão dos Últimos Lançamentos."""
    opcoes      = get_opcoes_formulario()
    cats_db     = opcoes.get("categorias", [])
    contas_db   = opcoes.get("contas", [])
    cat_nomes   = [c["nome"] for c in cats_db]
    conta_nomes = [c["nome"] for c in contas_db]

    rows_edit = [
        {
            "ID":        tx["id"],
            "Tipo":      _tipo_tx_label(tx),
            "Categoria": tx["categoria"],
            "Data":      tx["data"],
            "Valor":     abs(tx["valor"]),
            "Descrição": tx["descricao"],
            "Conta":     tx["conta"],
        }
        for tx in txs[:limit]
    ]
    df_edit = pd.DataFrame(rows_edit)
    tipo_opcoes = ["entrada", "saída", "investimento", "transferência"]

    # No claro a grade nativa não serve: o data_editor pinta num canvas cujas
    # cores o Streamlit monta em JS a partir do tema do config (escuro), e CSS
    # não alcança (memória: canvas-do-data-editor-ignora-css). O seletor de
    # página fica fora do form — dentro dele a troca só seria lida no submit.
    fatia = (_pagina_lancamentos(len(df_edit), prefixo=editor_key)
             if no_claro() else range(len(df_edit)))

    with st.form(form_key, clear_on_submit=False):
        edited = _editor_lancamentos_claro(
            df_edit, fatia, tipo_opcoes, cat_nomes, conta_nomes, prefixo=editor_key,
        ) if no_claro() else st.data_editor(
            df_edit,
            num_rows="fixed",
            hide_index=True,
            width="stretch",
            key=editor_key,
            column_config={
                "ID": None,
                "Tipo": st.column_config.SelectboxColumn("Tipo", options=tipo_opcoes),
                "Conta": st.column_config.SelectboxColumn(
                    "Conta", options=conta_nomes if conta_nomes else ["Sem conta"],
                ),
                "Categoria": st.column_config.SelectboxColumn(
                    "Categoria", options=cat_nomes if cat_nomes else ["Sem categoria"],
                ),
                "Data":  st.column_config.DateColumn("Data"),
                "Valor": st.column_config.NumberColumn("Valor (R$)", format="%.2f", step=0.01),
                "Descrição": st.column_config.TextColumn("Descrição"),
            },
        )
        salvar = st.form_submit_button("Salvar alterações", type="primary")

    if not salvar:
        return

    erros, ok_count = [], 0
    for i, row in edited.iterrows():
        orig = df_edit.iloc[i]
        row_data  = pd.to_datetime(row["Data"]).date() if pd.notna(row["Data"]) else None
        orig_data = pd.to_datetime(orig["Data"]).date() if pd.notna(orig["Data"]) else None
        campos_mudaram = (
            row["Descrição"] != orig["Descrição"]
            or row["Categoria"] != orig["Categoria"]
            or row["Tipo"] != orig["Tipo"]
            or row["Conta"] != orig["Conta"]
            or abs(row["Valor"] - orig["Valor"]) > 0.001
            or row_data != orig_data
        )
        if not campos_mudaram:
            continue
        cat_m   = next((c for c in cats_db if c["nome"] == row["Categoria"]), None)
        cat_id  = cat_m["id"] if cat_m else None
        conta_m = next((c for c in contas_db if c["nome"] == row["Conta"]), None)
        if not conta_m:
            erros.append(f"ID {row['ID']}: conta inválida ou não encontrada.")
            continue
        tipo_tx = {
            "entrada": "income", "saída": "expense",
            "investimento": "investment", "transferência": "transfer",
        }.get(row["Tipo"], "expense")
        sinal = 1.0 if tipo_tx in ("income", "transfer") else -1.0
        ok, msg = atualizar_transacao(
            tx_id=str(row["ID"]),
            descricao=str(row["Descrição"]),
            valor=sinal * abs(float(row["Valor"])),
            data=row_data,
            categoria_id=cat_id,
            conta_id=conta_m["id"],
            tipo=tipo_tx,
        )
        if ok:
            ok_count += 1
        else:
            erros.append(f"ID {row['ID']}: {msg}")

    if ok_count > 0:
        st.success(f"✅ {ok_count} lançamento(s) atualizado(s).")
        st.rerun()
    if erros:
        _falha_gravacao(erros, "Não foi possível atualizar alguns lançamentos.")
    if ok_count == 0 and not erros:
        st.info("Nenhuma alteração detectada.")


def _categorias_orcaveis(opcoes: dict) -> list[dict]:
    """Categorias de despesa que aceitam limite (aporte não é gasto)."""
    return [
        c for c in (opcoes.get("categorias") or [])
        if str(c.get("tipo") or "") == "expense"
        and not is_investment_category(c.get("nome"))
    ]


def _linha_consumo_html(linha: dict) -> str:
    """Barra de consumo de uma categoria orçada, num bloco HTML só."""
    pct = float(linha.get("pct_usado") or 0.0)
    cor = (_COR_DESPESA if pct >= orc.LIMIAR_ESTOURO else
           "#F6C90E" if pct >= orc.LIMIAR_ALERTA else _COR_RECEITA)
    largura = min(pct, 100.0)
    nome = html.escape(str(linha.get("nome") or "—"))
    valores = escapar_cifrao(
        f"{fmt_moeda(linha['gasto'])} de {fmt_moeda(linha['orcamento'])} · {pct:.0f}%")
    return (
        '<div style="background:var(--app-surface);border:1px solid var(--app-border);'
        'border-radius:8px;padding:10px 14px;margin-bottom:6px;">'
        '<div style="display:flex;justify-content:space-between;font-size:0.82rem;'
        f'color:var(--app-text);margin-bottom:6px;"><span>{nome}</span>'
        f'<span style="color:{cor_token(cor)};font-weight:700">{valores}</span></div>'
        '<div style="background:var(--app-bg);border-radius:4px;height:6px;">'
        f'<div style="width:{largura:.1f}%;background:{cor_token(cor)};height:6px;'
        'border-radius:4px;"></div></div></div>'
    )


def _tab_orcamento(d: dict, ano: int, mes: int, rotulo_mes: str) -> None:
    """Orçamento por categoria: consumo do mês e editor de limites.

    O limite vale do mês em que é gravado em diante (core.orcamento.vigentes).
    Categoria sem limite aparece como "sem orçamento", nunca com um limite
    inventado.
    """
    dados_orc = d.get("orcamento") or {}
    linhas = dados_orc.get("linhas") or []
    orcadas = [c for c in linhas if c.get("orcamento")]
    sem_orc = [c for c in linhas if not c.get("orcamento") and c["gasto"] > 0]

    _secao_titulo("🎯", f"Orçamento de {rotulo_mes}")
    cobertura = dados_orc.get("cobertura_pct")
    estouradas = dados_orc.get("categorias_estouradas", 0)
    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        st.markdown(_kpi_card(
            "Categorias orçadas",
            str(dados_orc.get("categorias_orcadas", 0)),
            f"{estouradas} com 90% ou mais do limite usado.",
            _COR_DESPESA if estouradas else _COR_NEUTRO,
        ), unsafe_allow_html=True)
    with c2:
        st.markdown(_kpi_card(
            "Gasto nas orçadas",
            fmt_moeda(dados_orc.get("gasto_orcado", 0.0)),
            f"Limite somado: {fmt_moeda(dados_orc.get('limite_total', 0.0))}.",
            _COR_NEUTRO,
        ), unsafe_allow_html=True)
    with c3:
        st.markdown(_kpi_card(
            "Cobertura do orçamento",
            "—" if cobertura is None else f"{cobertura:.0f}%",
            "Parte do gasto do mês em categoria com limite. Tudo dentro do "
            "limite com cobertura baixa não é mês sob controle.",
            _COR_NEUTRO,
        ), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    if orcadas:
        st.markdown("".join(_linha_consumo_html(c) for c in orcadas),
                    unsafe_allow_html=True)
    else:
        st.caption("Nenhuma categoria tem limite em vigor neste mês.")
    if sem_orc:
        nomes = ", ".join(f"{c['nome']} ({fmt_moeda(c['gasto'])})" for c in sem_orc)
        st.caption(escapar_cifrao(f"Gasto sem orçamento: {nomes}."))

    st.markdown("<br>", unsafe_allow_html=True)
    _secao_titulo("✏️", "Definir limites")
    st.caption(
        f"O limite gravado vale de {rotulo_mes} em diante, até você gravar outro "
        "valor num mês seguinte. Zerar encerra o orçamento da categoria daqui para "
        "a frente, sem mexer nos meses anteriores."
    )
    categorias = _categorias_orcaveis(get_opcoes_formulario())
    if not categorias:
        st.caption("Sem categorias de despesa cadastradas.")
        return
    vigentes = get_orcamentos_vigentes(ano, mes)
    gastos = {c["nome"]: c["gasto"] for c in linhas}
    with st.form("cf_form_orcamento"):
        cols = st.columns(3, gap="small")
        valores: dict[str, float] = {}
        for n, cat in enumerate(sorted(categorias, key=lambda c: str(c["nome"]))):
            cid = str(cat["id"])
            with cols[n % 3]:
                valores[cid] = st.number_input(
                    str(cat["nome"]),
                    min_value=0.0,
                    step=50.0,
                    value=float(vigentes.get(cid, 0.0)),
                    help=escapar_cifrao(
                        f"Gasto no mês: {fmt_moeda(gastos.get(cat['nome'], 0.0))}"),
                    key=f"cf_orc_{cid}",
                )
        gravar = st.form_submit_button("Salvar orçamento", type="primary")
    if not gravar:
        return
    mudou = {
        cid: v for cid, v in valores.items()
        if round(v, 2) != round(float(vigentes.get(cid, 0.0)), 2)
    }
    if not mudou:
        st.info("Nenhum limite mudou.")
        return
    ok, msg = salvar_orcamentos(ano, mes, mudou)
    if ok:
        st.success(f"{len(mudou)} limite(s) gravado(s) a partir de {rotulo_mes}.")
        st.rerun()
    else:
        falha_de_acao("Não foi possível gravar os limites.", RuntimeError("falha de gravação"))


def _render_conciliacao(d: dict) -> None:
    """Lançamento manual e extrato importado que parecem a mesma movimentação.

    Os dois contam no fluxo de caixa; digitar o gasto e depois subir o
    extrato soma a mesma saída duas vezes sem erro nenhum. A tela só aponta:
    quem decide qual apagar é o usuário.
    """
    pares = orc.duplicatas_provaveis(d.get("transacoes") or [])
    if not pares:
        return
    total = sum(p["valor"] for p in pares)
    with st.expander(
        escapar_cifrao(f"⚠️ {len(pares)} possível(is) lançamento(s) em dobro no mês "
                       f"({fmt_moeda(total)})"),
        expanded=False,
    ):
        st.caption(
            f"Mesma conta, mesmo valor e datas a até {orc.TOLERANCIA_DIAS} dias: "
            "um lançamento manual e um do extrato importado. Se forem a mesma "
            "movimentação, ela está contada duas vezes no mês. Confira e remova a "
            "cópia manual na edição de lançamentos abaixo. Pares que cruzam a "
            "virada do mês não aparecem aqui."
        )
        blocos = []
        for p in pares:
            m, i = p["manual"], p["importado"]
            valor = escapar_cifrao(fmt_moeda(p["valor"]))
            blocos.append(
                '<div style="background:var(--app-surface);border:1px solid var(--app-border);'
                'border-radius:8px;padding:8px 12px;margin-bottom:6px;font-size:0.80rem;'
                'color:var(--app-text);">'
                f'<b>{valor}</b> · {html.escape(str(m.get("conta") or "—"))}<br>'
                '<span style="color:var(--app-muted)">'
                f'Manual {html.escape(str(m.get("data_fmt") or "—"))}: '
                f'{html.escape(str(m.get("descricao") or "—"))}<br>'
                f'Extrato {html.escape(str(i.get("data_fmt") or "—"))}: '
                f'{html.escape(str(i.get("descricao") or "—"))}</span></div>'
            )
        st.markdown("".join(blocos), unsafe_allow_html=True)


def _tab_tabelas(d: dict) -> None:
    """
    Consulta de lançamentos com filtros completos (Tipo, Categoria, Ano, Mês, Dia, Texto).
    """
    _secao_titulo("🔍", "Consulta de lançamentos")

    # 1) Tipo — radio fora do form
    aba = st.radio(
        "Tipo de lançamento",
        ["Todos", "Receitas", "Despesas", "Investimentos"],
        horizontal=True,
        key="tab_tipo_radio",
    )

    f_incluir_fatura = st.checkbox(
        "Incluir fatura de cartão (fluxo futuro)",
        value=False,
        key="tab_incluir_fatura",
        help=(
            "Lançamentos importados de fatura de cartão (CSV) ainda não saíram da conta — "
            "são fluxo futuro, não fluxo de caixa realizado. Ficam fora da consulta por padrão "
            "para não misturar com receitas/despesas/investimentos já efetivados."
        ),
    )

    # 2) Coleta todos os lançamentos do usuário para popular os seletores
    # incluir_fatura_cartao=True aqui para os dropdowns mostrarem todas as opções possíveis
    todos = get_transacoes_filtradas(incluir_fatura_cartao=True)

    cats_disponiveis = sorted({t["categoria"] for t in todos})
    anos_disp = sorted({t.get("ano") for t in todos if t.get("ano")}, reverse=True)
    [f"{m:02d} - {_MESES_PT[m]}" for m in sorted({t.get("mes") for t in todos if t.get("mes")})]

    col_f1, col_f2, col_f3, col_f4 = st.columns(4)
    with col_f1:
        f_cat = st.selectbox("Categoria", ["Todas"] + cats_disponiveis, key="tab_fcat")
    with col_f2:
        f_ano_opcoes = ["Todos"] + [str(a) for a in anos_disp]
        f_ano_label = st.selectbox("Ano", f_ano_opcoes, index=1 if anos_disp else 0, key="tab_fano")
        f_ano = int(f_ano_label) if f_ano_label != "Todos" else None
    with col_f3:
        meses_opcoes_full = ["Todos"] + [f"{m:02d} - {_MESES_PT[m]}" for m in range(1, 13)]
        f_mes_label = st.selectbox("Mês", meses_opcoes_full, key="tab_fmes")
        f_mes = int(f_mes_label.split(" - ")[0]) if f_mes_label != "Todos" else None
    with col_f4:
        # Dias disponíveis dado ano+mês selecionados
        if f_ano is not None and f_mes is not None:
            dias_disp = sorted({
                t.get("dia") for t in todos
                if t.get("ano") == f_ano and t.get("mes") == f_mes and t.get("dia")
            })
            dias_opcoes = ["Todos"] + [str(d) for d in dias_disp]
        else:
            dias_opcoes = ["Todos"]
        f_dia_label = st.selectbox("Dia", dias_opcoes, key="tab_fdia")
        f_dia = int(f_dia_label) if f_dia_label != "Todos" else None

    f_busca = st.text_input(
        "Buscar na descrição",
        placeholder="Ex: mercado, aluguel, salário...",
        key="tab_busca",
    )

    # Aplica os filtros de período, categoria e busca — MENOS o tipo. Os cards
    # de Entradas, Saídas e Investimentos somavam a lista já recortada pelo
    # rádio: com "Despesas" marcado, Entradas e Investimentos mostravam R$ 0,00
    # "no filtro aplicado", e a leitura era "não investi nada em 2026" num ano
    # com R$ 137 mil aportados. Cada card agora mostra o seu tipo no período;
    # o rádio recorta só a tabela e o Total Filtrado.
    txs_periodo = get_transacoes_filtradas(
        tipo="Todos",
        categoria=f_cat,
        ano=f_ano,
        mes=f_mes,
        dia=f_dia,
        texto=f_busca,
        incluir_fatura_cartao=f_incluir_fatura,
    )
    fluxo_do_tipo = {"Receitas": "income", "Despesas": "expense",
                     "Investimentos": "investment"}.get(aba)
    txs_f = [t for t in txs_periodo
             if fluxo_do_tipo is None or t.get("tipo_fluxo") == fluxo_do_tipo]

    # ── Resumo ─────────────────────────────────────────────
    total_filtrado = sum(abs(t["valor"]) for t in txs_f)
    total_rec      = sum(abs(t["valor"]) for t in txs_periodo if t.get("tipo_fluxo") == "income")
    total_desp     = sum(abs(t["valor"]) for t in txs_periodo if t.get("tipo_fluxo") == "expense")
    total_inv      = sum(abs(t["valor"]) for t in txs_periodo if t.get("tipo_fluxo") == "investment")

    col_s1, col_s2, col_s3, col_s4 = st.columns(4, gap="small")
    with col_s1:
        st.markdown(_kpi_card(
            "Total Filtrado", fmt_moeda(total_filtrado),
            f"{len(txs_f)} lançamento(s) selecionado(s)",
            "#E2E8F0",
        ), unsafe_allow_html=True)
    with col_s2:
        st.markdown(_kpi_card(
            "Entradas", fmt_moeda(total_rec),
            "Receitas no período, qualquer que seja o tipo marcado",
            _COR_RECEITA,
        ), unsafe_allow_html=True)
    with col_s3:
        st.markdown(_kpi_card(
            "Saídas", fmt_moeda(total_desp),
            "Despesas no período, qualquer que seja o tipo marcado",
            _COR_DESPESA,
        ), unsafe_allow_html=True)
    with col_s4:
        st.markdown(_kpi_card(
            "Investimentos", fmt_moeda(total_inv),
            "Aportes no período, qualquer que seja o tipo marcado",
            _COR_INVEST,
        ), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    if not txs_f:
        st.caption("Nenhum lançamento com os filtros aplicados.")
        _render_bank_statement_section(f_ano, f_mes)
        return

    # ── Edição in-place das linhas filtradas ──────────────────────────────────
    edit_mode = st.checkbox(
        "✏️ Habilitar edição das linhas filtradas",
        key="tab_edit_mode",
        help="Edite Tipo, Categoria, Data, Valor, Descrição e Conta dos lançamentos filtrados.",
    )
    if edit_mode:
        st.info(
            "Edite os campos desejados e clique **Salvar alterações**. "
            "A edição opera sobre o resultado filtrado (até 200 linhas)."
        )
        _editor_lancamentos(txs_f, form_key="form_editor_tabelas", editor_key="editor_tabelas", limit=200)
        _render_bank_statement_section(f_ano, f_mes)
        return

    # ── Tabela ────────────────────────────────────────────────────────────────
    st.markdown(
        '<div style="display:grid;'
        'grid-template-columns:90px 1fr 150px 80px 130px 80px;'
        'gap:4px;padding:5px 10px;background:var(--app-bg);border-radius:4px 4px 0 0;'
        'font-size:0.63rem;font-weight:700;text-transform:uppercase;'
        'letter-spacing:0.1em;color:var(--app-subtle);">'
        '<span>Data</span><span>Descrição</span>'
        '<span style="text-align:center">Categoria</span>'
        '<span style="text-align:center">Tipo</span>'
        '<span style="text-align:right">Valor</span>'
        '<span style="text-align:center">Conta</span>'
        '</div>',
        unsafe_allow_html=True,
    )

    for tx in txs_f[:200]:
        cor = _cor_tx(tx)
        tipo_label = _tipo_tx_label(tx)
        st.markdown(
            f'<div style="display:grid;'
            f'grid-template-columns:90px 1fr 150px 80px 130px 80px;'
            f'gap:4px;padding:6px 10px;background:var(--app-surface);'
            f'border-bottom:1px solid var(--app-border);'
            f'font-size:0.81rem;align-items:center;">'
            f'<span style="color:var(--app-muted)">{tx["data_fmt"]}</span>'
            f'<span style="color:var(--app-text)" title="{tx["descricao"]}">'
            f'{tx["descricao"][:38]}</span>'
            f'<span style="text-align:center;background:var(--app-surface-raised);border-radius:4px;'
            f'padding:2px 5px;font-size:0.70rem;color:{cor_token(_COR_NEUTRO)}">'
            f'{tx["categoria"]}</span>'
            f'<span style="text-align:center;font-size:0.72rem;font-weight:700;color:{cor_token(cor)}">'
            f'{tipo_label}</span>'
            f'<span style="text-align:right;font-weight:700;color:{cor_token(cor)}">'
            f'{tx["valor_fmt"]}</span>'
            f'<span style="text-align:center;font-size:0.72rem;color:var(--app-subtle)">'
            f'{tx["conta"]}</span>'
            f'</div>',
            unsafe_allow_html=True,
        )

    if len(txs_f) >= 200:
        st.caption(f"Exibindo 200 de {len(txs_f)} registros.")
    else:
        st.caption(f"{len(txs_f)} lançamento(s) encontrado(s).")

    _render_bank_statement_section(f_ano, f_mes)


def _fmt_date_ui(value: object) -> str:
    return value.strftime("%d/%m/%Y") if hasattr(value, "strftime") else "-"


_EXTRATO_COLS = [1.1, 1.0, 2.6, 1.2, 1.7, 1.2]


def _editor_extratos_claro(df: pd.DataFrame, fatia: range, options: list) -> pd.DataFrame:
    """Movimentos de extrato desenhados com widgets nativos, para o tema claro.

    Mesmo motivo dos outros editores desta tela: o ``st.data_editor`` pinta a
    grade num canvas cujas cores o Streamlit monta em JS a partir do tema do
    config (escuro), e CSS não alcança (memória:
    canvas-do-data-editor-ignora-css).

    Data, Banco e Status são só leitura aqui como são na grade escura — viram
    texto, não widget. Devolve o quadro INTEIRO: as linhas fora da página voltam
    idênticas às de entrada, e o laço de gravação não as vê.
    """
    options = options or ["Pendente"]

    cabecalho = st.columns(_EXTRATO_COLS, gap="small")
    for coluna, titulo in zip(cabecalho, ("Data · Banco", "Status", "Descrição",
                                          "Direção", "Categoria", "Valor (R$)")):
        coluna.markdown(
            f'<div style="font-size:0.68rem;font-weight:700;letter-spacing:0.05em;'
            f'text-transform:uppercase;color:var(--app-muted);padding-bottom:4px;'
            f'border-bottom:1px solid var(--app-border);">{html.escape(titulo)}</div>',
            unsafe_allow_html=True,
        )

    edited = df.copy()
    for i in fatia:
        r = df.iloc[i]
        mov_id = str(r["ID"])
        c_data, c_status, c_desc, c_dir, c_cat, c_valor = st.columns(
            _EXTRATO_COLS, gap="small")
        c_data.markdown(
            f'<div style="padding-top:6px;font-size:0.82rem;color:var(--app-text);">'
            f'{html.escape(str(r["Data"]))}<br>'
            f'<span style="color:var(--app-muted);font-size:0.72rem;">'
            f'{html.escape(str(r["Banco"]))}</span></div>',
            unsafe_allow_html=True,
        )
        c_status.markdown(
            f'<div style="padding-top:6px;font-size:0.78rem;color:var(--app-muted);">'
            f'{html.escape(str(r["Status"]))}</div>',
            unsafe_allow_html=True,
        )
        edited.at[i, "Descrição"] = c_desc.text_input(
            "Descrição", value=str(r["Descrição"]),
            key=f"extrato_desc_{mov_id}", label_visibility="collapsed")
        edited.at[i, "Direção"] = c_dir.selectbox(
            "Direção", ["entrada", "saida"],
            index=_indice_opcao(["entrada", "saida"], r["Direção"]),
            key=f"extrato_dir_{mov_id}", label_visibility="collapsed")
        edited.at[i, "Categoria"] = c_cat.selectbox(
            "Categoria", options, index=_indice_opcao(options, r["Categoria"]),
            key=f"extrato_cat_{mov_id}", label_visibility="collapsed")
        edited.at[i, "Valor (R$)"] = c_valor.number_input(
            "Valor (R$)", value=float(r["Valor (R$)"]), step=0.01, format="%.2f",
            key=f"extrato_valor_{mov_id}", label_visibility="collapsed")
    return edited


def _editor_extratos(rows: list, categories: list) -> None:
    """Editor in-place dos movimentos de extrato importados.
    Permite editar Descrição, Direção, Valor e Categoria e grava via
    update_bank_statement_movement (sincroniza a transação publicada)."""
    from core.bank_statement_import import (
        ROTULO_PENDENTE,
        rotulo_da_linha,
        rotulos_de_categoria,
        update_bank_statement_movement,
    )

    # Pelo id, nunca pelo nome: com três "Outros" no banco, o dicionário por
    # nome guardava um só, e editar só a descrição de um movimento trocava a
    # categoria dele pela de outro tipo.
    cat_por_rotulo, rotulo_por_id = rotulos_de_categoria(categories)
    options = [ROTULO_PENDENTE] + list(cat_por_rotulo.keys())

    def _cat_label(r: dict) -> str:
        return rotulo_da_linha(r, rotulo_por_id)

    df = pd.DataFrame([
        {
            "ID": row.get("id"),
            "Data": _fmt_date_ui(row.get("data_movimento")),
            "Banco": row.get("banco") or "-",
            "Descrição": row.get("descricao_original") or "",
            "Direção": row.get("direcao") or "saida",
            "Categoria": _cat_label(row),
            "Status": row.get("status_classificacao") or "pendente",
            "Valor (R$)": float(row.get("valor") or 0.0),
        }
        for row in rows
    ])

    # O seletor de página fica fora do form: dentro dele a troca só seria lida
    # no submit.
    fatia = (_pagina_lancamentos(len(df), prefixo="extrato")
             if no_claro() else range(len(df)))

    with st.form("form_editor_extratos", clear_on_submit=False):
        edited = _editor_extratos_claro(df, fatia, options) if no_claro() else st.data_editor(
            df,
            num_rows="fixed",
            hide_index=True,
            width="stretch",
            key="editor_extratos",
            column_config={
                "ID": None,
                "Data":   st.column_config.TextColumn("Data", disabled=True),
                "Banco":  st.column_config.TextColumn("Banco", disabled=True),
                "Status": st.column_config.TextColumn("Status", disabled=True),
                "Descrição": st.column_config.TextColumn("Descrição", width="large"),
                "Direção": st.column_config.SelectboxColumn("Direção", options=["entrada", "saida"], required=True),
                "Categoria": st.column_config.SelectboxColumn("Categoria", options=options, required=True),
                "Valor (R$)": st.column_config.NumberColumn("Valor (R$)", format="R$ %.2f", step=0.01),
            },
        )
        salvar = st.form_submit_button("Salvar alterações dos extratos", type="primary")

    if not salvar:
        return

    erros, ok_count = [], 0
    for i, row in edited.iterrows():
        orig = df.iloc[i]
        mudou = (
            row["Descrição"] != orig["Descrição"]
            or row["Direção"] != orig["Direção"]
            or row["Categoria"] != orig["Categoria"]
            or abs(float(row["Valor (R$)"]) - float(orig["Valor (R$)"])) > 0.001
        )
        if not mudou:
            continue
        cat = cat_por_rotulo.get(str(row["Categoria"]))
        ok, msg = update_bank_statement_movement(
            movement_id=str(row["ID"]),
            category_id=cat["id"] if cat else None,
            descricao=str(row["Descrição"]),
            valor=float(row["Valor (R$)"]),
            direcao=str(row["Direção"]),
        )
        if ok:
            ok_count += 1
        else:
            erros.append(f"ID {row['ID']}: {msg}")

    if ok_count > 0:
        st.success(f"✅ {ok_count} movimento(s) de extrato atualizado(s).")
        st.rerun()
    if erros:
        _falha_gravacao(erros, "Não foi possível atualizar alguns lançamentos.")
    if ok_count == 0 and not erros:
        st.info("Nenhuma alteração detectada.")


def _render_bank_statement_section(ano: int | None, mes: int | None) -> None:
    """Fila operacional dos extratos bancarios importados, sem upload nesta aba."""
    try:
        from core.bank_statement_import import (
            confirm_bank_statement_movement,
            get_bank_statement_categories,
            get_bank_statement_review_rows,
        )
    except Exception as exc:
        st.caption("Os extratos bancários não estão disponíveis no momento.")
        aviso_lacuna(
            "Módulo de extratos bancários não carregou.",
            codigo="tela.controle.extratos_indisponiveis",
        )
        detalhe_tecnico(f"Import de core.bank_statement_import falhou: {type(exc).__name__}",
                        codigo="controle.extratos_import")
        return

    st.divider()
    _secao_titulo("🏦", "Extratos bancários importados")
    st.caption("O upload fica em Configurações > Extratos Bancários. Aqui entram conferência, filtros e confirmação.")

    col_s, col_b, col_d, col_c = st.columns(4, gap="small")
    with col_s:
        status = st.selectbox(
            "Status do extrato",
            ["Todos", "pendente", "sugerida", "confirmada"],
            key="bank_tx_status_filter",
        )

    rows = get_bank_statement_review_rows(status=status, ano=ano, mes=mes, limit=400)
    bancos = sorted({str(row.get("banco") or "") for row in rows if row.get("banco")})
    directions = sorted({str(row.get("direcao") or "") for row in rows if row.get("direcao")})
    categories_in_rows = sorted({
        str(row.get("categoria_confirmada_nome") or row.get("categoria_nome") or row.get("categoria_sugerida_texto") or "Pendente")
        for row in rows
    })

    with col_b:
        bank_filter = st.selectbox("Banco", ["Todos"] + bancos, key="bank_tx_bank_filter")
    with col_d:
        direction_filter = st.selectbox("Direção", ["Todos"] + directions, key="bank_tx_direction_filter")
    with col_c:
        category_filter = st.selectbox("Categoria", ["Todas"] + categories_in_rows, key="bank_tx_category_filter")

    filtered = []
    for row in rows:
        category_label = str(row.get("categoria_confirmada_nome") or row.get("categoria_nome") or row.get("categoria_sugerida_texto") or "Pendente")
        if bank_filter != "Todos" and row.get("banco") != bank_filter:
            continue
        if direction_filter != "Todos" and row.get("direcao") != direction_filter:
            continue
        if category_filter != "Todas" and category_label != category_filter:
            continue
        filtered.append(row)

    if not filtered:
        st.caption("Nenhuma movimentação bancária importada para os filtros atuais.")
        return

    # ── Edição in-place dos extratos importados ───────────────────────────────
    edit_extratos = st.checkbox(
        "✏️ Habilitar edição dos extratos",
        key="bank_tx_edit_mode",
        help="Edite Descrição, Direção, Valor e Categoria dos lançamentos importados.",
    )
    if edit_extratos:
        cats_edit = get_bank_statement_categories()
        if not cats_edit:
            st.warning("A edição não está disponível no momento.")
            aviso_lacuna("Categorias de extrato indisponíveis para edição.",
                         codigo="tela.controle.extrato_sem_categorias")
            return
        st.info(
            "Edite os campos e clique **Salvar alterações dos extratos**. "
            "Definir uma categoria confirma o lançamento e publica/atualiza no Controle Financeiro."
        )
        _editor_extratos(filtered, cats_edit)
        return

    df = pd.DataFrame([
        {
            "Data": _fmt_date_ui(row.get("data_movimento")),
            "Banco": row.get("banco"),
            "Descrição": row.get("descricao_original"),
            "Direção": row.get("direcao"),
            "Categoria": row.get("categoria_confirmada_nome") or row.get("categoria_nome") or row.get("categoria_sugerida_texto") or "Pendente",
            "Status": row.get("status_classificacao"),
            "Valor (R$)": row.get("valor"),
        }
        for row in filtered
    ])
    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        column_config={"Valor (R$)": st.column_config.NumberColumn("Valor (R$)", format="R$ %.2f")},
    )

    editable = [row for row in filtered if row.get("status_classificacao") in {"pendente", "sugerida"}]
    if not editable:
        st.caption("Todos os lançamentos desse filtro já estão confirmados.")
        return

    categories = get_bank_statement_categories()
    if not categories:
        st.warning("A revisão não está disponível no momento.")
        aviso_lacuna("Categorias de extrato indisponíveis para revisão.",
                     codigo="tela.controle.extrato_sem_categorias")
        return

    with st.expander("Revisar e confirmar classificação"):
        selected_idx = st.selectbox(
            "Lançamento",
            range(len(editable)),
            format_func=lambda idx: (
                f"{_fmt_date_ui(editable[idx].get('data_movimento'))} · "
                f"{fmt_moeda(editable[idx].get('valor') or 0.0)} · "
                f"{str(editable[idx].get('descricao_original') or '')[:72]}"
            ),
            key="bank_tx_review_selected",
        )
        selected = editable[selected_idx]
        category_idx = st.selectbox(
            "Categoria real",
            range(len(categories)),
            format_func=lambda idx: f"{categories[idx]['nome']} ({categories[idx]['tipo']})",
            key="bank_tx_review_category",
        )
        save_rule = st.checkbox("Salvar regra para próximas importações", value=True, key="bank_tx_review_save_rule")
        keyword = st.text_input(
            "Palavra-chave",
            value=str(selected.get("descricao_original") or "")[:80],
            key="bank_tx_review_keyword",
        )
        if st.button("Confirmar lançamento importado", type="primary", width="stretch", key="bank_tx_review_confirm"):
            ok, msg = confirm_bank_statement_movement(
                selected["id"],
                categories[category_idx]["id"],
                save_rule=save_rule,
                palavra_chave=keyword,
            )
            if ok:
                st.success("Classificação confirmada.")
                st.rerun()
            falha_de_acao("Falha ao confirmar classificação.", RuntimeError("falha de gravação"))


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 — Cartão de Crédito
# ══════════════════════════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 - NOVO PAINEL ANALITICO DO CARTAO
# ══════════════════════════════════════════════════════════════════════════════

_CC_FEE_TERMS = ("anuidade", "iof", "juros", "multa", "tarifa", "encargo")
_CC_PAYMENT_TERMS = ("pag fatura", "pagamento fatura", "pagamento de cartao", "boleto fatura")
_CC_REFUND_TERMS = ("estorno", "credito", "creditos", "reembolso", "cashback")
_CC_MERCHANT_PREFIXES = {
    "ec", "ecommerce", "mp", "mercadopago", "pag", "pagseguro", "ifd", "paypal",
    "br", "www", "loja", "compra", "debito", "credito",
}
_CC_MERCHANT_SUFFIXES = {
    "sa", "s", "a", "ltda", "me", "epp", "eireli", "brasil", "br",
}
def _norm_ui_text(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.replace("_", " ").replace("-", " ").strip().casefold()
    return " ".join(text.split())


def _safe(value: object) -> str:
    return html.escape(str(value if value is not None else "-"))


def _to_timestamp(value: object) -> object:
    if value is None or value == "":
        return pd.NaT
    try:
        return pd.to_datetime(value)
    except Exception:
        return pd.NaT


def _extract_card_final(description: object) -> str:
    desc = str(description or "")
    match = re.search(r"Cart\S*\s+(\d{4})", desc, flags=re.IGNORECASE)
    return match.group(1) if match else "Não informado"


def _clean_card_description(description: object) -> str:
    desc = str(description or "").strip()
    if " | Compra " in desc:
        desc = desc.split(" | Compra ", 1)[0].strip()
    desc = re.sub(r"\s*\|\s*Cart\S*\s+\d{4}.*$", "", desc, flags=re.IGNORECASE).strip()
    desc = re.sub(r"\s*\|\s*Parcela\s+.*$", "", desc, flags=re.IGNORECASE).strip()
    return desc or "Sem descricao"


def _normalize_merchant_name(description: object) -> str:
    merchant = _clean_card_description(description)
    text = _norm_ui_text(merchant)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    tokens = [t for t in text.split() if t]

    while tokens and tokens[0] in _CC_MERCHANT_PREFIXES:
        tokens.pop(0)
    while tokens and (tokens[-1] in _CC_MERCHANT_SUFFIXES or tokens[-1].isdigit()):
        tokens.pop()

    cleaned = []
    for token in tokens:
        if token.isdigit() or (len(token) <= 1 and token not in {"i"}):
            continue
        cleaned.append(token)

    if len(cleaned) >= 4 and cleaned[-1] in {"loja", "site", "app"}:
        cleaned = cleaned[:-1]
    return " ".join(cleaned[:6]) or _norm_ui_text(merchant) or "sem descricao"


def _best_merchant_label(values: pd.Series) -> str:
    clean = [str(v or "").strip() for v in values if str(v or "").strip()]
    if not clean:
        return "Sem descricao"
    counts = pd.Series(clean).value_counts()
    top_count = counts.iloc[0]
    candidates = [idx for idx, value in counts.items() if value == top_count]
    return sorted(candidates, key=lambda s: (-len(s), s))[0]


# ── Assinaturas: nomes canônicos por marca ────────────────────────────────────
# A operadora muda o descritor do mesmo serviço entre meses (ex.: "CLAUDE.AI
# SUBSCRIPTION SA" vs "ANTHROPIC* CLAUDE SUB SA"), o que quebra a detecção de
# recorrência por estabelecimento. Este mapa canoniza variantes conhecidas para
# um nome único, e também identifica marcas de assinatura fora da categoria
# "Assinaturas" (ex.: Wellhub, que fica em Saúde).
# (palavra-chave em MAIÚSCULO sem acento) -> nome exibido
_SUBSCRIPTION_BRANDS = [
    ("ANTHROPIC", "Claude (Anthropic)"), ("CLAUDE", "Claude (Anthropic)"),
    ("CHATGPT", "OpenAI"), ("OPENAI", "OpenAI"),
    ("IFOOD", "iFood Club"), ("LIVELO", "Clube Livelo"), ("SMILES", "Smiles"),
    ("WELLHUB", "Wellhub"), ("GYMPASS", "Wellhub"),
    ("SUPABASE", "Supabase"), ("BRAPI", "Brapi"), ("JUSBRASIL", "JusBrasil"),
    ("GOOGLE", "Google"), ("SPOTIFY", "Spotify"), ("NETFLIX", "Netflix"),
    ("DISNEY", "Disney+"), ("AMAZON PRIME", "Amazon Prime"), ("PRIME VIDEO", "Prime Video"),
    ("YOUTUBE", "YouTube Premium"), ("NIO FIBRA", "Nio Fibra"), ("MICROSOFT", "Microsoft"),
    ("APPLE", "Apple"), ("ICLOUD", "Apple iCloud"),
]


def _subscription_brand(description: object) -> str | None:
    """Nome canônico da assinatura se a descrição casar uma marca conhecida."""
    up = _norm_ui_text(description).upper()
    for kw, nome in _SUBSCRIPTION_BRANDS:
        if kw in up:
            return nome
    return None


def _prepare_subscriptions(df: pd.DataFrame) -> list[dict]:
    """
    Lista consolidada de ASSINATURAS/serviços recorrentes, agrupada por marca
    canônica. Fonte confiável: tudo na categoria 'Assinaturas' (ou no nome antigo
    da fatura, ainda não migrado) MAIS qualquer compra cuja descrição case uma marca de assinatura conhecida
    (ex.: Wellhub, que fica em Saúde). Agrega as linhas de IOF junto do principal.
    """
    if df.empty:
        return []
    compras = df[df["tipo_lancamento"] == "compra"].copy()
    if compras.empty:
        return []
    marca = compras["descricao"].map(_subscription_brand)
    eh_assinatura_cat = compras["categoria"].map(nome_unificado) == "Assinaturas"
    # Guarda anti-marketplace: uma compra PARCELADA (installment_total > 1) sem
    # marca de assinatura conhecida quase nunca é assinatura — é compra avulsa
    # que pode ter caído na categoria por engano. Só entra por marca conhecida.
    nao_parcelada = ~compras["is_parcelada"].fillna(False).astype(bool)
    base = compras[(eh_assinatura_cat & nao_parcelada) | marca.notna()].copy()
    if base.empty:
        return []
    base["_marca"] = base["descricao"].map(
        lambda d: _subscription_brand(d) or _clean_card_description(d))

    # Referência de "atividade": ordinal (ano*12+mês) da fatura MAIS RECENTE entre
    # TODAS as compras do cartão. Uma assinatura é ATIVA se sua última cobrança
    # está na fatura mais recente ou na anterior (gap <= 1). Assim, assinaturas
    # canceladas/pontuais (ex.: um mês só, há vários meses) não são contadas como
    # "em uso" — evita inflar o total mensal atual.
    def _ord(ano, mes) -> int:
        return int(ano) * 12 + int(mes)

    comp_ok = compras.dropna(subset=["ano_vencimento", "mes_vencimento"])
    global_last = int((comp_ok["ano_vencimento"].astype(int) * 12
                       + comp_ok["mes_vencimento"].astype(int)).max()) if not comp_ok.empty else 0

    linhas = []
    for nome, grupo in base.groupby("_marca"):
        g_ok = grupo.dropna(subset=["ano_vencimento", "mes_vencimento"])
        meses = sorted({int(m) for m in grupo["mes_vencimento"].dropna()})
        total = float(grupo["valor_fatura"].sum())
        n_meses = len(meses) or 1
        cat = grupo["categoria"].mode()
        last_ord = int((g_ok["ano_vencimento"].astype(int) * 12
                        + g_ok["mes_vencimento"].astype(int)).max()) if not g_ok.empty else 0
        ativa = bool(global_last and (global_last - last_ord) <= 1)
        ult_ano, ult_mes = (last_ord // 12, last_ord % 12) if last_ord else (0, 0)
        linhas.append({
            "Assinatura": str(nome),
            "Categoria": str(cat.iloc[0]) if not cat.empty else "-",
            "Total (R$)": round(total, 2),
            "Meses": n_meses,
            "Média mensal": round(total / n_meses, 2),
            "Lancamentos": int(len(grupo)),
            "Ativa": ativa,
            "Ultima cobranca": f"{_MESES_PT.get(ult_mes, '')}/{ult_ano}" if last_ord else "-",
        })
    # Ativas primeiro, depois por custo mensal.
    linhas.sort(key=lambda x: (not x["Ativa"], -x["Média mensal"]))
    return linhas


def _classify_card_movement(tx: dict) -> str:
    tipo_fluxo = tx.get("tipo_fluxo")
    text = _norm_ui_text(f"{tx.get('categoria', '')} {tx.get('descricao', '')}")

    if tipo_fluxo == "expense":
        if any(term in text for term in _CC_FEE_TERMS):
            return "tarifa"
        return "compra"
    if any(term in text for term in _CC_PAYMENT_TERMS):
        return "pagamento"
    if any(term in text for term in _CC_REFUND_TERMS):
        return "estorno"
    if tipo_fluxo == "transfer":
        return "ajuste"
    return "ajuste"


def _movement_invoice_value(movement: str, amount: float) -> float:
    value = abs(float(amount or 0.0))
    if movement in {"compra", "tarifa"}:
        return value
    if movement in {"pagamento", "estorno", "ajuste"}:
        return -value
    return float(amount or 0.0)


def _annotate_card_recurrence(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["recorrencia_qtd"] = 0
    df["recorrencia_meses"] = 0
    df["recorrencia_valor_medio"] = 0.0
    df["recorrencia_cv"] = 0.0
    df["recorrencia_status"] = "-"
    df["possivel_recorrente"] = False

    compras = df[(df["tipo_lancamento"] == "compra") & (df["estabelecimento_norm"] != "sem descricao")].copy()
    if compras.empty:
        return df

    stats = (
        compras.groupby("estabelecimento_norm", as_index=False)
        .agg(
            recorrencia_qtd=("id", "count"),
            recorrencia_meses=("ano_mes", "nunique"),
            recorrencia_valor_medio=("valor_fatura", "mean"),
            recorrencia_valor_std=("valor_fatura", "std"),
            categoria_ref=("categoria", lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0]),
        )
    )
    stats["recorrencia_valor_std"] = stats["recorrencia_valor_std"].fillna(0.0)
    stats["recorrencia_cv"] = (
        stats["recorrencia_valor_std"] / stats["recorrencia_valor_medio"].replace(0, pd.NA)
    ).fillna(0.0)

    def _status(row: pd.Series) -> str:
        cat_norm = _norm_ui_text(row["categoria_ref"])
        is_subscription = any(term in cat_norm for term in ("assinatura", "streaming", "recorrente"))
        stable_value = float(row["recorrencia_cv"]) <= 0.25
        if int(row["recorrencia_meses"]) >= 3 or (int(row["recorrencia_meses"]) >= 2 and stable_value):
            return "recorrente"
        if int(row["recorrencia_qtd"]) >= 3 and stable_value:
            return "recorrente"
        if int(row["recorrencia_meses"]) >= 2 or (is_subscription and int(row["recorrencia_qtd"]) >= 1):
            return "possivel"
        return "-"

    stats["recorrencia_status"] = stats.apply(_status, axis=1)
    stats["possivel_recorrente"] = stats["recorrencia_status"].isin(["recorrente", "possivel"])

    merged = df.merge(
        stats[[
            "estabelecimento_norm", "recorrencia_qtd", "recorrencia_meses",
            "recorrencia_valor_medio", "recorrencia_cv", "recorrencia_status",
            "possivel_recorrente",
        ]],
        on="estabelecimento_norm",
        how="left",
        suffixes=("", "_calc"),
    )
    merged["recorrencia_qtd"] = merged["recorrencia_qtd_calc"].fillna(merged["recorrencia_qtd"]).astype(int)
    merged["recorrencia_meses"] = merged["recorrencia_meses_calc"].fillna(merged["recorrencia_meses"]).astype(int)
    merged["recorrencia_valor_medio"] = merged["recorrencia_valor_medio_calc"].fillna(merged["recorrencia_valor_medio"]).astype(float)
    merged["recorrencia_cv"] = merged["recorrencia_cv_calc"].fillna(merged["recorrencia_cv"]).astype(float)
    merged["recorrencia_status"] = merged["recorrencia_status_calc"].fillna(merged["recorrencia_status"])
    merged["possivel_recorrente"] = merged["possivel_recorrente_calc"].where(
        merged["possivel_recorrente_calc"].notna(),
        merged["possivel_recorrente"],
    ).astype(bool)
    return merged.drop(columns=[
        "recorrencia_qtd_calc", "recorrencia_meses_calc", "recorrencia_valor_medio_calc",
        "recorrencia_cv_calc", "recorrencia_status_calc", "possivel_recorrente_calc",
    ])


def _card_rows_dataframe(transacoes: list[dict]) -> pd.DataFrame:
    rows = []
    for tx in transacoes or []:
        if tx.get("account_type") != "credit_card":
            continue
        if not _is_credit_card_invoice_source(tx.get("source")):
            continue

        due_ts = _to_timestamp(tx.get("data") or tx.get("due_date"))
        purchase_ts = _to_timestamp(tx.get("data_compra") or tx.get("payment_date") or tx.get("data"))
        if pd.isna(purchase_ts):
            purchase_ts = due_ts

        movement = _classify_card_movement(tx)
        amount = float(tx.get("valor") or 0.0)
        invoice_value = _movement_invoice_value(movement, amount)
        inst_current = int(tx.get("installment_current") or 1)
        inst_total = int(tx.get("installment_total") or 1)
        desc = str(tx.get("descricao") or "")
        estabelecimento = _clean_card_description(desc)
        estabelecimento_norm = _normalize_merchant_name(desc)

        rows.append({
            "id": tx.get("id"),
            "data_vencimento": due_ts,
            "data_compra": purchase_ts,
            "ano_vencimento": int(due_ts.year) if not pd.isna(due_ts) else None,
            "mes_vencimento": int(due_ts.month) if not pd.isna(due_ts) else None,
            "ano_mes": due_ts.strftime("%Y-%m") if not pd.isna(due_ts) else "-",
            "mes_label": f"{_MESES_PT[int(due_ts.month)]}/{int(due_ts.year)}" if not pd.isna(due_ts) else "-",
            "descricao": desc,
            "estabelecimento_raw": estabelecimento,
            "estabelecimento": estabelecimento,
            "estabelecimento_norm": estabelecimento_norm,
            "categoria": tx.get("categoria") or "Sem categoria",
            "conta": tx.get("conta") or "Sem cartão",
            "final_cartao": _extract_card_final(desc),
            "tipo_lancamento": movement,
            "valor_original": amount,
            "valor_abs": abs(amount),
            "valor_fatura": round(invoice_value, 2),
            "installment_current": inst_current,
            "installment_total": inst_total,
            "installment_label": f"{inst_current}/{inst_total}" if inst_total > 1 else "Unica",
            "installment_group": tx.get("installment_group") or tx.get("id"),
            "is_parcelada": inst_total > 1,
            "parcelas_restantes": max(inst_total - inst_current, 0),
            "source": tx.get("source") or "manual",
            "status": tx.get("status") or "-",
        })

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df["valor_pendente_estimado"] = df["valor_fatura"].clip(lower=0) * df["parcelas_restantes"]
    return _annotate_card_recurrence(df)


def _render_card_filters(df: pd.DataFrame, selected_year: int, selected_month: int) -> dict:
    years = sorted([int(y) for y in df["ano_vencimento"].dropna().unique()], reverse=True)
    year_options: list[object] = ["Todos"] + years
    default_year = selected_year if selected_year in years else (years[0] if years else "Todos")

    if default_year == "Todos":
        available_months = sorted(int(m) for m in df["mes_vencimento"].dropna().unique())
    else:
        available_months = sorted(
            int(m) for m in df.loc[df["ano_vencimento"] == int(default_year), "mes_vencimento"].dropna().unique()
        )
    default_month = selected_month if selected_month in available_months else (available_months[-1] if available_months else selected_month)
    month_labels = {f"{m:02d} - {_MESES_PT[m]}": m for m in range(1, 13)}
    month_options = ["Todos"] + list(month_labels.keys())
    default_month_label = next((label for label, month in month_labels.items() if month == default_month), "Todos")

    card_options = ["Todos"] + sorted(v for v in df["final_cartao"].dropna().unique() if v)
    cat_options = ["Todas"] + sorted(v for v in df["categoria"].dropna().unique() if v)
    type_options = ["Todos", "compra", "tarifa", "estorno", "pagamento", "ajuste"]

    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        year = st.selectbox("Ano", year_options, index=year_options.index(default_year), key="cc_filter_year")
    with c2:
        month = st.selectbox(
            "Mês de referência",
            month_options,
            index=month_options.index(default_month_label) if default_month_label in month_options else 0,
            key="cc_filter_month",
        )
    with c3:
        card = st.selectbox("Final do cartão", card_options, key="cc_filter_card")
    with c4:
        category = st.selectbox("Categoria", cat_options, key="cc_filter_category")

    c5, c6, c7, c8 = st.columns([1.2, 1.8, 1.2, 1.3], gap="small")
    with c5:
        movement = st.selectbox("Tipo de lançamento", type_options, key="cc_filter_type")
    with c6:
        search = st.text_input("Buscar por descrição", placeholder="Ex: mercado, smiles, anuidade...", key="cc_filter_search")
    with c7:
        only_installments = st.checkbox("Apenas parceladas", key="cc_filter_installments")
    with c8:
        min_value = st.number_input("Valor mínimo", min_value=0.0, value=0.0, step=50.0, key="cc_filter_min_value")

    return {
        "year": year,
        "month": month_labels.get(month),
        "card": card,
        "category": category,
        "movement": movement,
        "search": search,
        "only_installments": only_installments,
        "min_value": float(min_value or 0.0),
    }


def _apply_card_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    out = df.copy()
    if filters["year"] != "Todos":
        out = out[out["ano_vencimento"] == int(filters["year"])]
    if filters["month"]:
        out = out[out["mes_vencimento"] == int(filters["month"])]
    if filters["card"] != "Todos":
        out = out[out["final_cartao"] == filters["card"]]
    if filters["category"] != "Todas":
        out = out[out["categoria"] == filters["category"]]
    if filters["movement"] != "Todos":
        out = out[out["tipo_lancamento"] == filters["movement"]]
    if filters["search"]:
        needle = _norm_ui_text(filters["search"])
        out = out[out["descricao"].map(_norm_ui_text).str.contains(needle, na=False, regex=False)]
    if filters["only_installments"]:
        out = out[out["is_parcelada"]]
    if filters["min_value"] > 0:
        out = out[out["valor_abs"] >= filters["min_value"]]
    return out


def _prepare_category_analysis(df: pd.DataFrame) -> pd.DataFrame:
    compras = df[df["tipo_lancamento"] == "compra"]
    if compras.empty:
        return pd.DataFrame(columns=["Categoria", "Total (R$)", "Transações", "Ticket médio", "% compras"])
    total = compras["valor_fatura"].sum() or 1.0
    out = (
        compras.groupby("categoria", as_index=False)
        .agg(total=("valor_fatura", "sum"), transacoes=("id", "count"), ticket=("valor_fatura", "mean"))
        .sort_values("total", ascending=False)
    )
    out["pct"] = out["total"] / total * 100
    return out.rename(columns={
        "categoria": "Categoria",
        "total": "Total (R$)",
        "transacoes": "Transações",
        "ticket": "Ticket médio",
        "pct": "% compras",
    })


def _prepare_merchant_analysis(df: pd.DataFrame) -> pd.DataFrame:
    compras = df[df["tipo_lancamento"] == "compra"]
    if compras.empty:
        return pd.DataFrame(columns=[
            "Estabelecimento", "Categoria principal", "Total (R$)", "Transações",
            "Maior compra", "% compras", "Recorrência", "Meses recorrentes",
        ])
    total = compras["valor_fatura"].sum() or 1.0
    out = (
        compras.groupby("estabelecimento_norm", as_index=False)
        .agg(
            estabelecimento=("estabelecimento", _best_merchant_label),
            categoria=("categoria", lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0]),
            total=("valor_fatura", "sum"),
            transacoes=("id", "count"),
            maior=("valor_fatura", "max"),
            recorrencia=("recorrencia_status", lambda s: "recorrente" if "recorrente" in set(s) else "possivel" if "possivel" in set(s) else "-"),
            meses_recorrentes=("recorrencia_meses", "max"),
        )
        .sort_values("total", ascending=False)
    )
    out["pct"] = out["total"] / total * 100
    return out.rename(columns={
        "estabelecimento": "Estabelecimento",
        "categoria": "Categoria principal",
        "total": "Total (R$)",
        "transacoes": "Transações",
        "maior": "Maior compra",
        "recorrencia": "Recorrência",
        "meses_recorrentes": "Meses recorrentes",
        "pct": "% compras",
    })[[
        "Estabelecimento", "Categoria principal", "Total (R$)", "Transações",
        "Maior compra", "% compras", "Recorrência", "Meses recorrentes",
    ]]


def _prepare_recurring_analysis(df: pd.DataFrame) -> pd.DataFrame:
    base = df[(df["tipo_lancamento"] == "compra") & (df["possivel_recorrente"])].copy()
    if base.empty:
        return pd.DataFrame(columns=[
            "Estabelecimento", "Categoria principal", "Recorrência",
            "Meses", "Transações", "Valor médio", "Total (R$)",
        ])
    out = (
        base.groupby("estabelecimento_norm", as_index=False)
        .agg(
            estabelecimento=("estabelecimento", _best_merchant_label),
            categoria=("categoria", lambda s: s.mode().iloc[0] if not s.mode().empty else s.iloc[0]),
            recorrencia=("recorrencia_status", lambda s: "recorrente" if "recorrente" in set(s) else "possivel"),
            meses=("recorrencia_meses", "max"),
            transacoes=("id", "count"),
            valor_medio=("valor_fatura", "mean"),
            total=("valor_fatura", "sum"),
        )
    )
    out["_ordem"] = out["recorrencia"].map({"recorrente": 0, "possivel": 1}).fillna(2)
    out = out.sort_values(["_ordem", "total"], ascending=[True, False]).drop(columns=["_ordem"])
    return out.rename(columns={
        "estabelecimento": "Estabelecimento",
        "categoria": "Categoria principal",
        "recorrencia": "Recorrência",
        "meses": "Meses",
        "transacoes": "Transações",
        "valor_medio": "Valor médio",
        "total": "Total (R$)",
    })[[
        "Estabelecimento", "Categoria principal", "Recorrência",
        "Meses", "Transações", "Valor médio", "Total (R$)",
    ]]


def _prepare_future_invoice_projection(df: pd.DataFrame, months: int = 6) -> pd.DataFrame:
    parcelas = df[
        (df["tipo_lancamento"] == "compra")
        & (df["is_parcelada"])
        & (df["parcelas_restantes"] > 0)
    ].copy()
    if parcelas.empty:
        return pd.DataFrame(columns=["Mês", "Valor projetado", "Parcelas futuras"])

    rows = []
    for _, row in parcelas.iterrows():
        due = row["data_vencimento"]
        if pd.isna(due):
            continue
        remaining = min(int(row["parcelas_restantes"]), int(months))
        for offset in range(1, remaining + 1):
            future = due + pd.DateOffset(months=offset)
            rows.append({
                "ano_mes": future.strftime("%Y-%m"),
                "Mês": f"{_MESES_PT[int(future.month)]}/{int(future.year)}",
                "Valor projetado": float(row["valor_fatura"]),
                "Parcelas futuras": 1,
            })
    if not rows:
        return pd.DataFrame(columns=["Mês", "Valor projetado", "Parcelas futuras"])
    return (
        pd.DataFrame(rows)
        .groupby(["ano_mes", "Mês"], as_index=False)
        .agg({"Valor projetado": "sum", "Parcelas futuras": "sum"})
        .sort_values("ano_mes")
        [["Mês", "Valor projetado", "Parcelas futuras"]]
    )


def _prepare_installment_analysis(df: pd.DataFrame) -> pd.DataFrame:
    parcelas = df[(df["tipo_lancamento"] == "compra") & (df["is_parcelada"])].copy()
    if parcelas.empty:
        return pd.DataFrame(columns=[
            "Estabelecimento", "Categoria", "Final", "Parcela atual",
            "Total parcelas", "Valor no mês", "Restantes", "Pendente estimado",
        ])
    out = (
        parcelas.groupby("installment_group", as_index=False)
        .agg(
            estabelecimento=("estabelecimento", "first"),
            categoria=("categoria", "first"),
            final=("final_cartao", "first"),
            parcela_atual=("installment_current", "max"),
            total_parcelas=("installment_total", "max"),
            valor_mes=("valor_fatura", "sum"),
            restantes=("parcelas_restantes", "max"),
            pendente=("valor_pendente_estimado", "sum"),
        )
        .sort_values("pendente", ascending=False)
    )
    return out.rename(columns={
        "estabelecimento": "Estabelecimento",
        "categoria": "Categoria",
        "final": "Final",
        "parcela_atual": "Parcela atual",
        "total_parcelas": "Total parcelas",
        "valor_mes": "Valor no mês",
        "restantes": "Restantes",
        "pendente": "Pendente estimado",
    }).drop(columns=["installment_group"], errors="ignore")


def _prepare_non_consumption(df: pd.DataFrame) -> pd.DataFrame:
    base = df[df["tipo_lancamento"].isin(["tarifa", "estorno", "pagamento", "ajuste"])].copy()
    if base.empty:
        return pd.DataFrame(columns=["Data", "Tipo", "Descrição", "Categoria", "Valor (R$)"])
    base["Data"] = base["data_compra"].dt.strftime("%d/%m/%Y")
    base["Tipo"] = base["tipo_lancamento"].str.title()
    base["Descrição"] = base["estabelecimento"]
    base["Categoria"] = base["categoria"]
    base["Valor (R$)"] = base["valor_abs"]
    return base[["Data", "Tipo", "Descrição", "Categoria", "Valor (R$)"]].sort_values("Valor (R$)", ascending=False)


def _summary_credit_card(df: pd.DataFrame) -> dict:
    compras = df[df["tipo_lancamento"] == "compra"]
    tarifas = df[df["tipo_lancamento"] == "tarifa"]
    estornos = df[df["tipo_lancamento"] == "estorno"]
    pagamentos = df[df["tipo_lancamento"] == "pagamento"]
    parceladas = compras[compras["is_parcelada"]]

    maior = compras.sort_values("valor_fatura", ascending=False).head(1)
    cat = _prepare_category_analysis(df).head(1)
    return {
        "total_compras": round(float(compras["valor_fatura"].sum()), 2),
        "total_liquido": round(float(df["valor_fatura"].sum()), 2),
        "ticket_medio": round(float(compras["valor_fatura"].mean()), 2) if not compras.empty else 0.0,
        "maior_valor": round(float(maior["valor_fatura"].iloc[0]), 2) if not maior.empty else 0.0,
        "maior_desc": str(maior["estabelecimento"].iloc[0]) if not maior.empty else "-",
        "parceladas_total": round(float(parceladas["valor_fatura"].sum()), 2),
        "parceladas_qtd": int(len(parceladas)),
        "tarifas": round(float(tarifas["valor_fatura"].sum()), 2),
        "estornos": round(float(estornos["valor_abs"].sum()), 2),
        "pagamentos": round(float(pagamentos["valor_abs"].sum()), 2),
        "categoria_dominante": str(cat["Categoria"].iloc[0]) if not cat.empty else "-",
        "categoria_pct": round(float(cat["% compras"].iloc[0]), 1) if not cat.empty else 0.0,
        "compras_qtd": int(len(compras)),
    }


def _prepare_annual_card_totals(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["Ano", "Compras reais (R$)", "Tarifas (R$)", "Total (R$)"]
    base = df[df["tipo_lancamento"].isin(["compra", "tarifa"])].dropna(subset=["ano_vencimento"]).copy()
    if base.empty:
        return pd.DataFrame(columns=cols)

    annual = (
        base.groupby(["ano_vencimento", "tipo_lancamento"])["valor_fatura"]
        .sum()
        .unstack(fill_value=0.0)
        .reset_index()
        .rename(columns={"ano_vencimento": "Ano", "compra": "Compras reais (R$)", "tarifa": "Tarifas (R$)"})
    )
    for col in ["Compras reais (R$)", "Tarifas (R$)"]:
        if col not in annual.columns:
            annual[col] = 0.0
    annual["Total (R$)"] = annual["Compras reais (R$)"] + annual["Tarifas (R$)"]
    annual["Ano"] = annual["Ano"].astype(int)
    return annual[cols].sort_values("Ano", ascending=False).reset_index(drop=True)


def _render_summary_cards(df: pd.DataFrame) -> None:
    s = _summary_credit_card(df)
    c1, c2, c3, c4 = st.columns(4, gap="small")
    with c1:
        st.markdown(_kpi_card("Total de compras reais", fmt_moeda(s["total_compras"]), f"{s['compras_qtd']} compra(s) no filtro.", _COR_DESPESA), unsafe_allow_html=True)
    with c2:
        color = _COR_DESPESA if s["total_liquido"] >= 0 else _COR_RECEITA
        st.markdown(_kpi_card("Total líquido da fatura", fmt_moeda(s["total_liquido"]), "Compras + tarifas - estornos - pagamentos.", color), unsafe_allow_html=True)
    with c3:
        st.markdown(_kpi_card("Ticket médio", fmt_moeda(s["ticket_medio"]), "Exclui pagamentos, estornos e tarifas.", _COR_NEUTRO), unsafe_allow_html=True)
    with c4:
        st.markdown(_kpi_card("Maior compra", fmt_moeda(s["maior_valor"]), _safe(s["maior_desc"][:42]), "#F6C90E"), unsafe_allow_html=True)

    c5, c6, c7, c8 = st.columns(4, gap="small")
    with c5:
        st.markdown(_kpi_card("Compras parceladas", fmt_moeda(s["parceladas_total"]), f"{s['parceladas_qtd']} lançamento(s) parcelado(s).", _COR_INVEST), unsafe_allow_html=True)
    with c6:
        st.markdown(_kpi_card("Tarifas e encargos", fmt_moeda(s["tarifas"]), "Anuidade, IOF, juros, multa e tarifas.", "#F6C90E"), unsafe_allow_html=True)
    with c7:
        st.markdown(_kpi_card("Estornos", fmt_moeda(s["estornos"]), "Créditos abatidos na fatura.", _COR_RECEITA), unsafe_allow_html=True)
    with c8:
        st.markdown(_kpi_card("Categoria dominante", _safe(s["categoria_dominante"][:24]), f"{s['categoria_pct']:.1f}% das compras reais.", _COR_NEUTRO), unsafe_allow_html=True)


def _fig_donut_categoria(cat_df: pd.DataFrame) -> go.Figure:
    chart = cat_df[["Categoria", "Total (R$)", "% compras"]].copy()
    if len(chart) > 7:
        top = chart.head(6)
        other = pd.DataFrame([{
            "Categoria": "Outros",
            "Total (R$)": chart.iloc[6:]["Total (R$)"].sum(),
            "% compras": chart.iloc[6:]["% compras"].sum(),
        }])
        chart = pd.concat([top, other], ignore_index=True)
    fig = go.Figure(go.Pie(
        labels=chart["Categoria"],
        values=chart["Total (R$)"],
        hole=0.62,
        marker={"colors": _CORES_CAT[:len(chart)]},
        textinfo="percent",
        hovertemplate="<b>%{label}</b><br>R$ %{value:,.2f}<br>%{percent}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 8, "b": 8, "l": 8, "r": 8},
        height=330,
        showlegend=True,
        legend={"orientation": "h", "y": -0.08},
    )
    return fig


def _fig_horizontal_bar(df: pd.DataFrame, label_col: str, value_col: str, color: str, height: int = 330) -> go.Figure:
    chart = df.head(10).sort_values(value_col, ascending=True)
    fig = go.Figure(go.Bar(
        x=chart[value_col],
        y=chart[label_col],
        orientation="h",
        marker_color=color,
        opacity=0.88,
        hovertemplate="<b>%{y}</b><br>R$ %{x:,.2f}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 8, "b": 8, "l": 0, "r": 8},
        height=height,
        xaxis={"showgrid": True, "gridcolor": "#1E2533", "tickformat": ",.0f", "tickprefix": "R$ "},
        yaxis={"showgrid": False},
    )
    return fig


def _fig_monthly_evolution(df: pd.DataFrame) -> go.Figure:
    compras = df[df["tipo_lancamento"] == "compra"]
    monthly = (
        compras.groupby(["ano_mes", "mes_label"], as_index=False)
        .agg(total=("valor_fatura", "sum"))
        .sort_values("ano_mes")
    )
    fig = go.Figure(go.Scatter(
        x=monthly["mes_label"],
        y=monthly["total"],
        mode="lines+markers",
        line={"color": _COR_INVEST, "width": 2.8},
        marker={"size": 8},
        fill="tozeroy",
        fillcolor="rgba(74,158,255,0.10)",
        hovertemplate="<b>%{x}</b><br>R$ %{y:,.2f}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 8, "b": 8, "l": 0, "r": 8},
        height=320,
        xaxis={"showgrid": False},
        yaxis={"showgrid": True, "gridcolor": "#1E2533", "tickformat": ",.0f", "tickprefix": "R$ "},
    )
    return fig


def _fig_future_projection(projection_df: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=projection_df["Mês"],
        y=projection_df["Valor projetado"],
        marker_color=_COR_INVEST,
        opacity=0.88,
        customdata=projection_df["Parcelas futuras"],
        hovertemplate="<b>%{x}</b><br>R$ %{y:,.2f}<br>%{customdata} parcela(s)<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 8, "b": 8, "l": 0, "r": 8},
        height=280,
        xaxis={"showgrid": False},
        yaxis={"showgrid": True, "gridcolor": "#1E2533", "tickformat": ",.0f", "tickprefix": "R$ "},
    )
    return fig


def _fig_non_consumption(df: pd.DataFrame) -> go.Figure:
    base = df[df["tipo_lancamento"].isin(["tarifa", "estorno", "pagamento", "ajuste"])]
    agg = (
        base.groupby("tipo_lancamento", as_index=False)
        .agg(total=("valor_abs", "sum"))
        .sort_values("total", ascending=True)
    )
    colors = {
        "tarifa": "#F6C90E",
        "estorno": _COR_RECEITA,
        "pagamento": _COR_NEUTRO,
        "ajuste": _COR_INVEST,
    }
    fig = go.Figure(go.Bar(
        x=agg["total"],
        y=agg["tipo_lancamento"].str.title(),
        orientation="h",
        marker_color=[colors.get(v, _COR_NEUTRO) for v in agg["tipo_lancamento"]],
        hovertemplate="<b>%{y}</b><br>R$ %{x:,.2f}<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 8, "b": 8, "l": 0, "r": 8},
        height=260,
        xaxis={"showgrid": True, "gridcolor": "#1E2533", "tickformat": ",.0f", "tickprefix": "R$ "},
        yaxis={"showgrid": False},
    )
    return fig


def _render_money_dataframe(df: pd.DataFrame, money_cols: list[str], pct_cols: list[str] | None = None) -> None:
    pct_cols = pct_cols or []
    column_config = {
        col: st.column_config.NumberColumn(col, format="R$ %.2f")
        for col in money_cols
        if col in df.columns
    }
    for col in pct_cols:
        if col in df.columns:
            column_config[col] = st.column_config.NumberColumn(col, format="%.1f%%")
    st.dataframe(df, hide_index=True, width="stretch", column_config=column_config)


def _render_credit_card_insights(
    df: pd.DataFrame,
    projection_df: pd.DataFrame | None = None,
) -> None:
    if df.empty:
        st.info("Não há lançamentos no filtro atual para gerar insights.")
        return

    s = _summary_credit_card(df)
    insights = []
    if s["total_compras"] <= 0 and s["total_liquido"] < 0:
        insights.append(("info", "O filtro atual mostra mais abatimentos/pagamentos do que consumo real."))
    if s["categoria_pct"] >= 40:
        insights.append(("warning", f"A categoria {_safe(s['categoria_dominante'])} concentra {s['categoria_pct']:.1f}% das compras reais."))
    if s["tarifas"] > 0:
        insights.append(("warning", f"Foram identificados {fmt_moeda(s['tarifas'])} em tarifas/encargos. Vale conferir anuidade, IOF ou juros."))
    if s["total_compras"] > 0 and s["parceladas_total"] / s["total_compras"] >= 0.30:
        share = s["parceladas_total"] / s["total_compras"] * 100
        insights.append(("warning", f"Compras parceladas representam {share:.1f}% das compras reais do filtro."))

    if projection_df is not None and not projection_df.empty:
        peak = projection_df.sort_values("Valor projetado", ascending=False).iloc[0]
        insights.append(("info", f"Parcelas já contratadas projetam {fmt_moeda(peak['Valor projetado'])} para {peak['Mês']}."))

    recorrentes = _prepare_recurring_analysis(df)
    if not recorrentes.empty:
        top = recorrentes.iloc[0]
        insights.append(("info", f"Gasto recorrente detectado: {_safe(top['Estabelecimento'])} aparece em {int(top['Meses'])} mês(es), somando {fmt_moeda(top['Total (R$)'])}."))
    if not insights:
        insights.append(("success", "Nenhum alerta relevante no filtro atual. A fatura está bem segmentada entre consumo, ajustes e parcelas."))

    for level, message in insights[:5]:
        if level == "warning":
            st.warning(message)
        elif level == "success":
            st.success(message)
        else:
            st.info(message)


_DETALHE_POR_PAGINA = 10
# Nove campos editaveis nao cabem numa linha so: a 1180px as datas viravam
# "10/09/2(" e a categoria, "Alimen...". Cada lancamento ocupa duas linhas.
_DETALHE_LINHA_A = [1.2, 1.2, 3.2, 1.4]
_DETALHE_LINHA_B = [2.0, 1.8, 0.9, 0.9, 1.4]


def _indice_opcao(opcoes: list, valor) -> int:
    """Posicao do valor atual na lista; 0 quando ele nao esta la."""
    try:
        return opcoes.index(valor)
    except ValueError:
        return 0


def _pagina_detalhado(total: int) -> range:
    """Faixa de linhas visivel no editor claro.

    Cada lancamento custa nove widgets nativos, e a fatura inteira de uma vez
    deixa a tela lenta. O seletor fica FORA do form de proposito: dentro dele o
    Streamlit so leria a troca de pagina no submit.
    """
    if total <= _DETALHE_POR_PAGINA:
        return range(total)
    paginas = (total + _DETALHE_POR_PAGINA - 1) // _DETALHE_POR_PAGINA
    rotulos = [
        f"{p * _DETALHE_POR_PAGINA + 1}–"
        f"{min((p + 1) * _DETALHE_POR_PAGINA, total)} de {total}"
        for p in range(paginas)
    ]
    escolhida = st.selectbox(
        "Linhas", rotulos, key="cc_detail_pagina",
        help="A gravação salva o que você alterou nesta página.",
    )
    p = rotulos.index(escolhida)
    return range(p * _DETALHE_POR_PAGINA, min((p + 1) * _DETALHE_POR_PAGINA, total))


def _editor_detalhado_claro(
    df_edit: pd.DataFrame, fatia: range,
    cat_nomes: list, conta_nomes: list, status_opcoes: list,
) -> pd.DataFrame:
    """
    Fatura detalhada desenhada com widgets nativos, para o tema claro.

    Mesmo motivo do painel "a categorizar": o ``st.data_editor`` pinta num canvas
    cujas cores vem do tema do config (escuro), e CSS nao alcanca — medido
    injetando as ``--gdg-*`` no container do grid, que passam a valer sem que o
    canvas mude de cor.

    Devolve o quadro INTEIRO, nao so a pagina visivel: as linhas de fora voltam
    identicas as de entrada, e o laco de gravacao — que grava apenas o que
    diverge da entrada — simplesmente nao as ve.
    """
    # Mesmo recuo da grade escura: lista vazia deixaria o selectbox sem valor.
    cat_nomes = cat_nomes or ["Sem categoria"]
    conta_nomes = conta_nomes or ["Sem cartão"]

    edited = df_edit.copy()
    for posicao, i in enumerate(fatia):
        r = df_edit.iloc[i]
        tx_id = str(r["ID"])
        if posicao:
            st.markdown(
                '<hr style="border:none;border-top:1px solid var(--app-border);'
                'margin:10px 0 4px;">',
                unsafe_allow_html=True,
            )
        c_venc, c_comp, c_desc, c_valor = st.columns(_DETALHE_LINHA_A, gap="small")
        edited.at[i, "Vencimento"] = c_venc.date_input(
            "Vencimento", value=r["Vencimento"], format="DD/MM/YYYY",
            key=f"cc_det_venc_{tx_id}")
        edited.at[i, "Compra"] = c_comp.date_input(
            "Compra", value=r["Compra"], format="DD/MM/YYYY",
            key=f"cc_det_comp_{tx_id}")
        edited.at[i, "Descrição"] = c_desc.text_input(
            "Descrição", value=str(r["Descrição"]),
            key=f"cc_det_desc_{tx_id}")
        edited.at[i, "Valor"] = c_valor.number_input(
            "Valor (R$)", value=float(r["Valor"]), min_value=0.0, step=0.01,
            format="%.2f", key=f"cc_det_valor_{tx_id}")

        c_cat, c_cartao, c_pa, c_pt, c_status = st.columns(_DETALHE_LINHA_B, gap="small")
        edited.at[i, "Categoria"] = c_cat.selectbox(
            "Categoria", cat_nomes, index=_indice_opcao(cat_nomes, r["Categoria"]),
            key=f"cc_det_cat_{tx_id}")
        edited.at[i, "Cartão"] = c_cartao.selectbox(
            "Cartão", conta_nomes, index=_indice_opcao(conta_nomes, r["Cartão"]),
            key=f"cc_det_conta_{tx_id}")
        edited.at[i, "Parc. atual"] = c_pa.number_input(
            "Parcela", value=int(r["Parc. atual"]), min_value=1, step=1, format="%d",
            key=f"cc_det_pa_{tx_id}")
        edited.at[i, "Parc. total"] = c_pt.number_input(
            "de", value=int(r["Parc. total"]), min_value=1, step=1, format="%d",
            key=f"cc_det_pt_{tx_id}")
        edited.at[i, "Status"] = c_status.selectbox(
            "Status", status_opcoes, index=_indice_opcao(status_opcoes, r["Status"]),
            key=f"cc_det_status_{tx_id}")
    return edited


def _editor_detalhado_escuro(
    df_edit: pd.DataFrame,
    cat_nomes: list, conta_nomes: list, status_opcoes: list,
) -> pd.DataFrame:
    """Grade nativa do tema escuro — o canvas ja nasce com as cores certas."""
    return st.data_editor(
        df_edit,
        num_rows="fixed",
        hide_index=True,
        width="stretch",
        key="cc_detail_editor",
        column_config={
            "ID": None,
            "Vencimento": st.column_config.DateColumn("Vencimento", format="DD/MM/YYYY"),
            "Compra":     st.column_config.DateColumn("Compra", format="DD/MM/YYYY"),
            "Descrição":  st.column_config.TextColumn("Descrição"),
            "Categoria":  st.column_config.SelectboxColumn(
                "Categoria", options=cat_nomes if cat_nomes else ["Sem categoria"]),
            "Cartão":     st.column_config.SelectboxColumn(
                "Cartão", options=conta_nomes if conta_nomes else ["Sem cartão"]),
            "Valor":      st.column_config.NumberColumn("Valor (R$)", format="%.2f", step=0.01, min_value=0.0),
            "Parc. atual": st.column_config.NumberColumn("Parc. atual", format="%d", step=1, min_value=1),
            "Parc. total": st.column_config.NumberColumn("Parc. total", format="%d", step=1, min_value=1),
            "Status":     st.column_config.SelectboxColumn("Status", options=status_opcoes),
        },
    )


def _editor_cartao_detalhado(detail: pd.DataFrame) -> None:
    """
    Editor in-place da fatura de cartão: grava via atualizar_transacao_cartao,
    e apenas as linhas alteradas.

    A grade em si depende do tema da sessão (ver _editor_detalhado_claro): as
    duas versões devolvem o mesmo quadro, então a gravação abaixo é uma só.

    Campos editáveis (armazenados no banco): Vencimento, Compra, Descrição,
    Categoria, Cartão, Valor, Parcela atual/total e Status. As colunas derivadas
    (Tipo, Recorrência, Final, Valor fatura) são recalculadas automaticamente na
    próxima leitura a partir desses campos, por isso não aparecem aqui.
    """
    opcoes    = get_opcoes_formulario()
    cats_db   = opcoes.get("categorias", []) or []
    contas_db = get_contas_cartao_credito() or []
    cat_nomes   = sorted({c["nome"] for c in cats_db} | set(detail["categoria"].dropna()))
    conta_nomes = sorted({c["nome"] for c in contas_db} | set(detail["conta"].dropna()))
    status_opcoes = sorted(set(detail["status"].dropna()) | {"settled", "pending"})

    rows_edit = []
    for _, tx in detail.iterrows():
        venc = tx["data_vencimento"]
        comp = tx["data_compra"]
        rows_edit.append({
            "ID":           tx["id"],
            "Vencimento":   venc.date() if pd.notna(venc) else None,
            "Compra":       comp.date() if pd.notna(comp) else None,
            "Descrição":    str(tx.get("descricao") or ""),
            "Categoria":    tx.get("categoria") or "Sem categoria",
            "Cartão":       tx.get("conta") or "Sem cartão",
            "Valor":        round(abs(float(tx.get("valor_original") or 0.0)), 2),
            "Parc. atual":  int(tx.get("installment_current") or 1),
            "Parc. total":  int(tx.get("installment_total") or 1),
            "Status":       tx.get("status") or "settled",
        })
    df_edit = pd.DataFrame(rows_edit)

    st.caption(
        "Edite qualquer campo e clique em **Salvar alterações**. O valor é a "
        "magnitude da compra (o sinal original é preservado). Colunas derivadas "
        "(Tipo, Recorrência, Final, Valor fatura) recalculam sozinhas."
    )

    if no_claro():
        fatia = _pagina_detalhado(len(df_edit))

    with st.form("cc_detail_editor_form", clear_on_submit=False):
        if no_claro():
            edited = _editor_detalhado_claro(
                df_edit, fatia, cat_nomes, conta_nomes, status_opcoes)
        else:
            edited = _editor_detalhado_escuro(
                df_edit, cat_nomes, conta_nomes, status_opcoes)
        salvar = st.form_submit_button("Salvar alterações", type="primary")

    if not salvar:
        return

    erros, ok_count = [], 0
    for i, row in edited.iterrows():
        orig = df_edit.iloc[i]
        row_venc = pd.to_datetime(row["Vencimento"]).date() if pd.notna(row["Vencimento"]) else None
        orig_venc = pd.to_datetime(orig["Vencimento"]).date() if pd.notna(orig["Vencimento"]) else None
        row_comp = pd.to_datetime(row["Compra"]).date() if pd.notna(row["Compra"]) else None
        orig_comp = pd.to_datetime(orig["Compra"]).date() if pd.notna(orig["Compra"]) else None

        mudou = (
            row["Descrição"] != orig["Descrição"]
            or row["Categoria"] != orig["Categoria"]
            or row["Cartão"] != orig["Cartão"]
            or row["Status"] != orig["Status"]
            or abs(float(row["Valor"]) - float(orig["Valor"])) > 0.001
            or int(row["Parc. atual"]) != int(orig["Parc. atual"])
            or int(row["Parc. total"]) != int(orig["Parc. total"])
            or row_venc != orig_venc
            or row_comp != orig_comp
        )
        if not mudou:
            continue

        if row_venc is None:
            erros.append(f"Linha {i + 1}: 'Vencimento' é obrigatório.")
            continue
        conta_m = next((c for c in contas_db if c["nome"] == row["Cartão"]), None)
        if not conta_m:
            erros.append(f"Linha {i + 1}: cartão inválido ou não encontrado.")
            continue
        cat_m = next((c for c in cats_db if c["nome"] == row["Categoria"]), None)
        cat_id = cat_m["id"] if cat_m else None

        # Preserva o sinal original do amount; edita apenas a magnitude.
        orig_amount = float(detail.iloc[i].get("valor_original") or 0.0)
        sinal = -1.0 if orig_amount < 0 else 1.0
        novo_amount = sinal * abs(float(row["Valor"]))

        ok, msg = atualizar_transacao_cartao(
            tx_id=str(row["ID"]),
            descricao=str(row["Descrição"]),
            valor=novo_amount,
            data_vencimento=row_venc,
            data_compra=row_comp,
            categoria_id=cat_id,
            conta_id=conta_m["id"],
            installment_current=int(row["Parc. atual"]),
            installment_total=int(row["Parc. total"]),
            status=str(row["Status"]),
        )
        if ok:
            ok_count += 1
        else:
            erros.append(f"Linha {i + 1} (ID {row['ID']}): {msg}")

    if ok_count > 0:
        st.success(f"✅ {ok_count} lançamento(s) atualizado(s).")
        st.rerun()
    if erros:
        _falha_gravacao(erros, "Não foi possível atualizar alguns lançamentos.")
    if ok_count == 0 and not erros:
        st.info("Nenhuma alteração detectada.")


_REVISAR_COLS = [1.0, 2.5, 1.0, 1.9, 0.9]
_REVISAR_CABECALHO = ("Compra", "Estabelecimento", "Valor (R$)", "Categoria", "Criar regra")


def _celula_revisar(texto: str, alinhamento: str = "left") -> str:
    return (
        f'<div style="font-size:0.84rem;color:var(--app-text);padding:9px 2px;'
        f'border-bottom:1px solid var(--app-border);text-align:{alinhamento};'
        f'white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{texto}</div>'
    )


def _editor_a_revisar_escuro(df_edit: pd.DataFrame, opcoes_cat: list) -> pd.DataFrame:
    """Grade nativa do tema escuro — o canvas ja nasce com as cores certas."""
    return st.data_editor(
        df_edit,
        hide_index=True,
        width="stretch",
        num_rows="fixed",
        key="cc_revisar_editor",
        column_config={
            "ID": None,
            "Data":  st.column_config.DateColumn("Compra", format="DD/MM/YYYY", disabled=True),
            "Descrição": st.column_config.TextColumn("Estabelecimento", disabled=True),
            "Valor": st.column_config.NumberColumn("Valor (R$)", format="%.2f", disabled=True),
            "Categoria": st.column_config.SelectboxColumn("Categoria", options=opcoes_cat, required=True),
            "Criar regra": st.column_config.CheckboxColumn(
                "Criar regra", help="Aprende estabelecimento → categoria para as próximas faturas."),
        },
    )


def _editor_a_revisar_claro(df_edit: pd.DataFrame, opcoes_cat: list) -> pd.DataFrame:
    """
    Versao do painel "a categorizar" desenhada com widgets nativos.

    O ``st.data_editor`` pinta a grade num canvas cujas cores o Streamlit escreve
    a partir do tema do config (escuro) — nenhuma regra de CSS a alcanca, mesmo
    motivo que levou design/tabela_clara.py a reemitir ``st.dataframe`` como HTML.
    Aqui cada linha vira selectbox/checkbox, que obedecem a camada clara.

    Devolve um quadro com as mesmas colunas que o ``st.data_editor`` devolveria,
    para que o laco de gravacao siga sendo um so.
    """
    cabecalho = st.columns(_REVISAR_COLS, gap="small")
    for coluna, titulo in zip(cabecalho, _REVISAR_CABECALHO):
        coluna.markdown(
            f'<div style="font-size:0.72rem;font-weight:700;letter-spacing:0.04em;'
            f'text-transform:uppercase;color:var(--app-muted);padding-bottom:6px;'
            f'border-bottom:1px solid var(--app-border);">{html.escape(titulo)}</div>',
            unsafe_allow_html=True,
        )

    escolhas = []
    for _, r in df_edit.iterrows():
        tx_id = str(r["ID"])
        c_data, c_desc, c_valor, c_cat, c_regra = st.columns(_REVISAR_COLS, gap="small")
        data_txt = r["Data"].strftime("%d/%m/%Y") if r["Data"] is not None else "—"
        descricao = str(r["Descrição"])
        c_data.markdown(_celula_revisar(data_txt), unsafe_allow_html=True)
        c_desc.markdown(_celula_revisar(html.escape(descricao)), unsafe_allow_html=True)
        c_valor.markdown(
            _celula_revisar(f'{float(r["Valor"]):,.2f}'.replace(",", "X").replace(".", ",").replace("X", "."), "right"),
            unsafe_allow_html=True,
        )
        categoria = c_cat.selectbox(
            "Categoria", opcoes_cat, index=opcoes_cat.index(REVIEW_SENTINEL),
            key=f"cc_rev_cat_{tx_id}", label_visibility="collapsed",
        )
        criar_regra = c_regra.checkbox(
            "Criar regra", value=True, key=f"cc_rev_regra_{tx_id}",
            label_visibility="collapsed",
            help="Aprende estabelecimento → categoria para as próximas faturas.",
        )
        escolhas.append({
            "ID": tx_id, "Data": r["Data"], "Descrição": descricao,
            "Valor": r["Valor"], "Categoria": categoria, "Criar regra": criar_regra,
        })
    return pd.DataFrame(escolhas, columns=list(df_edit.columns))


def _render_cartao_a_revisar(df_all: pd.DataFrame) -> None:
    """
    Painel de revisão dos lançamentos que o importador não soube categorizar
    (categoria = 'A revisar'). O usuário escolhe a categoria correta e, opcional-
    mente, cria uma regra (estabelecimento → categoria) que passa a valer nas
    próximas faturas automaticamente.
    """
    if "categoria" not in df_all.columns:
        return
    pend = df_all[df_all["categoria"] == REVIEW_SENTINEL].copy()
    if pend.empty:
        return

    pend = pend.sort_values("valor_abs", ascending=False)
    n = len(pend)
    st.markdown(
        f'<div style="background:color-mix(in srgb, var(--app-warning) 14%, transparent);border:1px solid color-mix(in srgb, var(--app-warning) 38%, transparent);border-radius:10px;'
        f'padding:12px 16px;margin-bottom:12px;">'
        f'<span style="font-size:0.95rem;font-weight:800;color:var(--app-warning);">'
        f'🏷️ {n} lançamento(s) a categorizar</span>'
        f'<span style="color:var(--app-muted);font-size:0.8rem;">'
        f' — o importador não reconheceu o estabelecimento. Escolha a categoria e, '
        f'se marcar “criar regra”, as próximas faturas desse estabelecimento entram '
        f'nela automaticamente.</span></div>',
        unsafe_allow_html=True,
    )

    opcoes_cat = [REVIEW_SENTINEL] + categorias_disponiveis()
    id_to_merchant = {str(r["id"]): str(r.get("estabelecimento") or r.get("descricao") or "")
                      for _, r in pend.iterrows()}

    rows = [{
        "ID":         str(r["id"]),
        "Data":       r["data_compra"].date() if pd.notna(r["data_compra"]) else None,
        "Descrição":  str(r.get("estabelecimento") or r.get("descricao") or ""),
        "Valor":      round(abs(float(r.get("valor_original") or 0.0)), 2),
        "Categoria":  REVIEW_SENTINEL,
        "Criar regra": True,
    } for _, r in pend.iterrows()]
    df_edit = pd.DataFrame(rows)

    with st.form("cc_revisar_form", clear_on_submit=False):
        if no_claro():
            edited = _editor_a_revisar_claro(df_edit, opcoes_cat)
        else:
            edited = _editor_a_revisar_escuro(df_edit, opcoes_cat)
        salvar = st.form_submit_button("Salvar categorizações", type="primary")

    if not salvar:
        return

    ok_count, regras, erros = 0, 0, []
    for _, row in edited.iterrows():
        cat = str(row["Categoria"])
        if cat == REVIEW_SENTINEL or cat not in opcoes_cat:
            continue  # ainda não definido — ignora
        tx_id = str(row["ID"])
        ok, msg = definir_categoria_transacao_cartao(tx_id, cat)
        if not ok:
            erros.append(f"{row['Descrição'][:30]}: {msg}")
            continue
        ok_count += 1
        if bool(row["Criar regra"]):
            kw = id_to_merchant.get(tx_id, "")
            if kw:
                r_ok, _r_msg = add_card_category_rule(kw, cat)
                if r_ok:
                    regras += 1

    if ok_count:
        extra = f" · {regras} regra(s) aprendida(s)" if regras else ""
        st.success(f"✅ {ok_count} lançamento(s) categorizado(s){extra}.")
        st.rerun()
    if erros:
        _falha_gravacao(erros, "Não foi possível categorizar alguns lançamentos.")
    if ok_count == 0 and not erros:
        st.info("Escolha uma categoria (≠ “A revisar”) em pelo menos uma linha.")


def _tab_cartao(d: dict, selected_year: int, selected_month: int) -> None:
    st.markdown(
        '<h2 style="font-size:1.45rem;font-weight:800;color:var(--app-text);margin-bottom:0;">'
        'Cartão de Crédito</h2>'
        '<p style="color:var(--app-muted);font-size:0.86rem;margin-top:4px;">'
        'Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.</p>',
        unsafe_allow_html=True,
    )

    all_cc_txs = get_transacoes_cartao_credito()
    df_all = _card_rows_dataframe(all_cc_txs)

    if df_all.empty:
        st.info("Importe uma fatura em Configurações > Fatura do Cartão para visualizar os indicadores e gráficos do cartão.")
        return

    # Itens que o importador não soube classificar → o usuário define a categoria.
    _render_cartao_a_revisar(df_all)

    _secao_titulo("", "Filtro")
    filters = _render_card_filters(df_all, selected_year, selected_month)
    df = _apply_card_filters(df_all, filters)

    if df.empty:
        st.warning("Nenhum lançamento encontrado para os filtros selecionados.")
        return

    _secao_titulo("🧾", "Resumo executivo da fatura")
    _render_summary_cards(df)
    st.markdown("<br>", unsafe_allow_html=True)

    cat_df = _prepare_category_analysis(df)
    merchant_df = _prepare_merchant_analysis(df)

    _secao_titulo("📊", "Gráficos principais")
    col_cat, col_top = st.columns(2, gap="medium")
    with col_cat:
        st.markdown("**Distribuição dos gastos por categoria**")
        if cat_df.empty:
            st.caption("Sem compras reais no filtro atual.")
        else:
            st.plotly_chart(_fig_donut_categoria(cat_df), width="stretch", config={"displayModeBar": False})
    with col_top:
        st.markdown("**Categorias que mais pesaram na fatura**")
        if cat_df.empty:
            st.caption("Sem categorias de consumo para exibir.")
        else:
            st.plotly_chart(_fig_horizontal_bar(cat_df, "Categoria", "Total (R$)", _COR_DESPESA), width="stretch", config={"displayModeBar": False})

    st.markdown("**Maiores gastos por estabelecimento**")
    if merchant_df.empty:
        st.caption("Sem estabelecimentos de compra para exibir.")
    else:
        st.plotly_chart(_fig_horizontal_bar(merchant_df, "Estabelecimento", "Total (R$)", _COR_INVEST, height=360), width="stretch", config={"displayModeBar": False})

    st.markdown("<br>", unsafe_allow_html=True)
    _secao_titulo("🔁", "Compras parceladas")
    installment_df = _prepare_installment_analysis(df)
    projection_df = _prepare_future_invoice_projection(df)
    if installment_df.empty:
        st.caption("Nenhuma compra parcelada no filtro atual.")
    else:
        col_parc_chart, col_parc_table = st.columns([1, 1.25], gap="medium")
        with col_parc_chart:
            st.plotly_chart(_fig_horizontal_bar(installment_df, "Estabelecimento", "Pendente estimado", _COR_INVEST, height=320), width="stretch", config={"displayModeBar": False})
        with col_parc_table:
            _render_money_dataframe(installment_df.head(12), ["Valor no mês", "Pendente estimado"])
        st.markdown("**Projeção de faturas futuras pelas parcelas restantes**")
        if projection_df.empty:
            st.caption("Não há parcelas futuras a projetar no filtro atual.")
        else:
            col_proj_chart, col_proj_table = st.columns([1, 1], gap="medium")
            with col_proj_chart:
                st.plotly_chart(_fig_future_projection(projection_df), width="stretch", config={"displayModeBar": False})
            with col_proj_table:
                _render_money_dataframe(projection_df, ["Valor projetado"])

    st.markdown("<br>", unsafe_allow_html=True)
    _secao_titulo("⚖️", "Tarifas, estornos e pagamentos")
    non_df = _prepare_non_consumption(df)
    if non_df.empty:
        st.caption("Nenhuma tarifa, estorno, pagamento ou ajuste no filtro atual.")
    else:
        col_non_chart, col_non_table = st.columns([1, 1.35], gap="medium")
        with col_non_chart:
            st.plotly_chart(_fig_non_consumption(df), width="stretch", config={"displayModeBar": False})
        with col_non_table:
            _render_money_dataframe(non_df.head(20), ["Valor (R$)"])

    st.markdown("<br>", unsafe_allow_html=True)
    _secao_titulo("📈", "Evolução mensal dos gastos no cartão")
    monthly_points = df[df["tipo_lancamento"] == "compra"]["ano_mes"].nunique()
    if monthly_points < 2:
        st.caption("Ainda não há meses suficientes para comparar a evolução.")
    else:
        st.plotly_chart(_fig_monthly_evolution(df), width="stretch", config={"displayModeBar": False})

    st.markdown("<br>", unsafe_allow_html=True)
    with st.expander("Tabela detalhada de lançamentos", expanded=False):
        detail = df.sort_values(["data_vencimento", "data_compra"], ascending=[False, False]).copy()

        modo_edicao = st.toggle(
            "✏️ Editar lançamentos",
            key="cc_detail_edit_mode",
            help="Ative para editar qualquer campo diretamente na tabela e salvar no banco.",
        )

        if modo_edicao:
            _editor_cartao_detalhado(detail)
        else:
            detail["Vencimento"] = detail["data_vencimento"].dt.strftime("%d/%m/%Y")
            detail["Compra"] = detail["data_compra"].dt.strftime("%d/%m/%Y")
            detail["Tipo"] = detail["tipo_lancamento"].str.title()
            detail["Valor fatura"] = detail["valor_fatura"]
            # O status é chave interna ("possivel"); .title() a publicava sem
            # acento na tabela. O rótulo é traduzido só aqui, na exibição.
            detail["Recorrência"] = detail["recorrencia_status"].map(
                {"recorrente": "Recorrente", "possivel": "Possível"}).fillna("—")
            cols = [
                "Vencimento", "Compra", "final_cartao", "Tipo", "estabelecimento",
                "categoria", "installment_label", "Recorrência", "Valor fatura", "source",
            ]
            display = detail[cols].rename(columns={
                "final_cartao": "Final",
                "estabelecimento": "Descrição",
                "categoria": "Categoria",
                "installment_label": "Parcela",
                "source": "Origem",
            })
            _render_money_dataframe(display, ["Valor fatura"])

    st.markdown("<br>", unsafe_allow_html=True)
    _secao_titulo("💡", "Insights automáticos")
    _render_credit_card_insights(df, projection_df)

    # ── Analista Financeiro do Cartão (chat com IA) ───────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<hr style='border-color:var(--app-border);'>", unsafe_allow_html=True)
    _render_chat_cartao(df, df_all, filters)


def _evolucao_compras_mensal(df: pd.DataFrame) -> list[dict]:
    """Série [{label, total}] das compras do cartão por mês de vencimento."""
    compras = df[df["tipo_lancamento"] == "compra"].copy()
    if compras.empty:
        return []
    grp = (compras.groupby("ano_mes", as_index=False)
           .agg(total=("valor_fatura", "sum"),
                label=("mes_label", "first")))
    grp = grp.sort_values("ano_mes")
    return [{"label": str(r["label"]), "total": round(float(r["total"]), 2)}
            for _, r in grp.iterrows()]


def _render_chat_cartao(df: pd.DataFrame, df_all: pd.DataFrame, filters: dict) -> None:
    """
    Chat "Analista Financeiro do Cartão": conversa em linguagem natural sobre a
    FATURA (compras, categorias, estabelecimentos, parcelas, recorrências,
    projeções). Usa apenas os dados do usuário (filtrados por OWNER_USER_ID) e o
    mesmo protocolo de gráficos do chat de Análises.

    `df` = lançamentos filtrados (contexto principal); `df_all` = todas as faturas
    (usado só para a lista de assinaturas, que deve ser completa independentemente
    do filtro de mês/cartão).
    """
    from core.financeiro_chat_charts import (
        infer_cartao_chart_directives,
        render_financas_charts,
    )
    from core.llm_b3 import llm_disponivel, provedores_disponiveis
    from core.llm_context_financeiro import build_cartao_chat_context
    from core.llm_financeiro import chat_com_cartao, parse_chart_directives

    _secao_titulo("🤖", "Analista Financeiro do Cartão (IA)")
    st.markdown(
        '<p style="color:var(--app-muted);font-size:0.82rem;margin-top:2px;margin-bottom:12px;">'
        'Converse sobre a sua <b style="color:var(--app-text)">fatura</b>: categorias, '
        'estabelecimentos, assinaturas recorrentes, parcelas e projeções. A IA usa '
        'apenas os lançamentos do cartão (respeitando os filtros acima), mostra os '
        'cálculos e sinaliza quando algo é estimativa.</p>',
        unsafe_allow_html=True,
    )

    if not llm_disponivel():
        st.info("A análise não está disponível no momento.")
        aviso_lacuna(
            "IA indisponível: nenhum provedor LLM configurado.",
            codigo="tela.controle.llm_indisponivel",
        )
        return

    provider_labels = {"anthropic": "Claude", "openai": "OpenAI", "gemini": "Gemini"}
    detalhe_tecnico(
        "Provedor(es) LLM: " + ", ".join(
            provider_labels.get(p, p) for p in provedores_disponiveis()),
        codigo="controle.provedores_llm",
    )

    # Descrição do filtro ativo + assinatura de contexto (reinicia o chat se mudar).
    anos = sorted({int(a) for a in df["ano_vencimento"].dropna().unique()})
    filtro_label = (f"{len(df)} lançamento(s)"
                    + (f"; vencimentos {anos[0]}–{anos[-1]}" if anos else "")
                    + (f"; cartão final {filters.get('card')}" if filters.get("card") else ""))
    _ctx_sig = f"{filtro_label}|{round(float(df['valor_fatura'].sum()), 2)}"
    _memory_key = conversation_key("cartao_credito", _ctx_sig)
    if st.session_state.get("cc_chat_ctx_sig") not in (None, _ctx_sig):
        st.session_state.pop("cc_chat_history", None)
    st.session_state["cc_chat_ctx_sig"] = _ctx_sig

    suggestions = [
        "Quais assinaturas recorrentes eu tenho e quanto somam por mês?",
        "Onde posso cortar na fatura sem afetar o essencial?",
        "Quanto das minhas compras é essencial vs não essencial?",
        "Projete minhas próximas faturas pelas parcelas em aberto.",
        "Quais estabelecimentos mais pesaram na fatura?",
        "Simule o impacto de cortar 20% dos gastos não essenciais.",
    ]
    suggested_input = None
    _sug_cols = st.columns(3)
    for i, q in enumerate(suggestions):
        with _sug_cols[i % 3]:
            if st.button(q, key=f"cc_chat_sug_{i}", width="stretch"):
                suggested_input = q

    _, _clr = st.columns([5, 1])
    with _clr:
        if st.button("🗑️ Limpar", key="cc_chat_clear", width="stretch"):
            clear_chat_history(_memory_key, session_key="cc_chat_history")
            st.rerun()

    # A conversa mora num container aberto antes do st.chat_input. Dentro de
    # aba ou coluna a barra aparece onde é chamada; a pergunta nova e a
    # resposta escritas aqui ficam acima dela, e a barra fica no fim do chat.
    conversa = st.container()
    history = load_chat_history(_memory_key, session_key="cc_chat_history")
    for msg in visible_chat_history(history, "cc_chat_history"):
        with conversa.chat_message(msg["role"]):
            st.markdown(escapar_cifrao(msg["content"]))
            for direc in msg.get("_charts", []) or []:
                try:
                    render_financas_charts([direc], msg.get("_chart_meta", {}))
                except Exception:
                    pass

    typed_input = st.chat_input("Pergunte sobre a sua fatura…", key="cc_chat_input")
    user_input = suggested_input or typed_input
    if not user_input:
        return

    history.append({"role": "user", "content": user_input})
    with conversa.chat_message("user"):
        st.markdown(escapar_cifrao(user_input))

    with conversa.chat_message("assistant"):
        chart_directives: list[dict] = []
        chart_meta: dict = {}
        aviso_ancoragem = ""
        with st.spinner("Analisando a sua fatura…"):
            try:
                context, chart_meta = build_cartao_chat_context(
                    user_question=user_input,
                    resumo=_summary_credit_card(df),
                    categorias=_prepare_category_analysis(df).to_dict("records"),
                    estabelecimentos=_prepare_merchant_analysis(df).to_dict("records"),
                    parcelas=_prepare_installment_analysis(df).to_dict("records"),
                    projecao=_prepare_future_invoice_projection(df).to_dict("records"),
                    nao_consumo=_prepare_non_consumption(df).to_dict("records"),
                    evolucao_mensal=_evolucao_compras_mensal(df),
                    recorrentes=_prepare_recurring_analysis(df).to_dict("records"),
                    # Assinaturas: SEMPRE de todas as faturas (df_all), para a lista
                    # ser completa mesmo com filtro de mês/cartão ativo.
                    assinaturas=_prepare_subscriptions(df_all),
                    filtro_label=filtro_label,
                )
                # Premissa do app: macro e noticiário geral acompanham toda
                # conversa — juro e inflação mudam a leitura do orçamento.
                from core.contexto_mercado import bloco_contexto_mercado

                context = context + "\n\n" + bloco_contexto_mercado()
                resposta_raw = chat_com_cartao(context, history[:-1], user_input)
                resposta, chart_directives = parse_chart_directives(resposta_raw)
                if not chart_directives:
                    chart_directives = infer_cartao_chart_directives(user_input, chart_meta)
                aviso_ancoragem = _aviso_ancoragem(resposta, context, user_input)
            except Exception as exc:
                from core.llm_falha import mensagem_falha_llm
                resposta = None
                falha = mensagem_falha_llm(exc, "chat do cartão de crédito")
        if resposta is None:
            # A falha é aviso, não fala do assistente: gravada, voltava no
            # contexto do turno seguinte como resposta dele (LLM-A11).
            st.warning(falha)
            history.pop()  # pergunta sem resposta não vai ao histórico
            return
        st.markdown(escapar_cifrao(resposta))
        if aviso_ancoragem:
            st.caption(aviso_ancoragem)
        desenhados = 0
        if chart_directives:
            try:
                desenhados = render_financas_charts(chart_directives, chart_meta)
            except Exception as exc:
                falha_de_acao("Não foi possível gerar os gráficos.", exc)

    msg_assistant = {"role": "assistant", "content": resposta}
    if desenhados and chart_directives:
        msg_assistant["_charts"] = chart_directives[:2]
        msg_assistant["_chart_meta"] = chart_meta
    history.append(msg_assistant)
    save_chat_history(_memory_key, history, session_key="cc_chat_history")


# ══════════════════════════════════════════════════════════════════════════════
# RENDER PRINCIPAL
# ══════════════════════════════════════════════════════════════════════════════

def _opcoes_mes(n: int = 12) -> list:
    hoje = _date.today()
    result = []
    for i in range(n):
        m = hoje.month - i
        y = hoje.year
        while m <= 0:
            m += 12
            y -= 1
        result.append({"label": f"{_MESES_PT[m]}/{y}", "ano": y, "mes": m})
    return result


def _indice_periodo_com_dados(opcoes: list[dict], historico: list[dict]) -> int:
    """Retorna o índice do mês mais recente realmente presente no histórico."""
    indices = {
        (int(opcao["ano"]), int(opcao["mes"])): indice
        for indice, opcao in enumerate(opcoes)
    }
    periodos_disponiveis: list[tuple[int, int]] = []
    for item in historico:
        try:
            periodo = (int(item["ano"]), int(item["mes"]))
        except (KeyError, TypeError, ValueError):
            continue
        if periodo in indices:
            periodos_disponiveis.append(periodo)

    if not periodos_disponiveis:
        return 0
    return indices[max(periodos_disponiveis)]


def render() -> None:
    # ── Seletor de mês no header ──────────────────────────────────────────────
    opcoes     = _opcoes_mes(12)
    periodos   = [(o["ano"], o["mes"]) for o in opcoes]
    labels_mes = {(o["ano"], o["mes"]): o["label"] for o in opcoes}
    historico  = get_cashflow_mensal()
    indice_padrao = _indice_periodo_com_dados(opcoes, historico)

    container_pagina(
        "Controle Financeiro",
        "Acompanhe renda, despesas, aportes e saldo mensal em uma única visão.",
        "💰",
        metadados=[("Atualizado", _date.today().strftime("%d/%m/%Y"))],
    )

    with st.container(border=True, key="cf_period_filter"):
        col_contexto, col_mes = st.columns([3, 1], vertical_alignment="center")
        with col_contexto:
            st.markdown("**Período de análise**")
            st.caption("Selecione o mês usado nos indicadores, gráficos e lançamentos.")
        with col_mes:
            st.caption("Mês de referência")
            periodo_selecionado = st.selectbox(
                "Mês",
                periodos,
                index=indice_padrao,
                format_func=lambda periodo: labels_mes[periodo],
                key="cf_periodo_ref",
                label_visibility="collapsed",
            )

    ano_selecionado, mes_selecionado = periodo_selecionado
    sel = next(
        opcao for opcao in opcoes
        if opcao["ano"] == ano_selecionado and opcao["mes"] == mes_selecionado
    )
    d   = get_controle(sel["ano"], sel["mes"])

    periodo_tem_dados = any(
        item.get("ano") == sel["ano"] and item.get("mes") == sel["mes"]
        for item in historico
    )
    if not periodo_tem_dados and d.get("data_source") == "real":
        st.info(
            f"Não há lançamentos liquidados em {sel['label']}. "
            "Os indicadores permanecem zerados até existirem movimentações nesse período."
        )

    # Badge de fonte de dados
    _fonte = d.get("data_source", "mock")
    badge_status(
        "Dados reais"     if _fonte == "real" else
        "Fallback (mock)" if _fonte == "mock_fallback" else "Modo mock",
        "sucesso" if _fonte == "real" else
        "erro"    if _fonte == "mock_fallback" else "alerta",
    )

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Sidebar completo ──────────────────────────────────────────────────────
    _sidebar_render(sel["ano"], sel["mes"])

    # ── Dados compartilhados entre tabs ──────────────────────────────────────
    hist_anual   = get_historico_anual()
    evolucao     = get_evolucao_patrimonial()
    fluxo_inv    = {(f["ano"], f["mes"]): f["aporte"] for f in evolucao.get("fluxo_mensal", [])}

    # Investido no mês selecionado (de transfers para categorias de investimento)
    investido_mes = next(
        (h["investimentos"] for h in historico
         if h["ano"] == sel["ano"] and h["mes"] == sel["mes"]),
        0.0,
    )

    # Gastos com Pagamento de Cartão (apenas lançamentos manuais) — {ano_str: [items]}
    _ano_ref = sel["ano"]
    _anos_hist = hist_anual.get("anos", [_ano_ref])
    gastos_cartao: dict = {"todos": []}
    for _a in _anos_hist:
        _dados_a = get_gastos_cartao_mensal(_a)
        gastos_cartao[str(_a)] = _dados_a
        gastos_cartao["todos"].extend(_dados_a)

    # ── Sub-navegação (persistente entre reruns) ──────────────────────────────
    # Componente compartilhado: mesmo visual das abas de Investimentos, com
    # estado preservado (st.tabs não expõe `key` e voltava para Dashboard quando
    # um filtro interno disparava rerun) e rolagem ao topo na troca de seção —
    # sem ela, Análises e Cartão de Crédito abriam no rodapé, junto do chat.
    # A aba "Orçamento" saiu da navegação a pedido do usuário (30/09/2026).
    # `_tab_orcamento` continua no módulo, sem rota, porque o orçamento em si
    # não foi desligado: `core.alertas` (R1) e o Dashboard Geral seguem lendo
    # os limites, editados em Configurações → Geral desde 31/10/2026.
    _SECOES = ["📊  Dashboard", "📈  Análises", "🧾  Tabelas",
               "📅  A pagar e receber", "💳  Cartão de Crédito",
               "🧮  IPCA Pessoal", "🧺  IPCA Pessoal v2"]
    secao = abas_secao(_SECOES, key="cf_secao_ativa", default=_SECOES[0])

    if secao == _SECOES[1]:
        _tab_analises(d, historico, hist_anual, gastos_cartao, investido_mes,
                      evolucao, sel["ano"], sel["mes"])
    elif secao == _SECOES[2]:
        _render_conciliacao(d)
        _tab_tabelas(d)
    elif secao == _SECOES[3]:
        render_previstos()
    elif secao == _SECOES[4]:
        _tab_cartao(d, sel["ano"], sel["mes"])
    elif secao == _SECOES[5]:
        render_ipca_pessoal(sel["ano"], sel["mes"])
    elif secao == _SECOES[6]:
        render_ipca_pessoal_v2()
    else:
        _tab_dashboard(d, historico, fluxo_inv, investido_mes)
