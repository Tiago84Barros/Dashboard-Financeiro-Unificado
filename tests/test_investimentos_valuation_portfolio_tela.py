"""Valuation médio do portfólio: regra única do Streamlit e da API (dados sintéticos)."""
import core.investimentos_valuation_portfolio_tela as vp
from core.portfolio_valuations import METRICS

_POS = [
    {'ticker': 'AAAA3F', 'classe': 'Ações', 'valor_mercado': 200},
    {'ticker': 'CCCC11', 'classe': 'FII', 'valor_mercado': 100},
    {'ticker': 'TIPCA2029', 'classe': 'Tesouro Direto', 'valor_mercado': 700},
    {'ticker': 'USAA', 'classe': 'Ações', 'moeda': 'USD', 'pais': 'US', 'valor_mercado': 500},
]


def test_tickers_separa_classes_e_ignora_exterior():
    acoes, fiis, apelidos = vp.tickers_valuation(_POS)
    assert acoes == {'AAAA3'} and fiis == {'CCCC11'}
    assert apelidos == {'AAAA3F': 'AAAA3', 'CCCC11': 'CCCC11'}


def test_sem_acoes_nem_fiis_nao_monta_cards():
    d = vp.montar_valuation_portfolio(_POS[2:], {})
    assert d['aplicavel'] is False and d['cards'] == [] and d['lacunas'] == []
    assert d['info'] == vp.INFO_SEM_ATIVOS


def test_cards_seguem_a_media_ponderada_do_streamlit():
    dados = {'AAAA3': {'dy': 8., 'pl': 12., 'pvp': 1.2}, 'CCCC11': {'dy': 10., 'pvp': 0.9}}
    d = vp.montar_valuation_portfolio(_POS, dados)
    assert d['aplicavel'] is True
    assert [c['chave'] for c in d['cards']] == list(METRICS)
    cards = {c['chave']: c for c in d['cards']}
    # DY: (200·8 + 100·10) / 300
    assert cards['dy']['valor'] == f'{(200 * 8 + 100 * 10) / 300:.2f}%'
    assert cards['pl']['valor'] == '12.00x'
    assert cards['psr']['valor'] == '—'
    assert cards['dy']['sub'] == vp.SUB_APLICAVEL
    assert all(c['aplicavel'] for c in d['cards'])


def test_so_fiis_marca_multiplo_de_empresa_como_nao_aplicavel():
    d = vp.montar_valuation_portfolio(_POS[1:2], {'CCCC11': {'dy': 10., 'pvp': 0.9}})
    cards = {c['chave']: c for c in d['cards']}
    assert cards['pl']['sub'] == vp.SUB_NAO_APLICAVEL and not cards['pl']['aplicavel']
    assert cards['dy']['aplicavel'] and cards['pvp']['aplicavel']
    # Só as métricas aplicáveis viram lacuna de cobertura.
    assert {lac['entidade'] for lac in d['lacunas']} == {'DY', 'P/VP'}


def test_lacuna_de_cobertura_e_sobre_a_carteira_inteira():
    d = vp.montar_valuation_portfolio(_POS, {'AAAA3': {'dy': 8.}})
    lac = {x['entidade']: x for x in d['lacunas']}
    assert lac['DY']['tipo'] == 'detalhe' and 'da carteira' in lac['DY']['texto']
    assert lac['P/L']['tipo'] == 'aviso'
    assert lac['P/L']['codigo'] == 'tela.carteira.valuation_sem_media'


def test_metricas_aplicaveis():
    assert vp.metricas_aplicaveis(False, True) == {'dy', 'pvp'}
    assert 'ev_ebit' in vp.metricas_aplicaveis(True, False)
    assert vp.metricas_aplicaveis(False, False) == set()


def test_carga_sem_nenhum_valor_nao_vale_como_consulta():
    assert vp.carga_tem_valuation({'AAAA3': {'dy': 8.}})
    assert not vp.carga_tem_valuation({'AAAA3': {'dy': None, 'pl': ''}, 'CCCC11': {}})
    assert not vp.carga_tem_valuation({})


def test_textos_de_fonte_e_consulta():
    assert vp.texto_fonte_indisponivel(['FIIs']) == 'Fonte indisponível para: FIIs'
    assert vp.detalhe_consulta('01/01/2026 10:00 UTC').startswith('Consulta: 01/01/2026 10:00 UTC')


def test_streamlit_emite_as_mesmas_lacunas_do_core(monkeypatch):
    """Gêmeo: a tela do Streamlit registra exatamente o que o core devolve."""
    from streamlit.testing.v1 import AppTest

    emitidas = []
    monkeypatch.setattr('design.portfolio_valuations.aviso_lacuna',
                        lambda texto, **k: emitidas.append(('aviso', texto, k.get('codigo'))))
    monkeypatch.setattr('design.portfolio_valuations.detalhe_tecnico',
                        lambda texto, **k: emitidas.append(('detalhe', texto, k.get('codigo'))))
    dados = {'AAAA3': {'dy': 8., 'pl': 12.}, 'CCCC11': {'dy': 10., 'pvp': 0.9}}
    monkeypatch.setattr('design.portfolio_valuations._load',
                        lambda *a: (dados, ['FIIs'], '01/01/2026 10:00 UTC'))
    app = AppTest.from_string('''
from design.portfolio_valuations import render_portfolio_valuations
render_portfolio_valuations([
    {'ticker': 'AAAA3F', 'classe': 'Ações', 'valor_mercado': 200},
    {'ticker': 'CCCC11', 'classe': 'FII', 'valor_mercado': 100},
    {'ticker': 'TIPCA2029', 'classe': 'Tesouro Direto', 'valor_mercado': 700}])
''').run()
    assert not app.exception
    d = vp.montar_valuation_portfolio(_POS[:3], dados)
    esperadas = [(x['tipo'], x['texto'], x['codigo'])
                 for x in d['lacunas'] + vp.lacunas_fechamento(['FIIs'], '01/01/2026 10:00 UTC')]
    assert sorted(emitidas) == sorted(esperadas)
    assert any(c == vp.LEGENDA for c in (x.value for x in app.caption))
