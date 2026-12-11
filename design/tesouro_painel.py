"""
design/tesouro_painel.py — a sub-aba "Tesouro" como resposta, não como planilha.

A tela antiga empilhava oito KPIs e dois cards por título em duas linguagens
visuais, e quem lia terminava sem resposta para a única pergunta que importa:
*levo este título até o vencimento ou vendo antes, pela marcação?* Este módulo
monta a resposta em faixas, na ordem em que ela se lê:

1. **o veredito da carteira** — "leve até o vencimento" ou "vale vender X";
2. **o veredito por título** — com o motivo numa frase, que já traz a taxa
   de indiferença e a melhor oferta do dia;
3. **o que cada título entrega** — carregar até o fim × vender hoje;
4. **um gráfico por título** — para onde o papel vai se for carregado até
   o fim, e quanto a marcação já oscilou nele.

Toda função é pura e devolve HTML ou uma figura: o que a tela promete se
verifica sem subir o Streamlit e sem tocar o banco. Cor sempre por token
``var(--app-*)`` — a paleta clara redefine os mesmos nomes e a tela acompanha
os dois temas sozinha. As figuras saem na paleta escura de propósito:
``design/tema_canvas.clarear_figura`` converte a moldura quando o tema é claro,
e passar tema explícito aqui desligaria esse adaptador.
"""
from __future__ import annotations

import html
from datetime import date

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core import investimentos_tesouro_painel_tela as _nucleo
from core.tesouro_venda import (
    LEVAR,
    SEM_RESPOSTA,
    VENDER,
    LeituraVenda,
)

# A moldura (fundo, grade, eixo, fonte) é convertida pelo adaptador de tema.
# Cor de série, não: foi medido que `design.tema_canvas.clarear_figura` devolve
# `marker.color` e `line.color` intactos. Então a paleta das figuras é escolhida
# para servir aos DOIS temas — contraste de pelo menos 3:1 tanto sobre o fundo
# escuro (#0E1117) quanto sobre o branco. O amarelo da paleta do app (#F6C90E,
# 1,58:1 no claro) e o cinza tênue de antes não passavam nesse critério.
_GRAFICO_NEUTRO = "#9CA3AF"
_GRAFICO_GRADE = "#1E2533"
_GRAFICO_LINHA_ZERO = "#7C879B"

#: As três barras de "levar até o fim × vender hoje".
_FIG_INVESTIDO = "#8792A6"
_FIG_VENDER = "#3B82F6"
_FIG_VENCIMENTO = "#0D9488"

#: A linha de referência do gráfico por título: o que a posição valeria pela
#: taxa contratada, sem oscilação de mercado.
_FIG_CURVA = "#8792A6"

#: Tom do veredito. Levar é o desfecho calmo (a taxa contratada segue
#: valendo); vender é o que pede ação, por isso o tom de destaque.
_TOM = {
    LEVAR: "var(--app-primary, #00C896)",
    VENDER: "var(--app-warning, #F6C90E)",
    SEM_RESPOSTA: "var(--app-subtle, #6B7280)",
}

_ICONE = _nucleo.ICONE

TD_CSS = """
<style>
.td-estado { display: flex; flex-wrap: wrap; align-items: center; gap: 7px;
    margin: 2px 0 10px; }
.td-chip {
    --td-tom: var(--app-muted, #8A99AE);
    display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 10px;
    border: 1px solid color-mix(in srgb, var(--td-tom) 30%, transparent);
    border-radius: 999px;
    background: color-mix(in srgb, var(--td-tom) 10%, transparent);
    color: var(--app-text, #E2E8F0);
    font-size: .66rem; font-weight: 700; white-space: nowrap;
}
.td-chip b { color: var(--td-tom); font-weight: 820; }
.td-hero {
    --td-tom: var(--app-primary, #00C896);
    margin: 0 0 14px; padding: 20px 24px;
    border: 1px solid var(--app-border, rgba(148,163,184,.14));
    border-left: 3px solid var(--td-tom);
    border-radius: 14px;
    background: linear-gradient(135deg,
        color-mix(in srgb, var(--td-tom) 10%, transparent),
        var(--app-surface-raised, #171D2B) 58%);
}
.td-hero-rotulo {
    color: var(--app-muted, #8A99AE);
    font-size: .64rem; font-weight: 700; letter-spacing: .09em;
    text-transform: uppercase;
}
.td-hero-valor {
    margin: 6px 0 6px;
    color: var(--td-tom);
    font-size: 1.7rem; font-weight: 860; line-height: 1.15;
}
.td-hero-frase {
    color: var(--app-text, #E2E8F0);
    font-size: .82rem; line-height: 1.5; max-width: 72ch;
}
.td-faixa {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 10px; margin: 16px 0 0;
}
.td-kpi {
    padding: 12px 14px;
    border: 1px solid var(--app-border, rgba(148,163,184,.14));
    border-radius: 11px;
    background: var(--app-surface, #121725);
}
.td-kpi-rotulo {
    color: var(--app-muted, #8A99AE);
    font-size: .6rem; font-weight: 700; letter-spacing: .07em;
    text-transform: uppercase;
}
.td-kpi-valor {
    margin-top: 3px;
    color: var(--app-text, #E2E8F0);
    font-size: 1.15rem; font-weight: 820;
    font-variant-numeric: tabular-nums;
}
.td-kpi-nota {
    margin-top: 2px;
    color: var(--app-subtle, #6B7280);
    font-size: .66rem; line-height: 1.35;
}
.td-cards {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(330px, 1fr));
    gap: 12px; margin: 6px 0 2px;
}
.td-card {
    --td-tom: var(--app-info, #4A9EFF);
    display: flex; flex-direction: column; gap: 9px;
    padding: 15px 17px;
    border: 1px solid var(--app-border, rgba(148,163,184,.14));
    border-top: 2px solid var(--td-tom);
    border-radius: 13px;
    background: var(--app-surface-raised, #171D2B);
}
.td-card-topo {
    display: flex; align-items: baseline; justify-content: space-between;
    gap: 10px;
}
.td-card-nome {
    color: var(--app-text, #E2E8F0);
    font-size: .95rem; font-weight: 800; line-height: 1.25;
}
.td-card-venc {
    color: var(--app-subtle, #6B7280);
    font-size: .64rem; font-weight: 700; white-space: nowrap;
}
.td-selo {
    display: inline-flex; align-items: center; gap: 6px;
    align-self: flex-start; padding: 3px 10px;
    border: 1px solid color-mix(in srgb, var(--td-tom) 38%, transparent);
    border-radius: 999px;
    background: color-mix(in srgb, var(--td-tom) 13%, transparent);
    color: var(--td-tom);
    font-size: .66rem; font-weight: 800;
}
.td-grade {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px 14px;
    padding: 9px 0 1px;
    border-top: 1px solid var(--app-border, rgba(148,163,184,.14));
}
.td-celula-rotulo {
    color: var(--app-muted, #8A99AE);
    font-size: .58rem; font-weight: 700; letter-spacing: .06em;
    text-transform: uppercase;
}
.td-celula-valor {
    color: var(--app-text, #E2E8F0);
    font-size: .92rem; font-weight: 800;
    font-variant-numeric: tabular-nums;
}
.td-celula-nota {
    color: var(--app-subtle, #6B7280);
    font-size: .62rem; line-height: 1.3;
}
.td-regra {
    padding: 9px 12px;
    border-left: 2px solid var(--td-tom);
    border-radius: 0 8px 8px 0;
    background: color-mix(in srgb, var(--td-tom) 8%, transparent);
    color: var(--app-text, #E2E8F0);
    font-size: .74rem; line-height: 1.45;
}
.td-regra b { color: var(--td-tom); font-weight: 840; }
/* Nome do título acima do gráfico dele. Com um gráfico por papel, sem esta
   etiqueta a sequência vira uma pilha de curvas sem dono. */
.td-grafico-nome {
    margin: 14px 0 -8px; padding-left: 2px;
    color: var(--app-text, #E2E8F0);
    font-size: .92rem; font-weight: 800; letter-spacing: .01em;
}
.td-grafico-prazo {
    color: var(--app-muted, #8A99AE);
    font-size: .78rem; font-weight: 600;
}
</style>
"""


# ─────────────────────────────────────────────────────────────────────────────
# Formatação
# ─────────────────────────────────────────────────────────────────────────────

#: Os números e textos moram em ``core.investimentos_tesouro_painel_tela``; a
#: tela web lê os mesmos. Aqui fica só a tradução para HTML e plotly.
_reais = _nucleo.reais
_rotulo_curto = _nucleo.rotulo_curto
rotulos_escolha = _nucleo.rotulos_escolha

#: Tom do chip de procedência, pelo nome que o núcleo dá a ele.
_TOM_CHIP = {
    "primario": "var(--app-primary, #00C896)",
    "alerta": "var(--app-warning, #F6C90E)",
    "sutil": "var(--app-subtle, #6B7280)",
    "info": "var(--app-info, #4A9EFF)",
}


def _esc(texto) -> str:
    return html.escape(str(texto or ""))


# ─────────────────────────────────────────────────────────────────────────────
# Faixa 1 — procedência e resposta direta
# ─────────────────────────────────────────────────────────────────────────────

def estado_html(*, data_curva: date | None, data_extrato: date | None,
                hoje: date, dias_curva_velha: int = 5,
                data_movimentacao: date | None = None) -> str:
    """Chips de procedência: de que dia é o preço e de que dia é a posição.

    O conteúdo de cada chip vem de ``chips_estado`` do núcleo, que explica por
    que as duas datas são diferentes.
    """
    chips = _nucleo.chips_estado(
        data_curva=data_curva, data_extrato=data_extrato, hoje=hoje,
        dias_curva_velha=dias_curva_velha, data_movimentacao=data_movimentacao)
    corpo = "".join(
        f'<span class="td-chip" style="--td-tom: {_TOM_CHIP[c["tom"]]};">'
        f'{_esc(c["antes"])}<b>{_esc(c["negrito"])}</b>{_esc(c["depois"])}</span>'
        for c in chips)
    return f'<div class="td-estado">{corpo}</div>'


def hero_html(resumo: dict, *, veredito: str, manchete: str, frase: str) -> str:
    """A resposta da sub-aba: levar até o vencimento ou vender antes.

    A manchete é o veredito, não um número. O ágio em reais existe, mas sozinho
    ele não responde nada — R$ 1.000 de ágio que não paga a troca continua
    sendo motivo para carregar. Os números ficam na faixa de baixo, como prova.
    """
    tom = _TOM.get(veredito, _TOM[SEM_RESPOSTA])
    return "".join([
        f'<div class="td-hero" style="--td-tom: {tom};">',
        f'<div class="td-hero-rotulo">{_esc(_nucleo.PERGUNTA)}</div>',
        f'<div class="td-hero-valor">{_esc(manchete)}</div>',
        f'<div class="td-hero-frase">{_esc(frase)}</div>',
        _faixa_kpis_html(resumo),
        "</div>",
    ])


def _faixa_kpis_html(resumo: dict) -> str:
    blocos = "".join(
        f'<div class="td-kpi"><div class="td-kpi-rotulo">{_esc(k["rotulo"])}</div>'
        f'<div class="td-kpi-valor">{k["valor"]}</div>'
        f'<div class="td-kpi-nota">{_esc(k["nota"])}</div></div>'
        for k in _nucleo.kpis_hero(resumo))
    return f'<div class="td-faixa">{blocos}</div>'


# ─────────────────────────────────────────────────────────────────────────────
# Faixa 3 — veredito por título
# ─────────────────────────────────────────────────────────────────────────────

def card_html(leitura: LeituraVenda) -> str:
    """Um título: o veredito, o motivo em uma frase e os dois valores.

    O motivo já carrega a taxa de indiferença e a melhor oferta do dia — a
    régua que decide. Faixa de marcação, histórico de oscilação e comparação
    com alternativa escolhida à mão saíram: nenhum deles muda a resposta.
    """
    card = _nucleo.card_titulo(leitura)
    grade = "".join(
        f'<div><div class="td-celula-rotulo">{_esc(c["rotulo"])}</div>'
        f'<div class="td-celula-valor">{c["valor"]}</div>'
        f'<div class="td-celula-nota">{_esc(c["nota"])}</div></div>'
        for c in card["celulas"])
    return "".join([
        f'<article class="td-card" style="--td-tom: {_TOM[card["veredito"]]};">',
        '<div class="td-card-topo">'
        f'<span class="td-card-nome">{_esc(card["titulo"])}</span>'
        f'<span class="td-card-venc">{_esc(card["vencimento"])}</span></div>',
        f'<span class="td-selo">{card["icone"]} {_esc(card["selo"])}</span>',
        f'<div class="td-regra">{_esc(card["motivo"])}</div>',
        f'<div class="td-grade">{grade}</div>',
        "</article>",
    ])


def cards_html(leituras) -> str:
    """Grade CSS com um card por título.

    Grade, e não ``st.columns``: coluna empilha na própria altura e a fileira
    sai desencontrada quando um card tem motivo mais longo que o vizinho.
    """
    corpo = "".join(card_html(leitura) for leitura in leituras)
    return f'<div class="td-cards">{corpo}</div>'


# ─────────────────────────────────────────────────────────────────────────────
# Figuras
# ─────────────────────────────────────────────────────────────────────────────

def fig_carregar_vs_vender(leituras) -> go.Figure:
    """Barras horizontais: investido × líquido hoje × líquido no vencimento.

    Horizontal porque nome de título não cabe no eixo x sem girar o rótulo, e
    as três barras na mesma linha deixam ler de uma vez o que o pedido pede:
    quanto cada título entrega se for até o fim, e quanto entregaria se fosse
    vendido hoje.

    Título sem projeção entra com ``None`` na terceira barra — barra ausente é
    lacuna visível; barra em zero seria afirmação falsa.
    """
    linhas = _nucleo.barras(leituras)
    nomes = [linha["nome"] for linha in linhas]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Investido", y=nomes, x=[linha["investido"] for linha in linhas],
        orientation="h", marker_color=_FIG_INVESTIDO,
        hovertemplate="<b>%{y}</b><br>Investido: R$ %{x:,.2f}<extra></extra>"))
    fig.add_trace(go.Bar(
        name="Líquido se vender hoje", y=nomes,
        x=[linha["liquido_hoje"] for linha in linhas], orientation="h",
        marker_color=_FIG_VENDER,
        hovertemplate="<b>%{y}</b><br>Vendendo hoje: R$ %{x:,.2f}<extra></extra>"))
    fig.add_trace(go.Bar(
        name="Líquido no vencimento", y=nomes,
        x=[linha["liquido_vencimento"] for linha in linhas], orientation="h",
        marker_color=_FIG_VENCIMENTO,
        # O rótulo existe porque a escala é compartilhada: ao lado de uma
        # posição de R$ 93 mil, uma de R$ 2,4 mil vira traço e some. O número
        # impresso devolve a leitura ao título pequeno sem distorcer o eixo.
        text=[linha["texto_vencimento"] for linha in linhas],
        textposition="outside", cliponaxis=False,
        textfont={"size": 10, "color": _GRAFICO_NEUTRO},
        hovertemplate="<b>%{y}</b><br>No vencimento: R$ %{x:,.2f}<extra></extra>"))
    fig.update_layout(
        barmode="group", bargap=0.28,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color=_GRAFICO_NEUTRO,
        legend={"orientation": "h", "y": -0.14, "x": 0,
                "font": {"size": 11}, "bgcolor": "rgba(0,0,0,0)"},
        margin={"t": 10, "b": 10, "l": 0, "r": 90},
        height=max(240, 62 * len(nomes) + 90),
        xaxis={"showgrid": True, "gridcolor": _GRAFICO_GRADE,
               "tickformat": ",.0f", "tickprefix": "R$ "},
        yaxis={"showgrid": False, "automargin": True},
    )
    return fig


def nome_grafico_html(leitura: LeituraVenda) -> str:
    """A etiqueta do título acima do gráfico dele, com o vencimento ao lado.

    Vive aqui, e não na view, porque é apresentação: a view passou a desenhar
    um gráfico por papel e precisa dizer de quem é cada um sem montar HTML.
    """
    prazo = _nucleo.prazo_grafico(leitura)
    prazo = f" · {prazo}" if prazo else ""
    return (f'<div class="td-grafico-nome">{_esc(leitura.titulo)}'
            f'<span class="td-grafico-prazo">{prazo}</span></div>')


def fig_titulo(leitura: LeituraVenda, serie: list[dict],
               trajetoria: list[dict]) -> go.Figure:
    """Um título, dois painéis: para onde ele vai, e quanto ele já oscilou.

    O gráfico consolidado de antes empilhava seis linhas de marcação num eixo
    só. Dava para ver que a carteira oscila; não dava para responder a pergunta
    de quem olha um papel específico — *quanto eu terei neste aqui, e o que a
    marcação já fez com ele*. Daí um gráfico por título, com as duas coisas no
    mesmo quadro.

    **Em cima, reais.** A linha cheia é o valor de mercado dia a dia; a
    tracejada ao lado dela é o que a posição valeria pela taxa contratada. A
    distância entre as duas *é* a marcação — ágio quando a cheia está por cima.
    Da data da curva em diante vem a trajetória de carregar até o fim, e o
    losango no vencimento marca o que sobra depois do imposto.

    **Embaixo, a mesma história em percentual**, com o zero tracejado. Está num
    painel próprio, e não no mesmo eixo, porque uma oscilação de 3% sobre uma
    linha que sobe some; e com eixo x próprio, porque um papel de 2034 tem oito
    anos de futuro contra um ano e meio de passado — compartilhar o eixo
    espremeria a oscilação inteira contra a margem esquerda.

    O futuro sai tracejado de propósito: ele é aritmética de carregar pela taxa
    de hoje, não observação. Em título indexado, nem isso — depende do índice
    que vier, e o rótulo do painel diz.
    """
    dados = _nucleo.grafico_titulo(leitura, serie, trajetoria)
    com_oscilacao = dados["titulo_oscilacao"] is not None
    titulo_reais = dados["titulo_reais"]

    if com_oscilacao:
        fig = make_subplots(
            rows=2, cols=1, shared_xaxes=False, vertical_spacing=0.19,
            row_heights=[0.62, 0.38],
            subplot_titles=(titulo_reais, dados["titulo_oscilacao"]))
    else:
        fig = make_subplots(rows=1, cols=1, subplot_titles=(titulo_reais,))

    if dados["mercado"]:
        fig.add_trace(go.Scatter(
            name="Valor de mercado", x=[p["data"] for p in dados["mercado"]],
            y=[p["valor"] for p in dados["mercado"]], mode="lines",
            line={"color": _FIG_VENDER, "width": 1.9},
            hovertemplate="%{x|%d/%m/%Y}<br>Mercado: R$ %{y:,.2f}<extra></extra>"),
            row=1, col=1)
        if dados["curva"]:
            fig.add_trace(go.Scatter(
                name="Pela taxa que você contratou",
                x=[p["data"] for p in dados["curva"]],
                y=[p["valor"] for p in dados["curva"]], mode="lines",
                line={"color": _FIG_CURVA, "width": 1.4, "dash": "dot"},
                hovertemplate="%{x|%d/%m/%Y}<br>Pela taxa contratada: "
                              "R$ %{y:,.2f}<extra></extra>"),
                row=1, col=1)

    if dados["trajetoria"]:
        fig.add_trace(go.Scatter(
            name="Levando até o vencimento",
            x=[p["data"] for p in dados["trajetoria"]],
            y=[p["valor"] for p in dados["trajetoria"]], mode="lines",
            line={"color": _FIG_VENCIMENTO, "width": 1.9, "dash": "dash"},
            hovertemplate="%{x|%d/%m/%Y}<br>Carregando: R$ %{y:,.2f}"
                          "<extra></extra>"),
            row=1, col=1)

    final = dados["final"]
    if final is not None:
        fig.add_trace(go.Scatter(
            name="Líquido no vencimento", x=[final["data"]],
            y=[final["valor"]], mode="markers+text",
            marker={"color": _FIG_VENCIMENTO, "size": 10, "symbol": "diamond"},
            text=[final["texto"]],
            textposition="middle left", cliponaxis=False,
            textfont={"size": 11, "color": _GRAFICO_NEUTRO},
            hovertemplate="No vencimento, já com IR: R$ %{y:,.2f}<extra></extra>"),
            row=1, col=1)

    if com_oscilacao:
        fig.add_trace(go.Scatter(
            name="Marcação", x=[p["data"] for p in dados["oscilacao"]],
            y=[p["pct"] for p in dados["oscilacao"]], mode="lines",
            line={"color": _FIG_VENDER, "width": 1.6}, showlegend=False,
            hovertemplate="%{x|%d/%m/%Y}<br>Marcação: %{y:+.2f}%<extra></extra>"),
            row=2, col=1)
        fig.add_hline(y=0, line={"color": _GRAFICO_LINHA_ZERO, "width": 1,
                                 "dash": "dot"}, row=2, col=1)

    # Os títulos de painel vêm centralizados do plotly; à esquerda e menores
    # eles se leem como rótulo da faixa, não como título do gráfico.
    for nota in fig.layout.annotations:
        nota.update(x=0, xanchor="left", font={"size": 11.5,
                                               "color": _GRAFICO_NEUTRO})

    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color=_GRAFICO_NEUTRO, hovermode="x unified",
        legend={"orientation": "h", "y": -0.13, "x": 0, "font": {"size": 11},
                "bgcolor": "rgba(0,0,0,0)"},
        # A legenda é quem reserva a faixa onde os rótulos do eixo x caem; a
        # margem de baixo só completa o que falta.
        margin={"t": 26, "b": 10, "l": 0, "r": 20},
        height=400 if com_oscilacao else 260,
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(showgrid=True, gridcolor=_GRAFICO_GRADE, automargin=True)
    fig.update_yaxes(tickformat=",.0f", tickprefix="R$ ", row=1, col=1)
    if com_oscilacao:
        fig.update_yaxes(ticksuffix="%", tickformat="+.1f", zeroline=False,
                         row=2, col=1)
    return fig
