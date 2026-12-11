"""Valuation médio do portfólio (Visão Geral): regra única do Streamlit e da API.

Puro: recebe as posições e os fundamentos já carregados e devolve cards,
lacunas e textos. A busca (Fundamentus/B3) e o cache ficam com quem chama:
``design.portfolio_valuations`` no Streamlit e ``api.investimentos_payload``
na web.
"""
from __future__ import annotations

from core.investimentos_classe_tela import lacuna, lacuna_cobertura
from core.portfolio_valuations import METRICS, METRICS_BY_CLASS, aggregate_valuations

TITULO = 'Valuation médio do portfólio'
INFO_SEM_ATIVOS = ('Sem ações ou FIIs brasileiros na carteira — é a eles que este '
                   'resumo se aplica.')
SUB_APLICAVEL = 'média ponderada pelo valor'
SUB_NAO_APLICAVEL = 'não se aplica aos ativos da carteira'
LEGENDA = ('Médias aritméticas ponderadas pelo valor de mercado em BRL dos ativos com dado válido. '
           'Sem dado não significa zero; DY zero é incluído. Múltiplos nulos ou negativos são excluídos.')
CODIGO_FONTE_INDISPONIVEL = 'tela.carteira.fonte_valuation_indisponivel'
DETALHE_FONTES = (
    'Fontes: reconciliação B3/Fundamentus para ações e Fundamentus para FIIs, '
    'as mesmas da aba Análise; a vacância financeira dos FIIs, que o Fundamentus não '
    'publica, vem da vitrine da Seleção de FIIs (relatórios gerenciais, com a data de '
    'referência de cada fundo). DY em percentual informado pela fonte, não yield on cost '
    'nem renda efetivamente recebida. Tesouro, renda fixa, ETFs, BDRs e exterior não '
    'entram enquanto não houver indicadores comparáveis integrados neste painel. '
    'Cobertura sobre o valor positivo conhecido da carteira, incluindo renda fixa.')
DETALHE_LIMITACOES = (
    'Média dos múltiplos não equivale a preço total dividido por lucro ou patrimônio '
    'consolidado. EV/EBIT e EV/EBITDA são médias descritivas ponderadas por posição, '
    'não agregações de enterprise value. As fontes podem ter datas e janelas distintas; '
    'não se trata de uma fotografia contábil sincronizada nem previsão de retorno.')
CODIGO_FONTES = 'carteira.valuation_fontes'
CODIGO_LIMITACOES = 'carteira.valuation_limitacoes'
CODIGO_CONSULTA = 'carteira.valuation_consulta'


def tickers_valuation(positions) -> tuple[set[str], set[str], dict[str, str]]:
    """Ações e FIIs brasileiros da carteira e o apelido de cada posição.

    Ação fracionária (``AAAA3F``) consulta o ticker cheio. Posição em outra
    moeda ou outro país fica de fora: o resumo é dos ativos da B3.
    """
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
    return stocks, fiis, aliases


def metricas_aplicaveis(tem_acoes: bool, tem_fiis: bool) -> set[str]:
    """Indicadores que descrevem algum ativo da carteira.

    Carteira só de Tesouro e exterior não tem P/L a apurar, e uma só de FIIs não
    tem EV/EBIT: o "—" ali é não se aplicar, não dado faltando, e registrá-lo
    como lacuna enchia a aba Restrições de falsos positivos.
    """
    out = set(METRICS) if tem_acoes else set()
    if tem_fiis:
        out |= set(METRICS_BY_CLASS['fiis']) & set(METRICS)
    return out


def carga_tem_valuation(data: dict) -> bool:
    """A carga trouxe ao menos um indicador preenchido?

    Uma consulta que voltou vazia (fonte fora do ar sem exceção) não pode ser
    guardada em cache como se fosse a resposta: esconderia a falha por uma hora.
    """
    for campos in (data or {}).values():
        for chave in METRICS:
            valor = (campos or {}).get(chave)
            if valor is not None and valor != '':
                return True
    return False


def texto_fonte_indisponivel(unavailable) -> str:
    return 'Fonte indisponível para: ' + ', '.join(unavailable)


def detalhe_consulta(consulted: str) -> str:
    return (f'Consulta: {consulted} · cache de até 1 hora. '
            'Data-base contábil individual não disponível neste resumo.')


def montar_valuation_portfolio(positions, data: dict) -> dict:
    """Cards e lacunas do resumo, a partir dos fundamentos indexados pelo ticker base.

    O denominador é a carteira INTEIRA — renda fixa e exterior incluídos —,
    então cobertura baixa é o estado normal; ela vai para o log de lacunas,
    não para o card. Só as métricas aplicáveis viram lacuna.
    """
    positions = list(positions or [])
    stocks, fiis, aliases = tickers_valuation(positions)
    if not stocks and not fiis:
        return {'titulo': TITULO, 'aplicavel': False, 'info': INFO_SEM_ATIVOS,
                'cards': [], 'lacunas': [], 'resultado': None}
    aplicaveis = metricas_aplicaveis(bool(stocks), bool(fiis))
    fundamentals = {ticker: (data or {}).get(base, {}) for ticker, base in aliases.items()}
    result = aggregate_valuations(positions, fundamentals)
    cards, lacunas = [], []
    for key, label in METRICS.items():
        item = result[key]
        valor = item['value']
        aplicavel = key in aplicaveis
        if aplicavel:
            lacunas.append(lacuna_cobertura(label, item, 'carteira'))
        cards.append({
            'chave': key,
            'rotulo': label,
            'valor': '—' if valor is None else f'{valor:.2f}{"%" if key == "dy" else "x"}',
            'sub': SUB_APLICAVEL if aplicavel else SUB_NAO_APLICAVEL,
            'aplicavel': aplicavel,
        })
    return {'titulo': TITULO, 'aplicavel': True, 'info': None, 'cards': cards,
            'lacunas': lacunas, 'resultado': result}


def lacunas_fechamento(unavailable, consulted: str) -> list[dict]:
    """Aviso de fonte indisponível e os três detalhes técnicos, na ordem da tela."""
    saida = []
    if unavailable:
        saida.append(lacuna('aviso', texto_fonte_indisponivel(unavailable),
                            CODIGO_FONTE_INDISPONIVEL))
    saida.append(lacuna('detalhe', DETALHE_FONTES, CODIGO_FONTES))
    saida.append(lacuna('detalhe', DETALHE_LIMITACOES, CODIGO_LIMITACOES))
    saida.append(lacuna('detalhe', detalhe_consulta(consulted), CODIGO_CONSULTA))
    return saida
