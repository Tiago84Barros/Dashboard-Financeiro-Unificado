"""Bloco "Risco da carteira" da aba Histórico (INV-A4).

Só interface: a série e as métricas vêm de ``core.carteira_risco``; os textos
e os dados dos cards, de ``core.investimentos_risco_tela`` (sem Streamlit, a
API web lê o mesmo). Aqui ficam o desenho (HTML, Plotly, ``st.*``) e as
chamadas de ``aviso_lacuna`` e ``detalhe_tecnico``. Módulo à
parte para não importar de ``views.investimentos`` (import circular) e para
não engordar um arquivo de 4.600 linhas com mais um bloco.

Quem lê a tela não precisa saber o que é TWR, VaR, Sharpe ou beta: cada card
diz em palavras simples o que mede, e "Como ler estes números" explica cada
um com os valores da própria carteira. As fórmulas vão para o detalhe técnico.
"""
from __future__ import annotations

import html as _html

import plotly.graph_objects as go
import streamlit as st

import core.investimentos_risco_tela as _nucleo
from core.carteira_risco import get_risco_carteira
from core.investimentos_risco_tela import (
    DETALHE_FORMULAS,
    LEGENDA,
    TEXTO_INDISPONIVEL,
    aviso_cobertura_parcial,
    aviso_indisponivel,
    aviso_var,
    avisos_excluidos,
    cartoes_dados,
    detalhe_amostras,
    detalhe_serie_cobertura,
    leitura_beta,
    leitura_sharpe,
    notas_o_que_entra,
    tom_alerta,
)
from design.lacunas import aviso_lacuna, detalhe_tecnico

# Cores literais no Plotly (o adaptador de tema troca as do tema escuro); no
# HTML, só tokens — o tema claro só alcança o que passa por token.
_COR_LINHA = "#4A9EFF"
_COR_QUEDA = "#FC5C7D"
_COR_NEUTRO = "#9CA3AF"


# Nomes antigos, que os testes da view ainda usam.
_leitura_sharpe = leitura_sharpe
_leitura_beta = leitura_beta

# Tom do núcleo → cor do tema (só tokens no HTML).
_COR_TOM = {
    "texto": "var(--app-text)",
    "positivo": "var(--app-primary)",
    "negativo": "var(--app-danger)",
    "alerta": "var(--app-warning)",
    "info": "var(--app-info)",
}


def _card(titulo: str, valor: str, sub: str, cor: str = "var(--app-text)") -> str:
    return (
        f'<div style="background:var(--app-surface);border:1px solid var(--app-border);'
        f'border-radius:10px;padding:14px 14px 11px;height:100%;">'
        f'<div style="font-size:0.58rem;font-weight:800;text-transform:uppercase;'
        f'letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">{titulo}</div>'
        f'<div style="font-size:1.35rem;font-weight:800;color:{cor};'
        f'letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">{valor}</div>'
        f'<div style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">{sub}</div>'
        f'</div>'
    )


def _faixa(cor: str, texto: str) -> str:
    return (
        f'<div style="border-left:3px solid {cor};background:var(--app-surface);'
        f'padding:9px 13px;border-radius:0 8px 8px 0;margin:6px 0 10px;'
        f'font-size:0.80rem;color:var(--app-text);line-height:1.45;">{texto}</div>'
    )


def cartoes(risco: dict) -> list[str]:
    """Os seis cards em HTML, a partir de ``cartoes_dados`` do núcleo."""
    return [_card(d["titulo"], d["valor"], d["detalhe"], _COR_TOM[d["tom"]])
            for d in cartoes_dados(risco)]


def explicacoes(risco: dict) -> list[tuple[str, str]]:
    """Markdown pronto para ``st.markdown``: todo "R$" sai escapado."""
    return _nucleo.explicacoes(risco, escapar=True)


def _grafico(serie: list[dict]) -> go.Figure:
    datas = [s["data"] for s in serie]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=datas, y=[(s["indice"] - 1.0) * 100 for s in serie], name="TWR acumulado",
        mode="lines", line={"color": _COR_LINHA, "width": 2},
        hovertemplate="%{x|%d/%m/%Y}<br>TWR %{y:.2f}%<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=datas, y=[-s["drawdown"] * 100 for s in serie], name="Queda desde o pico",
        mode="lines", fill="tozeroy", line={"color": _COR_QUEDA, "width": 1},
        fillcolor="rgba(252,92,125,0.18)",
        hovertemplate="%{x|%d/%m/%Y}<br>Queda %{y:.2f}%<extra></extra>",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=_COR_NEUTRO,
        margin={"t": 8, "b": 0, "l": 0, "r": 0},
        height=260,
        yaxis={"showgrid": True, "gridcolor": "#1E2533", "ticksuffix": "%"},
        xaxis={"showgrid": False},
        legend={"orientation": "h", "y": 1.08, "x": 0},
    )
    return fig


def render_risco_carteira() -> None:
    st.markdown("#### Risco da carteira")
    risco = get_risco_carteira()
    if not risco.get("disponivel"):
        aviso_lacuna(aviso_indisponivel(risco),
                     codigo="tela.investimentos.risco_indisponivel")
        st.info(TEXTO_INDISPONIVEL)
        return

    detalhe_tecnico(
        detalhe_serie_cobertura(risco),
        codigo="investimentos.risco.serie_cobertura",
    )
    if (texto := aviso_cobertura_parcial(risco)) is not None:
        aviso_lacuna(texto, codigo="tela.investimentos.risco_cobertura_parcial")
    st.caption(LEGENDA)

    alerta = risco.get("alerta") or {}
    cor_alerta = _COR_TOM[tom_alerta(alerta.get("nivel"))]
    st.markdown(_faixa(cor_alerta, _html.escape(alerta.get("texto") or "")),
                unsafe_allow_html=True)

    if (texto := aviso_var(risco)) is not None:
        aviso_lacuna(texto, codigo="tela.investimentos.risco_var_amostra_curta")
    detalhe_tecnico(detalhe_amostras(risco), codigo="investimentos.risco.amostras")
    detalhe_tecnico(DETALHE_FORMULAS, codigo="investimentos.risco.formulas")
    cards = cartoes(risco)
    for linha in (cards[:3], cards[3:]):
        cols = st.columns(3)
        for col, html_card in zip(cols, linha):
            col.markdown(html_card, unsafe_allow_html=True)
        st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)

    with st.expander("📖 Como ler estes números, com os valores da sua carteira"):
        for titulo, texto in explicacoes(risco):
            st.markdown(f"**{titulo}**  \n{texto}")

    serie = risco.get("serie") or []
    if serie:
        st.plotly_chart(_grafico(serie), width="stretch",
                        config={"displayModeBar": False})

    for texto, ticker in avisos_excluidos(risco):
        aviso_lacuna(texto, codigo="tela.investimentos.risco_ativo_fora_da_serie",
                     entidade=ticker)
    for n in notas_o_que_entra(risco):
        detalhe_tecnico(n, codigo="investimentos.risco.o_que_entra")
