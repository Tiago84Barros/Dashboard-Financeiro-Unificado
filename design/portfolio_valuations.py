"""Resumo de valuation na carteira, sem persistência nem envio de posições."""
from datetime import datetime, timezone

import streamlit as st

from core.investimentos_classe_tela import (
    lacuna_cobertura,
    montar_valuations_classe,
    nota_vacancia,
)
from core.portfolio_valuations import (
    METRICS,
    METRICS_BY_CLASS,
    aggregate_tesouro,
    aggregate_valuations,
    load_valuation_fundamentals,
    texto_marcacao_tesouro,
)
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
    """Indicadores que descrevem algum ativo da carteira.

    Carteira só de Tesouro e exterior não tem P/L a apurar, e uma só de FIIs não
    tem EV/EBIT: o "—" ali é não se aplicar, não dado faltando, e registrá-lo
    como lacuna enchia a aba Restrições de falsos positivos.
    """
    out = set(METRICS) if tem_acoes else set()
    if tem_fiis:
        out |= set(METRICS_BY_CLASS['fiis']) & set(METRICS)
    return out


def render_portfolio_valuations(positions):
    st.subheader('Valuation médio do portfólio')
    stocks, fiis, aliases = set(), set(), {}
    for pos in positions:
        ticker = str(pos.get('ticker') or '').strip().upper()
        cls = str(pos.get('classe') or '').lower()
        if str(pos.get('moeda') or 'BRL').upper() != 'BRL' or str(
            pos.get('pais') or pos.get('country') or 'BR'
        ).upper() not in ('BR', ''):
            continue
        if 'fii' in cls or 'fundo imob' in cls:
            fiis.add(ticker)
            aliases[ticker] = ticker
        elif any(term in cls for term in ('ação', 'ações', 'acoes', 'acao')):
            base = ticker[:-1] if ticker.endswith('F') and len(ticker) > 4 else ticker
            stocks.add(base)
            aliases[ticker] = base
    if not stocks and not fiis:
        st.info('Sem ações ou FIIs brasileiros na carteira — é a eles que este '
                'resumo se aplica.')
        return
    aplicaveis = _metricas_aplicaveis(bool(stocks), bool(fiis))
    with st.spinner('Consolidando valuations disponíveis…'):
        data, unavailable, consulted = _load(tuple(sorted(stocks)), tuple(sorted(fiis)))
    fundamentals = {ticker: data.get(base, {}) for ticker, base in aliases.items()}
    result = aggregate_valuations(positions, fundamentals)
    # Mesmos cards CSS dos painéis por classe. Aqui o denominador é a carteira
    # INTEIRA — renda fixa e exterior incluídos —, então cobertura baixa é o
    # estado normal; ela vai para o log de lacunas, não para o card.
    itens = list(METRICS.items())
    for offset in range(0, len(itens), 4):
        for col, (key, label) in zip(st.columns(4), itens[offset:offset + 4]):
            item = result[key]
            valor = item['value']
            sufixo = '%' if key == 'dy' else 'x'
            aplicavel = key in aplicaveis
            if aplicavel:
                _registrar_cobertura(label, item, 'carteira')
            with col:
                st.markdown(_card(
                    label,
                    '—' if valor is None else f'{valor:.2f}{sufixo}',
                    'média ponderada pelo valor' if aplicavel
                    else 'não se aplica aos ativos da carteira',
                    'var(--app-text)',
                ), unsafe_allow_html=True)
    if unavailable:
        aviso_lacuna('Fonte indisponível para: ' + ', '.join(unavailable),
                     codigo='tela.carteira.fonte_valuation_indisponivel', nivel='warning')
    st.caption('Médias aritméticas ponderadas pelo valor de mercado em BRL dos ativos com dado válido. '
               'Sem dado não significa zero; DY zero é incluído. Múltiplos nulos ou negativos são excluídos.')
    detalhe_tecnico(
        'Fontes: reconciliação B3/Fundamentus para ações e Fundamentus para FIIs, '
        'as mesmas da aba Análise; a vacância financeira dos FIIs, que o Fundamentus não '
        'publica, vem da vitrine da Seleção de FIIs (relatórios gerenciais, com a data de '
        'referência de cada fundo). DY em percentual informado pela fonte, não yield on cost '
        'nem renda efetivamente recebida. Tesouro, renda fixa, ETFs, BDRs e exterior não '
        'entram enquanto não houver indicadores comparáveis integrados neste painel. '
        'Cobertura sobre o valor positivo conhecido da carteira, incluindo renda fixa.',
        codigo='carteira.valuation_fontes')
    detalhe_tecnico(
        'Média dos múltiplos não equivale a preço total dividido por lucro ou patrimônio '
        'consolidado. EV/EBIT e EV/EBITDA são médias descritivas ponderadas por posição, '
        'não agregações de enterprise value. As fontes podem ter datas e janelas distintas; '
        'não se trata de uma fotografia contábil sincronizada nem previsão de retorno.',
        codigo='carteira.valuation_limitacoes')
    detalhe_tecnico(f'Consulta: {consulted} · cache de até 1 hora. '
                    'Data-base contábil individual não disponível neste resumo.',
                    codigo='carteira.valuation_consulta')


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


def render_valuations_tesouro(positions, ano_atual: int):
    """Prazo, retorno e composição por indexador — o que é agregável em renda fixa."""
    resumo = aggregate_tesouro(positions, ano_atual)
    st.markdown('##### 📐 Médias do Tesouro Direto na carteira')
    st.caption(
        'Título público não tem lucro nem patrimônio, logo não tem P/L, P/VP '
        'nem DY comparável — inventar um múltiplo aqui seria pior que declarar '
        'a ausência. O que se agrega é prazo, retorno e indexador.'
    )
    prazo = resumo['prazo_medio_anos']
    retorno = resumo['retorno_pct']
    composicao = resumo['por_indexador']
    principal = next(iter(composicao.items()), None)
    cartoes = [
        ('Títulos distintos', str(resumo['titulos']), 'posições agregadas por código', 'var(--app-text)'),
        ('Prazo médio',
         '—' if prazo is None else f'{prazo:.1f} anos',
         'ponderado pelo valor',
         'var(--app-text)'),
        ('Retorno mercado/custo',
         '—' if retorno is None else f'{retorno:+.2f}%',
         'acumulado desde o aporte, não taxa ao ano',
         'var(--app-primary)' if (retorno or 0) >= 0 else 'var(--app-danger)'),
        ('Maior indexador',
         '—' if principal is None else f'{principal[1]:.0%}',
         '—' if principal is None else principal[0],
         'var(--app-info)'),
    ]
    detalhe_tecnico(
        f"Prazo médio: cobertura {resumo['cobertura_prazo']:.0%} do valor"
        + (' · Educa+ usa o ano de conversão' if 'Educa+' in composicao else ''),
        codigo='carteira.tesouro_prazo_cobertura')
    for col, (titulo, valor, sub, cor) in zip(st.columns(len(cartoes)), cartoes):
        with col:
            st.markdown(_card(titulo, valor, sub, cor), unsafe_allow_html=True)
    if composicao:
        st.caption('Composição por indexador: ' + ' · '.join(
            f'{nome} {peso:.1%}' for nome, peso in composicao.items()))
    if resumo['valor_sem_ano'] > 0:
        aviso_lacuna('Parte do valor está em títulos sem ano identificável no código '
                     'e ficou fora do prazo médio.',
                     codigo='tela.carteira.tesouro_titulo_sem_ano')
    marcacao = texto_marcacao_tesouro(resumo['marcacao'])
    if marcacao:
        detalhe_tecnico(marcacao, codigo='carteira.tesouro_valor_de_mercado')
    return resumo
