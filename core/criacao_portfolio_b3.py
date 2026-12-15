"""Criação de Portfólio B3: regra dos controles, sem Streamlit.

Regra única para ``views/portfolio_b3.py::render`` (Streamlit) e para a API
web (``api/empresas_b3_criacao.py``):

* a especificação dos controles (rótulo, faixa, opções, padrão e ajuda),
  idêntica aos widgets da tela -- ``tests/test_criacao_portfolio_b3.py`` lê a
  view e compara campo a campo;
* a validação dos valores que chegam pela API;
* o estado do perfil de configuração (selo, tom, alertas);
* os textos fixos da tela e os que dependem do critério de aprovação;
* a conversão dos rótulos escolhidos nos valores que a execução usa.

Nenhuma conta de carteira mora aqui, e nada aqui grava. O parecer
qualitativo (LLM) fica FORA de ``PARAMETROS``: depende de IA configurada e
a API não chama LLM.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from core.b3_portfolio_presets import (
    PERSONALIZADO,
    PRESETS,
    RECOMENDADO,
    avaliar_configuracao,
    identificar_perfil,
)

# ---------------------------------------------------------------- opções ---

ANO_INICIO_PADRAO = 2013

CRITERIOS = ("Econômico (Brasil)", "Sinal fundamental (Rank-IC)",
             "Retorno de 24m (FDR)")
JANELAS = ("~24 meses", "~36 meses", "Walk-forward (todos os ciclos)")
PISOS_EW = ("Apenas significância estatística", "Exigir margem mínima")
TAMANHOS = {"Sem filtro": 0.0, "≥ R$ 1 bi": 1e9, "≥ R$ 2 bi": 2e9,
            "≥ R$ 5 bi": 5e9}
LIQUIDEZES = {"Sem filtro": 0.0, "≥ R$ 500 mil": 5e5, "≥ R$ 1 mi": 1e6,
              "≥ R$ 5 mi": 5e6, "≥ R$ 20 mi": 2e7}
MACRO_LABELS = {
    "fundamental": "Sem ajuste pela economia",
    "moderate": "Ajuste moderado (padrão)",
    "scenario": "Ajuste ampliado",
}

GRUPO_SIMULACAO = "Simulação histórica"
GRUPO_APROVACAO = "Aprovação dos segmentos"
GRUPO_ELEGIBILIDADE = "Elegibilidade das empresas"
GRUPO_PESOS = "Pesos e diversificação"
GRUPOS = (GRUPO_SIMULACAO, GRUPO_APROVACAO, GRUPO_ELEGIBILIDADE, GRUPO_PESOS)

# ------------------------------------------------------------- controles ---


def _opcoes(valores, rotulos: Mapping[str, str] | None = None) -> list[dict]:
    return [{"valor": v, "rotulo": (rotulos or {}).get(v, v)} for v in valores]


# Mesma ordem, faixas, padrões e ajudas dos widgets do Streamlit. ``padrao``
# é o default do widget; a primeira carga semeia por cima o perfil
# recomendado (``valores_iniciais``), como ``_semear_perfil_padrao``.
# ``grupo`` None = fora dos parâmetros avançados (logo acima do botão).
PARAMETROS: tuple[dict, ...] = (
    {"chave": 'pb3_aporte',
     "rotulo": 'Aporte mensal (R$)',
     "tipo": 'numero',
     "min": 100.0,
     "max": 50000.0,
     "padrao": 1000.0,
     "passo": 100.0,
     "inteiro": False,
     "ajuda": None,
     "grupo": GRUPO_SIMULACAO},
    {"chave": 'pb3_ano_ini',
     "rotulo": 'Ano início da reconstrução',
     "tipo": 'numero',
     "min": 2010,
     "max": 2022,
     "padrao": ANO_INICIO_PADRAO,
     "passo": 1,
     "inteiro": True,
     "ajuda": None,
     "grupo": GRUPO_SIMULACAO},
    {"chave": 'pb3_incluir_saidas',
     "rotulo": 'Incluir empresas que saíram da bolsa na reconstrução histórica',
     "tipo": 'booleano',
     "padrao": True,
     "ajuda": ('O cadastro de setores só lista quem está na bolsa HOJE. Sem esta '
              'opção, a carteira de 2017 seria escolhida só entre as empresas que'
              ' sobreviveram até 2026 (viés de sobrevivência: só aparece quem deu'
              ' certo). Ligada, as empresas que saíram (falência, OPA, '
              'incorporação) concorrem nos anos em que estavam listadas, com '
              'preço, volume e múltiplos da época (COTAHIST, a base de preços da '
              'B3, e DFP, as demonstrações anuais da CVM). Elas nunca entram na '
              'carteira atual nem na do próximo ano. Quando a empresa sai, a '
              'posição vira caixa pelo último fechamento e é reinvestida no mês.'),
     "grupo": GRUPO_SIMULACAO},
    {"chave": 'pb3_criterio_aprov2',
     "rotulo": 'Critério de aprovação',
     "tipo": 'opcao',
     "opcoes": _opcoes(CRITERIOS),
     "padrao": 'Econômico (Brasil)',
     "ajuda": ('Econômico (Brasil) — padrão dos perfis: o segmento passa se render'
              ' mais que a Selic no histórico. Atenção: isso mede se o SEGMENTO '
              'rendeu mais que a renda fixa, não se a escolha das empresas dentro'
              ' dele foi boa. A estatística só barra o sinal claramente anti-'
              'preditivo (o score ordenando ao contrário) e não exige prova de '
              'significância. Sinal fundamental (Rank-IC): o score precisa '
              'acertar a ORDEM dos retornos seguintes (correlação de ranking '
              'positiva), com significância. Isso pede muitas empresas, e a B3 '
              'tem poucas. Retorno de 24m (FDR): exige significância do retorno '
              'recente. É o critério mais frágil aqui.'),
     "grupo": GRUPO_APROVACAO},
    {"chave": 'pb3_janela_val',
     "rotulo": 'Janela de validação',
     "tipo": 'opcao',
     "opcoes": _opcoes(JANELAS),
     "padrao": '~24 meses',
     "ajuda": ('Teste em período que o modelo não viu (fora da amostra). 24 ou 36 '
              'meses = uma única janela, a mais recente. Walk-forward = repete o '
              'teste ao longo de TODO o histórico, usando só o que se sabia em '
              'cada data (vários cenários de mercado). É mais robusto e depende '
              'menos de um período recente fora do normal.'),
     "grupo": GRUPO_APROVACAO},
    {"chave": 'pb3_thr_selic_hist',
     "rotulo": 'Margem mín. vs Selic · histórico (%)',
     "tipo": 'numero',
     "min": 0.0,
     "max": 500.0,
     "padrao": 0.0,
     "passo": 5.0,
     "inteiro": False,
     "ajuda": ("No modo 'Econômico (Brasil)' esta é a RÉGUA de aprovação: a "
              'estratégia precisa bater a Selic por esta margem no histórico (0 ='
              ' empatar; 20 = ganhar 20% a mais que a renda fixa). Nos modos '
              'estatísticos serve só de diagnóstico.'),
     "grupo": GRUPO_APROVACAO},
    {"chave": 'pb3_min_empresas',
     "rotulo": 'Mín. empresas por grupo',
     "tipo": 'numero',
     "min": 1,
     "max": 15,
     "padrao": 5,
     "passo": 1,
     "inteiro": True,
     "ajuda": ('Segmentos com menos empresas elegíveis que este mínimo são '
              'juntados no subsetor. Assim há empresas suficientes para medir o '
              'poder preditivo (Rank-IC: se a ordem do score acerta a ordem dos '
              'retornos seguintes). Use 1 para desligar o agrupamento.'),
     "grupo": GRUPO_APROVACAO},
    {"chave": 'pb3_ew_floor_mode2',
     "rotulo": 'Piso de magnitude vs Pesos Iguais',
     "tipo": 'opcao',
     "opcoes": _opcoes(PISOS_EW),
     "padrao": 'Apenas significância estatística',
     "ajuda": ('Decide se a estratégia precisa superar a carteira de Pesos Iguais '
              "pela margem ao lado. 'Apenas significância estatística' NÃO cobra "
              "piso nenhum sobre Pesos Iguais. No modo 'Econômico (Brasil)', o "
              'único teste estatístico é Rank-IC ≥ −0,05. Nos modos estatísticos,'
              ' vale a significância do critério escolhido (Rank-IC ou retorno de'
              ' 24m com FDR). Rank-IC = correlação, de −1 a +1, entre a ordem do '
              'score e a ordem dos retornos que as empresas tiveram depois. −0,05'
              ' é ordenar levemente ao contrário.'),
     "grupo": GRUPO_APROVACAO},
    {"chave": 'pb3_thr_ew_oos24',
     "rotulo": 'Margem mín. vs Pesos Iguais (%)',
     "tipo": 'numero',
     "min": 0.0,
     "max": 300.0,
     "padrao": 0.0,
     "passo": 5.0,
     "inteiro": False,
     "ajuda": ('Quanto a estratégia precisa render a mais que a carteira de Pesos '
              "Iguais. Vale só quando o campo ao lado for 'Exigir margem mínima'."
              " No modo 'Econômico (Brasil)' usa o histórico inteiro; nos modos "
              'estatísticos, a janela de validação. Com ou sem este campo, TODOS '
              'os modos passam pelo teste de seleção: o excesso mensal sobre '
              'Pesos Iguais na validação vira um intervalo de 90%, e o intervalo '
              'inteiro abaixo de zero reprova.'),
     "grupo": GRUPO_APROVACAO},
    {"chave": 'pb3_exigir_vantagem_sel',
     "rotulo": 'Exigir vantagem de seleção comprovada (IC 90% do excesso sobre Pesos Iguais acima de zero)',
     "tipo": 'booleano',
     "padrao": False,
     "ajuda": ('Por padrão, o teste de seleção só REPROVA quando a validação '
              'mostra a seleção pior que comprar o segmento inteiro (intervalo '
              'todo abaixo de zero). Ligado, só passa quem mostra vantagem: o '
              'intervalo inteiro acima de zero. Com ~24 meses de validação, isso '
              "reprova a maioria dos segmentos. É a prova mais honesta de que 'a "
              "escolha acrescenta algo', mas não é a regra comum."),
     "grupo": GRUPO_APROVACAO},
    {"chave": 'pb3_min_mcap',
     "rotulo": 'Tamanho mínimo (valor de mercado)',
     "tipo": 'opcao',
     "opcoes": _opcoes(TAMANHOS),
     "padrao": '≥ R$ 1 bi',
     "ajuda": ('Tira as empresas muito pequenas e as sem valor de mercado (sem '
              'negócios ou fora da bolsa, ex.: EKTR3). Mede TAMANHO, não '
              'facilidade de negociar: uma empresa de R$ 3 bi com quase nenhuma '
              'ação em circulação passa aqui e mesmo assim é difícil de comprar e'
              ' vender. Para isso existe o filtro de volume ao lado.'),
     "grupo": GRUPO_ELEGIBILIDADE},
    {"chave": 'pb3_min_adtv',
     "rotulo": 'Liquidez mínima (volume negociado · R$/dia)',
     "tipo": 'opcao',
     "opcoes": _opcoes(LIQUIDEZES),
     "padrao": '≥ R$ 1 mi',
     "ajuda": ('Facilidade REAL de negociar: mediana do volume financeiro diário '
              'dos últimos 6 meses. Usamos a mediana, não a média, porque um '
              'leilão ou um negócio de bloco isolado não prova liquidez. Este '
              "filtro separa 'empresa grande' de 'ação que dá para comprar e "
              "vender sem mover o preço'. Sem ele, o modelo escolhe classes com "
              'pouco negócio (ex.: a ON de uma holding cuja PN concentra todo o '
              'giro).'),
     "grupo": GRUPO_ELEGIBILIDADE},
    {"chave": 'pb3_max_anos',
     "rotulo": 'Máx. anos desde última liderança',
     "tipo": 'numero',
     "min": 1,
     "max": 20,
     "padrao": 5,
     "passo": 1,
     "inteiro": True,
     "ajuda": None,
     "grupo": GRUPO_ELEGIBILIDADE},
    {"chave": 'pb3_min_anos_dre',
     "rotulo": 'Histórico mínimo de DRE (anos)',
     "tipo": 'numero',
     "min": 4,
     "max": 20,
     "padrao": 10,
     "passo": 1,
     "inteiro": True,
     "ajuda": None,
     "grupo": GRUPO_ELEGIBILIDADE},
    {"chave": 'pb3_resiliencia',
     "rotulo": 'Exigir resiliência (ROIC > risco-livre)',
     "tipo": 'booleano',
     "padrao": False,
     "ajuda": ('Teste de resistência (método de Damodaran): além do sinal, as '
              'líderes do segmento precisam ter ROIC (retorno sobre o capital '
              'investido) acima da Selic, de forma constante ao longo dos ciclos.'
              ' A Selic é o piso do custo do capital. É um filtro EXTRA: aprova '
              'menos segmentos e dá mais confiança. EFEITO COLATERAL medido em '
              '29/07/2026: o corte por ROIC favorece setores que precisam de '
              'pouco capital e prejudica os REGULADOS. Só 20% das empresas de '
              'utilidade pública superam a Selic em 5 p.p., contra 27% das '
              'cíclicas. Com spread alto, este filtro tende a deixar a carteira '
              'mais dependente do ciclo da economia.'),
     "grupo": GRUPO_ELEGIBILIDADE},
    {"chave": 'pb3_roic_spread',
     "rotulo": 'Spread mín. ROIC − Selic (média, p.p.)',
     "tipo": 'numero',
     "min": -20.0,
     "max": 30.0,
     "padrao": 0.0,
     "passo": 1.0,
     "inteiro": False,
     "ajuda": ('Quanto o ROIC médio das líderes precisa superar a Selic, em pontos'
              ' percentuais. 0 = apenas empatar; positivo = criar valor acima da '
              'renda fixa. Exige também ROIC > Selic na maioria dos anos.'),
     "depende_de": 'pb3_resiliencia',
     "grupo": GRUPO_ELEGIBILIDADE},
    {"chave": 'pb3_piso_qualidade',
     "rotulo": 'Piso absoluto de qualidade — reprova e substitui no mesmo segmento',
     "tipo": 'booleano',
     "padrao": True,
     "ajuda": ('A carteira escolhe o LÍDER de cada segmento aprovado. Por isso a '
              'qualidade é medida DENTRO do segmento, nunca contra o mercado: uma'
              ' empresa entre as 10% mais endividadas da bolsa pode entrar só por'
              ' ser a melhor das suas pares. Ligado, quem a seção de Saúde marca '
              'como CRÍTICO é reprovado, e o PRÓXIMO do mesmo segmento fica com a'
              ' vaga. Assim a mistura de setores não se perde. Se nenhum '
              'candidato do segmento passar, a vaga fica vazia e o app avisa, em '
              'vez de baixar a exigência sem dizer. A régua é a mesma da seção de'
              ' Saúde. Dado que falta NUNCA reprova (uma holding não tem margem '
              'operacional própria).'),
     "grupo": GRUPO_ELEGIBILIDADE},
    {"chave": 'pb3_teto_setor',
     "rotulo": 'Teto por setor (%)',
     "tipo": 'numero',
     "min": 20,
     "max": 100,
     "padrao": 100,
     "passo": 5,
     "inteiro": True,
     "ajuda": ('Peso máximo somado dos ativos de um MESMO setor da B3. Segmento '
              'não é setor: quatro segmentos podem estar em dois setores e correr'
              ' o mesmo risco (indústria e commodities). FIIs e Empresas '
              'Americanas já tinham este teto; a carteira B3 não. 100% = '
              'desligado. Se o teto for impossível de cumprir (poucos setores), o'
              ' app avisa em vez de furá-lo sem dizer.'),
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_teto_ciclico',
     "rotulo": 'Teto para setores cíclicos (%)',
     "tipo": 'numero',
     "min": 30,
     "max": 100,
     "padrao": 100,
     "passo": 5,
     "inteiro": True,
     "ajuda": ('Peso máximo somado dos ativos de setores CÍCLICOS (materiais '
              'básicos, bens industriais, consumo cíclico, petróleo e gás). '
              'Cíclico é o setor que sobe e cai com a economia. Limitar cada '
              'setor a 30% pode deixar a carteira 82% cíclica, se quase todos os '
              'setores forem cíclicos. 100% = desligado. Se faltarem empresas não'
              ' cíclicas, o app avisa que o problema está na escolha das '
              'empresas, não nos pesos.'),
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_cheapness',
     "rotulo": 'Peso de barganha no score (%)',
     "tipo": 'numero',
     "min": 0,
     "max": 50,
     "padrao": 0,
     "passo": 5,
     "inteiro": True,
     "ajuda": ('Soma ao score de qualidade os múltiplos de preço (P/L, P/VP, '
              'EV/EBIT: menor = melhor). 0% = só qualidade (padrão). Ex.: 30% dá '
              "30% de peso a 'estar barato' e 70% à qualidade. Serve para comprar"
              ' boas empresas quando estão baratas.'),
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_macro_mode',
     "rotulo": 'Influência da economia nos pesos da carteira',
     "tipo": 'opcao',
     "opcoes": _opcoes(MACRO_LABELS, MACRO_LABELS),
     "padrao": 'moderate',
     "ajuda": ('O peso é a fatia da carteira dedicada a cada empresa. O app pode '
              'ajustar essas fatias conforme o efeito estimado de juros, inflação'
              ' e câmbio em cada setor.\n\n- **Sem ajuste pela economia** usa os '
              'pesos originais.\n- **Ajuste moderado (padrão)** limita a '
              'influência da economia.\n- **Ajuste ampliado** dá mais influência à'
              ' economia do que o modo moderado.\n\nAs empresas selecionadas e os '
              'limites de concentração são mantidos. Se o ajuste estiver '
              'indisponível, o app usa os pesos originais.'),
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_cap_adaptativo',
     "rotulo": 'Cap adaptativo (relaxa o teto por ativo quando faltam nomes)',
     "tipo": 'booleano',
     "padrao": True,
     "ajuda": ('O mercado da B3 é pequeno: muitos segmentos têm 2 ou 3 empresas, e'
              ' um teto de 25% exige 4. Ligado, o teto por ativo sobe até ficar '
              'possível de cumprir (ex.: 2 empresas → até 50% cada). Assim some o'
              " erro de 'restrição impossível'. Desligado, vale o teto fixo (o "
              'padrão de um mercado grande).'),
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_diversificar_corr',
     "rotulo": 'Diversificar por correlação (reduz peso / substitui ativos correlacionados)',
     "tipo": 'booleano',
     "padrao": True,
     "ajuda": ('Cada segmento escolhe seu líder olhando só para os PRÓPRIOS '
              'fundamentos, nunca para o que os outros segmentos já escolheram. '
              'Isso dá uma diversificação só de nome: 5 segmentos diferentes '
              'podem correr o mesmo risco (ex.: mineração + petroquímica + '
              'autopeças = mesmo ciclo de commodities). Ligado, a carteira final '
              'passa por dois ajustes. (1) No par mais correlacionado acima do '
              'limiar, a empresa mais fraca sai e entra a PRÓXIMA do ranking DO '
              'MESMO segmento, se isso baixar a correlação média. (2) Os pesos '
              'são refeitos pelo método de mínima variância (Ledoit-Wolf): ativos'
              ' que ajudam pouco a diversificar perdem peso, mesmo sem serem '
              'trocados. Nunca troca entre segmentos diferentes: só desempata '
              'dentro do ranking do próprio segmento, como o filtro qualitativo '
              'já faz.'),
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_corr_threshold',
     "rotulo": 'Limiar de correlação p/ substituição (ρ)',
     "tipo": 'numero',
     "min": 0.4,
     "max": 0.9,
     "padrao": 0.65,
     "passo": 0.05,
     "inteiro": False,
     "deslizante": True,
     "ajuda": ('Pares com correlação (valor absoluto) acima deste limiar disparam '
              'a tentativa de substituição do mais fraco dos dois.'),
     "depende_de": 'pb3_diversificar_corr',
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_corr_alpha',
     "rotulo": 'Peso da nota fundamentalista no reajuste (%)',
     "tipo": 'numero',
     "min": 0,
     "max": 100,
     "padrao": 60,
     "passo": 5,
     "inteiro": True,
     "deslizante": True,
     "ajuda": ('100% = pesos só pela nota e pelo orçamento do segmento (ignora a '
              'correlação). 0% = pesos só pela mínima variância (ignora a nota e '
              'busca o menor risco). 60% é o meio-termo: dá mais peso a quem '
              'pontuou melhor, mas reduz quem repete o risco de outro ativo.'),
     "depende_de": 'pb3_diversificar_corr',
     "grupo": GRUPO_PESOS},
    {"chave": 'pb3_audit',
     "rotulo": 'Mostrar segmentos aprovados',
     "tipo": 'booleano',
     "padrao": True,
     "ajuda": None,
     "grupo": None},
)

_POR_CHAVE = {p["chave"]: p for p in PARAMETROS}

# O parecer qualitativo depende de IA configurada. A tela o mostra desligado
# quando não há IA; a API nunca chama LLM, então ele vai desligado e travado.
PARAMETRO_GATE_QUALI: dict = {
    "chave": "pb3_gate_quali",
    "rotulo": "Parecer qualitativo (LLM) na seleção — veto com substituição",
    "tipo": "booleano", "grupo": GRUPO_ELEGIBILIDADE,
    "ajuda": ("Para cada líder escolhida pela estatística, o app monta um "
              "DOSSIÊ fixo (fundamentos de vários anos, dividendo recorrente "
              "e extraordinário, valuation calculado dos dados brutos, "
              "eventos societários da CVM e alertas de qualidade dos dados) e "
              "pede um parecer à IA. O veto é só para caso grave e "
              "documentado: a empresa sai, e o PRÓXIMO do ranking DO MESMO "
              "segmento fica com a vaga, com o motivo registrado. Vem DEPOIS "
              "da estatística e nunca altera score, FDR ou Rank-IC. Se a IA "
              "falhar, ninguém é vetado. Sem IA configurada, a opção fica "
              "desligada."),
}


def valores_iniciais() -> dict[str, Any]:
    """Defaults dos controles com o perfil recomendado semeado por cima."""
    valores = {p["chave"]: p["padrao"] for p in PARAMETROS}
    valores.update(PRESETS[RECOMENDADO].valores)
    return valores


#: Filtro nota + fatores na rota líder. Fica fora de ``PARAMETROS`` como o
#: parecer qualitativo: no Streamlit a caixa mora em
#: ``views/portfolio_b3_nota_fatores.py`` e não entra no perfil. Rótulo e ajuda
#: vêm de ``core.b3_nota_fatores_tela``, os mesmos da tela antiga.
def _parametro_filtro_nf() -> dict:
    from core.b3_nota_fatores_tela import AJUDA_FILTRO_LIDER, ROTULO_FILTRO_LIDER
    return {"chave": "pb3_filtro_nf", "rotulo": ROTULO_FILTRO_LIDER,
            "tipo": "booleano", "grupo": GRUPO_ELEGIBILIDADE,
            "ajuda": AJUDA_FILTRO_LIDER, "padrao": False}


PARAMETRO_FILTRO_NF: dict = _parametro_filtro_nf()


def separar_filtro_nf(brutos: Mapping[str, object] | None
                      ) -> tuple[dict[str, object], bool]:
    """Tira a caixa do filtro dos controles e devolve ``(resto, ligado)``.

    ``normalizar_valores`` recusa chave fora de ``PARAMETROS``; o filtro é
    lido aqui, com a mesma regra de valor lógico."""
    resto = dict(brutos or {})
    bruto = resto.pop(PARAMETRO_FILTRO_NF["chave"], None)
    return resto, (False if bruto is None else _como_bool(bruto))


def _como_bool(bruto: object) -> bool:
    if isinstance(bruto, bool):
        return bruto
    texto = str(bruto).strip().lower()
    if texto in ("1", "true", "sim", "on"):
        return True
    if texto in ("0", "false", "nao", "não", "off", ""):
        return False
    raise ValueError(f"valor lógico inválido: {bruto!r}")


def normalizar_valores(brutos: Mapping[str, object] | None) -> dict[str, Any]:
    """Valores dos controles validados contra a especificação.

    Parte de ``valores_iniciais`` e sobrepõe o que veio. Chave desconhecida,
    opção fora da lista ou número fora da faixa do widget levantam
    ``ValueError`` -- a API não aceita o que a tela não permitiria escolher.
    """
    valores = valores_iniciais()
    for chave, bruto in (brutos or {}).items():
        spec = _POR_CHAVE.get(chave)
        if spec is None:
            raise ValueError(f"controle desconhecido: {chave}")
        if bruto is None:
            continue
        if spec["tipo"] == "opcao":
            permitidas = [o["valor"] for o in spec["opcoes"]]
            if bruto not in permitidas:
                raise ValueError(f"{chave}: opção inválida")
            valores[chave] = bruto
        elif spec["tipo"] == "booleano":
            valores[chave] = _como_bool(bruto)
        else:
            try:
                numero = float(bruto)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                raise ValueError(f"{chave}: número inválido") from None
            if not math.isfinite(numero):
                raise ValueError(f"{chave}: número inválido")
            if numero < spec["min"]:
                raise ValueError(f"{chave}: abaixo de {spec['min']}")
            if numero > spec["max"]:
                raise ValueError(f"{chave}: acima de {spec['max']}")
            if spec["inteiro"]:
                if numero != int(numero):
                    raise ValueError(f"{chave}: precisa ser inteiro")
                valores[chave] = int(numero)
            else:
                valores[chave] = numero
    return valores


# ------------------------------------------------- valores para a execução ---


def modo_criterio(rotulo: str) -> str:
    """``economico``, ``sinal`` ou ``retorno`` a partir do rótulo escolhido."""
    if rotulo.startswith("Econômico"):
        return "economico"
    if rotulo.startswith("Sinal"):
        return "sinal"
    return "retorno"


def janela_validacao(rotulo: str) -> tuple[bool, int]:
    """(walk_forward, anos da janela única) a partir do rótulo escolhido."""
    return "Walk-forward" in rotulo, 3 if "36" in rotulo else 2


def usa_piso_ew(rotulo: str) -> bool:
    return rotulo == "Exigir margem mínima"


def params_de_valores(valores: Mapping[str, Any]) -> dict[str, Any]:
    """Os valores que a execução usa, convertidos dos rótulos e porcentagens."""
    criterio = modo_criterio(valores["pb3_criterio_aprov2"])
    walk_forward, janela_anos = janela_validacao(valores["pb3_janela_val"])
    return {
        "aporte_mensal": float(valores["pb3_aporte"]),
        "ano_inicio": int(valores["pb3_ano_ini"]),
        "incluir_saidas": bool(valores["pb3_incluir_saidas"]),
        "criterio_modo": criterio,
        "usar_gate_sinal": criterio == "sinal",
        "walk_forward": walk_forward,
        "janela_val_anos": janela_anos,
        "thr_selic_pct": float(valores["pb3_thr_selic_hist"]),
        "min_empresas_grupo": int(valores["pb3_min_empresas"]),
        "usar_ew_como_criterio": usa_piso_ew(valores["pb3_ew_floor_mode2"]),
        "thr_ew_pct": float(valores["pb3_thr_ew_oos24"]),
        "exigir_vantagem_selecao": bool(valores["pb3_exigir_vantagem_sel"]),
        "min_mcap": TAMANHOS[valores["pb3_min_mcap"]],
        "min_adtv": LIQUIDEZES[valores["pb3_min_adtv"]],
        "max_anos_lideranca": int(valores["pb3_max_anos"]),
        "min_anos_dre": int(valores["pb3_min_anos_dre"]),
        "exigir_resiliencia": bool(valores["pb3_resiliencia"]),
        "thr_roic_spread": float(valores["pb3_roic_spread"]) / 100.0,
        "piso_qualidade": bool(valores["pb3_piso_qualidade"]),
        "teto_setor": float(valores["pb3_teto_setor"]) / 100.0,
        "teto_ciclico": float(valores["pb3_teto_ciclico"]) / 100.0,
        "cheapness_weight": float(valores["pb3_cheapness"]) / 100.0,
        "macro_mode": valores["pb3_macro_mode"],
        "cap_adaptativo": bool(valores["pb3_cap_adaptativo"]),
        "diversificar_corr": bool(valores["pb3_diversificar_corr"]),
        "corr_threshold": float(valores["pb3_corr_threshold"]),
        "corr_alpha": float(valores["pb3_corr_alpha"]) / 100.0,
        "mostrar_segmentos": bool(valores["pb3_audit"]),
    }


# ---------------------------------------------------------------- textos ---

INTRO = ("Escolha um perfil e clique em **Gerar portfólio B3**. A carteira padrão "
         "é a rota de valor; as outras estratégias ficam no seletor que aparece "
         "depois.")
TITULO_PARAMETROS = "⚙️ Parâmetros avançados"
LEGENDA_PARAMETROS = ("O perfil preenche os parâmetros abaixo. Ajuste apenas o que "
                      "quiser personalizar.")
TITULO_APROVACAO = "Como os segmentos são aprovados"
ROTULO_BOTAO = "Gerar portfólio B3"

APROVACAO_EW_LIGADO = (
    "✅ O piso **vs Pesos Iguais** está ligado. Neste modo ele "
    "vale sobre o histórico inteiro: o segmento precisa passar "
    "nos **dois** exames (Selic **e** 1/N).")
APROVACAO_EW_DESLIGADO = (
    "⚠️ O piso **vs Pesos Iguais** está desligado: o segmento "
    "passa só por bater a Selic. Sem esse segundo exame, nada "
    "garante que a seleção supere a divisão igual entre as "
    "empresas do próprio segmento.")
APROVACAO_ECONOMICO = (
    "**Como a aprovação funciona — modo Econômico (Brasil):** um "
    "segmento passa quando **rende mais que o Tesouro Selic no "
    "histórico**, pela margem definida acima. Este critério "
    "**econômico** aguenta amostra pequena e mercado instável. "
    "Estudos acadêmicos mostram que o critério econômico vence nos "
    "ciclos ruins, que dominam a B3. A **estatística** serve só de "
    "**freio**: ela **reprova** o segmento cujo sinal seja "
    "**claramente anti-preditivo** (Rank-IC < −0,05, ou seja, o "
    "score ordena as empresas ao contrário do retorno que elas "
    "tiveram depois). Ela **NÃO exige** prova de significância, "
    "pois na B3 (poucas empresas, história curta) isso reprovaria "
    "quase tudo. As colunas de valor-p e Rank-IC são só "
    "**diagnóstico**. Não decidem a aprovação.")
APROVACAO_ESTATISTICO = (
    "**Como a aprovação funciona — modo estatístico:** um segmento "
    "passa quando prova **habilidade de seleção**. Isso quer dizer "
    "duas coisas. Primeira: supera a carteira de **Pesos Iguais** "
    "do próprio segmento, com **significância estatística** "
    "(Benjamini-Hochberg, q ≤ 10%, + valor-p unilateral), na "
    "**janela de validação fora da amostra**. Segunda: tem **poder "
    "preditivo** consistente (≥ 2 anos de Rank-IC positivo). O "
    "teste é **neutro ao cenário da economia**: se o segmento todo "
    "caiu, os Pesos Iguais caíram junto. A **margem vs Selic** é só "
    "**diagnóstico** e **não reprova**.")
DETALHE_ESTATISTICO = (
    "Modo estatístico exige amplitude estatística que a B3 raramente "
    "tem — se aprovar pouco, use o modo Econômico (Brasil).")
GLOSSARIO_APROVACAO = (
    "📖 **Glossário:** *Pesos Iguais* = carteira que põe o mesmo valor "
    "em cada empresa do segmento (referência, sem escolha). *Fora da "
    "amostra / janela de validação* = os ~24 meses finais, que o modelo "
    "não usou para se montar. *Significância / valor-p* = chance de o "
    "resultado ser sorte (quanto menor, melhor). *Falsos positivos "
    "(Benjamini-Hochberg)* = ajuste por testar dezenas de segmentos de "
    "uma vez. *Poder preditivo (Rank-IC)* = correlação, de −1 a +1, "
    "entre a ordem do score e a ordem dos retornos que as empresas "
    "tiveram depois. 0 é ordem aleatória, +0,05 a +0,10 já é um fator "
    "útil e acima de +0,10 é raro. Não é retorno: +0,09 não quer dizer "
    "9% a mais.")


def textos_aprovacao(criterio_modo: str, usar_ew_como_criterio: bool) -> dict[str, Any]:
    """Legendas do quadro "Como os segmentos são aprovados".

    ``legendas`` sai na ordem da tela; ``detalhes`` é o texto técnico que a
    tela manda para o rodapé (``detalhe_tecnico``) no modo estatístico.
    """
    if criterio_modo == "economico":
        piso = APROVACAO_EW_LIGADO if usar_ew_como_criterio else APROVACAO_EW_DESLIGADO
        return {"legendas": [piso, APROVACAO_ECONOMICO, GLOSSARIO_APROVACAO],
                "detalhes": []}
    return {"legendas": [APROVACAO_ESTATISTICO, GLOSSARIO_APROVACAO],
            "detalhes": [DETALHE_ESTATISTICO]}


# ---------------------------------------------------------------- perfil ---

TITULO_PERFIL = "Perfil de configuração"
AJUDA_PERFIL = ("Combinações cujo efeito foi MEDIDO no universo real. Aplicar um "
                "perfil sobrescreve os parâmetros avançados; depois disso você "
                "pode ajustar o que quiser — o app avisa se a alteração tiver "
                "custo conhecido.")
ROTULO_APLICAR = "Aplicar perfil"
TEXTO_PERSONALIZADO = ("Os controles não correspondem a nenhum perfil medido. Para voltar "
                       f"ao padrão, escolha “{RECOMENDADO}” e clique em Aplicar perfil.")


def chaves_de_perfil() -> list[str]:
    chaves: list[str] = []
    for preset in PRESETS.values():
        for chave in preset.valores:
            if chave not in chaves:
                chaves.append(chave)
    return chaves


def estado_perfil(valores: Mapping[str, Any]) -> dict[str, Any]:
    """Selo, tom e alertas do estado ATUAL dos controles."""
    atual = {chave: valores.get(chave) for chave in chaves_de_perfil()}
    ativo = identificar_perfil(atual)
    alertas = avaliar_configuracao(atual)
    tom = ("positivo" if ativo != PERSONALIZADO and not alertas
           else "alerta" if alertas else "info")
    return {"ativo": ativo, "selo": ativo if ativo != PERSONALIZADO else "Personalizada",
            "tom": tom, "alertas": alertas,
            "personalizado": TEXTO_PERSONALIZADO if ativo == PERSONALIZADO else None}


def perfis() -> list[dict[str, Any]]:
    """Os perfis medidos, com valores, evidências e ressalva."""
    return [{"nome": nome, "resumo": p.resumo, "valores": dict(p.valores),
             "evidencias": list(p.evidencias), "ressalva": p.ressalva or None}
            for nome, p in PRESETS.items()]
