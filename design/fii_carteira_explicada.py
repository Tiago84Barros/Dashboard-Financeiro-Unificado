"""O porquê de cada fundo da carteira, desenhado para o Streamlit.

Gêmea de ``web/src/telas/fiis/ExplicacaoCarteira.tsx``. As duas só desenham: a
conta e os textos vêm prontos de ``core.fii_lista_explicacao``.
"""
from __future__ import annotations

from html import escape
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from core.fii_lista_explicacao import numero_br

ENTROU, FORA = "Na carteira", "Ficou fora"
_AZUL, _CINZA, _TEXTO = "#4A9EFF", "#9CA3AF", "#CBD5E0"

CSS = """
<style>
.fce { color:var(--app-text);font-size:.88rem;margin-bottom:14px; }
.fce-sub { color:var(--app-muted);font-size:.88rem;margin:0 0 4px; }
.fce p { margin:0; }
.fce .suave { color:var(--app-muted);font-size:.78rem; }
.fce .caixa { background:var(--app-surface);border:1px solid var(--app-border);
              border-radius:10px;padding:14px 16px; }
.fce .passo + .passo { margin-top:12px; }
.fce .linha { display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 12px; }
.fce .trilho { background:var(--app-border);border-radius:5px;height:11px;margin:4px 0; }
.fce .trilho > div { height:11px;border-radius:5px;min-width:4px; }
.fce .grade { display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr));gap:12px; }
.fce .razao { margin-top:10px; }
.fce .regua { position:relative;height:16px;margin:3px 0; }
.fce .regua .fio { position:absolute;left:0;right:0;top:6px;height:4px;border-radius:2px;
                   background:var(--app-border); }
.fce .regua .risco { position:absolute;top:0;width:2px;height:16px;background:var(--app-muted); }
.fce .regua .bola { position:absolute;top:2px;width:12px;height:12px;margin-left:-6px;border-radius:50%;
                    background:var(--app-info);box-shadow:0 0 0 2px var(--app-surface); }
.fce .meses { display:flex;gap:2px;margin:5px 0; }
.fce .meses span { flex:1;height:10px;border-radius:2px;background:var(--app-border); }
.fce .meses span.pago { background:var(--app-info); }
.fce .selo { display:inline-block;background:var(--app-info);color:var(--app-on-accent);
             border-radius:5px;padding:2px 7px;margin:4px 3px 4px 0;font-size:.76rem;font-weight:700; }
.fce .nome { white-space:nowrap;overflow:hidden;text-overflow:ellipsis; }
</style>
"""


def _pct(valor: float | None, casas: int = 1) -> str:
    return "N/D" if valor is None else f"{numero_br(100 * valor, casas)}%"


def _lugar(valor: float) -> str:
    return f"{100 * max(0.0, min(1.0, float(valor))):.1f}%"


def _fundos(n: int) -> str:
    return f"<strong>{n}</strong> {'fundo' if n == 1 else 'fundos'}"


def caminho_html(passos: list[dict[str, Any]]) -> str:
    total = max([p["restam"] for p in passos] + [1])
    itens = []
    for i, p in enumerate(passos):
        saida = (f" <span class='suave'>({p['sairam']} {'saiu' if p['sairam'] == 1 else 'saíram'})</span>"
                 if p["sairam"] else "")
        cor = "var(--app-info)" if i == len(passos) - 1 else "var(--app-subtle)"
        itens.append(
            f"<div class='passo'><div class='linha'><strong>{i + 1}. {escape(p['titulo'])}</strong>"
            f"<span>{_fundos(p['restam'])}{saida}</span></div>"
            f"<div class='trilho'><div style='width:{_lugar(p['restam'] / total)};background:{cor}'></div></div>"
            f"<p class='suave'>{escape(p['texto'])}</p></div>")
    return f"<div class='fce'><div class='caixa'>{''.join(itens)}</div></div>"


def _desenho(razao: dict[str, Any]) -> str:
    posicao = razao["posicao"]
    if posicao is None:
        return ""
    if razao["chave"] == "regularidade":
        pagos = round(12 * posicao)
        return ("<div class='meses'>"
                + "".join(f"<span{' class=pago' if i < pagos else ''}></span>" for i in range(12))
                + "</div>")
    risco = (f"<div class='risco' style='left:{_lugar(razao['marca'])}'></div>"
             if razao["marca"] is not None else "")
    return (f"<div class='regua'><div class='fio'></div>{risco}"
            f"<div class='bola' style='left:{_lugar(posicao)}'></div></div>")


def _cartao(fundo: dict[str, Any]) -> str:
    nome = escape(fundo["nome"] or "")
    razoes = "".join(
        f"<div class='razao'><p class='suave'>{escape(r['rotulo'])}</p>"
        f"<strong>{escape(r['valor'])}</strong>{_desenho(r)}"
        f"<p class='suave'>{escape(r['texto'])}</p></div>" for r in fundo["razoes"])
    return (f"<div class='caixa'><div class='linha'><strong>{fundo['posicao']}. {escape(fundo['ticker'])}</strong>"
            f"<span class='suave'>{escape(fundo['tipo_rotulo'])}</span></div>"
            f"<p class='suave nome' title='{nome}'>{nome}</p>"
            f"<p style='margin-top:6px'>{escape(fundo['resumo'])}</p>{razoes}</div>")


def fundos_html(fundos: list[dict[str, Any]]) -> str:
    return f"<div class='fce'><div class='grade'>{''.join(map(_cartao, fundos))}</div></div>"


def tipos_html(tipos: list[dict[str, Any]]) -> str:
    blocos = "".join(
        f"<div><strong>{escape(t['rotulo'])}:</strong> {t['fundos']} "
        f"{'fundo' if t['fundos'] == 1 else 'fundos'}<div>"
        + "".join(f"<span class='selo'>{escape(tk)}</span>" for tk in t["tickers"]) + "</div>"
        + (f"<p class='suave'>Eles {escape(t['texto'])}.</p>" if t["texto"] else "") + "</div>"
        for t in tipos)
    return f"<div class='fce'><div class='caixa grade'>{blocos}</div></div>"


def quase_html(quase: list[dict[str, Any]]) -> str:
    linhas = "".join(
        f"<p><strong>{escape(q['ticker'])}</strong> <span class='suave'>({escape(q['tipo_rotulo'])}, "
        f"paga {_pct(q['dy_12m'])})</span>: {escape(q['texto'])}</p>" for q in quase)
    return f"<div class='fce'><div class='caixa grade'>{linhas}</div></div>"


def figura_do_mapa(explicacao: dict[str, Any]) -> go.Figure:
    """Dividendo contra preço; o nome de cada fundo aparece na dica do ponto."""
    figura = go.Figure()
    for grupo, cor in ((FORA, _CINZA), (ENTROU, _AZUL)):
        pontos = [p for p in explicacao["mapa"] if p["escolhido"] == (grupo == ENTROU)]
        figura.add_trace(go.Scatter(
            x=[100 * p["pvp"] for p in pontos], y=[100 * p["dy_12m"] for p in pontos],
            customdata=[[p["ticker"], _pct(p["dy_12m"]), numero_br(100 * p["pvp"], 0)] for p in pontos],
            mode="markers", name=grupo,
            marker={"color": cor, "size": 10 if grupo == ENTROU else 8,
                    "opacity": 1 if grupo == ENTROU else .6},
            hovertemplate=("<b>%{customdata[0]}</b><br>Dividendo: %{customdata[1]}<br>"
                           "Preço: R$ %{customdata[2]} por R$ 100<extra></extra>")))
    for campo, rotulo in (("dividendo_limite", "limite"), ("dividendo_comum", "comum")):
        if explicacao[campo] is not None:
            figura.add_hline(y=100 * explicacao[campo], line_dash="dash", line_color=_CINZA, line_width=1,
                             annotation_text=f"{rotulo} {_pct(explicacao[campo])}",
                             annotation_position="top right", annotation_font_color=_TEXTO)
    figura.add_vline(x=100, line_dash="dash", line_color=_CINZA, line_width=1,
                     annotation_text="preço igual ao que tem", annotation_position="top left",
                     annotation_font_color=_TEXTO)
    figura.update_layout(
        height=400, margin={"l": 0, "r": 10, "t": 24, "b": 0},
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font_color=_TEXTO,
        legend={"orientation": "h", "y": -.2},
        xaxis={"title": "Preço para cada R$ 100 que o fundo tem", "tickprefix": "R$ ",
               "rangemode": "tozero", "gridcolor": "#1E2533", "zeroline": False},
        yaxis={"title": "Dividendo em 12 meses", "ticksuffix": "%", "rangemode": "tozero",
               "gridcolor": "#1E2533", "zeroline": False})
    return figura


def _apoio(texto: str) -> None:
    """Texto de apoio legível nos dois temas (o ``st.caption`` some no escuro)."""
    st.markdown(f'<p class="fce-sub">{escape(texto)}</p>', unsafe_allow_html=True)


def mostrar(explicacao: dict[str, Any] | None) -> None:
    """A explicação inteira. Carteira montada antes dela existir não tem o bloco."""
    if not explicacao:
        return
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown("#### O caminho até a carteira")
    _apoio("Quantos fundos restam depois de cada pergunta.")
    st.markdown(caminho_html(explicacao["caminho"]), unsafe_allow_html=True)
    if explicacao["fundos"]:
        st.markdown("#### Por que cada fundo entrou")
        _apoio("A bolinha é o fundo. O traço é a comparação: o dividendo comum entre os que "
               "passaram, ou o preço igual ao que o fundo tem.")
        st.markdown(fundos_html(explicacao["fundos"]), unsafe_allow_html=True)
    if explicacao["mapa"]:
        st.markdown("#### Dividendo e preço lado a lado")
        _apoio(explicacao["como_ler_o_mapa"])
        st.plotly_chart(figura_do_mapa(explicacao), width="stretch", key="fii_estudo_mapa")
    if explicacao["tipos"]:
        st.markdown("#### A mistura de tipos")
        _apoio("Há um máximo por tipo, para não depender de um só.")
        st.markdown(tipos_html(explicacao["tipos"]), unsafe_allow_html=True)
    if explicacao["quase"]:
        st.markdown("#### Quem quase entrou")
        _apoio("Alguns exemplos, com o motivo de cada um. " + explicacao["peneira_rigorosa"])
        st.markdown(quase_html(explicacao["quase"]), unsafe_allow_html=True)
