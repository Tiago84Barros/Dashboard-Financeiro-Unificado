"""Resumo de valuation na carteira, sem persistência nem envio de posições."""
from datetime import datetime, timezone

import streamlit as st

from core import investimentos_valuation_portfolio_tela as vp
from core.investimentos_classe_tela import (
    lacuna_cobertura,
    montar_valuations_classe,
    nota_vacancia,
)
from core.investimentos_tesouro_tela import montar_medias_tesouro
from core.portfolio_valuations import load_valuation_fundamentals
from design.lacunas import aviso_lacuna, detalhe_tecnico


@st.cache_data(ttl=3600, show_spinner=False)
def _load(stocks, fiis):
    data, unavailable = load_valuation_fundamentals(stocks, fiis)
    return data, unavailable, datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M UTC')


_FUNDO_CARD = 'var(--app-surface)'
_BORDA_CARD = 'var(--app-border)'


def _card(titulo: str, valor: str, sub: str, cor: str) -> str:
    """Card CSS em UM único bloco — moldura e conteúdo nunca se separam."""
    return (
        f'<div style="background:{_FUNDO_CARD};border:1px solid {_BORDA_CARD};'
        f'border-radius:10px;padding:14px 14px 12px;height:100%;">'
        f'<div style="font-size:0.58rem;font-weight:800;text-transform:uppercase;'
        f'letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">{titulo}</div>'
        f'<div style="font-size:1.35rem;font-weight:800;color:{cor};'
        f'letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">{valor}</div>'
        f'<div style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">{sub}</div>'
        f'</div>'
    )


def _entidade(item: dict) -> dict:
    """``entidade=`` só quando a lacuna do núcleo a trouxe (mesmo que None)."""
    return {"entidade": item["entidade"]} if "entidade" in item else {}


def _registrar_cobertura(rotulo: str, item: dict, denominador: str,
                         base: str = 'valor', *, lacuna: dict | None = None) -> None:
    """Contagem de ativos e cobertura da média vão para o log, não para o card.

    Emite daqui mesmo: o módulo gravado na lacuna é o de quem chama o
    ``aviso_lacuna``, e a triagem a identifica por ele.
    """
    lac = lacuna or lacuna_cobertura(rotulo, item, denominador, base)
    if lac["tipo"] == "aviso":
        aviso_lacuna(lac["texto"], codigo=lac["codigo"], **_entidade(lac))
    else:
        detalhe_tecnico(lac["texto"], codigo=lac["codigo"], **_entidade(lac))


def _metricas_aplicaveis(tem_acoes: bool, tem_fiis: bool) -> set[str]:
    """Indicadores que descrevem algum ativo da carteira (regra em ``core``)."""
    return vp.metricas_aplicaveis(tem_acoes, tem_fiis)


def render_portfolio_valuations(positions):
    """Resumo da carteira inteira; a regra mora em ``core.investimentos_valuation_portfolio_tela``."""
    st.subheader(vp.TITULO)
    stocks, fiis, _ = vp.tickers_valuation(positions)
    if not stocks and not fiis:
        st.info(vp.INFO_SEM_ATIVOS)
        return
    with st.spinner('Consolidando valuations disponíveis…'):
        data, unavailable, consulted = _load(tuple(sorted(stocks)), tuple(sorted(fiis)))
    d = vp.montar_valuation_portfolio(positions, data)
    # Mesmos cards CSS dos painéis por classe. Aqui o denominador é a carteira
    # INTEIRA — renda fixa e exterior incluídos —, então cobertura baixa é o
    # estado normal; ela vai para o log de lacunas, não para o card.
    for lac in d['lacunas']:
        _registrar_cobertura(lac['entidade'], {}, 'carteira', lacuna=lac)
    cards = d['cards']
    for offset in range(0, len(cards), 4):
        for col, card in zip(st.columns(4), cards[offset:offset + 4]):
            with col:
                st.markdown(_card(card['rotulo'], card['valor'], card['sub'],
                                  'var(--app-text)'), unsafe_allow_html=True)
    fechamento = vp.lacunas_fechamento(unavailable, consulted)
    for lac in fechamento:
        if lac['tipo'] == 'aviso':
            aviso_lacuna(lac['texto'], codigo=lac['codigo'], nivel='warning')
    st.caption(vp.LEGENDA)
    for lac in fechamento:
        if lac['tipo'] == 'detalhe':
            detalhe_tecnico(lac['texto'], codigo=lac['codigo'])


# ══════════════════════════════════════════════════════════════════════════════
# Painéis por classe — usados nas sub-abas da Análise do Portfólio.
# Os fundamentos chegam JÁ carregados pela aba: refazer a busca aqui daria
# médias de uma foto e cards de outra, e a divergência não apareceria na tela.
# ══════════════════════════════════════════════════════════════════════════════

_COD_VACANCIA = 'carteira.valuation_vacancia_financeira_fonte'
_COD_COBERTURA = ('tela.carteira.valuation_sem_media', 'carteira.valuation_cobertura')


def _grade_medias(grade: dict, colunas: int) -> None:
    """Uma grade de cards, a mesma para os dois pesos."""
    cards = grade["cards"]
    for offset in range(0, len(cards), colunas):
        for col, card in zip(st.columns(colunas), cards[offset:offset + colunas]):
            with col:
                st.markdown(_card(card["rotulo"], card["valor"], grade["sub"],
                                  'var(--app-text)'), unsafe_allow_html=True)


def render_valuations_classe(classe, positions, fundamentals, *, colunas: int = 4):
    """Médias da classe a partir dos fundamentos que a aba já buscou.

    Mostra duas grades: a média ponderada pelo valor de mercado de hoje e a
    ponderada pelo custo de aquisição. A primeira descreve a carteira como ela
    está; a segunda, como ela foi montada — o ativo que subiu pesa mais na
    primeira, o que caiu pesa mais na segunda.

    Devolve ``(pelo_mercado, pelo_custo)`` para que o chat receba exatamente os
    mesmos números exibidos. A regra mora em ``core.investimentos_classe_tela``.
    """
    d = montar_valuations_classe(classe, positions, fundamentals, colunas=colunas)
    st.markdown(f"##### {d['titulo']}")
    if not d["disponivel"]:
        st.info(d["info"])
    for grade in d["grades"]:
        st.markdown(f"**{grade['titulo']}**")
        if grade["cards"]:
            _grade_medias(grade, colunas)
        if grade["info"]:
            st.info(grade["info"])
    if d["legenda"]:
        st.caption(d["legenda"])
    # Cada lacuna sai de quem a emitia antes, na mesma ordem: o módulo do frame
    # compõe a impressão digital dela na triagem.
    for lac in d["lacunas"]:
        if lac["codigo"] == _COD_VACANCIA:
            continue
        if lac["codigo"] in _COD_COBERTURA:
            _registrar_cobertura(lac["entidade"], {}, "classe", lacuna=lac)
        else:
            aviso_lacuna(lac["texto"], codigo=lac["codigo"], **_entidade(lac))
    _nota_vacancia_financeira(positions, fundamentals, d["resultado"])
    return d["resultado"], d["pelo_custo"]


def _nota_vacancia_financeira(positions, fundamentals, resultado) -> None:
    """Diz de onde e de quando veio a vacância financeira que entrou na média."""
    nota = nota_vacancia(positions, fundamentals, resultado)
    if nota:
        detalhe_tecnico(nota["texto"], codigo=nota["codigo"], **_entidade(nota))


_COR_MEDIA_TESOURO = {"texto": "var(--app-text)", "positivo": "var(--app-primary)",
                      "negativo": "var(--app-danger)", "info": "var(--app-info)"}


def render_valuations_tesouro(positions, ano_atual: int):
    """Prazo, retorno e composição por indexador — o que é agregável em renda fixa."""
    medias = montar_medias_tesouro(positions, ano_atual)
    st.markdown(f'##### {medias["titulo"]}')
    st.caption(medias["nota"])
    for col, card in zip(st.columns(len(medias["cards"])), medias["cards"]):
        with col:
            st.markdown(_card(card["titulo"], card["valor"], card["detalhe"],
                              _COR_MEDIA_TESOURO[card["tom"]]), unsafe_allow_html=True)
    if medias["composicao"]:
        st.caption(medias["composicao"])
    for item in medias["lacunas"]:
        (aviso_lacuna if item["tipo"] == "aviso" else detalhe_tecnico)(
            item["texto"], codigo=item["codigo"])
    return medias["resumo"]
