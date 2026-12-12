"""Aba 📒 Carteira 20 (Empresas B3).

Só lê o registro append-only ``data/public/carteira20_registro.jsonl`` que
``scripts/carteira20_revisao.py`` grava, o desempenho diário
``data/public/carteira20_desempenho.json`` que ``scripts/carteira20_desempenho.py``
publica e a medição mensal ``data/public/carteira20_medicao.json`` de
``scripts/carteira20_medicao.py``; nada é treinado nem calculado aqui. A tela
mostra a carteira vigente em cards, o caminho desde a execução contra os
comparadores, os fechamentos mensais do protocolo, o histórico das revisões com
os hashes, o estado da cadeia e o que a pesquisa espera -- sem antecipar
conclusão: o protocolo proíbe qualquer veredito antes de 12 meses de registro.

As regras e os textos moram em ``core.carteira20_tela``, que a API web também
chama; aqui fica só o desenho em Streamlit.
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.carteira20 as c20
import core.carteira20_desempenho as cd
import core.carteira20_tela as tela
from design.componentes import badge_status, card_metrica, estado_vazio, secao_titulo
from design.lacunas import aviso_lacuna
from design.market_companies import company_logo_html

DESEMPENHO = tela.DESEMPENHO
MEDICAO = tela.MEDICAO

# Nomes que outras telas e os testes usam: a regra é a do core.
medicao_do_registro = tela.medicao_do_registro
desempenho_da_vigente = tela.desempenho_da_vigente
proxima_revisao = tela.proxima_revisao
primeiro_fechamento = tela.primeiro_fechamento
ultimo_fechamento = tela.ultimo_fechamento
em_lotes = tela.em_lotes
_pct = tela.pct
_reais = tela.reais
_data = tela.data_br


@st.cache_data(show_spinner=False)
def _ler(caminho: str, mtime: float) -> list[dict]:
    del mtime  # só invalida o cache quando o arquivo muda
    return c20.ler(caminho)


def carregar(caminho: Path = c20.REGISTRO) -> list[dict] | None:
    """Registros da cadeia, ou None se o arquivo não existe ou não se lê."""
    return tela.ler_arquivo(caminho, _ler)


@st.cache_data(show_spinner=False)
def _ler_desempenho(caminho: str, mtime: float) -> dict:
    del mtime
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def carregar_desempenho(caminho: Path = DESEMPENHO) -> dict | None:
    """Artefato do desempenho diário, ou None se ainda não foi publicado."""
    return tela.ler_arquivo(caminho, _ler_desempenho)


def carregar_medicao(caminho: Path = MEDICAO) -> dict | None:
    """Artefato da medição mensal, ou None se ainda não foi publicado."""
    return carregar_desempenho(caminho)


def _cifrao(texto: str) -> str:
    """"\\$": dois cifrões no mesmo texto viram fórmula LaTeX no markdown do Streamlit."""
    return texto.replace("$", "\\$")


def _lacuna(lacuna: dict | None) -> None:
    if lacuna:
        aviso_lacuna(lacuna["texto"], codigo=lacuna["codigo"])


def _secao_cadeia(status: c20.StatusCadeia) -> None:
    selo = tela.cadeia(status)
    badge_status(selo["texto"], "sucesso" if selo["integra"] else "erro")
    for erro in selo["erros"]:
        st.caption(f"⚠️ {erro}")


def _cards(registros: list[dict], hoje: date) -> None:
    for col, card in zip(st.columns(3), tela.cards_topo(registros, hoje)):
        with col:
            card_metrica(card["rotulo"], card["valor"], delta=card["delta"], positivo=None,
                         ajuda=card["ajuda"])


_CSS_CARDS = """<style>
.c20-grid { display:grid;grid-template-columns:repeat(auto-fill,minmax(215px,1fr));gap:12px;
            margin:4px 0 10px; }
.c20-grid .b3-card { min-height:0;padding:12px 13px 11px; }
.c20-rank { margin-left:auto;align-self:flex-start;font-size:.68rem;font-weight:800;
            color:var(--app-info);border:1px solid var(--app-border-strong);border-radius:999px;
            padding:1px 8px;background:var(--app-surface-raised);white-space:nowrap; }
.c20-mets { display:grid;grid-template-columns:1fr 1fr;gap:6px 10px;margin-top:8px;
            padding-top:8px;border-top:1px solid var(--app-border); }
.c20-lbl  { font-size:.60rem;color:var(--app-muted);text-transform:uppercase;letter-spacing:.04em; }
.c20-val  { font-size:.84rem;font-weight:700;color:var(--app-text);font-variant-numeric:tabular-nums; }
.c20-val.c20-pos { color:var(--app-primary); }
.c20-val.c20-neg { color:var(--app-danger); }
.c20-val.c20-nd  { color:var(--app-subtle);font-weight:600; }
</style>"""

_CLASSE_TOM = {"pos": "c20-pos", "neg": "c20-neg", "nd": "c20-nd", "": ""}


def cadastro_por_ticker(cadastro: pd.DataFrame | None) -> dict[str, dict]:
    """Nome e setor por ticker, do cadastro que Empresas B3 já carregou."""
    if cadastro is None or cadastro.empty or "ticker" not in cadastro.columns:
        return {}
    return tela.cadastro_por_ticker(cadastro.to_dict("records"))


def _metrica(rotulo: str, valor: str, classe: str = "") -> str:
    return (f'<div><div class="c20-lbl">{html.escape(rotulo)}</div>'
            f'<div class="c20-val {classe}">{html.escape(valor)}</div></div>')


def cards_carteira(corpo: dict, cadastro: dict[str, dict], desempenho: dict | None) -> str:
    """Grade de cards da carteira vigente, num bloco só de HTML."""
    cards = []
    for card in tela.cards_ativos(corpo, cadastro, desempenho):
        tk = card["ticker"]
        cards.append(
            '<div class="b3-card"><div class="b3-card-head">'
            f'{company_logo_html(tk, card["logo"])}'
            f'<div class="b3-card-idt"><div class="b3-card-ticker">{html.escape(tk)}</div>'
            f'<div class="b3-card-nome">{html.escape(card["nome"])}</div></div>'
            f'<span class="c20-rank">#{card["rank"]}</span></div>'
            f'<div class="b3-card-tag">{html.escape(card["setor"])}'
            '</div><div class="c20-mets">'
            + "".join(_metrica(m["rotulo"], m["valor"], _CLASSE_TOM.get(m["tom"], ""))
                      for m in card["metricas"])
            + "</div></div>")
    return _CSS_CARDS + '<div class="c20-grid">' + "".join(cards) + "</div>"


def _secao_carteira(registros: list[dict], cadastro: dict[str, dict],
                    desempenho: dict | None) -> None:
    atual = c20.vigente(registros)
    secao_titulo(*tela.TITULO_CARTEIRA)
    if not atual:
        estado_vazio(tela.TEXTO_SEM_REVISAO, "📒")
        return
    corpo = atual["corpo"]
    st.markdown(cards_carteira(corpo, cadastro, desempenho), unsafe_allow_html=True)
    st.caption(tela.legenda_carteira(corpo, desempenho))
    nota = tela.nota_correcoes(atual)
    if nota:
        st.caption(nota)


def _secao_historico(registros: list[dict]) -> None:
    secao_titulo(*tela.TITULO_HISTORICO)
    st.dataframe(pd.DataFrame(tela.linhas_historico(registros)), hide_index=True,
                 width="stretch")
    st.caption(tela.TEXTO_HISTORICO)


def figura_desempenho(desempenho: dict) -> go.Figure:
    """Retorno líquido acumulado de cada curva: diário no 1º ano, mensal depois."""
    dados = tela.grafico(desempenho)
    modo = "lines+markers" if dados["marcadores"] else "lines"
    fig = go.Figure()
    for s in dados["series"]:
        fig.add_trace(go.Scatter(
            x=dados["datas"], y=s["valores"], name=s["rotulo"], mode=modo,
            line={"color": s["cor"], "width": s["largura"], "dash": s["traco"]},
            marker={"size": 5}, hovertemplate=f"{s['rotulo']}: %{{y:+.2%}}<extra></extra>"))
    fig.add_hline(y=0, line={"color": "#64748B", "width": 1, "dash": "dot"})
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font_color="#9CA3AF",
        height=360, margin={"t": 10, "b": 10, "l": 0, "r": 0}, hovermode="x unified",
        legend={"orientation": "h", "y": -0.18, "bgcolor": "rgba(0,0,0,0)", "font": {"size": 11}},
        yaxis={"showgrid": True, "gridcolor": "#1E2533", "tickformat": "+.0%",
               "title": "Retorno líquido sobre R$ 1.000"},
        xaxis={"showgrid": False, "tickformat": "%d/%m/%y"})
    return fig


def _cards_desempenho(desempenho: dict) -> None:
    cards = tela.cards_desempenho(desempenho)
    for col, card in zip(st.columns(len(cards)), cards):
        with col:
            card_metrica(card["rotulo"], card["valor"], delta=card["delta"],
                         positivo=card["positivo"], ajuda=card["ajuda"])


def _secao_desempenho(registros: list[dict], hoje: date, desempenho: dict | None) -> None:
    secao_titulo(*tela.TITULO_DESEMPENHO)
    badge_status(tela.TEXTO_PERIODO_CURTO, "alerta")
    estado = tela.estado_desempenho(registros, hoje, desempenho)
    if desempenho:
        if estado["alerta"]:
            badge_status(estado["alerta"], "alerta")
        _lacuna(estado["lacuna"])
        _cards_desempenho(desempenho)
        st.plotly_chart(figura_desempenho(desempenho), width="stretch",
                        config={"displayModeBar": False})
        execucao = ((c20.vigente(registros) or {}).get("corpo") or {}).get("pregao_execucao")
        st.caption(_cifrao(tela.legenda_desempenho(desempenho, execucao)))
        for aviso in desempenho.get("avisos") or []:
            st.caption(_cifrao(tela.texto_aviso(aviso)))
    elif estado["vazio"]:
        estado_vazio(estado["vazio"], "⏳")
        _lacuna(estado["lacuna"])


def tabela_medicao(medicao: dict, curva: str, real: bool) -> pd.DataFrame:
    """Um fechamento por linha: o aportado e o valor líquido de cada carteira."""
    return pd.DataFrame(tela.linhas_medicao(medicao, curva, real))


def _secao_medicao(registros: list[dict], hoje: date, medicao: dict | None) -> None:
    st.markdown(f"**{tela.TITULO_MEDICAO}**")
    estado = tela.estado_medicao(registros, hoje, medicao)
    if estado["estado"] == "vazio":
        estado_vazio(estado["vazio"], "⏳")
    else:
        if estado["alerta"]:
            badge_status(estado["alerta"], "alerta")
        _lacuna(estado["lacuna"])
        if estado["estado"] == "publicada":
            _tabela_da_medicao(registros, medicao)
    for regra in tela.regras_medicao(registros):
        st.caption(regra)


def _tabela_da_medicao(registros: list[dict], medicao: dict) -> None:
    rotulos = dict(tela.CURVAS_MEDICAO)
    c1, c2 = st.columns([3, 2])
    with c1:
        escolha = st.radio("Curva", tuple(rotulos.values()), horizontal=True,
                           key="c20_medicao_curva", help=tela.TEXTO_AJUDA_CURVA)
    with c2:
        real = st.toggle(tela.rotulo_reais_do_inicio(registros), key="c20_medicao_real")
    curva = next(chave for chave, rotulo in rotulos.items() if rotulo == escolha)
    st.dataframe(tabela_medicao(medicao, curva, real), hide_index=True, width="stretch")
    st.caption(_cifrao(tela.legenda_medicao(medicao, curva)))
    if real and tela.ipca_pendente(medicao):
        st.caption(tela.TEXTO_IPCA_PENDENTE)
    posicoes = tela.posicoes_aportes(medicao)
    if curva == "aportes" and posicoes:
        with st.expander(posicoes["titulo"]):
            st.dataframe(pd.DataFrame(posicoes["linhas"]), hide_index=True, width="stretch")
    for aviso in medicao.get("avisos") or []:
        st.caption(_cifrao(tela.texto_aviso(aviso)))


def _secao_expectativa(registros: list[dict]) -> None:
    exp = tela.expectativa(registros)
    if not exp:
        return
    secao_titulo(*tela.TITULO_EXPECTATIVA)
    st.markdown(f"**Expectativa:** {exp['resumo'].removeprefix('Expectativa: ')}")
    linhas = tela.linhas_expectativa(registros)
    if linhas:
        st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch",
                     column_config={
                         "Rank-IC": st.column_config.NumberColumn(
                             format="%.3f", help=tela.AJUDA_RANK_IC),
                         "Excesso a.a. sobre pesos iguais": st.column_config.NumberColumn(
                             format="percent")})
        st.caption(tela.NOTA_RANK_IC)
    if exp["contra_o_indice"]:
        st.caption(exp["contra_o_indice"])
    for criterio in exp["criterio"]:
        st.caption(criterio)


def render(show_header: bool = False, hoje: date | None = None,
           cadastro: pd.DataFrame | None = None) -> None:
    del show_header
    registros = carregar()
    if not registros:
        aviso_lacuna("Registro da Carteira 20 ausente ou ilegível "
                     f"({c20.REGISTRO.name}); rode scripts/carteira20_revisao.py.",
                     codigo=tela.LACUNA_REGISTRO)
        estado_vazio(tela.TEXTO_SEM_REGISTRO, "📒")
        return
    hoje = hoje or datetime.now(c20.FUSO_B3).date()
    secao_titulo(*tela.TITULO)
    _secao_cadeia(c20.verificar_cadeia(registros))
    _cards(registros, hoje)
    desempenho = desempenho_da_vigente(registros, carregar_desempenho())
    _secao_carteira(registros, cadastro_por_ticker(cadastro), desempenho)
    _secao_desempenho(registros, hoje, desempenho)
    _secao_medicao(registros, hoje, medicao_do_registro(registros, carregar_medicao()))
    _secao_expectativa(registros)
    _secao_historico(registros)


# ``cd`` segue exposto para os testes que montam o artefato com as mesmas regras.
__all__ = ["cd", "render"]
