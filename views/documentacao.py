"""
views/documentação.py
Documentação visual do App 4.

O conteúdo (fluxos, nós, dicionários, ordem das abas) mora em
``core/documentacao_conteudo.py``, lido também pela versão web; aqui fica só o
desenho em Streamlit.

Cria fluxogramas interativos para explicar as partes mais complexas do app:
simulador/criação de portfólio B3, análise de portfólio e
dicionário de indicadores/demonstrações financeiras.
"""
from __future__ import annotations

import html
from collections.abc import Callable

import streamlit as st

# O conteúdo mora em ``core/documentacao_conteudo.py``, sem Streamlit, para a
# API da versão web ler o mesmo texto. Os nomes seguem importáveis daqui.
from core.documentacao_conteudo import (  # noqa: F401
    _FLOW_DETAIL_OVERRIDES,
    _GROUP_ACCENTS,
    ABAS,
    AUTORES,
    DEMONSTRACOES,
    DICIONARIO,
    FLOW_ANALISE_PORTFOLIO,
    FLOW_CONFIGURACOES,
    FLOW_CONTROLE_CNPJ,
    FLOW_CONTROLE_FINANCEIRO,
    FLOW_CRIACAO_PORTFOLIO,
    FLOW_DASHBOARD_GERAL,
    FLOW_EMPRESAS_B3_TELAS,
    FLOW_EMPRESAS_EUA,
    FLOW_INTELIGENCIA_IR,
    FLOW_INVESTIMENTOS,
    FLOW_PORTFOLIO_GLOBAL,
    FLOW_QUALIDADE_DADOS,
    FLOW_SELECAO_FIIS,
    FLOW_SIMULADOR,
    FLOWS,
    INDICADORES,
    INDICADORES_INTRO,
    INDICADORES_TITULO,
    INTRO_FLUXO,
    NOTA_AUTORES,
    VISAO_GERAL,
    FlowNode,
    FlowSpec,
    _flow_sequence,
    _generic_flow_detail,
    _node,
)
from design.componentes import container_pagina, cor_token

_CSS = """
<style>
.doc-intro {
    background: linear-gradient(135deg, color-mix(in srgb, var(--app-primary) 10%, transparent), color-mix(in srgb, var(--app-info) 8%, transparent));
    border: 1px solid color-mix(in srgb, var(--app-primary) 22%, transparent);
    border-radius: 10px;
    padding: 18px 20px;
    margin-bottom: 18px;
}
.doc-intro-title {
    color: var(--app-text);
    font-weight: 850;
    font-size: 1.05rem;
    margin-bottom: 6px;
}
.doc-intro-text {
    color: var(--app-muted);
    font-size: .86rem;
    line-height: 1.55;
}
.doc-flow-shell {
    border: 1px solid var(--app-border);
    background: var(--app-surface);
    border-radius: 10px;
    padding: 14px 14px 4px;
}
.doc-row-label {
    color: var(--app-subtle);
    font-size: .68rem;
    letter-spacing: .12em;
    text-transform: uppercase;
    font-weight: 800;
    margin: 2px 0 7px;
}
.doc-arrow {
    color: var(--app-subtle);
    text-align: center;
    font-weight: 800;
    font-size: 1.15rem;
    margin: 1px 0 5px;
}
.doc-detail {
    background: var(--app-surface);
    border: 1px solid var(--app-border);
    border-radius: 10px;
    padding: 18px 20px;
}
.doc-detail-kicker {
    color: var(--app-primary);
    font-size: .68rem;
    letter-spacing: .12em;
    text-transform: uppercase;
    font-weight: 850;
}
.doc-detail-title {
    color: var(--app-text);
    font-size: 1.25rem;
    font-weight: 900;
    margin: 4px 0 8px;
}
.doc-detail-body {
    color: var(--app-muted);
    line-height: 1.58;
    font-size: .88rem;
}
.doc-chip {
    display: inline-block;
    border: 1px solid var(--app-border);
    background: var(--app-surface-raised);
    color: var(--app-muted);
    border-radius: 999px;
    padding: 3px 9px;
    margin: 4px 5px 0 0;
    font-size: .70rem;
    font-weight: 750;
}
.doc-note {
    color: var(--app-subtle);
    font-size: .75rem;
    margin-top: 10px;
}
.doc-card-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 12px;
    margin-top: 12px;
}
.doc-card {
    border: 1px solid var(--app-border);
    background: var(--app-surface);
    border-radius: 10px;
    padding: 14px 16px;
}
.doc-card-title {
    color: var(--app-text);
    font-weight: 850;
    font-size: .92rem;
    margin-bottom: 5px;
}
.doc-card-text {
    color: var(--app-muted);
    line-height: 1.5;
    font-size: .80rem;
}
.doc-indicator-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(315px, 1fr));
    gap: 14px;
    margin-top: 14px;
}
.doc-indicator-card {
    position: relative;
    overflow: hidden;
    border: 1px solid var(--app-border);
    background: var(--app-surface);
    border-radius: 10px;
    padding: 16px 17px 15px;
    min-height: 270px;
}
.doc-indicator-card::before {
    content: "";
    position: absolute;
    left: 0;
    top: 0;
    bottom: 0;
    width: 4px;
    background: var(--accent, var(--app-primary));
}
.doc-indicator-top {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 10px;
}
.doc-indicator-name {
    color: var(--app-text);
    font-size: 1.08rem;
    font-weight: 900;
    line-height: 1.15;
}
.doc-indicator-group {
    color: var(--accent, var(--app-primary));
    border: 1px solid color-mix(in srgb, var(--accent, var(--app-primary)) 42%, transparent);
    background: color-mix(in srgb, var(--accent, var(--app-primary)) 13%, transparent);
    border-radius: 999px;
    padding: 3px 9px;
    font-size: .64rem;
    font-weight: 850;
    text-transform: uppercase;
    letter-spacing: .08em;
    white-space: nowrap;
}
.doc-field {
    border-top: 1px solid var(--app-border);
    padding-top: 9px;
    margin-top: 9px;
}
.doc-field-label {
    color: var(--app-subtle);
    font-size: .63rem;
    font-weight: 850;
    text-transform: uppercase;
    letter-spacing: .10em;
    margin-bottom: 3px;
}
.doc-field-text {
    color: var(--app-muted);
    font-size: .80rem;
    line-height: 1.48;
}
.doc-author-note {
    color: var(--app-muted);
    font-size: .78rem;
    line-height: 1.5;
    padding: 10px 11px;
    border-radius: 8px;
    background: color-mix(in srgb, var(--app-warning) 7%, transparent);
    border: 1px solid color-mix(in srgb, var(--app-warning) 18%, transparent);
    margin-top: 10px;
}
.doc-statement-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(270px, 1fr));
    gap: 12px;
    margin-top: 12px;
}
.doc-statement-card {
    border: 1px solid var(--app-border);
    background: var(--app-surface);
    border-radius: 10px;
    padding: 15px 16px;
}
.doc-statement-title {
    color: var(--app-text);
    font-weight: 900;
    font-size: .96rem;
    margin-bottom: 9px;
}
.doc-av-shell {
    border: 1px solid var(--app-border);
    background: var(--app-surface);
    border-radius: 10px;
    padding: 16px;
}
.doc-av-flow-title {
    color: var(--app-text);
    font-size: .82rem;
    font-weight: 850;
    text-transform: uppercase;
    letter-spacing: .10em;
    margin-bottom: 12px;
}
.doc-av-arrow {
    color: var(--app-subtle);
    text-align: center;
    font-size: 1.35rem;
    font-weight: 900;
    margin: -2px 0 2px;
}
.doc-av-detail {
    border: 1px solid var(--app-border);
    background:
        linear-gradient(180deg, color-mix(in srgb, var(--app-primary) 7%, transparent), color-mix(in srgb, var(--app-info) 3%, transparent)),
        var(--app-surface);
    border-radius: 10px;
    padding: 18px 20px;
}
.doc-av-kicker {
    color: var(--app-primary);
    font-size: .68rem;
    font-weight: 900;
    letter-spacing: .12em;
    text-transform: uppercase;
    margin-bottom: 3px;
}
.doc-av-title {
    color: var(--app-text);
    font-size: 1.38rem;
    font-weight: 950;
    margin-bottom: 8px;
}
.doc-av-section {
    border-top: 1px solid var(--app-border);
    padding-top: 10px;
    margin-top: 10px;
}
.doc-av-label {
    color: var(--app-subtle);
    font-size: .65rem;
    font-weight: 900;
    letter-spacing: .10em;
    text-transform: uppercase;
    margin-bottom: 4px;
}
.doc-av-text {
    color: var(--app-muted);
    font-size: .86rem;
    line-height: 1.56;
}
.doc-av-impact {
    border: 1px solid color-mix(in srgb, var(--app-info) 22%, transparent);
    background: color-mix(in srgb, var(--app-info) 7%, transparent);
    border-radius: 9px;
    padding: 11px 12px;
    margin-top: 11px;
}
.doc-mini-title {
    color: var(--app-text);
    font-weight: 850;
    font-size: .95rem;
    margin: 18px 0 8px;
}
.stButton > button {
    border-radius: 8px;
    border: 1px solid var(--app-border);
    background: var(--app-surface);
    color: var(--app-text);
    min-height: 54px;
    font-weight: 800;
    white-space: normal;
    line-height: 1.15;
}
.stButton > button:hover {
    border-color: color-mix(in srgb, var(--app-primary) 55%, transparent);
    background: color-mix(in srgb, var(--app-primary) 10%, transparent);
    color: var(--app-text);
}
</style>
"""


def _set_selected(flow_key: str, node_id: str) -> None:
    st.session_state[f"doc_selected_{flow_key}"] = node_id


def _select_fluxograma_documentacao(flow_key: str, node_id: str) -> None:
    st.session_state[f"doc_fluxograma_{flow_key}"] = node_id


def _render_flow(flow: FlowSpec) -> None:
    st.markdown(
        f"""
        <div class="doc-intro">
            <div class="doc-intro-title">{html.escape(flow.title)}</div>
            <div class="doc-intro-text">
                {html.escape(flow.subtitle)}
                {html.escape(INTRO_FLUXO)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    sequence = _flow_sequence(flow)
    selected_key = f"doc_fluxograma_{flow.key}"
    if selected_key not in st.session_state:
        st.session_state[selected_key] = flow.default

    col_fluxo, col_detalhe = st.columns([1.05, 1.45], gap="large")
    with col_fluxo:
        st.markdown(
            '<div class="doc-av-shell"><div class="doc-av-flow-title">Sequência do fluxo</div>',
            unsafe_allow_html=True,
        )
        for idx, (node_id, label) in enumerate(sequence):
            node = flow.nodes[node_id]
            selected = st.session_state[selected_key] == node_id
            button_label = f"{node.layer}: {label}"
            st.button(
                button_label,
                key=f"doc_fluxo_{flow.key}_{node_id}",
                width="stretch",
                type="primary" if selected else "secondary",
                on_click=_select_fluxograma_documentacao,
                args=(flow.key, node_id),
            )
            if idx < len(sequence) - 1:
                st.markdown('<div class="doc-av-arrow">↓</div>', unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

    node = flow.nodes.get(st.session_state[selected_key], flow.nodes[flow.default])
    etapa = _generic_flow_detail(flow, node)
    with col_detalhe:
        st.markdown(
            f"""
            <div class="doc-av-detail">
                <div class="doc-av-kicker">Etapa selecionada</div>
                <div class="doc-av-title">{html.escape(etapa["titulo"])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        _render_av_field("Objetivo", etapa["objetivo"])
        _render_av_field("Dados utilizados", etapa["dados"])

        st.markdown('<div class="doc-av-section"><div class="doc-av-label">Fórmula matemática ou regra de cálculo</div></div>', unsafe_allow_html=True)
        st.code(etapa["formula"], language="text")

        st.markdown('<div class="doc-av-section"><div class="doc-av-label">Exemplo numérico simplificado</div></div>', unsafe_allow_html=True)
        st.code(etapa["exemplo"], language="text")

        _render_av_field("Interpretação", etapa["interpretacao"])
        st.markdown(
            f"""
            <div class="doc-av-impact">
                <div class="doc-av-label">Impacto no fluxo</div>
                <div class="doc-av-text">{html.escape(etapa["impacto"])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.warning(etapa["limitacao"])
        if flow.notes:
            for note in flow.notes:
                st.caption(note)


def _render_node_detail(node: FlowNode) -> None:
    chips = "".join(f'<span class="doc-chip">{html.escape(item)}</span>' for item in node.contains)
    st.markdown(
        f"""
        <div class="doc-detail">
            <div class="doc-detail-kicker">{html.escape(node.layer)}</div>
            <div class="doc-detail-title">{html.escape(node.title)}</div>
            <div class="doc-detail-body">{html.escape(node.summary)}</div>
            <div style="margin-top:12px;">{chips}</div>
            <div class="doc-mini-title">Por que importa</div>
            <div class="doc-detail-body">{html.escape(node.why)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_av_field(label: str, text: str) -> None:
    st.markdown(
        f"""
        <div class="doc-av-section">
            <div class="doc-av-label">{html.escape(label)}</div>
            <div class="doc-av-text">{html.escape(text)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


_ALTURA_VISAO_GERAL = 900


def _render_visao_geral() -> None:
    """O diagrama de como o app inteiro se encaixa, num iframe com o tema do app.

    Os fluxogramas das outras abas explicam cada tela por dentro; este mostra
    de onde o dado vem, onde mora, que tela lê o quê e as regras que valem
    para todas. A página está em ``docs/visao_geral/como_funciona.html``.
    """
    import streamlit.components.v1 as components

    from design.theme_selector import tema_pintado
    from design.visao_geral_app import pagina_html

    components.html(pagina_html(tema_pintado()), height=_ALTURA_VISAO_GERAL,
                    scrolling=True)


def _render_indicadores() -> None:
    st.markdown(
        f"""
        <div class="doc-intro">
            <div class="doc-intro-title">{html.escape(INDICADORES_TITULO)}</div>
            <div class="doc-intro-text">
                {html.escape(INDICADORES_INTRO)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="doc-mini-title">Indicadores usados no score e nas análises</div>', unsafe_allow_html=True)
    grupos = ["Todos"] + sorted({item["Grupo"] for item in INDICADORES})
    grupo = st.radio(
        "Grupo",
        grupos,
        index=0,
        horizontal=True,
        label_visibility="collapsed",
        key="doc_indicadores_grupo",
    )
    indicadores = [
        item for item in INDICADORES
        if grupo == "Todos" or item["Grupo"] == grupo
    ]

    indicador_cards = []
    for item in indicadores:
        # Roxo de Valuation nao tem token; os outros quatro sao a paleta
        # canonica e `cor_token` os troca pelo tom do tema em vigor.
        accent = cor_token(_GROUP_ACCENTS.get(item["Grupo"], "#00C896"))
        indicador_cards.append(
            f'<div class="doc-indicator-card" style="--accent:{accent};">'
            '<div class="doc-indicator-top">'
            f'<div class="doc-indicator-name">{html.escape(item["Indicador"])}</div>'
            f'<div class="doc-indicator-group">{html.escape(item["Grupo"])}</div>'
            '</div>'
            '<div class="doc-field">'
            '<div class="doc-field-label">O que mede</div>'
            f'<div class="doc-field-text">{html.escape(item["O que mede"])}</div>'
            '</div>'
            '<div class="doc-field">'
            '<div class="doc-field-label">Importância na análise</div>'
            f'<div class="doc-field-text">{html.escape(item["Importância"])}</div>'
            '</div>'
            '<div class="doc-field">'
            '<div class="doc-field-label">Como interpretar</div>'
            f'<div class="doc-field-text">{html.escape(item["Leitura"])}</div>'
            '</div>'
            f'<div class="doc-author-note">{html.escape(item["Autores"])}</div>'
            '</div>'
        )
    st.markdown(
        f'<div class="doc-indicator-grid">{"".join(indicador_cards)}</div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="doc-mini-title">Demonstrações financeiras e bases auxiliares</div>', unsafe_allow_html=True)
    demonstracao_cards = []
    for item in DEMONSTRACOES:
        demonstracao_cards.append(
            '<div class="doc-statement-card">'
            f'<div class="doc-statement-title">{html.escape(item["Demonstração"])}</div>'
            '<div class="doc-field">'
            '<div class="doc-field-label">Componentes</div>'
            f'<div class="doc-field-text">{html.escape(item["Componentes"])}</div>'
            '</div>'
            '<div class="doc-field">'
            '<div class="doc-field-label">Importância</div>'
            f'<div class="doc-field-text">{html.escape(item["Importância"])}</div>'
            '</div>'
            '<div class="doc-field">'
            '<div class="doc-field-label">Cuidados</div>'
            f'<div class="doc-field-text">{html.escape(item["Cuidados"])}</div>'
            '</div>'
            '</div>'
        )
    st.markdown(
        f'<div class="doc-statement-grid">{"".join(demonstracao_cards)}</div>',
        unsafe_allow_html=True,
    )

    cards = []
    for autor, texto in AUTORES:
        cards.append(
            '<div class="doc-card">'
            f'<div class="doc-card-title">{html.escape(autor)}</div>'
            f'<div class="doc-card-text">{html.escape(texto)}</div>'
            '</div>'
        )
    st.markdown(
        '<div class="doc-mini-title">Como os autores entram na leitura</div>'
        f'<div class="doc-card-grid">{"".join(cards)}</div>'
        f'<div class="doc-note">{html.escape(NOTA_AUTORES)}</div>',
        unsafe_allow_html=True,
    )


def render() -> None:
    """Tela avulsa, com cabeçalho próprio.

    Desde 24/09/2026 a Documentação não é mais rota da sidebar: mora como aba
    de Configurações, que chama ``render_corpo()`` direto -- o cabeçalho da
    página repetiria o título da aba logo abaixo dela.
    """
    container_pagina(
        "Documentação",
        "Fluxogramas clicáveis e explicações para entender as partes complexas do App 4.",
        "📚",
    )
    render_corpo()


def render_corpo() -> None:
    """CSS e abas da documentação, sem o cabeçalho da página."""
    st.markdown(_CSS, unsafe_allow_html=True)

    # Visão geral primeiro (o app inteiro num diagrama), depois as telas na
    # ordem do menu lateral; Qualidade dos dados e Indicadores são transversais.
    # Rótulo e fluxo em listas paralelas, conferidas pelo tamanho: a versão
    # numerada à mão (``with tabs[7]``) desalinhava rótulo e conteúdo a cada aba
    # que entrava no meio. ``tab_labels`` continua sendo uma lista de textos
    # porque o Mapa do App é conferido contra ela
    # (``tests/test_configuracoes_sincronizadas.py``).
    tab_labels = [
        "Visão geral do app",
        "Dashboard Geral",
        "Controle financeiro",
        "Controle CNPJ",
        "Carteira atual",
        "Inteligência e IR",
        "Empresas e Carteira 20 (B3)",
        "Criação de portfólio (B3)",
        "Simulação (B3)",
        "Avaliação de portfólio (B3)",
        "Empresas Americanas",
        "Seleção de FIIs",
        "Portfólio Global",
        "Qualidade dos dados",
        "Configurações",
        "Indicadores",
    ]
    # Cada aba tem um fluxo ou uma função que a desenha.
    fluxos: list[FlowSpec | Callable[[], None]] = [
        _render_visao_geral,
        FLOW_DASHBOARD_GERAL,
        FLOW_CONTROLE_FINANCEIRO,
        FLOW_CONTROLE_CNPJ,
        FLOW_INVESTIMENTOS,
        FLOW_INTELIGENCIA_IR,
        FLOW_EMPRESAS_B3_TELAS,
        FLOW_CRIACAO_PORTFOLIO,
        FLOW_SIMULADOR,
        FLOW_ANALISE_PORTFOLIO,
        FLOW_EMPRESAS_EUA,
        FLOW_SELECAO_FIIS,
        FLOW_PORTFOLIO_GLOBAL,
        FLOW_QUALIDADE_DADOS,
        FLOW_CONFIGURACOES,
        _render_indicadores,
    ]
    assert len(fluxos) == len(tab_labels), "documentação: aba sem fluxo ou fluxo sem aba"
    # A versão web lê ``ABAS`` do core: as duas telas têm de abrir as mesmas
    # abas, na mesma ordem e com o mesmo conteúdo.
    assert tab_labels == [rotulo for rotulo, _ in ABAS], "documentação: abas fora de ABAS"
    assert all(
        f is c if isinstance(c, FlowSpec) else not isinstance(f, FlowSpec)
        for f, (_, c) in zip(fluxos, ABAS)
    ), "documentação: conteúdo fora de ABAS"
    tabs = st.tabs(tab_labels)
    for tab, flow in zip(tabs, fluxos):
        with tab:
            if isinstance(flow, FlowSpec):
                _render_flow(flow)
            else:
                flow()
