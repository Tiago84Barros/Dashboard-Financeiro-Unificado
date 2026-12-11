"""Risco da carteira: textos e dados num núcleo sem Streamlit (etapa 4d2).

Os literais abaixo foram capturados da view ANTES de ela delegar ao núcleo
(``vr.cartoes``, ``vr.explicacoes`` e o que ``render_risco_carteira`` passava a
``aviso_lacuna``, ``detalhe_tecnico``, ``st.caption``, ``st.info`` e
``st.markdown``). O núcleo tem de devolver exatamente esses textos, e a view,
agora delegando, tem de emitir a mesma sequência (função, codigo, entidade,
texto) — é isso que prova que o Streamlit não mudou.

Dado sintético (repositório público): AAAA3, TIPCA2029, ZZZZ34, valores redondos.
"""
from __future__ import annotations

import copy
from datetime import date

import pytest

import core.investimentos_risco_tela as rt
from views import investimentos_risco as vr


def _risco_completo() -> dict:
    return {
        "disponivel": True, "motivo": None, "frequencia": "diária",
        "inicio": date(2026, 4, 14), "fim": date(2026, 10, 29), "n_dias": 140,
        "twr": 0.05, "cdi_periodo": 0.08, "vol_anual": 0.15, "vol_benchmark": 0.2,
        "max_drawdown": 0.12, "drawdown_atual": 0.06,
        "pico_data": date(2026, 8, 14), "vale_data": date(2026, 9, 10),
        "var_1d": 0.014, "var_1m": 0.042, "sharpe": 0.5, "beta": 0.6,
        "tolerancia_pct": 10.0,
        "alerta": {"nivel": "excedido",
                   "texto": "A queda máxima de 12,0% passou da tolerância de 10% & <ok>."},
        "cobertura": {"pct_observado": 0.8, "pct_modelado": 0.15, "pct_fora": 0.05,
                      "diaria_min": 0.9, "diaria_mediana": 1.0},
        "n_janelas_1m": 120, "n_beta": 130, "n_vol_benchmark": 135,
        "excluidos": [{"ticker": "ZZZZ34", "classe": "BDR", "motivo": "sem cotação diária"}],
        "incluidos": [{"ticker": "AAAA3", "fonte": "cotação diária"},
                      {"ticker": "TIPCA2029", "fonte": "modelado pelo CDI"}],
        "quantidade": {"conciliados": 4, "degraus": 1, "com_degrau": ["AAAA3"]},
        "saltos": ["2026-05-04"],
        "serie": [
            {"data": date(2026, 4, 14), "indice": 1.0, "drawdown": 0.0},
            {"data": date(2026, 4, 15), "indice": 1.25, "drawdown": 0.0},
            {"data": date(2026, 4, 16), "indice": 1.0, "drawdown": 0.2},
        ],
    }


def _risco_negativo() -> dict:
    """Beta negativo, sem VaR de 1 mês, sem Sharpe, nada fora da série."""
    r = _risco_completo()
    r.update({
        "twr": 0.1, "cdi_periodo": 0.08, "beta": -0.4, "var_1m": None, "sharpe": None,
        "max_drawdown": 0.0, "drawdown_atual": 0.0, "tolerancia_pct": None,
        "alerta": {"nivel": "dentro", "texto": "Sem tolerância declarada."},
        "cobertura": {"pct_observado": 1.0, "pct_modelado": 0.0, "pct_fora": 0,
                      "diaria_min": 1.0, "diaria_mediana": 1.0},
        "excluidos": [],
        "incluidos": [{"ticker": "AAAA3", "fonte": "cotação diária"}],
        "quantidade": {"conciliados": 5, "degraus": 0, "com_degrau": []},
        "saltos": [],
    })
    return r


# ── literais capturados da view antes da mudança ────────────────────────────

CARTOES_HTML_A = ['<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Rendimento '
 '· TWR</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-danger);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">+5,00%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">o CDI rendeu 8,00% no '
 'mesmo período</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Oscilação '
 '· volatilidade anual</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">15,0%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">o quanto o valor sobe '
 'e desce · BOVA11 no período: 20,0%</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Queda '
 'máxima · drawdown</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-warning);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">12,0%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">hoje 6,0% abaixo do '
 'pico · tolerância 10%</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Perda '
 'em dia ruim · VaR 95%</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">1,40%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">só 1 dia em cada 20 '
 'perde mais · 1 mês: 4,20%</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Retorno '
 'por risco · Sharpe</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">0,50</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">acima do CDI na média '
 'dos dias, mas pouco para o risco</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Sensibilidade '
 'à bolsa · beta</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">0,60</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">Ibovespa ±10% → '
 'carteira ±6,0%, em média</div></div>']

CARTOES_HTML_B = ['<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Rendimento '
 '· TWR</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-primary);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">+10,00%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">o CDI rendeu 8,00% no '
 'mesmo período</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Oscilação '
 '· volatilidade anual</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">15,0%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">o quanto o valor sobe '
 'e desce · BOVA11 no período: 20,0%</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Queda '
 'máxima · drawdown</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">0,0%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">hoje 0,0% abaixo do '
 'pico · tolerância não declarada</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Perda '
 'em dia ruim · VaR 95%</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">1,40%</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">só 1 dia em cada 20 '
 'perde mais · 1 mês: —</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Retorno '
 'por risco · Sharpe</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">—</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">sem amostra '
 'suficiente</div></div>',
 '<div style="background:var(--app-surface);border:1px solid '
 'var(--app-border);border-radius:10px;padding:14px 14px 11px;height:100%;"><div '
 'style="font-size:0.58rem;font-weight:800;text-transform:uppercase;letter-spacing:0.12em;color:var(--app-subtle);margin-bottom:6px;">Sensibilidade '
 'à bolsa · beta</div><div '
 'style="font-size:1.35rem;font-weight:800;color:var(--app-text);letter-spacing:-0.02em;line-height:1.1;margin-bottom:5px;">-0,40</div><div '
 'style="font-size:0.68rem;color:var(--app-subtle);line-height:1.3;">Ibovespa +10% → '
 'carteira −4,0%, em média</div></div>']

EXPLICACOES_A = [('Rendimento (TWR)',
  'Quanto a carteira rendeu no período, como se você tivesse investido R\\$ 100 no '
  'primeiro dia e não tivesse colocado nem tirado mais nada. Por isso um aporte não '
  'aparece como lucro, nem um resgate como prejuízo. TWR é a sigla em inglês de *retorno '
  'ponderado no tempo*. **Na sua carteira:** +5,00%, ou seja, cada R\\$ 100 viraram R\\$ '
  '105,00. Os mesmos R\\$ 100 no CDI, a referência da renda fixa, teriam virado R\\$ '
  '108,00.'),
 ('Oscilação (volatilidade anual)',
  'Mede o quanto o valor da carteira sobe e desce de um dia para o outro, convertido para '
  'a escala de um ano. Não diz se ela ganhou ou perdeu: diz o quanto ela balança no '
  'caminho. Quanto maior, mais solavancos. A renda fixa pós-fixada, como o CDI, fica perto '
  'de zero. **Na sua carteira:** 15,0% ao ano. Como regra de bolso, em cerca de 2 a cada 3 '
  'anos o resultado fica até 15,0% acima ou abaixo do rendimento médio. Para comparar: nos '
  'mesmos dias, o BOVA11, fundo que copia o Ibovespa, oscilou 20,0%.'),
 ('Queda máxima (drawdown)',
  'O maior tombo do período: a distância entre o ponto mais alto que a carteira atingiu e '
  'o ponto mais baixo que veio depois. Responde à pergunta "qual foi o pior susto?". Em '
  'inglês, *drawdown*. **Na sua carteira:** 12,0%, entre 14/08/2026 e 10/09/2026. Quem '
  'tinha R\\$ 100 no pico chegou a ter R\\$ 88,00. Hoje ela está 6,0% abaixo do maior '
  'valor que já teve. A queda que você declarou aceitar é de 10%.'),
 ('Perda em dia ruim (VaR 95%)',
  'Responde a "num dia ruim, quanto posso perder?". VaR é a sigla em inglês de *valor em '
  'risco*. O app olha todos os dias da carteira no período: em 19 de cada 20 dias a perda '
  'ficou abaixo deste número, e em 1 a cada 20 passou dele. Não é a perda máxima: nos '
  'piores dias a queda pode ser bem maior. **Na sua carteira:** 1,40% em um dia, ou R\\$ '
  '1,40 a cada R\\$ 100. Olhando períodos de um mês (21 pregões), o mesmo corte dá 4,20%.'),
 ('Retorno por risco (índice de Sharpe)',
  'Diz se o risco valeu a pena. Compara quanto a carteira rendeu por dia, em média, acima '
  'do CDI com o quanto ela balançou para chegar lá. Pela régua usual do mercado: abaixo de '
  '0, os dias renderam em média menos que o CDI, ou seja, você correu risco e ganhou menos '
  'do que ganharia sem correr; entre 0 e 1, renderam acima do CDI, mas pouco para o sobe e '
  'desce; acima de 1, o risco foi bem pago. O nome vem do economista William Sharpe. **Na '
  'sua carteira:** 0,50, ou seja, acima do CDI na média dos dias, mas pouco para o risco. '
  'Repare que no acumulado do período a carteira rendeu +5,00%, menos que o CDI (8,00%). A '
  'média dos dias e o acumulado discordam quando a carteira balança muito: cair 2% e '
  'depois subir 2% não devolve tudo (R\\$ 100 viram R\\$ 98 e depois R\\$ 99,96). Para '
  'saber se o período bateu o CDI, vale o card Rendimento.'),
 ('Sensibilidade à bolsa (beta)',
  'Mede o quanto a carteira acompanha a bolsa brasileira. A régua é o BOVA11, um fundo '
  'negociado em bolsa que copia o Ibovespa. Beta 1: a carteira sobe e cai na mesma '
  'proporção da bolsa. Beta 0: não liga para a bolsa, como a renda fixa. Entre 0 e 1: '
  'acompanha só em parte. Acima de 1: exagera os movimentos da bolsa. **Na sua carteira:** '
  '0,60, ou seja, se o Ibovespa subir ou cair 10%, a carteira tende a subir ou cair cerca '
  'de 6,0%, em média. Num dia específico ela pode se mover bem diferente.'),
 ('O gráfico',
  'A linha **TWR acumulado** mostra quanto R\\$ 100 investidos no início teriam rendido '
  'até cada dia; 0% é o ponto de partida. A área **Queda desde o pico** mostra, em cada '
  'dia, quanto a carteira estava abaixo do maior valor que já tinha alcançado. Quando a '
  'área encosta no zero, a carteira está no seu recorde.')]

EXPLICACOES_B = [('Rendimento (TWR)',
  'Quanto a carteira rendeu no período, como se você tivesse investido R\\$ 100 no '
  'primeiro dia e não tivesse colocado nem tirado mais nada. Por isso um aporte não '
  'aparece como lucro, nem um resgate como prejuízo. TWR é a sigla em inglês de *retorno '
  'ponderado no tempo*. **Na sua carteira:** +10,00%, ou seja, cada R\\$ 100 viraram R\\$ '
  '110,00. Os mesmos R\\$ 100 no CDI, a referência da renda fixa, teriam virado R\\$ '
  '108,00.'),
 ('Oscilação (volatilidade anual)',
  'Mede o quanto o valor da carteira sobe e desce de um dia para o outro, convertido para '
  'a escala de um ano. Não diz se ela ganhou ou perdeu: diz o quanto ela balança no '
  'caminho. Quanto maior, mais solavancos. A renda fixa pós-fixada, como o CDI, fica perto '
  'de zero. **Na sua carteira:** 15,0% ao ano. Como regra de bolso, em cerca de 2 a cada 3 '
  'anos o resultado fica até 15,0% acima ou abaixo do rendimento médio. Para comparar: nos '
  'mesmos dias, o BOVA11, fundo que copia o Ibovespa, oscilou 20,0%.'),
 ('Queda máxima (drawdown)',
  'O maior tombo do período: a distância entre o ponto mais alto que a carteira atingiu e '
  'o ponto mais baixo que veio depois. Responde à pergunta "qual foi o pior susto?". Em '
  'inglês, *drawdown*. **Na sua carteira:** ela nunca ficou abaixo do maior valor que já '
  'tinha. Hoje ela está no maior valor que já teve. Você ainda não declarou qual queda '
  'aceitaria (Inteligência dos Ativos → estratégia). Com esse número, o app avisa quando '
  'ele for ultrapassado.'),
 ('Perda em dia ruim (VaR 95%)',
  'Responde a "num dia ruim, quanto posso perder?". VaR é a sigla em inglês de *valor em '
  'risco*. O app olha todos os dias da carteira no período: em 19 de cada 20 dias a perda '
  'ficou abaixo deste número, e em 1 a cada 20 passou dele. Não é a perda máxima: nos '
  'piores dias a queda pode ser bem maior. **Na sua carteira:** 1,40% em um dia, ou R\\$ '
  '1,40 a cada R\\$ 100.'),
 ('Retorno por risco (índice de Sharpe)',
  'Diz se o risco valeu a pena. Compara quanto a carteira rendeu por dia, em média, acima '
  'do CDI com o quanto ela balançou para chegar lá. Pela régua usual do mercado: abaixo de '
  '0, os dias renderam em média menos que o CDI, ou seja, você correu risco e ganhou menos '
  'do que ganharia sem correr; entre 0 e 1, renderam acima do CDI, mas pouco para o sobe e '
  'desce; acima de 1, o risco foi bem pago. O nome vem do economista William Sharpe.'),
 ('Sensibilidade à bolsa (beta)',
  'Mede o quanto a carteira acompanha a bolsa brasileira. A régua é o BOVA11, um fundo '
  'negociado em bolsa que copia o Ibovespa. Beta 1: a carteira sobe e cai na mesma '
  'proporção da bolsa. Beta 0: não liga para a bolsa, como a renda fixa. Entre 0 e 1: '
  'acompanha só em parte. Acima de 1: exagera os movimentos da bolsa. **Na sua carteira:** '
  '-0,40, ou seja, tende a ir na direção contrária: se o Ibovespa subir 10%, a carteira '
  'tende a cair cerca de 4,0%, em média. Num dia específico ela pode se mover bem '
  'diferente.'),
 ('O gráfico',
  'A linha **TWR acumulado** mostra quanto R\\$ 100 investidos no início teriam rendido '
  'até cada dia; 0% é o ponto de partida. A área **Queda desde o pico** mostra, em cada '
  'dia, quanto a carteira estava abaixo do maior valor que já tinha alcançado. Quando a '
  'área encosta no zero, a carteira está no seu recorde.')]

SERIE_COBERTURA_A = ('Série diária de 14/04/2026 a 29/10/2026 (140 pregões); o histórico diário de cotações no '
 'banco começa em abril de 2026. Cobertura: 80,0% do patrimônio com cotação diária e 15,0% '
 'modelado pelo CDI (Tesouro Selic); 5,0% fica fora da série e não entra no risco (não '
 'vira retorno zero).')

SERIE_COBERTURA_B = ('Série diária de 14/04/2026 a 29/10/2026 (140 pregões); o histórico diário de cotações no '
 'banco começa em abril de 2026. Cobertura: 100,0% do patrimônio com cotação diária e 0,0% '
 'modelado pelo CDI (Tesouro Selic); 0,0% fica fora da série e não entra no risco (não '
 'vira retorno zero).')

COBERTURA_PARCIAL = 'Parte do patrimônio fica fora da série de risco por falta de preço diário.'

LEGENDA_ESPERADA = ('Os números medem só o desempenho dos investimentos: o dinheiro que você colocou (aporte) '
 'ou tirou (resgate) não conta como ganho nem como perda.')

FAIXA_A = ('<div style="border-left:3px solid '
 'var(--app-warning);background:var(--app-surface);padding:9px 13px;border-radius:0 8px '
 '8px 0;margin:6px 0 10px;font-size:0.80rem;color:var(--app-text);line-height:1.45;">A '
 'queda máxima de 12,0% passou da tolerância de 10% &amp; &lt;ok&gt;.</div>')

FAIXA_B = ('<div style="border-left:3px solid '
 'var(--app-primary);background:var(--app-surface);padding:9px 13px;border-radius:0 8px '
 '8px 0;margin:6px 0 10px;font-size:0.80rem;color:var(--app-text);line-height:1.45;">Sem '
 'tolerância declarada.</div>')

VAR_SEM_AMOSTRA = 'VaR de 1 mês sem amostra suficiente.'

AMOSTRAS = ('VaR 1 mês: 120 janelas sobrepostas; beta: 130 pregões; volatilidade do BOVA11: 135 '
 'pregões em comum com a carteira.')

FORMULAS = ('Fórmulas: TWR é o produto de (1 + retorno diário); volatilidade é o desvio-padrão diário '
 '× √252; VaR 95% é a estatística de ordem dos retornos diários, sem interpolar (1 mês: '
 'janelas móveis de 21 pregões); Sharpe é a média do excesso diário sobre o CDI ÷ o '
 'desvio-padrão desse excesso × √252; beta é a covariância com o BOVA11 ÷ a variância do '
 'BOVA11, proxy do Ibovespa.')

EXCLUIDO_A = 'ZZZZ34 (BDR) fora da série de risco: sem cotação diária.'

NOTAS_A = ['2 ativos na série; TIPCA2029 com preço modelado pelo CDI (PU de hoje descontado pelo CDI '
 'diário).',
 'Cobertura diária dentro dos ativos da série: mínima 90,0%, mediana 100,0% (dia em que um '
 'ativo não tem cotação, ele sai daquele dia).',
 'Quantidade ao longo do tempo ancorada nas fotos de posição; 4 intervalos fecharam com os '
 'eventos e 1 entraram como degrau na foto seguinte (AAAA3) — degrau é fluxo, não ganho.',
 'Proventos entram como renda na data de pagamento (só os da B3, em reais: os ETFs '
 'americanos não têm dividendos registrados no banco, e o retorno deles fica sem essa '
 'renda).',
 'VaR e queda máxima são de uma série de meses: não estimam a cauda de uma crise que a '
 'amostra não viu.',
 'Dias descartados por salto acima de 35%: 2026-05-04.']

NOTAS_B = ['1 ativos na série.',
 'Cobertura diária dentro dos ativos da série: mínima 100,0%, mediana 100,0% (dia em que '
 'um ativo não tem cotação, ele sai daquele dia).',
 'Quantidade ao longo do tempo ancorada nas fotos de posição; 5 intervalos fecharam com os '
 'eventos e 0 entraram como degrau na foto seguinte  — degrau é fluxo, não ganho.',
 'Proventos entram como renda na data de pagamento (só os da B3, em reais: os ETFs '
 'americanos não têm dividendos registrados no banco, e o retorno deles fica sem essa '
 'renda).',
 'VaR e queda máxima são de uma série de meses: não estimam a cauda de uma crise que a '
 'amostra não viu.']

INDISPONIVEL = 'Série diária da carteira indisponível: sem fotos de posição.'

INDISPONIVEL_SEM_MOTIVO = 'Série diária da carteira indisponível: sem motivo informado.'

TEXTO_INFO = 'Esta análise não está disponível no momento.'


CARTOES_DADOS_A = [
    {"id": "twr", "titulo": "Rendimento · TWR", "valor": "+5,00%",
     "detalhe": "o CDI rendeu 8,00% no mesmo período", "tom": "negativo"},
    {"id": "volatilidade", "titulo": "Oscilação · volatilidade anual", "valor": "15,0%",
     "detalhe": "o quanto o valor sobe e desce · BOVA11 no período: 20,0%", "tom": "texto"},
    {"id": "drawdown", "titulo": "Queda máxima · drawdown", "valor": "12,0%",
     "detalhe": "hoje 6,0% abaixo do pico · tolerância 10%", "tom": "alerta"},
    {"id": "var", "titulo": "Perda em dia ruim · VaR 95%", "valor": "1,40%",
     "detalhe": "só 1 dia em cada 20 perde mais · 1 mês: 4,20%", "tom": "texto"},
    {"id": "sharpe", "titulo": "Retorno por risco · Sharpe", "valor": "0,50",
     "detalhe": "acima do CDI na média dos dias, mas pouco para o risco", "tom": "texto"},
    {"id": "beta", "titulo": "Sensibilidade à bolsa · beta", "valor": "0,60",
     "detalhe": "Ibovespa ±10% → carteira ±6,0%, em média", "tom": "texto"},
]

CARTOES_DADOS_B = [
    {"id": "twr", "titulo": "Rendimento · TWR", "valor": "+10,00%",
     "detalhe": "o CDI rendeu 8,00% no mesmo período", "tom": "positivo"},
    {"id": "volatilidade", "titulo": "Oscilação · volatilidade anual", "valor": "15,0%",
     "detalhe": "o quanto o valor sobe e desce · BOVA11 no período: 20,0%", "tom": "texto"},
    {"id": "drawdown", "titulo": "Queda máxima · drawdown", "valor": "0,0%",
     "detalhe": "hoje 0,0% abaixo do pico · tolerância não declarada", "tom": "texto"},
    {"id": "var", "titulo": "Perda em dia ruim · VaR 95%", "valor": "1,40%",
     "detalhe": "só 1 dia em cada 20 perde mais · 1 mês: —", "tom": "texto"},
    {"id": "sharpe", "titulo": "Retorno por risco · Sharpe", "valor": "—",
     "detalhe": "sem amostra suficiente", "tom": "texto"},
    {"id": "beta", "titulo": "Sensibilidade à bolsa · beta", "valor": "-0,40",
     "detalhe": "Ibovespa +10% → carteira −4,0%, em média", "tom": "texto"},
]

_TITULO = ("st.markdown", None, None, "#### Risco da carteira")
_ESPACO = ("st.markdown", None, None, '<div style="height:8px"></div>')
_EXPANDER = ("st.expander", None, None,
             "📖 Como ler estes números, com os valores da sua carteira")
_GRAFICO = ("st.plotly_chart", None, None, None)


def _cards(html: list[str]) -> list[tuple]:
    out = [("col.markdown", None, None, h) for h in html[:3]] + [_ESPACO]
    return out + [("col.markdown", None, None, h) for h in html[3:]] + [_ESPACO]


def _como_ler(expl: list[tuple[str, str]]) -> list[tuple]:
    return [_EXPANDER] + [("st.markdown", None, None, f"**{t}**  \n{x}") for t, x in expl]


def _notas(notas: list[str]) -> list[tuple]:
    return [("detalhe_tecnico", "investimentos.risco.o_que_entra", None, n) for n in notas]


RENDER_A = [
    _TITULO,
    ("detalhe_tecnico", "investimentos.risco.serie_cobertura", None, SERIE_COBERTURA_A),
    ("aviso_lacuna", "tela.investimentos.risco_cobertura_parcial", None, COBERTURA_PARCIAL),
    ("st.caption", None, None, LEGENDA_ESPERADA),
    ("st.markdown", None, None, FAIXA_A),
    ("detalhe_tecnico", "investimentos.risco.amostras", None, AMOSTRAS),
    ("detalhe_tecnico", "investimentos.risco.formulas", None, FORMULAS),
    *_cards(CARTOES_HTML_A),
    *_como_ler(EXPLICACOES_A),
    _GRAFICO,
    ("aviso_lacuna", "tela.investimentos.risco_ativo_fora_da_serie", "ZZZZ34", EXCLUIDO_A),
    *_notas(NOTAS_A),
]

RENDER_B = [
    _TITULO,
    ("detalhe_tecnico", "investimentos.risco.serie_cobertura", None, SERIE_COBERTURA_B),
    ("st.caption", None, None, LEGENDA_ESPERADA),
    ("st.markdown", None, None, FAIXA_B),
    ("aviso_lacuna", "tela.investimentos.risco_var_amostra_curta", None, VAR_SEM_AMOSTRA),
    ("detalhe_tecnico", "investimentos.risco.amostras", None, AMOSTRAS),
    ("detalhe_tecnico", "investimentos.risco.formulas", None, FORMULAS),
    *_cards(CARTOES_HTML_B),
    *_como_ler(EXPLICACOES_B),
    _GRAFICO,
    *_notas(NOTAS_B),
]


# ── o núcleo devolve exatamente os textos de hoje ───────────────────────────

def test_nucleo_sem_streamlit_nem_plotly():
    import ast
    import inspect
    arvore = ast.parse(inspect.getsource(rt))
    nomes = {a.name for n in ast.walk(arvore) if isinstance(n, ast.Import) for a in n.names}
    nomes |= {n.module for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)}
    assert not any(m and (m.startswith("streamlit") or m.startswith("plotly"))
                   for m in nomes)


def test_formatadores_e_leituras():
    assert rt.pct(None) == "—"
    assert rt.pct(0.05, 2, sinal=True) == "+5,00%"
    assert rt.pct(0.12) == "12,0%"
    assert rt.num(None) == "—"
    assert rt.num(-0.4) == "-0,40"
    assert rt.num(6.0, 1) == "6,0"
    assert rt.data_br(None) == "—"
    assert rt.data_br(date(2026, 8, 14)) == "14/08/2026"
    assert rt.leitura_sharpe(-0.2) == "abaixo do CDI na média dos dias"
    assert rt.leitura_sharpe(0.5) == "acima do CDI na média dos dias, mas pouco para o risco"
    assert rt.leitura_sharpe(1.4) == "acima do CDI na média dos dias, com folga para o risco"
    assert rt.leitura_beta(0.6) == ("se o Ibovespa subir ou cair 10%, a carteira tende a "
                                    "subir ou cair cerca de 6,0%")
    assert rt.leitura_beta(-0.4) == ("tende a ir na direção contrária: se o Ibovespa subir "
                                     "10%, a carteira tende a cair cerca de 4,0%")


@pytest.mark.parametrize("risco, esperado", [
    (_risco_completo(), EXPLICACOES_A),
    (_risco_negativo(), EXPLICACOES_B),
])
def test_explicacoes_iguais_as_da_view(risco, esperado):
    assert rt.explicacoes(risco) == esperado
    assert rt.explicacoes(risco, escapar=True) == esperado


@pytest.mark.parametrize("risco", [_risco_completo(), _risco_negativo()])
def test_explicacoes_sem_escape_so_trocam_o_cifrao(risco):
    com = rt.explicacoes(risco, escapar=True)
    sem = rt.explicacoes(risco, escapar=False)
    assert sem == [(t, x.replace("R\\$", "R$")) for t, x in com]
    assert all("\\$" not in x for _t, x in sem)


@pytest.mark.parametrize("risco, esperado", [
    (_risco_completo(), CARTOES_DADOS_A),
    (_risco_negativo(), CARTOES_DADOS_B),
])
def test_cartoes_dados(risco, esperado):
    assert rt.cartoes_dados(risco) == esperado


def test_cartoes_dados_tons():
    ids = [c["id"] for c in rt.cartoes_dados(_risco_completo())]
    assert ids == ["twr", "volatilidade", "drawdown", "var", "sharpe", "beta"]
    sem_cdi = rt.cartoes_dados({**_risco_completo(), "cdi_periodo": None})
    assert sem_cdi[0]["tom"] == "texto"
    atual = rt.cartoes_dados({**_risco_completo(),
                              "alerta": {"nivel": "atual_excede", "texto": "x"}})
    assert atual[2]["tom"] == "negativo"
    dentro = rt.cartoes_dados({**_risco_completo(), "alerta": {"nivel": "dentro"}})
    assert dentro[2]["tom"] == "texto"


def test_tom_alerta():
    assert rt.TOM_ALERTA == {"atual_excede": "negativo", "excedido": "alerta",
                             "dentro": "positivo"}
    assert rt.tom_alerta("excedido") == "alerta"
    assert rt.tom_alerta("outro") == "info"
    assert rt.tom_alerta(None) == "info"


def test_textos_do_bloco():
    a, b = _risco_completo(), _risco_negativo()
    assert rt.TEXTO_INDISPONIVEL == TEXTO_INFO
    assert rt.aviso_indisponivel({"disponivel": False, "motivo": "sem fotos de posição"}) \
        == INDISPONIVEL
    assert rt.aviso_indisponivel({"disponivel": False}) == INDISPONIVEL_SEM_MOTIVO
    assert rt.detalhe_serie_cobertura(a) == SERIE_COBERTURA_A
    assert rt.detalhe_serie_cobertura(b) == SERIE_COBERTURA_B
    assert rt.aviso_cobertura_parcial(a) == COBERTURA_PARCIAL
    assert rt.aviso_cobertura_parcial(b) is None
    assert rt.aviso_cobertura_parcial({}) is None
    assert rt.LEGENDA == LEGENDA_ESPERADA
    assert rt.aviso_var(a) is None
    assert rt.aviso_var(b) == VAR_SEM_AMOSTRA
    assert rt.detalhe_amostras(a) == AMOSTRAS
    assert rt.DETALHE_FORMULAS == FORMULAS
    assert rt.avisos_excluidos(a) == [(EXCLUIDO_A, "ZZZZ34")]
    assert rt.avisos_excluidos(b) == []
    assert rt.notas_o_que_entra(a) == NOTAS_A
    assert rt.notas_o_que_entra(b) == NOTAS_B


def test_serie_grafico_em_fracoes():
    assert rt.serie_grafico(_risco_completo()["serie"]) == [
        {"data": "2026-04-14", "twr": 0.0, "queda": 0.0},
        {"data": "2026-04-15", "twr": 0.25, "queda": 0.0},
        {"data": "2026-04-16", "twr": 0.0, "queda": -0.2},
    ]
    assert rt.serie_grafico([]) == []


# ── a view, delegando, desenha o mesmo de antes ─────────────────────────────

@pytest.mark.parametrize("risco, esperado", [
    (_risco_completo(), CARTOES_HTML_A),
    (_risco_negativo(), CARTOES_HTML_B),
])
def test_view_cartoes_html_iguais(risco, esperado):
    assert vr.cartoes(risco) == esperado


@pytest.mark.parametrize("risco, esperado", [
    (_risco_completo(), EXPLICACOES_A),
    (_risco_negativo(), EXPLICACOES_B),
])
def test_view_explicacoes_iguais(risco, esperado):
    assert vr.explicacoes(risco) == esperado


class _Col:
    def __init__(self, reg):
        self.reg = reg

    def markdown(self, texto, **_kw):
        self.reg.append(("col.markdown", None, None, texto))


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class _St:
    def __init__(self, reg):
        self.reg = reg

    def markdown(self, texto, **_kw):
        self.reg.append(("st.markdown", None, None, texto))

    def caption(self, texto, **_kw):
        self.reg.append(("st.caption", None, None, texto))

    def info(self, texto, **_kw):
        self.reg.append(("st.info", None, None, texto))

    def columns(self, n):
        return [_Col(self.reg) for _ in range(n)]

    def expander(self, titulo, **_kw):
        self.reg.append(("st.expander", None, None, titulo))
        return _Ctx()

    def plotly_chart(self, *_a, **_kw):
        self.reg.append(("st.plotly_chart", None, None, None))


def _capturar(monkeypatch, risco: dict) -> list[tuple]:
    reg: list[tuple] = []

    def _aviso(mensagem, *, codigo, entidade=None, **_kw):
        reg.append(("aviso_lacuna", codigo, entidade, mensagem))

    def _detalhe(mensagem, *, codigo, entidade=None):
        reg.append(("detalhe_tecnico", codigo, entidade, mensagem))

    monkeypatch.setattr(vr, "st", _St(reg))
    monkeypatch.setattr(vr, "get_risco_carteira", lambda: copy.deepcopy(risco))
    monkeypatch.setattr(vr, "aviso_lacuna", _aviso)
    monkeypatch.setattr(vr, "detalhe_tecnico", _detalhe)
    vr.render_risco_carteira()
    return reg


@pytest.mark.parametrize("risco, esperado", [
    (_risco_completo(), RENDER_A),
    (_risco_negativo(), RENDER_B),
])
def test_view_render_emite_a_mesma_sequencia(monkeypatch, risco, esperado):
    assert _capturar(monkeypatch, risco) == esperado


@pytest.mark.parametrize("risco, texto", [
    ({"disponivel": False, "motivo": "sem fotos de posição"}, INDISPONIVEL),
    ({"disponivel": False}, INDISPONIVEL_SEM_MOTIVO),
])
def test_view_render_indisponivel(monkeypatch, risco, texto):
    assert _capturar(monkeypatch, risco) == [
        _TITULO,
        ("aviso_lacuna", "tela.investimentos.risco_indisponivel", None, texto),
        ("st.info", None, None, TEXTO_INFO),
    ]


def test_serie_grafico_sem_zero_negativo():
    import math
    pts = rt.serie_grafico([{"data": date(2026, 4, 14), "indice": 1.0, "drawdown": 0.0},
                            {"data": date(2026, 4, 15), "indice": 1.0, "drawdown": -0.0}])
    assert [math.copysign(1.0, p["queda"]) for p in pts] == [1.0, 1.0]
