"""Bloco "Atribuição contra a meta" da aba Histórico (Tema 5 da auditoria).

Só interface: os números vêm de ``core.carteira_atribuicao``; os textos, as
tabelas por classe e os pontos do gráfico, de ``core.investimentos_atribuicao_tela``
(sem Streamlit, a API web lê o mesmo). Aqui ficam o desenho (HTML, Plotly,
``st.*``) e as chamadas de ``aviso_lacuna`` e ``detalhe_tecnico``. Fica logo abaixo
do "Risco da carteira" porque mede a mesma série diária — o risco diz quanto
a carteira oscila; a atribuição diz de onde veio a diferença para a meta.
"""
from __future__ import annotations

import html as _html

import plotly.graph_objects as go
import streamlit as st

from core.carteira_atribuicao import EFEITOS, get_atribuicao_carteira, mes_br
from core.investimentos_atribuicao_tela import (
    AVISO_NAO_CONTIGUO,
    AVISO_SEM_MES,
    NOME_EFEITO,
    TEXTO_INDISPONIVEL,
    TEXTO_MES_INCOMPLETO,
    aviso_indisponivel,
    aviso_mes_incompleto,
    detalhe_metodologia,
    faixa_resumo,
    grafico_meses,
    itens_efeito,
    legenda,
    linhas_classe,
    linhas_mes,
    notas_limitacoes,
    notas_mes,
    titulo_mes,
)
from design.lacunas import aviso_lacuna, detalhe_tecnico

# Cores literais no Plotly (o adaptador de tema troca as do tema escuro).
_COR_EFEITO = {"alocacao": "#4A9EFF", "selecao": "#2ECC9A", "interacao": "#F5A623"}
_COR_EXCESSO = "#E5E7EB"
_COR_NEUTRO = "#9CA3AF"


def _grafico(meses: list[dict]) -> go.Figure:
    # Pontos em fração (núcleo); o eixo do Plotly é em pontos percentuais.
    pontos = grafico_meses(meses)
    x = [p["mes"] for p in pontos]
    fig = go.Figure()
    for e in EFEITOS:
        fig.add_trace(go.Bar(
            x=x, y=[p[e] * 100 for p in pontos],
            name=NOME_EFEITO[e], marker_color=_COR_EFEITO[e],
            hovertemplate="%{x}<br>" + NOME_EFEITO[e] + " %{y:+.2f} p.p.<extra></extra>",
        ))
    fig.add_trace(go.Scatter(
        x=x, y=[p["excesso"] * 100 for p in pontos], name="Excesso sobre a meta",
        mode="markers", marker={"color": _COR_EXCESSO, "size": 11, "symbol": "diamond",
                                "line": {"color": "#111827", "width": 1}},
        hovertemplate="%{x}<br>Excesso %{y:+.2f} p.p.<extra></extra>",
    ))
    fig.update_layout(
        barmode="relative",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 8, "b": 0, "l": 0, "r": 0},
        height=260,
        yaxis={"showgrid": True, "gridcolor": "#1E2533", "ticksuffix": " p.p.",
               "zeroline": True, "zerolinecolor": "#374151"},
        xaxis={"showgrid": False, "type": "category"},
        legend={"orientation": "h", "y": 1.1, "x": 0},
    )
    return fig


def render_atribuicao_carteira() -> None:
    st.markdown("#### Atribuição contra a meta")
    atr = get_atribuicao_carteira()
    if not atr.get("disponivel"):
        aviso_lacuna(aviso_indisponivel(atr),
                     codigo="tela.investimentos.atribuicao_indisponivel")
        st.info(TEXTO_INDISPONIVEL)
        return

    detalhe_tecnico(
        detalhe_metodologia(atr),
        codigo="investimentos.atribuicao.metodologia",
    )
    st.caption(legenda(atr))
    st.markdown(
        "\n".join(f"- **{nome}** — {explica}" for nome, explica in itens_efeito())
    )

    faixa = faixa_resumo(atr)
    acc = atr.get("acumulado") or {}
    if faixa:
        st.markdown(
            '<div style="border-left:3px solid var(--app-primary);background:var(--app-surface);'
            'padding:9px 13px;border-radius:0 8px 8px 0;margin:6px 0 10px;'
            f'font-size:0.80rem;color:var(--app-text);line-height:1.45;">{_html.escape(faixa)}'
            '</div>',
            unsafe_allow_html=True,
        )
        if not atr.get("contiguo"):
            aviso_lacuna(AVISO_NAO_CONTIGUO,
                         codigo="tela.investimentos.atribuicao_meses_nao_contiguos")
        st.plotly_chart(_grafico(atr["meses"]), width="stretch",
                        config={"displayModeBar": False})
        st.markdown("**Acumulado por classe**")
        st.dataframe(linhas_classe(acc["efeitos"]), hide_index=True, width="stretch")
    else:
        aviso_lacuna(AVISO_SEM_MES,
                     codigo="tela.investimentos.atribuicao_sem_mes_completo")
        st.info(TEXTO_INDISPONIVEL)

    st.markdown("**Mês a mês**")
    for m in atr.get("meses") or []:
        rotulo = mes_br(m["mes"])
        if not m["completo"]:
            aviso_lacuna(aviso_mes_incompleto(m),
                         codigo="tela.investimentos.atribuicao_mes_incompleto")
            st.markdown(f"- **{rotulo}** — {TEXTO_MES_INCOMPLETO}")
            continue
        with st.expander(titulo_mes(m)):
            st.dataframe(linhas_mes(m), hide_index=True, width="stretch")
            for nota in notas_mes(m):
                detalhe_tecnico(nota,
                                codigo="investimentos.atribuicao.nota_mensal")

    for n in notas_limitacoes(atr):
        detalhe_tecnico(n, codigo="investimentos.atribuicao.cobertura_limitacoes")
