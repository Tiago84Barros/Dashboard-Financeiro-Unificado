"""Conteúdo da 📚 Documentação, sem Streamlit: fluxogramas, nós e dicionários.

A tela do Streamlit (``views/documentacao.py``) e a API da versão web
(``api/configuracoes_payload.py``) leem daqui. Texto, ordem das abas e o
detalhe de cada etapa moram num lugar só: as duas telas mostram a mesma
coisa sem cópia (regra dos gêmeos, CLAUDE.md).

Mudou a estrutura de uma tela? O fluxo dela é editado aqui -- ``FlowSpec``,
nós, notas -- e a aba nova entra em ``ABAS``.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FlowNode:
    id: str
    title: str
    layer: str
    summary: str
    contains: tuple[str, ...]
    why: str


@dataclass(frozen=True)
class FlowSpec:
    key: str
    title: str
    subtitle: str
    rows: tuple[tuple[str, tuple[str, ...]], ...]
    nodes: dict[str, FlowNode]
    default: str
    notes: tuple[str, ...] = ()
    # Tela do menu que o fluxo explica, sem emoji ("" = transversal, como
    # Qualidade dos dados) e as subabas dela que ele cobre, com o nome exato
    # da tela. A guarda ``tests/test_configuracoes_sincronizadas.py`` cobra
    # que cada subaba do menu seja declarada e nomeada no texto do fluxo.
    tela: str = ""
    abas: tuple[str, ...] = ()


def _node(
    id_: str,
    title: str,
    layer: str,
    summary: str,
    contains: tuple[str, ...],
    why: str,
) -> FlowNode:
    return FlowNode(id_, title, layer, summary, contains, why)


FLOW_CRIACAO_PORTFOLIO = FlowSpec(
    key="criacao_portfolio",
    title="Criação de portfólio B3",
    subtitle=(
        "Subaba Criação de Portfólio de Empresas B3: setores, subsetores e segmentos "
        "entram no motor; o app testa desempenho e mostra a estratégia escolhida no "
        "seletor: rota de valor (padrão), nota + fatores ou a líder de cada "
        "segmento. As três, e a lista de 20 empresas do estudo dentro da rota, podem "
        "ser salvas como carteira modelo."
    ),
    tela="Empresas B3",
    abas=("Criação de Portfólio",),
    rows=(
        ("Dados", ("setores_cp", "historico_cp", "macro_cp")),
        ("Segmentação", ("setor_cp", "subsetor_cp", "segmento_cp")),
        ("Motor", ("variacao_cp", "score_cp", "lideres_cp")),
        ("Simulação", ("backtest_cp", "comparacao_cp", "aprovacao_cp")),
        ("Portfólio", ("pesos_cp", "salvar_cp", "rota_valor_cp", "ampla_cp")),
    ),
    default="setores_cp",
    nodes={
        "setores_cp": _node(
            "setores_cp", "Escolha do universo", "Dados",
            "Carrega todas as empresas B3 cobertas e organiza por setor, subsetor e segmento.",
            ("load_setores()", "Tickers elegíveis", "Nome da empresa e classificação setorial"),
            "É o ponto de partida para que cada empresa seja julgada dentro de um grupo econômico justo.",
        ),
        "historico_cp": _node(
            "historico_cp", "Histórico de indicadores", "Dados",
            "Busca múltiplos e DRE históricos para cada ticker, exigindo um mínimo de anos válidos.",
            ("load_multiplos_todos()", "load_multiplos_historico_batch()", "Histórico DRE mínimo"),
            "Sem histórico suficiente, o modelo evita aprovar segmentos que parecem bons por uma única observação.",
        ),
        "macro_cp": _node(
            "macro_cp", "Cenário macro", "Dados",
            "Carrega Selic e demais variáveis macro para simular benchmark e ajustar o score. "
            "O desempenho safra a safra usa a Selic realizada mês a mês; a meta do ano só "
            "cobre mês sem dado, e esses meses aparecem nomeados. As duas visões do "
            "gráfico usam as carteiras escolhidas em abril de cada ano, lidas das "
            "medições gravadas (rota de valor, líder de cada segmento e nota + "
            "fatores, as três líquidas do custo do giro, ao lado de pesos iguais, "
            "Selic e Ibovespa). A rota sai da comparação de estratégias gravada e "
            "só entra quando os pesos iguais dela batem com os da tabela. "
            "Ano a ano: uma barra por safra e a contagem de safras em que cada "
            "carteira rendeu mais que os pesos iguais. Acumulado: linha do R$ 1 "
            "encadeado, com um card por série com o R$ 1 final e a taxa ao ano; "
            "é o resultado do período, a prova segue o teste ano a ano. Os três "
            "cartões do topo e a tabela leem as mesmas medições. Na rota de valor, "
            "uma linha por safra com a rota líquida e bruta, a diferença para a "
            "Selic e para os pesos iguais, a líder, a nota + fatores, o custo e "
            "as ações compradas. Na líder, a líder líquida, bruta e com IR, a "
            "diferença para a Selic e para os pesos iguais, giro, custo e as "
            "maiores posições. O bloco "
            "\"O que esperar da safra vigente\" lê as mesmas safras medidas para "
            "as faixas contra a Selic e os pesos iguais, e o Rank-IC de cada ano "
            "do universo inteiro, sem portão e fora da amostra "
            "(data/vantagem_oos.json), para \"Ordena?\" e \"Fragilidade\"; ele "
            "mede a líder de cada segmento, também na rota de valor. Sem "
            "essas medições, ele volta à reconstrução com os segmentos de hoje e "
            "diz isso na tela.",
            ("load_selic_macro()", "load_selic_mensal()", "load_macro_history()", "Taxa Selic média de fallback"),
            "A comparação contra Selic é essencial porque o investidor brasileiro sempre tem uma alternativa de renda fixa.",
        ),
        "setor_cp": _node(
            "setor_cp", "Setor", "Segmentação",
            "Primeiro nível de agrupamento: bancos, energia, consumo, materiais, saúde e outros.",
            ("Pesos setoriais", "Comparação ampla", "Contexto de negócio"),
            "Define quais indicadores recebem mais peso.",
        ),
        "subsetor_cp": _node(
            "subsetor_cp", "Subsetor", "Segmentação",
            "Nível intermediário que refina empresas com dinâmicas econômicas parecidas.",
            ("Grupo operacional", "Filtro de comparabilidade", "Fallback quando o segmento é pequeno"),
            "Ajuda a evitar comparações grosseiras dentro de setores grandes.",
        ),
        "segmento_cp": _node(
            "segmento_cp", "Segmento", "Segmentação",
            "Menor unidade do motor: cada segmento passa por score, líderes e backtest.",
            ("Tickers do segmento", "Score anual", "Histórico de liderança"),
            "É a camada mais próxima do desenho manual: segmento gera variáveis, score, empresas e líder.",
        ),
        "variacao_cp": _node(
            "variacao_cp", "Variáveis do segmento", "Motor",
            "Seleciona indicadores relevantes e calcula score ano a ano com lag de "
            "publicação, respeitando a data em que cada dado ficou disponível (point-in-time).",
            ("Pesos do setor", "Snapshot até N-1", "AvailableAt (vintages) <= abril do ano", "Indicadores saneados"),
            "Garante que o modelo de compra em um ano só use dados que já existiam "
            "naquela data — sem look-ahead bias.",
        ),
        "score_cp": _node(
            "score_cp", "Score e pesos", "Motor",
            "Ordena empresas, aplica penalidade de liderança recorrente e calcula pesos proporcionais ao score.",
            ("Decay penalty", "Heurística top-N", "Gamma tilt", "Cap e soft cap"),
            "O objetivo é escolher líderes sem deixar a carteira virar uma aposta concentrada em uma única empresa.",
        ),
        "lideres_cp": _node(
            "lideres_cp", "Líderes", "Motor",
            "Identifica a melhor empresa, e opcionalmente a maior participação histórica quando ainda faz sentido. "
            "Na rota \"Líder de cada segmento\", a caixa \"Filtro nota + fatores (em teste)\", "
            "desmarcada por padrão, tira da líder quem está entre os 30% de pior sinal "
            "nota + fatores de hoje, depois do piso de qualidade. Entra a próxima do mesmo "
            "segmento que passe pela guarda de entrada e pelo piso; sem substituta, a vaga "
            "se perde. As piores ficam barradas também na Inteligência dos Ativos, no "
            "parecer da IA, na troca ON/PN de liquidez e na diversificação. A caixa avisa "
            "quando a medição é de outro perfil. A tela lista as trocas e a carteira salva "
            "registra se o filtro estava ligado.",
            ("Líder por score", "Maior participação", "Recência de liderança", "Rank atual",
             "Filtro nota + fatores: core/b3_nota_fatores.py::trocar_piores, a mesma regra da medição",
             "data/oos_lider_filtro_nota_fatores_b3.json (scripts/medir_lider_filtro_nota_fatores_b3.py)"),
            "Une desempenho quantitativo com continuidade histórica do segmento. O filtro testa "
            "se o sinal amplo, o único com ganho medido, melhora a carteira concentrada; "
            "a regra registrada antes de medir só o liga por padrão se a diferença "
            "pareada líquida, safra a safra, tiver intervalo de 95% acima do zero.",
        ),
        "backtest_cp": _node(
            "backtest_cp", "Simulação mensal", "Simulação",
            "Reconstrói aportes mensais nos líderes de cada ano com preço mensal ajustado: "
            "primeiro do banco de mercado (market.historical_prices) e, na falta dele, do "
            "yfinance. O backtest roda com dividendos=None, porque o adjusted_close já é "
            "retorno total.",
            ("_batch_yf_precos_mensais()", "adjusted_close (retorno total)",
             "dividendos=None, sem dupla contagem", "Aporte mensal",
             "Rebalanceamento anual dos novos aportes"),
            "Transforma a ideia em uma trilha de patrimônio acumulado. Somar dividendos ao "
            "preço ajustado contaria o mesmo provento duas vezes.",
        ),
        "comparacao_cp": _node(
            "comparacao_cp", "Comparação", "Simulação",
            "Compara o patrimônio da estratégia com Tesouro Selic e equal-weight do próprio "
            "segmento — tanto no histórico cheio quanto no holdout final de ~24 meses, que é a base da aprovação.",
            ("Valor estratégia", "Valor Selic", "Valor equal-weight", "Margens no histórico", "Margens no holdout OOS ~24m"),
            "Uma empresa líder precisa provar valor contra alternativas simples — e, sobretudo, "
            "fora da janela usada para desenvolver a estratégia.",
        ),
        "aprovacao_cp": _node(
            "aprovacao_cp", "Aprovação do segmento", "Simulação",
            "O seletor Critério de aprovação tem três modos. Econômico (Brasil), o padrão "
            "dos perfis, aprova pela margem contra a Selic no histórico cheio (e contra "
            "Pesos Iguais, se o piso estiver ligado), e a estatística só serve de trava: "
            "reprova apenas sinal claramente antipreditivo (Rank-IC < −0,05 — o Rank-IC "
            "é a correlação, de −1 a +1, entre a ordem do score e a ordem dos retornos "
            "do ano seguinte). Sinal "
            "fundamental (Rank-IC) e Retorno de 24m (FDR), o mais frágil, exigem poder "
            "preditivo positivo e significância, e neles a margem contra a Selic vira "
            "diagnóstico.",
            ("Econômico (Brasil): margem vs Selic decide; padrão dos perfis",
             "Sinal fundamental (Rank-IC): Rank-IC médio positivo em 2 anos ou mais e p-valor do IC significante",
             "Retorno de 24m (FDR): Rank-IC positivo e retorno de validação aprovado pela correção FDR (q ≤ 10%)",
             "Em todos: o excesso mensal sobre Pesos Iguais na validação vira intervalo de 90%; intervalo inteiro abaixo de zero reprova",
             "Em todos: liderança recente; resiliência (ROIC > Selic) é filtro opcional",
             "Status do bloco: ✅ Aprovado, ⚠️ Abaixo da margem ou ❌ Falhou vs Selic"),
            "O modo econômico responde à pergunta do investidor brasileiro (vale mais que a "
            "renda fixa?); os modos estatísticos respondem se o score tem habilidade de "
            "seleção. O teste de seleção vale nos três, para que nenhum modo aprove um "
            "segmento que perdeu dos próprios pares na validação.",
        ),
        "pesos_cp": _node(
            "pesos_cp", "Montagem do portfólio", "Portfólio",
            "Remove duplicatas, consolida motivos e distribui empresas selecionadas por peso e setor. "
            "Quem entrou pelo piso de qualidade ou pela Inteligência dos Ativos vem etiquetado "
            "no card da líder; o afrouxamento do piso e a vaga que ficou sem substituto vão "
            "para Configurações → Restrições. Quando os líderes não fecham nos limites de "
            "concentração, a carteira normal continua na tela com um aviso: os pesos "
            "passam do limite, a camada macro não é aplicada e o botão de salvar fica "
            "desligado; por isso a medição fora da amostra conta essas safras (poucos "
            "ativos para o limite ou tetos de setor e ciclo que não cabem juntos) como "
            "caixa a Selic, e os pesos da tela vão só para uma sensibilidade à parte -- "
            "a mesma regra da Seleção de FIIs. Só quando nenhum segmento "
            "deixa líder entra a composição para revisão, com a mesma nota: uma empresa por "
            "segmento, aprovados no backtest primeiro, e o card diz se o segmento foi aprovado. "
            "Abaixo dela vêm os mesmos painéis da carteira normal, a começar pela distribuição "
            "setorial, em que o dinheiro sem aplicar aparece como \"Não alocado\". A nota é "
            "percentil dentro do segmento entre as compráveis de hoje: segmento com uma só "
            "comprável não tem par, o card diz \"sem par comparável\" em vez de 0,0 e essa "
            "nota fica fora do score médio.",
            ("Lista de empresas líderes", "Score médio sem as notas sem par", "Alpha médio",
             "Distribuição setorial"),
            "É a transição do motor por segmento para uma carteira única e acionável.",
        ),
        "salvar_cp": _node(
            "salvar_cp", "Salvar modelo", "Portfólio",
            "Persiste a carteira sugerida como portfólio B3 ativo do usuário.",
            ("b3_portfolio_models", "b3_portfolio_model_items", "Parâmetros e métricas JSON"),
            "Esse registro vira a base da Avaliação de Portfólio e aparece no Dashboard Geral.",
        ),
        "rota_valor_cp": _node(
            "rota_valor_cp", "Rota de valor (estratégia padrão)", "Portfólio",
            "Estratégia padrão da aba desde 26/11/2026, por escolha do usuário depois "
            "da comparação das 21 estratégias (§29 do guia): o seletor \"Estratégia\", "
            "logo depois dos testes complementares, abre nela. Compra em pesos iguais "
            "todo nome com nota de hoje que a rota de valor classifica como "
            "oportunidade: valor justo pelo menos 20% acima do preço (média de "
            "Graham e Bazin disponíveis) e solvência dentro dos limites (dívida/PL até "
            "2,5, liquidez corrente de 1 ou mais, FCO positivo). A Selic da ressalva de "
            "ROIC é a do ano anterior à safra, como na medição. Seis cards mostram a "
            "medição gravada: excesso líquido sobre pesos iguais com intervalo de 95%, "
            "o mesmo depois do IR, a tendência da renda, os anos de queda da renda, o "
            "capital final só pelo preço e a renda total, sempre ao lado de pesos "
            "iguais; uma tabela abre a renda safra a safra. A lista de hoje sai depois "
            "de rodar a aba, com a nota da rota, o desconto, a folga de solvência e o "
            "motivo; de janeiro a março é prévia. Depois vêm os cards das empresas "
            "(logo, nome e o motivo da rota), a pizza por setor e os Patches 1-5, "
            "os mesmos da líder (função única); no Patch 1 a régua é a nota da rota, "
            "e os Patches 2 e 4 avisam que medem a estratégia de líder. Por fim, o "
            "desempenho safra a safra e a metodologia. Não chama LLM e pode ser salva como "
            "carteira modelo. Logo abaixo do seletor, um quadro põe as três estratégias "
            "lado a lado, da mesma medição, e diz de que investidores vem cada regra "
            "(core/b3_veredito_estrategias.py): bom resultado no teste e regra "
            "conhecida dão \"aceitável, não provada\", nunca prova. A tela avisa quando a medição é de outra versão ou "
            "de outro perfil. A nota 🧩 Onde este portfólio entra no seu patrimônio diz "
            "quanto do patrimônio a estratégia (ou, sem ela, o estudo: 30%) reserva para "
            "ações da B3 (views/estrategia_referencia.py). Desde 30/12/2026, a rota traz "
            "também a Lista do estudo: as 20 primeiras empresas, em partes iguais, uma "
            "ação por empresa (a mais negociada). Ela tem o próprio botão de salvar e "
            "não tem limite por setor; é aceitável, não provada.",
            ("core/b3_estrategias_fundamentalistas.py: carteira_rota_valor, a regra da medição",
             "core/b3_lista_estudo.py: a lista de 20 empresas do estudo 30/20/40/10",
             "core/b3_value_route.py: rank_value_opportunities",
             "data/oos_comparacao_estrategias_b3.json (scripts/comparar_estrategias_b3.py)",
             "Sem guarda de entrada, piso de qualidade, portão de LLM nem tetos de setor",
             "Nove safras; vantagem concentrada em 2020; giro de ~63% ao ano"),
            "Na comparação da §29 (renda medida pelo pregão diário, só o provento "
            "observado) ela tem o maior retorno sobre pesos iguais com intervalo acima "
            "de zero (+16,3 pp ao ano), a renda em dinheiro crescendo mais (25,1% "
            "contra 20,4% ao ano), com 2 quedas como pesos iguais, e capital final "
            "quase o dobro: passa nas três regras e é também a escolha da regra. "
            "Passa por pouco: antes, com o provento estimado na renda, caía em 3 anos "
            "e a regra escolhia a nota + fatores. Se as duas escolhas divergirem, a "
            "tela avisa. Com IR o intervalo encosta no zero, e sem 2020 a vantagem cai "
            "para +5,8 pp: a tela diz as duas coisas.",
        ),
        "ampla_cp": _node(
            "ampla_cp", "Nota + fatores", "Portfólio",
            "Estratégia padrão da aba de 20/11/2026 a 26/11/2026; hoje é a segunda "
            "opção do seletor \"Estratégia\". \"Líder de cada segmento\", a "
            "terceira, leva à carteira concentrada, com o portão de LLM. "
            "Esta rota mostra esta seção, o botão de salvar, o desempenho safra a safra e a "
            "metodologia, e não chama LLM. Em vez de escolher o "
            "líder de cada segmento, junta todo nome com nota de hoje, tira os 30% de "
            "pior sinal e divide igualmente entre o resto. O sinal é a média do "
            "percentil da nota com o percentil de três fatores: momento 12-1, baixa "
            "volatilidade em 36 meses e o último ROE publicado antes de abril. Nome sem "
            "fator fica no meio (50). A carteira é refeita uma vez por ano, em abril; "
            "de janeiro a março a lista sai como prévia. Os três cards mostram a "
            "medição fora da amostra gravada (excesso líquido sobre pesos iguais, com "
            "intervalo de 95%), a mesma régua só com a nota e a líder de cada segmento. "
            "Outros três cards encadeiam R$ 1 pelas mesmas safras (nota + fatores, só "
            "a nota e pesos iguais), com a taxa composta ao ano: é resultado do "
            "período, não prova, que continua sendo o teste ano a ano. A tela avisa "
            "quando a medição é de outra versão ou de outro perfil.",
            ("core/b3_nota_fatores.py: a regra, a mesma da medição",
             "core/b3_nota_fatores_tela.py: lista, cards e avisos, os mesmos no Streamlit e na web",
             "data/oos_nota_fatores_b3.json (scripts/medir_nota_fatores_b3.py)",
             "Sem guarda de entrada, piso de qualidade, portão de LLM nem tetos de setor",
             "Nove safras: efeito pequeno, um ano ruim apaga a vantagem"),
            "Tirar os piores foi a única estratégia com ganho medido fora do zero na B3 "
            "(+2,5 pp ao ano sobre pesos iguais); a líder de cada segmento tem intervalo "
            "que cruza o zero. Por isso foi a padrão até a comparação da §29. Ali ela "
            "passa nas três regras, mas a rota de valor também passa e rende muito "
            "mais (+16,3 pp ao ano contra +1,7): a regra e o usuário escolhem a rota. "
            "Segue no seletor, na mesma régua da líder.",
        ),
    },
    notes=(
        "Na web, os cartões das líderes trazem o logo, e os textos longos da medição da nota + fatores e do "
        "Rank-IC não aparecem: ficam só no Streamlit.",
        "Na web, a tela de criação da carteira mostra um globo com a cidade da sede de cada empresa (CVM). "
        "Os lugares vêm de data/public/globo_empresas.json.gz, gerado do armazém local por "
        "scripts/gerar_globo_empresas.py e servido por GET /api/globo/{mercado}. Quem não tem lugar "
        "conhecido fica fora e é contado na tela; o globo não entra em nota nem peso.",
        "Na web, o botão Gerar portfólio B3 roda a seleção no servidor sem gravar nada e mostra o seletor de estratégia com a rota de valor, a nota + fatores e a líder de cada segmento (os textos e contas saem de core/b3_rota_valor.py, core/b3_nota_fatores_tela.py e core/b3_lider_selecao.py, os mesmos do Streamlit; a líder da web roda o parecer da IA só com a caixa dele marcada, pela rota de escrita POST /api/chat/empresas-b3/criacao/rodar-com-portao, com o token de escrita e a mesma regra do Streamlit, core/b3_lider_selecao.aplicar_gate_qualitativo, e aplica a camada macro com a mesma regra do Streamlit, core/b3_lider_selecao.aplicar_macro, e mostra em cada cartão o peso antes do ajuste; logo abaixo do aviso macro, o quadro da trajetória macro desde 2010 usa a rota GET /criacao/trajetoria, que reaplica core.macro_data.b3_weights.apply_b3_macro, com os mesmos tetos, à carteira líder guardada pela API daquela geração por 15 minutos, sem gravar nada) e, abaixo, o desempenho safra a safra (core/b3_safras_tela.py e core/b3_aprovacao_segmento.py, também os mesmos do Streamlit), com o bloco \"O que esperar da safra vigente\" (core/b3_safras_expectativa.py, o mesmo do Streamlit); os preços mensais vêm só do armazém local, sem yfinance. Na líder de cada segmento, o botão Salvar portfólio padrão (uma rota de escrita da API, com o token de escrita) grava a carteira que a API guardou daquela geração por 15 minutos, com os mesmos parâmetros, métricas e regra de bloqueio do Streamlit (core/b3_carteira_gravacao.py); a carteira salva registra se o parecer da IA rodou, com os vetos e as substituições; o filtro nota + fatores tem a mesma caixa do Streamlit (pb3_filtro_nf, desmarcada por padrão; a regra é core/b3_nota_fatores.py::trocar_piores e os textos saem de core/b3_nota_fatores_tela.py), usa a carteira nota + fatores da mesma geração e grava como no Streamlit: ligado só quando rodou, com a versão e as trocas; o modo, o recorte e o giro da camada macro entram como no Streamlit.",
    ),
)


FLOW_SIMULADOR = FlowSpec(
    key="simulador_portfolio",
    title="Simulação (Criação de portfólio B3)",
    subtitle=(
        "Por dentro da subaba Criação de Portfólio: o motor _simular_seg_backtest "
        "transforma líderes por segmento em trajetórias de patrimônio, com aportes, "
        "preço ajustado, benchmarks e regras de aprovação."
    ),
    tela="Empresas B3",
    abas=("Criação de Portfólio",),
    rows=(
        ("Preparação", ("precos_sp", "dividendos_sp", "aportes_sp")),
        ("Carteiras paralelas", ("estrategia_sp", "selic_sp", "equal_weight_sp")),
        ("Tempo", ("rebalance_sp", "cotas_sp", "custos_sp")),
        ("Resultado", ("montante_sp", "margem_sp", "stress_sp")),
    ),
    default="precos_sp",
    nodes={
        "precos_sp": _node(
            "precos_sp", "Preços mensais", "Preparação",
            "Lê fechamentos mensais AJUSTADOS (retorno total) do banco market.* "
            "(market.historical_prices); cai no yfinance só se o market.* não estiver ativo "
            "ou falhar, e a fonte usada fica rotulada na série.",
            ("_batch_yf_precos_mensais()", "Colunas por ticker", "adjusted_close (retorno total)",
             "Rótulo de fonte: market.historical_prices, yfinance ou indisponível"),
            "Preço ajustado é a ponte entre score teórico e retorno realmente simulado.",
        ),
        "dividendos_sp": _node(
            "dividendos_sp", "Dividendos", "Preparação",
            "Não há passo separado de dividendos: o preço ajustado (adjusted_close) já "
            "embute proventos e splits reinvestidos, evitando dupla contagem.",
            ("adjusted_close", "Proventos já embutidos", "Sem reinvestimento duplicado"),
            "Reinvestir dividendos por cima do preço ajustado contaria os proventos duas vezes.",
        ),
        "aportes_sp": _node(
            "aportes_sp", "Aporte mensal", "Preparação",
            "Todo mês o simulador injeta novo capital na estratégia, Selic e equal-weight.",
            ("Aporte configurável", "Cotas compradas", "Mês a mês"),
            "A simulação representa acumulação recorrente, não apenas uma compra única.",
        ),
        "estrategia_sp": _node(
            "estrategia_sp", "Estratégia", "Carteiras paralelas",
            "Compra os líderes definidos pelo score do segmento, com pesos ajustados por score e "
            "limites. Quem executa mês a mês é _simular_seg_backtest.",
            ("_simular_seg_backtest()", "Líderes por ano", "Pesos por score", "Cap por ativo", "Soft cap"),
            "Mostra o resultado da tese principal do modelo.",
        ),
        "selic_sp": _node(
            "selic_sp", "Tesouro Selic", "Carteiras paralelas",
            "Acumula o mesmo aporte pela taxa Selic mensalizada de cada ano.",
            ("Selic anual", "Taxa mensal equivalente", "Benchmark de baixo risco"),
            "É a barra mínima para justificar risco de ações no contexto brasileiro.",
        ),
        "equal_weight_sp": _node(
            "equal_weight_sp", "Equal-weight", "Carteiras paralelas",
            "Distribui aportes igualmente entre todos os ativos disponíveis do segmento.",
            ("Todos os tickers do segmento", "Mesmo peso", "Benchmark simples"),
            "Se o score não vence uma regra simples, talvez ele esteja apenas complicando o óbvio.",
        ),
        "rebalance_sp": _node(
            "rebalance_sp", "Virada de ano", "Tempo",
            "No ano novo, o motor recalcula os líderes com dados disponíveis até o ano anterior.",
            ("Publication lag", "Troca de líderes", "Novos pesos para novos aportes"),
            "Evita usar demonstrações financeiras que ainda não tinham sido publicadas.",
        ),
        "cotas_sp": _node(
            "cotas_sp", "Cotas acumuladas", "Tempo",
            "O simulador acumula quantidade de ações por ticker e marca a mercado no fim da série.",
            ("Cotas da estratégia", "Cotas equal-weight", "Valor final por ticker"),
            "Permite ver quais empresas explicaram o patrimônio final.",
        ),
        "custos_sp": _node(
            "custos_sp", "Custos e limites", "Tempo",
            "O custo de transação vem ligado por padrão (CostConfig.brasil_pf_default): "
            "cada compra paga corretagem e meia-spread. A carteira também passa por "
            "limites de concentração e pela reponderação min-variance (Markowitz).",
            ("Corretagem/spread/IR estimados", "Custo ligado por padrão", "Cap de concentração",
             "Min-variance híbrido"),
            "Custos e concentração impedem que o backtest fique bonito demais e pouco executável.",
        ),
        "montante_sp": _node(
            "montante_sp", "Montante final", "Resultado",
            "Calcula o valor acumulado de cada carteira paralela no fim da simulação.",
            ("Valor estratégia", "Valor Selic", "Valor equal-weight", "Contribuição por ativo"),
            "É o número que aparece no desenho como montante antes da comparação.",
        ),
        "margem_sp": _node(
            "margem_sp", "Margens", "Resultado",
            "Transforma montantes em alpha percentual para aprovar ou reprovar segmentos.",
            ("Alpha vs Selic", "Alpha vs equal-weight", "Bloco de cada segmento aprovado"),
            "Ajuda o usuário a entender não só quem ganhou, mas por quanto ganhou.",
        ),
        "stress_sp": _node(
            "stress_sp", "Stress tests", "Resultado",
            "Em Investimentos › 🔍 Análise › 🌪️ Stress, a carteira atual também passa por "
            "choques históricos; o simulador da B3 não roda stress próprio.",
            ("Cenários adversos", "Perda estimada", "Tempo de recuperação"),
            "É a ponte entre retorno esperado e risco suportável.",
        ),
    },
)


FLOW_ANALISE_PORTFOLIO = FlowSpec(
    key="analise_portfolio",
    title="Avaliação de Portfólio (B3)",
    subtitle=(
        "Subaba Avaliação de Portfólio de Empresas B3: explica como a carteira salva é "
        "enriquecida com dados, documentos e LLM para gerar relatório, redistribuição de "
        "pesos e conversa com o portfólio."
    ),
    tela="Empresas B3",
    abas=("Avaliação de Portfólio",),
    rows=(
        ("Base", ("modelo_ap", "items_ap", "macro_ap")),
        ("Enriquecimento", ("multiplos_ap", "dre_ap", "rag_ap")),
        ("LLM", ("empresa_ap", "portfolio_ap", "json_ap")),
        ("Decisão", ("pesos_ap", "relatorio_ap", "chat_ap")),
    ),
    default="modelo_ap",
    nodes={
        "modelo_ap": _node(
            "modelo_ap", "Portfólio salvo", "Base",
            "Carrega o portfólio B3 ativo salvo na criação de portfólio.",
            ("load_active_b3_portfolio_model()", "Parâmetros", "Métricas", "Ano-base"),
            "Sem uma carteira modelo salva, a Avaliação de Portfólio não tem composição para avaliar.",
        ),
        "items_ap": _node(
            "items_ap", "Empresas e pesos", "Base",
            "Organiza cada ativo com ticker, nome, setor, peso, score e alpha histórico.",
            ("Itens do modelo", "Pesos originais", "Score quantitativo", "Alpha vs Selic"),
            "Essa é a fotografia quantitativa antes de chamar a camada qualitativa.",
        ),
        "macro_ap": _node(
            "macro_ap", "Macro atual", "Base",
            "Exibe e injeta no prompt Selic, IPCA, câmbio, PIB e variações recentes.",
            ("load_macro_history()", "Cards macro", "Contexto para sensibilidade setorial"),
            "A mesma carteira pode ser excelente ou perigosa dependendo do regime de juros, inflação e câmbio.",
        ),
        "multiplos_ap": _node(
            "multiplos_ap", "Múltiplos recentes", "Enriquecimento",
            "Carrega histórico de múltiplos de cada empresa para o prompt e para auditoria.",
            ("load_multiplos_historico_batch()", "Últimos 3 anos", "ROE, ROIC, margens, DY, valuation"),
            "Dá ao LLM a base numérica de rentabilidade, preço e balanço.",
        ),
        "dre_ap": _node(
            "dre_ap", "DRE", "Enriquecimento",
            "Busca demonstrações financeiras por empresa para mostrar crescimento, lucro, EBITDA e dívida.",
            ("load_demonstracoes_batch()", "Receita", "EBITDA", "Lucro", "Dívida"),
            "Ajuda a diferenciar empresa barata de empresa deteriorando.",
        ),
        "rag_ap": _node(
            "rag_ap", "Documentos CVM/IPE", "Enriquecimento",
            "Recupera trechos relevantes de documentos corporativos para enriquecer a análise.",
            ("retrieve_chunks()", "format_rag_context()", "Cobertura documental"),
            "Acrescenta fatos textuais que não aparecem nos múltiplos, como eventos, riscos e comunicados.",
        ),
        "empresa_ap": _node(
            "empresa_ap", "Análise por empresa", "LLM",
            "Chama o modelo para cada ativo, com o dossiê da empresa, e pede perspectiva, "
            "riscos, catalisadores, confiança e alocação sugerida.",
            ("generate_company_portfolio_report() (core/portfolio_report_b3.py)", "JSON estruturado",
             "Perspectiva forte/moderada/fraca", "Ação sugerida"),
            "Transforma dados quantitativos em uma tese legível e comparável por ativo.",
        ),
        "portfolio_ap": _node(
            "portfolio_ap", "Análise consolidada", "LLM",
            "Depois das empresas, o LLM avalia o portfólio como conjunto.",
            ("analyze_portfolio_report() (core/portfolio_report_b3.py)", "Qualidade da carteira",
             "Perspectiva 12m", "Pontos fortes e fracos"),
            "Uma boa lista de empresas não garante uma boa carteira; o conjunto precisa ser coerente.",
        ),
        "json_ap": _node(
            "json_ap", "Fallback e validação", "LLM",
            "A resposta é lida como JSON; se falhar, o app usa fallback estruturado para não quebrar a tela.",
            ("_parse_json()", "_fallback_company()", "_fallback_portfolio()"),
            "Mantém a experiência estável mesmo quando a IA responde fora do formato esperado.",
        ),
        "pesos_ap": _node(
            "pesos_ap", "Redistribuição", "Decisão",
            "Combina score quantitativo, score qualitativo, confiança, alpha, perspectiva e a "
            "corroboração entre banco e web para sugerir novos pesos.",
            ("redistribuir_pesos()", "60% quanti + 40% quali",
             "Multiplicador por perspectiva: forte 1,20 · moderada 1,00 · fraca 0,65",
             "Modelo único (sem escolha de modo)",
             "Corroboração banco x web (get_web_evidence_context)",
             "Mín. 2% e máx. 25% por ativo; com poucos ativos o teto acompanha o peso igual"),
            "Ajuda a transformar análise em ação: manter, aumentar, reduzir ou revisar.",
        ),
        "relatorio_ap": _node(
            "relatorio_ap", "Relatório", "Decisão",
            "Mostra síntese executiva, papel dos ativos, riscos, catalisadores e conclusão estratégica.",
            ("Relatório consolidado", "Cards de alocação", "Tags de riscos e catalisadores"),
            "Entrega uma leitura de gestor, não apenas uma tabela.",
        ),
        "chat_ap": _node(
            "chat_ap", "Chat com portfólio", "Decisão",
            "Permite tirar dúvidas sobre a carteira usando o contexto já montado. "
            "chat_coerente() envolve chat_com_portfolio() e confere a resposta contra os "
            "limites da Inteligência dos Ativos.",
            ("chat_coerente()", "chat_com_portfolio()", "build_llm_context_for_portfolio_chat()",
             "Histórico da conversa"),
            "Fecha o ciclo educativo: o usuário pode perguntar por que algo foi sugerido.",
        ),
    },
    notes=(
        "Na web, o botão Executar Análise LLM roda a mesma análise qualitativa (core/analise_portfolio_b3_llm.py, a mesma função do Streamlit): relatório consolidado, alocação do modelo, relatório por empresa e conclusão. A LLM só é chamada no clique, uma análise por vez, por uma rota de escrita da API com o token de escrita.",
        "O relatório do analista da Análise de Empresa também está na tela web: GET /api/empresas-b3/empresa/{ticker}/relatorio, entre o score e o chat, montado pelas mesmas regras e sem IA.",
    ),
)


FLOW_INVESTIMENTOS = FlowSpec(
    key="analise_investimentos",
    title="Análise da carteira atual de investimentos",
    subtitle=(
        "Mostra como a tela Investimentos lê a carteira real, consolida posições e "
        "apresenta, nas subabas Dashboard, Histórico, Proventos Rico e Análise, risco, distribuição, "
        "exposição macro e stress tests."
    ),
    tela="Investimentos",
    abas=("Dashboard", "Histórico", "Proventos Rico", "Análise"),
    rows=(
        ("Fontes", ("positions_ai", "quotes_ai", "dividends_ai")),
        ("Consolidação", ("snapshot_ai", "classes_ai", "setores_ai")),
        ("Análise", ("rentabilidade_ai", "risco_ai", "stress_ai")),
        ("Saída", ("dashboard_ai", "historico_ai", "proventos_rico_ai", "analise_ai", "alertas_ai")),
    ),
    default="positions_ai",
    nodes={
        "positions_ai": _node(
            "positions_ai", "Posições", "Fontes",
            "Lê os snapshots importados (portfolio_position_snapshots) e, na falta deles, a "
            "tabela portfolio_positions, recalculada pelas negociações, para montar a carteira atual.",
            ("portfolio_position_snapshots", "portfolio_positions", "Quantidade", "Preço médio",
             "Total investido", "Moeda"),
            "É a base patrimonial: sem posição correta, toda análise fica torta.",
        ),
        "quotes_ai": _node(
            "quotes_ai", "Cotações", "Fontes",
            "Busca a cotação mais recente de cada ativo e converte USD quando necessário. "
            "O Tesouro Direto não tem cotação de bolsa: vale pelo PU de recompra da curva "
            "oficial (tesouro_market_rates), a mesma ponta do painel do Tesouro e da "
            "Evolução, e só fica com o PU do extrato da B3 quando a curva é mais antiga "
            "que ele — o extrato traz um preço de dias antes da data do relatório. Curva "
            "com mais de 5 dias continua marcando, mas sai como desatualizada, igual à "
            "cotação de bolsa antiga.",
            ("asset_quotes", "tesouro_market_rates", "Preço atual", "FX USD/BRL",
             "Fallbacks"),
            "Marca a carteira a mercado e permite comparar custo com valor atual.",
        ),
        "dividends_ai": _node(
            "dividends_ai", "Proventos", "Fontes",
            "Carrega dividendos e JCP para mostrar renda, yield on cost e histórico.",
            ("dividends", "Eventos", "YoC", "Proventos por ativo"),
            "Renda recebida é parte relevante do retorno total.",
        ),
        "snapshot_ai": _node(
            "snapshot_ai", "Snapshot consolidado", "Consolidação",
            "Agrupa tickers fracionários, reconcilia custo e posição e classifica ativos.",
            ("BBAS3 + BBAS3F", "Venda parcial", "Histórico incompleto", "Tesouro por prefixo"),
            "Resolve detalhes operacionais antes de mostrar números finais.",
        ),
        "classes_ai": _node(
            "classes_ai", "Classes", "Consolidação",
            "Agrupa por Ações BR, FII, ETF, Cripto (inclui ETF de bitcoin da B3), "
            "Tesouro, Renda Fixa, Exterior e outros.",
            ("Valor por classe", "Percentual da carteira", "Rentabilidade por classe"),
            "Ajuda a enxergar a alocação antes de olhar ativo por ativo.",
        ),
        "setores_ai": _node(
            "setores_ai", "Setores", "Consolidação",
            "Agrupa ações e FIIs por setor para medir concentração econômica.",
            ("Setor", "Valor de mercado", "Percentual da carteira"),
            "Duas empresas diferentes podem ter o mesmo risco setorial escondido.",
        ),
        "rentabilidade_ai": _node(
            "rentabilidade_ai", "Rentabilidade", "Análise",
            "Calcula retorno sobre custo, evolução patrimonial e comparações internas.",
            ("Rentabilidade total", "TWRR/evolução", "Top 10 contribuidores"),
            "Mostra se a carteira está ganhando dinheiro e onde.",
        ),
        "risco_ai": _node(
            "risco_ai", "Risco e concentração", "Análise",
            "Mede concentração por ativo, classe e setor, além de indicadores de dependência macro.",
            ("Top 1", "Top 5", "HHI", "Dependências macro"),
            "Ajuda a ver riscos que uma rentabilidade positiva pode esconder.",
        ),
        "stress_ai": _node(
            "stress_ai", "Stress tests", "Análise",
            "Em Análise › 🌪️ Stress (Stress Tests Históricos), aplica à carteira de hoje os "
            "choques de crises passadas, calibrados em dados públicos da B3 e do BCB, para "
            "estimar perda e tempo de recuperação. Um evento ainda em curso (hoje, o Choque "
            "Eleitoral 2026) entra com o choque observado até agora, sem tempo de "
            "recuperação e com as classes de choque não medido nomeadas na tela.",
            ("core/stress_tests.py", "aplicar_todos_cenarios()", "cenario_pior_caso()",
             "Perda percentual", "Perda em R$", "Tempo de recuperação"),
            "Responde a pergunta que importa no susto: quanto isso pode cair?",
        ),
        "dashboard_ai": _node(
            "dashboard_ai", "Subaba 📊 Dashboard", "Saída",
            "Resume a carteira em seções: Visão Geral, Análise de Risco, Distribuição do "
            "Portfólio, Cenário Macroeconômico, Dependências Macro do Portfólio, Ativos "
            "expostos aos fatores macro e Correlação entre ativos. Logo abaixo dos cartões, o "
            "painel 🎯 Sua carteira e a divisão alvo mostra quanto falta em cada parte para a "
            "divisão da estratégia concluída ou para a dos estudos (30/20/40/10).",
            ("_tab_dashboard()", "KPIs", "Radar de risco", "Dependências e correlação",
             "Badges de fonte"),
            "Dá uma visão rápida para quem quer decidir o próximo passo.",
        ),
        "historico_ai": _node(
            "historico_ai", "Subaba 📈 Histórico", "Saída",
            "Mostra Evolução Patrimonial, Proventos e Proventos por ativo. O risco da "
            "carteira e a atribuição contra a meta saíram da aba.",
            ("_tab_historico()", "Evolução Patrimonial com o ganho separado em três partes",
             "Proventos mês a mês ou por ano",
             "Proventos por ativo abre no ano mais recente com pagamento, com todos os "
             "pagadores no gráfico (FIIs inclusive) e a lista de ativos fechada",
             "A tabela por ativo fica fechada em 'Ver tabela por ativo' e mostra a "
             "rentabilidade anual: renda recebida sobre o custo da posição de hoje"),
            "Mostra o caminho do patrimônio e da renda; não mede risco nem compara com a meta.",
        ),
        "proventos_rico_ai": _node(
            "proventos_rico_ai", "Subaba 🏦 Proventos Rico", "Saída",
            "Mostra os créditos que a Rico informou pelo Open Finance: total, mês atual, "
            "barras por mês e a lista de pagamentos. A coluna Situação diz se o app já tinha "
            "o pagamento por outra fonte ou se ele entrou pela Rico.",
            ("core/proventos_rico.py::get_proventos_rico()",
             "open_finance.proventos, gravada pela carga automática do Open Finance",
             "GET /api/investimentos/proventos-rico",
             "Amortização de título público fica fora: é devolução de principal"),
            "É a visão da corretora. Os totais das outras subabas saem de public.dividends e "
            "já incluem estes pagamentos, sem contar duas vezes.",
        ),
        "analise_ai": _node(
            "analise_ai", "Subaba 🔍 Análise", "Saída",
            "Análise do Portfólio em sete subabas: 📋 Visão Geral (com as Posições da "
            "Carteira), 📈 Ações, 🏢 FIIs, 🏦 Tesouro, 🌎 Exterior, 🔔 Alertas e 🌪️ Stress. "
            "Tabelas não é aba desta tela: as posições moram em Visão Geral. A Visão Geral "
            "traz também o Desempenho por Categoria: linhas de retorno de Ações, FIIs, "
            "Empresas Americanas, ETFs Americanos, Tesouro Direto e Renda Fixa, com as "
            "posições de hoje, cada ativo a partir do seu primeiro aporte; abre "
            "com Ações, FIIs, Empresas Americanas, ETFs Americanos e Tesouro Direto, e a legenda liga e desliga as "
            "outras; as linhas ligam os pontos em reta, um por pregão em 6 meses, um por "
            "semana em 12 e 24 meses e no ano, um por mês em 5 anos. "
            "📈 Ações, 🏢 FIIs, 🏦 Tesouro e 🌎 Exterior trazem a Oscilação no período: "
            "o mesmo gráfico recortado para a classe (Exterior junta Empresas "
            "Americanas e ETFs Americanos), com a mesma conta e o mesmo cache "
            "(recorte_da_subaba, no core; a tela só passa o id da subaba). Em "
            "📈 Ações, 🏢 FIIs e 🌎 Exterior, as Médias da classe saem em duas grades: "
            "ponderadas pelo valor de mercado de hoje e pelo custo de aquisição "
            "(total_investido); os indicadores são os mesmos, só o peso muda; custo "
            "imputado pelo mercado (mercado_fallback) ou em dólar pelo câmbio de hoje "
            "(cambio_atual_estimado, fx_rate_compra nulo) fica fora da segunda, "
            "nomeado na tela e no contexto, e o chat da "
            "classe recebe as duas. O chat do "
            "🏦 Tesouro recebe os lotes de cada título (tesouro_lots, do Extrato Analítico; "
            "na falta dele, as compras da Movimentação com a taxa deduzida): data de cada "
            "compra, taxa contratada, taxa de hoje na curva e marcação a mercado, além de "
            "quanto da posição atual esses lotes cobrem. Os chats de Visão Geral, Ações e "
            "FIIs recebem os proventos de cada ano dos ativos da B3 do arquivo publicado, "
            "que não depende do armazém local nem do túnel. O de Visão Geral recebe também "
            "quanto de bolsa combina com a queda tolerada. O cartão de cada ação e FII traz, "
            "no topo, a variação do dia e a do preço atual sobre o preço médio; com custo "
            "desconhecido, a segunda sai como '—'. Na tela web, o cartão de "
            "cada ativo (Posições da Carteira e 🌎 Exterior) abre enxuto, com as três "
            "linhas marcadas resumo por core.investimentos_cards_tela (Peso na carteira, "
            "Valor de mercado atual e Retorno mercado/custo); 'Ver tudo' abre as demais "
            "só naquele ativo. Na tela web, o chat de cada classe fica enxuto: a pergunta "
            "livre continua disponível, sem o cartão de escopo, sugestões nem dossiê.",
            ("_tab_analise()", "Desempenho por Categoria", "Posições da Carteira",
             "Uma subaba por classe", "Oscilação no período por classe",
             "tesouro_lots no chat do Tesouro",
             "bloco_detalhe_armazem(): armazém pelo túnel, varredura do armazém por "
             "classe e proventos publicados",
             "Alertas", "Stress Tests Históricos"),
            "A transparência fica no nível do ativo, separada por classe.",
        ),
        "alertas_ai": _node(
            "alertas_ai", "Alertas", "Saída",
            "Em Análise › 🔔 Alertas, aponta concentração, falta de cotação, queda, "
            "dependência e outras situações relevantes.",
            ("Severidade", "Mensagem", "Módulo de origem"),
            "Transforma análise em lista de pontos que merecem atenção.",
        ),
    },
    notes=(
        "Na tela web, o chat de Ações, FIIs, Tesouro e Exterior mantém apenas a pergunta livre.",
    ),
)


FLOW_CONTROLE_FINANCEIRO = FlowSpec(
    key="controle_financeiro",
    title="Controle financeiro",
    subtitle=(
        "Mostra como o app separa o dinheiro que já entrou/saiu no mês (fluxo de "
        "caixa), as contas a pagar e a receber que você previu (previstos) e a "
        "fatura futura do cartão (fluxo a vencer) — naturezas que nunca se misturam."
    ),
    tela="Controle Financeiro",
    abas=("Dashboard", "Análises", "Tabelas", "Cartão de Crédito", "Inflação pessoal",
          "Casa financiada"),
    rows=(
        ("Entrada", ("lanc_manual", "extrato", "fatura_cc")),
        ("Classificação", ("conta", "categoria")),
        ("Natureza do fluxo", ("fluxo_caixa", "previstos", "fluxo_futuro")),
        ("Visualização", ("abas", "graficos", "ipca_pessoal", "ipca_pessoal_v2",
                          "casa_financiada")),
    ),
    default="lanc_manual",
    nodes={
        "lanc_manual": _node(
            "lanc_manual", "Lançamento manual", "Entrada",
            "Barra lateral: você registra entradas, saídas e investimentos. Situação 'Pago' "
            "grava o que já aconteceu; 'Previsto' grava uma conta a pagar ou a receber, com a "
            "data como vencimento, e 'Repetir todo mês' cria a série mensal. Na web, o botão "
            "'Novo lançamento' do topo da tela grava só o 'Pago', e o 'Editar' de cada linha da "
            "aba Tabelas corrige um lançamento por vez, com as mesmas regras.",
            (
                "Tipo: entrada / saída / investimento",
                "Valor, data, categoria e descrição",
                "Situação: Pago ou Previsto",
                "Web: Novo lançamento (só Pago) e Editar por linha",
                "Grava source='manual'",
            ),
            "Pago é dinheiro que entrou ou saiu no ato — fluxo de caixa do presente. Previsto "
            "é compromisso: só vira caixa quando recebe a baixa.",
        ),
        "extrato": _node(
            "extrato", "Importação de extrato", "Entrada",
            "Configurações > Atualização de dados > Controle Financeiro > Extrato bancário: "
            "sobe o PDF do banco, confere direção, valor e categoria de cada movimento e grava. "
            "Movimento que já foi lançado à mão (mesma conta, mesmo valor, até 3 dias) se "
            "vincula ao lançamento existente em vez de criar outro. Depois de gravado, o "
            "movimento se revisa na aba Tabelas do Controle Financeiro: corrige descrição, "
            "direção, categoria e valor, ou confirma o pendente e guarda a regra para as "
            "próximas importações.",
            (
                "Extrato do banco em PDF",
                "Prévia revisável antes de gravar",
                "Classificação automática por regras",
                "Vínculo com lançamento manual",
                "Conferência do saldo do banco",
                "Revisão e confirmação depois de gravar",
                "Grava source='import'",
            ),
            "Dinheiro que JÁ saiu da conta também é fluxo de caixa, ainda que não digitado a mão. "
            "Por isso o extrato casa com o manual antes de gravar: sem o vínculo, quem lança à "
            "mão e importa o extrato conta a mesma saída duas vezes.",
        ),
        "fatura_cc": _node(
            "fatura_cc", "Upload da fatura (cartão)", "Entrada",
            "Configurações > Atualização de dados > Controle Financeiro > Fatura do cartão: "
            "sobe o CSV, revisa vencimento, conta e lançamentos, e só então publica a fatura. "
            "A importação não acontece na aba Cartão de Crédito; lá, depois de publicada, a "
            "fatura se corrige: 'Lançamentos a categorizar' dá categoria às compras que o "
            "importador não reconheceu (e, com 'Criar regra', ensina a loja para as próximas "
            "faturas), e 'Editar lançamento da fatura' corrige um lançamento por vez, com o "
            "valor em magnitude e o sinal original preservado.",
            (
                "Compras da fatura, parcelas, estornos",
                "Conta do tipo credit_card",
                "Revisão de vencimento e conta antes de publicar",
                "Depois de publicar: categorizar e editar na aba Cartão de Crédito",
                "Grava source='csv'",
            ),
            "É dinheiro que ainda NÃO saiu (fatura a vencer) — fluxo futuro, não do mês corrente.",
        ),
        "conta": _node(
            "conta", "Resolução de conta", "Classificação",
            "O lançamento manual é gravado na Conta Corrente (checking), nunca em conta de investimento.",
            (
                "Prioriza type='checking'",
                "Exclui contas de cartão de crédito",
                "Fallback seguro se não houver checking",
            ),
            "Fluxo de caixa é movimentação da conta corrente — não aporte em investimento como B3/XP.",
        ),
        "categoria": _node(
            "categoria", "Categorias", "Classificação",
            "Classifica cada lançamento; 'Pagamento de Cartão' representa a quitação da fatura pela conta. "
            "Categoria nova se cria — e a que você não usa se retira do seletor — em "
            "Configurações › ⚙️ Geral › 🏷️ Categorias. Extrato e fatura falam a mesma lista: o "
            "extrato só escolhe entre as categorias que existem, e a fatura usa os mesmos nomes "
            "(Saúde, Lazer, Combustível...), criando na conta só as que não têm par — Cuidados "
            "pessoais, Casa & Construção, Tarifas & Anuidade, Créditos e Estornos e 'A revisar'.",
            (
                "Entrada / saída / investimento",
                "'Pagamento de Cartão' permitido no manual",
                "Bloqueia consumo de cartão digitado a mão",
                "Débito e cartão caem na mesma categoria",
            ),
            "Separa a QUITAÇÃO da fatura (fluxo de caixa) do CONSUMO do cartão (que vem só do CSV).",
        ),
        "fluxo_caixa": _node(
            "fluxo_caixa", "Fluxo de caixa (presente)", "Natureza do fluxo",
            "Reúne lançamentos manuais + extrato: tudo que já entrou ou saiu da conta no mês.",
            (
                "source 'manual' + 'import'",
                "Dinheiro já movimentado",
                "Base do Dashboard e das Tabelas",
            ),
            "É a foto do dinheiro real do mês corrente — o que você de fato tem.",
        ),
        "previstos": _node(
            "previstos", "Previstos (a pagar e receber)", "Natureza do fluxo",
            "Aba A pagar e receber, no modo legado (Streamlit): contas em aberto por "
            "vencimento, vencidas sem baixa, totais "
            "dos próximos 30 dias e o saldo das contas de movimentação projetado em 30, 60 ou "
            "90 dias. Dá para dar baixa (data e valor pago) ou excluir. Ao importar o extrato, "
            "o movimento de mesmo valor até 3 dias do vencimento dá a baixa sozinho.",
            (
                "status 'pending' em conta que não é cartão",
                "Fora do saldo, dos totais do mês e do orçamento",
                "Baixa manual ou pela conciliação do extrato",
            ),
            "Previsto não é dinheiro: somá-lo ao mês faria o Dashboard mostrar gasto que ainda "
            "não aconteceu. Ele aparece só onde a pergunta é 'o que vem por aí'.",
        ),
        "fluxo_futuro": _node(
            "fluxo_futuro", "Cartão de crédito (futuro)", "Natureza do fluxo",
            "A fatura do cartão (CSV ou Open Finance) vive isolada: dinheiro que ainda vai sair, com projeção e parcelas. "
            "Na web, a aba abre pela fatura do mês: o total de compras comparado com a fatura "
            "anterior e com a média das faturas importadas nos 12 meses anteriores, para onde "
            "foi o dinheiro e o que já está comprometido em parcelas.",
            (
                "source 'csv' ou 'open_banking' + conta credit_card",
                "Fatura com as duas origens: vale o CSV, o Open Finance não soma de novo",
                "Fluxo a vencer (não saiu ainda)",
                "Exclusivo da aba Cartão de Crédito",
                "Média de 12 meses: só os meses com fatura importada entram na conta",
            ),
            "Natureza diferente do fluxo de caixa — parecem iguais, mas nunca se misturam.",
        ),
        "abas": _node(
            "abas", "Abas e filtros", "Visualização",
            "Navegação: Dashboard, Análises, Tabelas, Cartão de Crédito, Inflação pessoal "
            "e Casa financiada, com filtros e edição. As abas A pagar e receber e IPCA Pessoal (a primeira "
            "versão) ficam no modo legado (Streamlit).",
            (
                "KPIs do mês (renda, despesa, saldo)",
                "Filtros: categoria / ano / mês / dia",
                "Lista do Dashboard: tudo o que os números do mês somam, com a origem; "
                "todos se editam ali, menos os da conta do cartão",
            ),
            "Consultar, filtrar e corrigir os lançamentos sem sair da tela.",
        ),
        "graficos": _node(
            "graficos", "Gráficos e análises", "Visualização",
            "Gastos por categoria, histórico de 12 meses, renda, despesas e dinheiro transferido para "
            "investimentos por mês com a linha da média (na web), pagamento de cartão mensal com a linha da média e despesa média por dia dos últimos 12 meses (só fluxo de caixa). "
            "As tabelas abaixo dos gráficos abrem no botão 'Mostrar valores'.",
            (
                "Gastos por categoria (mês)",
                "Histórico Receitas x Despesas x Investimentos (12 meses na web, 6 no legado), "
                "até o mês atual",
                "Renda por mês, com a média dos 12 meses (só na web)",
                "Despesas por mês, sem compras no cartão de crédito, com a média dos 12 meses "
                "(só na web)",
                "Transferido para investimentos por mês, sem descontar resgates, com a média "
                "dos 12 meses (só na web)",
                "Pagamento de cartão mensal (exclui fatura CSV), com a média do ano",
                "Despesa média por dia: despesa do mês / 30, com a média dos 12 meses",
            ),
            "Analisar tendências sem misturar fluxo de caixa com a fatura futura do cartão.",
        ),
        "ipca_pessoal": _node(
            "ipca_pessoal", "IPCA Pessoal", "Visualização",
            "Primeira versão, no modo legado (Streamlit). "
            "A inflação da sua cesta nos últimos 12 meses ao lado do IPCA oficial: o "
            "peso de cada categoria vem do seu gasto; a variação de preço, dos seus "
            "gastos repetidos ou do grupo equivalente do IPCA.",
            (
                "IPCA Pessoal × IPCA oficial (12 meses) e a diferença",
                "Gráfico dos dois acumulados mês a mês",
                "Tabela por categoria: peso, variação, origem, contribuição",
                "Seus pesos × pesos do IBGE por grupo",
                "Série do IBGE (SIDRA 7060) lida de arquivo publicado",
            ),
            "Mostrar quanto a inflação pesa no seu bolso, e não na família média, "
            "dizendo de onde veio cada número.",
        ),
        "ipca_pessoal_v2": _node(
            "ipca_pessoal_v2", "Inflação pessoal", "Visualização",
            "Versão em teste (β) aberta para todos: você monta a cesta com subitens "
            "oficiais do IBGE e o peso de cada um, e a aba calcula a inflação dela "
            "pelo método Laspeyres com as variações oficiais de cada subitem. Na web, "
            "o botão 'Criar nova cesta pessoal', abaixo do resultado, pede só os grupos "
            "do IPCA que você consome (os 9 grandes grupos): o peso de cada grupo vem do "
            "seu gasto real dos últimos 12 meses fechados, com cada compra contada uma vez "
            "(cartão pelo tipo da conta). Pagamento de fatura, investimento, transferência "
            "e categoria sem grupo ficam fora e aparecem listados. Dentro do grupo, o IBGE "
            "só divide o peso entre os subitens. No alto da aba, o bloco 'Seus últimos "
            "12 meses, pelos gastos reais' mostra em % a sua inflação dos últimos 12 meses "
            "publicados contra o IPCA oficial, com o peso e a alta de cada grupo: é uma "
            "simulação para trás, com os seus gastos como pesos fixos, e não precisa da cesta salva.",
            (
                "Sua inflação dos últimos 12 meses (%) contra o IPCA oficial, pelos grupos do IPCA e pelos seus gastos reais",
                "Cesta de subitens do IBGE (SIDRA 7060): na web, pesos reais por grupo; no modo legado, pesos que você define",
                "Resultado em três degraus: cesta, grupo e IPCA geral",
                "Catálogo do IBGE lido de arquivo publicado (ipca_catalogo)",
                "Cesta salva por usuário, com cópia local criptografada",
            ),
            "Medir a inflação da sua cesta com a precisão dos subitens do IBGE, "
            "sem inventar preço onde o IBGE não publica.",
        ),
        "casa_financiada": _node(
            "casa_financiada", "Casa financiada", "Visualização",
            "Mostra como anda o financiamento da casa onde você mora. No alto, o anel de "
            "parcelas pagas e quatro números: saldo devedor, tempo para quitar, custo do mês e "
            "dívida já abatida. Embaixo, cada gráfico responde a uma pergunta: o saldo até a "
            "quitação, para onde vai cada parcela, o que as parcelas já fizeram, juros e "
            "abatimento por ano, custo do mês e quanto foi pago por mês. Com avaliação gravada, "
            "mostra também quanto da casa é dívida e quanto é seu. A aba só mostra: não há "
            "formulário. No fim fica uma conversa com IA sobre o financiamento.",
            (
                "Só na versão web; só imóvel cadastrado como moradia. Os outros ficam em "
                "Investimentos, na aba Imóveis e dívidas",
                "Contrato na tabela SAC (a parte que abate a dívida é igual todo mês), corrigido "
                "pela TR ou sem índice; TR lida do Banco Central, série 226",
                "Saldo de extrato do banco vence o calculado; sem extrato, o saldo é estimativa",
                "Conta em core/casa_financiada.py; GET /api/casa-financiada",
                "Pagamento novo com cara de parcela ou condomínio entra sozinho, sem gravar nada",
                "Mês sem pagamento lançado vira lembrete; a conta considera a parcela paga",
                "O previsto não inclui correção futura nem pagamento antecipado",
            ),
            "Acompanhar o financiamento sem misturar a casa com os investimentos.",
        ),
    },
    notes=(
        "Regra de ouro: fluxo de caixa (manual + extrato) e cartão de crédito "
        "(fatura CSV) são independentes e NUNCA se misturam.",
        "Previsto (conta a pagar ou a receber) só entra no caixa depois da baixa; até "
        "lá vive na aba A pagar e receber, no modo legado (Streamlit).",
        "O Streamlit fica desligado; o modo legado abre com "
        "scripts/abrir_streamlit_legado.bat para o que ainda não chegou à web.",
    ),
)


FLOW_CONTROLE_CNPJ = FlowSpec(
    key="controle_cnpj",
    title="Controle CNPJ",
    subtitle=(
        "O financeiro da empresa, separado do pessoal: o extrato da conta PJ entra, "
        "cada movimento ganha uma categoria do plano de contas da empresa e daí saem "
        "o caixa, a DRE, o balanço, as contas a pagar e a estimativa do DAS do Simples."
    ),
    tela="Controle CNPJ",
    abas=("Visão geral", "Lançamentos", "A pagar e receber", "DRE", "Balanço", "Impostos"),
    rows=(
        ("Entrada", ("cnpj_extrato", "cnpj_manual")),
        ("Classificação", ("cnpj_plano", "cnpj_conciliacao")),
        ("Visualização", ("cnpj_visao", "cnpj_previstos", "cnpj_dre", "cnpj_balanco",
                          "cnpj_impostos")),
    ),
    default="cnpj_extrato",
    nodes={
        "cnpj_extrato": _node(
            "cnpj_extrato", "Extrato da empresa", "Entrada",
            "Configurações > Atualização de dados > CNPJ: sobe o OFX da conta da empresa "
            "(o Cora exporta), confere a prévia e grava. O FITID de cada transação impede "
            "importar o mesmo movimento duas vezes.",
            (
                "Arquivo OFX (outros formatos entram em core/pj/extratos.py)",
                "Prévia com categoria por movimento",
                "Saldo final do arquivo guardado para conferência",
                "Grava em pj_lancamentos, nunca em transactions",
            ),
            "Tabela própria da empresa: o financeiro pessoal tem dezenas de consultas sobre "
            "transactions, e a que esquecesse um filtro somaria o faturamento da empresa à "
            "renda da pessoa.",
        ),
        "cnpj_manual": _node(
            "cnpj_manual", "Lançamento manual", "Entrada",
            "Aba Lançamentos ou A pagar e receber: registra o que não passou pelo extrato, "
            "pago ou previsto, com série mensal para contas fixas.",
            (
                "Entrada ou saída, categoria, data e valor",
                "Situação: Pago ou Previsto",
                "Repetir todo mês (só previsto)",
            ),
            "Conta a pagar registrada antes do vencimento é o que permite projetar o caixa.",
        ),
        "cnpj_plano": _node(
            "cnpj_plano", "Plano de contas da empresa", "Classificação",
            "Categorias próprias da empresa, cada uma presa a uma linha da DRE: receita, "
            "deduções (DAS e devoluções a clientes), custos, despesas, pessoal (pró-labore), "
            "financeiro e o que fica "
            "fora do resultado (aporte, distribuição de lucros, transferência). Regras sugerem "
            "a categoria, e a escolha do usuário para uma contraparte vira regra. O usuário "
            "cria categorias próprias (pj_categorias), cada uma presa a uma linha da DRE.",
            (
                "Regras padrão: DAS, pró-labore, tarifas, contador, rendimentos; crédito recebido sugere receita",
                "Regra aprendida por contraparte vence a padrão",
                "Saída para quem tem regra de receita vira devolução (dedução), não receita negativa",
                "Estorno ou reembolso recebido nunca vira receita: segue a despesa que desfaz",
                "Sem categoria: entra no caixa, fica fora da DRE",
                "Categoria própria: nome livre ('Sem categoria' é reservado), linha da DRE fixa; "
                "só se exclui sem lançamento",
            ),
            "Categoria da empresa não é a pessoal: pró-labore sai da empresa e entra na pessoa, "
            "e o DAS é dedução da receita, não despesa.",
        ),
        "cnpj_conciliacao": _node(
            "cnpj_conciliacao", "Conciliação", "Classificação",
            "Na importação, o movimento de mesmo valor até 3 dias de um lançamento manual "
            "(pago ou previsto) concilia com ele em vez de criar outro; o previsto recebe a "
            "baixa. O saldo do arquivo é comparado com o saldo calculado na mesma data.",
            (
                "Mesma regra de par do Controle Financeiro",
                "Primeiro extrato com saldo define o saldo de abertura",
                "Diferença de saldo vira aviso",
            ),
            "Sem o vínculo, lançar à mão e importar o extrato conta a mesma saída duas vezes.",
        ),
        "cnpj_visao": _node(
            "cnpj_visao", "Visão geral e Lançamentos", "Visualização",
            "Visão geral: receita bruta, resultado e margem do ano até hoje, saldo em conta, "
            "conferência com o último extrato e 12 meses de entradas, saídas e resultado. "
            "Lançamentos: a lista de um mês ou de todos os meses, com filtro por categoria e "
            "busca na descrição, a classificação dos que estão sem categoria, a correção da "
            "categoria de qualquer lançamento da lista filtrada e a exclusão de lançamento "
            "manual.",
            (
                "Saldo = saldo de abertura + lançamentos pagos",
                "Movimento do extrato não se exclui (o banco registrou)",
                "Busca ignora acento e maiúscula; todas as palavras precisam aparecer",
            ),
            "O mês precisa fechar com o banco antes de qualquer leitura de resultado.",
        ),
        "cnpj_previstos": _node(
            "cnpj_previstos", "A pagar e receber", "Visualização",
            "Contas em aberto por vencimento, vencidas sem baixa, totais de 30 dias e o saldo "
            "projetado em 90 dias, com baixa manual e exclusão.",
            (
                "Previsto não entra no caixa nem na DRE",
                "Vencido entra na projeção como pago hoje",
            ),
            "É a pergunta 'o caixa aguenta o mês que vem?', que o extrato sozinho não responde.",
        ),
        "cnpj_dre": _node(
            "cnpj_dre", "DRE gerencial", "Visualização",
            "Demonstração de resultado em regime de caixa, por mês, ano ou últimos 12 meses: "
            "receita bruta, deduções, receita líquida, custos, lucro bruto, despesas, pessoal, "
            "resultado operacional, financeiro e resultado do período.",
            (
                "Fora do resultado mostrado à parte",
                "Lançamento sem categoria avisado, não somado",
            ),
            "Caixa e não competência: o extrato só sabe quando o dinheiro passou.",
        ),
        "cnpj_balanco": _node(
            "cnpj_balanco", "Balanço patrimonial", "Visualização",
            "Ativo, passivo e patrimônio líquido hoje ou no fim de um mês fechado: caixa "
            "conferido com o banco, contas a receber e a pagar, aplicações, empréstimos, "
            "aportes, distribuição de lucros e o resultado acumulado da DRE.",
            (
                "Fecha por construção: tudo sai do mesmo caixa",
                "Aplicação e transferência viram ativo; empréstimo vira passivo",
                "Data passada: sem contas em aberto (o app não sabe o que estava aberto)",
            ),
            "Gerencial, não contábil: imobilizado, estoque e tributo a recolher ficam de fora; "
            "o balanço oficial é o do contador.",
        ),
        "cnpj_impostos": _node(
            "cnpj_impostos", "Impostos (Simples Nacional)", "Visualização",
            "Dados da empresa (CNPJ, razão social, anexo) e o DAS estimado do mês: RBT12 dos "
            "12 meses anteriores, faixa, alíquota efetiva e Fator R; compara com o DAS pago "
            "no mês seguinte.",
            (
                "Tabelas da LC 155/2016, Anexos I a V",
                "Fator R de 28% leva o Anexo V ao III",
                "Início de atividade: média dos meses × 12",
                "Base do DAS e da RBT12: receita bruta menos devoluções (LC 123, art. 3º, § 1º)",
            ),
            "É estimativa: o valor oficial é o do PGDAS-D, que trata atividade mista, ISS "
            "retido e segregação de receitas.",
        ),
    },
    notes=(
        "Nada da empresa entra no Controle Financeiro pessoal, e nada do pessoal entra aqui.",
        "Emissão de nota fiscal, boleto e envio ao contador não existem: dependem de "
        "certificado digital e convênio que o app não tem.",
    ),
)


FLOW_SELECAO_FIIS = FlowSpec(
    key="selecao_fiis",
    title="Seleção de FIIs — da vitrine publicada à carteira-modelo",
    subtitle=(
        "Como o app pontua fundos imobiliários, mede a própria confiança e decide "
        "se o que sai na tela é uma Carteira-Modelo ou apenas uma Lista de Diligência. "
        "A tela tem quatro subabas: FIIs Disponíveis, Busca de ativo, Carteira-modelo "
        "e Avaliação de Portfólio."
    ),
    tela="Seleção de FIIs",
    abas=("FIIs Disponíveis", "Busca de ativo", "Carteira-modelo", "Avaliação de Portfólio"),
    rows=(
        ("Universo", ("vitrine_fii", "tipos_fii", "integridade_fii")),
        ("Métricas", ("renda_fii", "valuation_fii", "risco_fii", "governanca_fii")),
        ("Score", ("percentil_fii", "cobertura_fii", "confianca_fii")),
        ("Validação", ("pit_fii", "gate_fii")),
        ("Carteira", ("preferencias_fii", "otimizacao_fii", "liquidez_fii", "estudo_fii", "monitor_fii")),
        ("Consulta", ("disponiveis_fii", "busca_fii")),
        ("Avaliação", ("avaliacao_fii",)),
    ),
    default="vitrine_fii",
    nodes={
        "vitrine_fii": _node(
            "vitrine_fii", "Vitrine publicada", "Universo",
            "A tela não calcula nada ao vivo: ela lê uma vitrine já publicada, gerada no "
            "armazém local e enviada para o banco de produção com data e versão de metodologia.",
            (
                "Snapshot com versão de metodologia e data de geração",
                "Selo de frescor: cadência alvo x limite de validade",
                "Publicação manual ou pela rotina noturna",
            ),
            "Você sabe de QUANDO e o número que está lendo. Vitrine antiga aparece "
            "como selo vencido, em vez de passar por dado atual.",
        ),
        "tipos_fii": _node(
            "tipos_fii", "Tipo do fundo", "Universo",
            "Cada fundo é classificado em tijolo, papel, FoF ou híbrido — e o tipo decide "
            "QUAIS métricas fazem sentido e com que peso entram no score.",
            (
                "Tijolo: vacância, WAULT, concentração de inquilinos, cap rate",
                "Papel: indexadores, inadimplência, LTV da carteira",
                "FoF e híbrido: composição e dupla camada de taxa",
            ),
            "Cobrar vacância de um fundo de papel não mede nada. O tipo evita comparar "
            "fundos que vivem de coisas diferentes com a mesma régua.",
        ),
        "integridade_fii": _node(
            "integridade_fii", "Integridade da leitura", "Universo",
            "Antes de pontuar, o app confere se o quadro lido tem as colunas esperadas. "
            "Quadro sem coluna é falha de leitura, não fundo inelegível.",
            (
                "Checagem de colunas obrigatórias",
                "Erro de leitura levanta erro, não vira lista vazia",
                "Coluna faltando vira aviso de lacuna na Carteira-modelo, não carteira vazia",
            ),
            "Já aconteceu de uma falha de leitura virar 'todos os fundos são inelegíveis'. "
            "Erro tem que parecer erro.",
        ),
        "renda_fii": _node(
            "renda_fii", "Renda e recorrência", "Métricas",
            "Não basta o dividend yield do mês: o motor olha o yield recorrente, o crescimento "
            "da renda por cota em 3 anos e quanto dessa renda se repete. Num fundo que "
            "desdobrou, os proventos de antes do evento são convertidos para a cota de "
            "hoje antes da conta, pela mesma regra das safras: sem isso, a renda parecia "
            "cair dez vezes sem o fundo ter piorado.",
            (
                "DY recorrente (descontando eventos não repetíveis)",
                "Crescimento da renda por cota em 3 anos",
                "Recorrência: fração da renda que se repete",
            ),
            "Um fundo que vendeu um imóvel e distribuiu o ganho mostra yield alto uma vez só. "
            "Separar recorrente de extraordinário evita comprar um evento passado.",
        ),
        "valuation_fii": _node(
            "valuation_fii", "Preço e valor patrimonial", "Métricas",
            "P/VP entra como ALVO, não como 'quanto menor melhor': desconto grande demais "
            "costuma ser o mercado precificando um problema que o balanço ainda não mostra.",
            (
                "P/VP com faixa-alvo, não monotônico",
                "VPA vindo da fonte regulatória",
                "Preço de mercado com prazo de validade próprio",
                "Cotação: vale a mais nova entre o fechamento do pregão da B3 (COTAHIST) e a "
                "brapi — etapa fiis-cotahist da cadeia; P/VP e DY acompanham o preço escolhido",
            ),
            "Ordenar por 'P/VP mais baixo' é uma armadilha clássica: a ponta barata concentra "
            "fundos com vacância alta ou crédito problemático.",
        ),
        "risco_fii": _node(
            "risco_fii", "Liquidez e risco", "Métricas",
            "Liquidez diária, drawdown máximo e tendência de retorno total, sempre com a "
            "janela ancorada no calendário do mercado — nunca no último dia do próprio fundo.",
            (
                "Liquidez diária média em janela recente",
                "Drawdown máximo e tendência de retorno total",
                "Janela ancorada na última data do mercado",
            ),
            "Ancorar a janela no próprio ativo faz um fundo parado há anos exibir liquidez "
            "com cara de fresca. A âncora precisa vir de fora.",
        ),
        "governanca_fii": _node(
            "governanca_fii", "Governança e estrutura", "Métricas",
            "Peso pequeno, mas presente: taxas, alavancagem, histórico do gestor e "
            "concentração por administradora entram no score e no teto da carteira.",
            (
                "Taxa de administração e de performance",
                "Alavancagem e obrigações a pagar",
                "Teto por administrador na carteira",
            ),
            "Concentrar a carteira inteira numa única administradora é um risco que "
            "nenhuma métrica de renda mostra.",
        ),
        "percentil_fii": _node(
            "percentil_fii", "Nota por percentil", "Score",
            "Cada métrica vira percentil DENTRO do tipo do fundo e as notas são combinadas "
            "por média ponderada. Valor ausente nunca vira zero.",
            (
                "Percentil calculado dentro do tipo (tijolo x papel x FoF)",
                "Média ponderada renormalizada sobre o que foi medido",
                "Ausente = fora da média, nunca zero",
            ),
            "Converter ausência em zero pune quem não publicou o dado como se tivesse "
            "publicado o pior número possível.",
        ),
        "cobertura_fii": _node(
            "cobertura_fii", "Cobertura da nota", "Score",
            "Junto da nota vem quanto do peso total foi efetivamente medido naquele fundo. "
            "Nota de 80 com 40% de cobertura não é a mesma coisa que 80 com 90%.",
            (
                "Fração do peso total efetivamente medida",
                "Exibida ao lado da nota, não escondida",
                "Piso de cobertura para entrar na carteira",
            ),
            "Sem cobertura ao lado, a nota mais alta tende a ser a do fundo com MENOS "
            "dado — porque sobra só o que ele tem de bom.",
        ),
        "confianca_fii": _node(
            "confianca_fii", "Confiança por fundo", "Score",
            "Além da cobertura, cada fundo carrega uma confiança própria: idade do dado, "
            "procedência da fonte e concordância entre fontes quando há mais de uma.",
            (
                "Idade do dado por métrica, com validade própria",
                "Procedência: qual fonte respondeu por aquele número",
                "Conciliação entre fontes quando existe duplicidade",
            ),
            "Confiança é por ativo. Uma média geral alta pode conviver com fundos "
            "individualmente mal cobertos dentro da mesma tela.",
        ),
        "pit_fii": _node(
            "pit_fii", "Validação point-in-time", "Validação",
            "A validação refaz a seleção safra a safra usando SÓ o que era "
            "conhecido naquela data e mede o que a regra teria escolhido. Fundo da "
            "carteira que sai de campo no período rende zero, nunca o que os "
            "sobreviventes renderam. Mês sem carteira publicável -- a publicação foi "
            "recusada, e a tela só mostrou o rascunho, ou o otimizador não montou "
            "carteira -- entra na conta como caixa a Selic, a mesma regra da Empresas "
            "B3, e o desempenho desses meses aparece em bloco separado; o rascunho "
            "medido com os próprios pesos vira sensibilidade. O selo "
            "\"Aprovado\" exige o protocolo íntegro E que a carteira tenha ganhado "
            "do IFIX na média do walk-forward, líquida de custos: empatar ou perder "
            "reprova. Ganhar com significância não é exigido -- ao lado do selo a "
            "tela mostra o intervalo de 95% do excesso e marca \"não "
            "significativo\" quando ele cruza o zero. O rendimento de cada mês "
            "divide o provento pelo preço da cota naquela época, tirado da fita da "
            "B3 -- o preço gravado é reajustado a cada desdobramento --, e o mesmo "
            "provento gravado duas vezes conta uma só; mês sem a escala confirmada "
            "e com rendimento acima de 5% fica fora da conta. No ano de um "
            "desdobramento, o DY, a recorrência e o crescimento da renda da safra "
            "convertem os proventos de antes para a cota da data da safra, e a "
            "liquidez da safra sai da fita diária da B3 pela mesma conta da "
            "liquidez publicada.",
            (
                "Safras reconstruídas com dado da época",
                "Provento dividido pelo preço da época (fita da B3)",
                "Mínimo metodológico de períodos para valer",
                "Snapshots verificados e contados na tela",
                "Excesso médio sobre o IFIX acima de zero para aprovar",
            ),
            "Sem point-in-time, o backtest lê o futuro e aprova qualquer regra. Mudar a "
            "versão de metodologia sem reconstruir a safra desliga o backtest em silêncio.",
        ),
        "gate_fii": _node(
            "gate_fii", "Portão de publicação", "Validação",
            "O app só chama o resultado de Carteira-Modelo se passar no portão: cobertura "
            "mínima, confiança mediana e validação PIT aprovada para a versão corrente "
            "-- e a validação só aprova a regra que ganhou do IFIX na média. Senão, sai "
            "como Lista de Diligência; a tela legada lista os motivos, a web não. Salvar continua possível: "
            "você marca que sabe que a metodologia não aprovou, e a carteira fica gravada como salva "
            "sem aprovação da metodologia.",
            (
                "Cobertura mínima do universo",
                "Confiança mediana acima do piso",
                "Validação PIT válida para a versão corrente",
                "Gravação com ciência: params_json.publication_status = "
                "diligence_override e publication_blockers",
            ),
            "É a diferença entre 'isto foi validado' e 'isto é um ponto de partida para "
            "você investigar'. O rótulo muda porque a evidência mudou; a decisão de "
            "adotar a carteira continua sendo sua.",
        ),
        "preferencias_fii": _node(
            "preferencias_fii", "Suas preferências", "Carteira",
            "Você define número de ativos, peso máximo por ativo e o piso de liquidez; os "
            "tetos por tipo e por administrador vêm da política e aparecem na tela, inclusive "
            "quando ficam inativos por falta de cobertura.",
            (
                "Quantidade de ativos e pesos mínimo/máximo",
                "Tetos por tipo e por administrador (não por gestora)",
                "Piso de liquidez diária",
                "Carteira só é montada no botão 🚀 Rodar seleção de FIIs; ajuste "
                "posterior avisa que a carteira mostrada é a anterior",
            ),
            "Teto que você não viu é premissa de quem escreveu o código — e envelhece "
            "sem parecer errado.",
        ),
        "otimizacao_fii": _node(
            "otimizacao_fii", "Montagem da carteira", "Carteira",
            "A otimização busca a melhor combinação dentro dos SEUS limites. Quando os "
            "limites se contradizem, o app avisa qual deles esvaziou a carteira. Quando "
            "nem a cessão fecha, a composição para revisão usa a mesma utilidade e as "
            "mesmas bandas por tipo da carteira normal: depois do capital, minimiza o "
            "desvio fora das bandas, porque a nota é percentil dentro do tipo e não "
            "decide quanto vai para cada tipo.",
            (
                "Otimização com restrições de peso e de grupo",
                "Diagnóstico quando a restrição é inalcançável",
                "Cessão controlada da forma, nunca do risco",
                "Revisão: capital, depois bandas por tipo, depois utilidade",
                "Nota 🧩 Onde este portfólio entra no seu patrimônio: quanto a estratégia "
                "(ou, sem ela, o estudo: 20%, em 10 fundos) reserva para FIIs; só informa (views/estrategia_referencia.py)",
            ),
            "Carteira vazia quase nunca é falta de ativo bom: é teto inalcançável. "
            "O app precisa dizer QUAL limite travou, não devolver uma lista em branco.",
        ),
        "liquidez_fii": _node(
            "liquidez_fii", "Modo Diversificada por liquidez", "Carteira",
            "Segundo método de criação da Carteira-modelo, escolhido no topo da subaba. "
            "Ordena os fundos elegíveis pela liquidez média de 12 meses (desempate pelo "
            "código) e dá o mesmo peso aos 20 primeiros, número que você ajusta. Liquidez "
            "mínima e histórico mínimo são critérios explícitos. O fundo que passaria do "
            "teto por fundo, administrador, tipo, segmento, inquilino ou devedor é pulado. "
            "Teto sem dado aparece como 'sem dados' e não é aplicado; carteira que não "
            "fecha sai como inviável, sem pesos e sem afrouxar o teto. Revisão anual.",
            (
                "core.fii_metodo_liquidez.montar_carteira() e verificar_tetos()",
                "Liquidez de 12 meses da vitrine (liquidez_media_12m); vitrine antiga "
                "usa a liquidez diária arbitrada fundo a fundo (fita da B3 ou cadastro), "
                "com a origem de cada fundo na tabela e aviso na tela",
                "Lista fixa desde o clique: a revisão conta da data da montagem, que vai "
                "para a gravação junto com a data da vitrine",
                "Teto ativo também medido na carteira escolhida: se poucos fundos dela "
                "têm o dado, o teto vira 'sem dados'",
                "Gestora sempre 'sem dados': a vitrine só tem o administrador",
                "Sugestão de aporte só com compras, com as posições FII da Carteira; "
                "sem carteira real, sem sugestão; posição sem cotação do dia é nomeada",
                "Gravação com ciência: regra medida e reprovada contra o IFIX",
            ),
            "Nenhuma seleção medida no app bateu o IFIX, e esta regra também não: nas "
            "safras de 2020 a 2025 rendeu 2,4 p.p. por ano abaixo dele. Ela não tenta "
            "prever: não prevê juros, não tem portão de mercado, não busca DY alto. Só "
            "diversifica entre os fundos mais negociados, e diz o que não conseguiu "
            "controlar.",
        ),
        "estudo_fii": _node(
            "estudo_fii", "Modo Lista do estudo (10 fundos)", "Carteira",
            "Terceiro método de criação da Carteira-modelo, desde 30/12/2026. Escolhe até "
            "10 fundos, em partes iguais, do maior dividendo para o menor, com no máximo "
            "3 do mesmo tipo. Só entra quem pagou em pelo menos 11 dos últimos 12 meses, "
            "custa até 1,15 vez o patrimônio e negocia R$ 300 mil por dia. Dividendo acima "
            "de uma vez e meia a mediana fica de fora. Revisão anual.",
            (
                "core.fii_lista_estudo: a única cópia da regra, igual no Streamlit e na web",
                "Rendimentos de 12 meses lidos de market.dividends "
                "(core.market_read.load_fii_rendimentos)",
                "A renda do mês é comparada com o preço de hoje; o estudo usou o de cada mês",
                "Menos de 10 fundos: a tela diz que o estudo pôs o resto num fundo do IFIX",
                "Gravação com ciência: a escolha é aceitável, não provada",
            ),
            "É a parte de FIIs do estudo da divisão 30/20/40/10. A regra foi escolhida depois "
            "de olhar o passado, e preferir quem paga mais costuma trazer mais risco.",
        ),
        "monitor_fii": _node(
            "monitor_fii", "Acompanhamento", "Carteira",
            "Depois de montada, a carteira é reavaliada a cada nova safra: o que caiu de "
            "nota, o que perdeu liquidez e o que saiu do universo.",
            (
                "Comparação entre safras",
                "Entradas e saídas do universo elegível",
                "Alerta de fundo que deixou de cumprir o piso",
            ),
            "Painel que só ganha ativos e nunca perde é assinatura de amostra sobrevivente. "
            "Contar as saídas é o teste barato.",
        ),
        "disponiveis_fii": _node(
            "disponiveis_fii", "Subaba 📋 FIIs Disponíveis", "Consulta",
            "Mostra o universo da vitrine em cards, filtrável por categoria, tipo, DY 12m "
            "mínimo e P/VP máximo. Só apresenta o que existe, sem aplicar elegibilidade: é "
            "o equivalente da Empresas por Setor das vitrines B3 e EUA.",
            (
                "_tab_ranking()",
                "Filtros: Categoria, Tipo, DY 12m mín., P/VP máx.",
                "Cards por fundo, com o botão que abre a Busca de ativo",
                "Sem mediana de DY ou P/VP sobre o recorte filtrado",
            ),
            "Mediana de um recorte filtrado não descreve o mercado nem uma carteira; quem "
            "decide alocação é a Carteira-modelo, com os próprios números.",
        ),
        "busca_fii": _node(
            "busca_fii", "Subaba 🔎 Busca de ativo", "Consulta",
            "Detalhe de um fundo: histórico fundamentalista (P/VP e VPA), vacância, "
            "composição e a carteira de imóveis com a região, para tijolo e logística.",
            (
                "_tab_busca()",
                "core.market_read.load_fii_one()",
                "Os cartões de preço, P/VP, DY, VPA, patrimônio e liquidez vêm da linha "
                "da vitrine do Ranking (_kpis_da_vitrine), com a data-base de cada um",
                "Seleção do FII ordenada pela nota",
                "Fundo sem dado vira aviso de lacuna, não tela vazia",
                "Chat do fundo: build_fii_ativo_context() com os rendimentos por cota de "
                "cada ano (proventos_ativo, arquivo publicado)",
                "O chat recebe o detalhe do armazém do fundo (informe CVM, liquidez, "
                "composição, imóveis e score, get_warehouse_detail_context) e a VARREDURA "
                "DO ARMAZÉM LOCAL, fonte por fonte, antes de afirmar lacuna",
            ),
            "O score resume; a busca mostra o que está por trás dele, fundo a fundo.",
        ),
        "avaliacao_fii": _node(
            "avaliacao_fii", "Subaba 🧠 Avaliação de Portfólio", "Avaliação",
            "Espelho da Avaliação de Portfólio da B3, sobre a Carteira-modelo salva: "
            "cartões da carteira (fundos, DY, P/VP e score), o que o portão de "
            "inteligência diz de cada fundo, o cenário macroeconômico, a Análise "
            "Qualitativa via LLM (relatório consolidado, alocação do modelo, relatório "
            "por fundo e conclusão) e o chat Tire Dúvidas sobre o Portfólio.",
            (
                "Cartões, fundos, portão e cenário da carteira salva",
                "Carteira salva: load_active_fii_portfolio_model(), só com a integridade "
                "conferida",
                "Análise por LLM: core/analise_portfolio_fii_llm.py, no clique do botão, "
                "uma por vez",
                "Cada fundo é comparado com fundos do mesmo tipo da vitrine",
                "Chat: core/chat_portfolio_fii_fluxo.py, com o contexto de mercado e a "
                "varredura do armazém",
            ),
            "A avaliação roda sobre a carteira SALVA, não sobre a que acabou de ser "
            "montada. Os pesos do modelo são sugestão: nada é regravado.",
        ),
    },
    notes=(
        "Na web, a Carteira-modelo não mostra o card Protocolo PIT, os motivos de a carteira não passar no "
        "portão nem a frase da carteira que está no banco, e a lista de motivos de "
        "exclusão só aparece quando nenhum fundo passa nos filtros.",
        "Na web, a tela de criação da carteira mostra um globo com o estado com mais imóveis de cada fundo (menos da metade dos fundos tem esse dado). "
        "Os lugares vêm de data/public/globo_empresas.json.gz, gerado do armazém local por "
        "scripts/gerar_globo_empresas.py e servido por GET /api/globo/{mercado}. Quem não tem lugar "
        "conhecido fica fora e é contado na tela; o globo não entra em nota nem peso.",
        "O relatório do analista da Busca de ativo também está na tela web: GET /api/fiis/relatorio/{ticker}, antes do chat do FII, montado pelas mesmas regras e sem IA. "
        "O botão Baixar composição para revisão já está na tela web e baixa o mesmo arquivo da tela legada. "
        "O mapa de correlação entre os FIIs selecionados já está na tela web, com a mesma conta e a mesma ordem.",
        "A Retrospectiva da seleção vs. mercado e o gráfico Risco × número de fundos também estão na tela web, com a mesma conta da tela legada.",
        "Carteira-Modelo e Lista de Diligência não são sinônimos: a primeira passou no "
        "portão de publicação, a segunda não — e a tela diz qual das duas você está vendo.",
        "A Carteira-modelo tem três métodos de criação: Seleção integrada (padrão, com "
        "score, otimização e portão), Diversificada por liquidez (fila de liquidez com "
        "pesos iguais e tetos) e Lista do estudo (até 10 fundos, do maior dividendo para "
        "o menor). O terceiro também não passa pelo portão e pede ciência de que é "
        "aceitável, não provado. O segundo nunca passa pelo portão de validação: a tela "
        "pede ciência de que ele foi medido contra o IFIX e perdeu (−2,4 p.p. por ano "
        "nas safras de 2020 a 2025).",
    ),
)


FLOW_EMPRESAS_EUA = FlowSpec(
    key="empresas_eua",
    title="Empresas Americanas — do arquivo da SEC ao ranking",
    subtitle=(
        "O módulo dos EUA repete a casca da B3 (Empresas por Setor, Análise de Empresa, "
        "Criação de Portfólio e Avaliação de Portfólio), mas com outra fonte, outro "
        "universo e outra forma de medir crescimento."
    ),
    tela="Empresas Americanas",
    abas=("Empresas por Setor", "Análise de Empresa", "Criação de Portfólio",
          "Avaliação de Portfólio"),
    rows=(
        ("Universo", ("sec_universo", "so_acoes", "vitrine_us")),
        ("Métricas", ("gaap_us", "trilhas_us", "crescimento_us")),
        ("Score", ("percentil_industria_us", "cobertura_us", "piso_us")),
        ("Validação", ("pit_us", "saidas_us")),
        ("Consulta", ("setor_us", "empresa_us")),
        ("Aplicação", ("carteira_us", "avaliacao_us")),
    ),
    default="sec_universo",
    nodes={
        "sec_universo": _node(
            "sec_universo", "Arquivos da SEC", "Universo",
            "A base vem dos próprios arquivos entregues à SEC (10-K, 10-Q, 8-K), não de "
            "um provedor que já mastigou o número.",
            (
                "10-K e 10-Q: demonstrações auditadas",
                "8-K: eventos, inclusive saída de bolsa",
                "Entregas dos últimos 180 dias: na seção de relatórios e no chat da empresa",
                "Preço de mercado complementado por fonte de cotação",
            ),
            "Número mastigado por terceiro traz o critério do terceiro junto. Ir na fonte "
            "custa mais trabalho e devolve a procedência.",
        ),
        "so_acoes": _node(
            "so_acoes", "Só ações operacionais", "Universo",
            "REIT, fundo, SPAC e classe preferencial ficam de fora. A regra é única e "
            "centralizada, para não divergir entre telas.",
            (
                "Exclui REIT, fundo, SPAC e preferencial",
                "Regra única em um só lugar do código",
                "Imobiliário operacional continua dentro",
            ),
            "Um REIT não se compara a uma indústria pelos mesmos múltiplos. E o código do "
            "setor não separa REIT de incorporadora — quem separa é a eleição fiscal no 10-K.",
        ),
        "vitrine_us": _node(
            "vitrine_us", "Vitrine publicada", "Universo",
            "Como nos FIIs, a tela lê uma vitrine publicada com versão de metodologia. "
            "Trocar a versão sem republicar deixa a tela lendo safra que não existe mais.",
            (
                "Versão de metodologia gravada na vitrine",
                "Selo de frescor na cabeça da tela",
                "Republicação a cada mudança de versão",
            ),
            "Já custou caro: vitrine sem as colunas novas zerou o ranking inteiro sem "
            "levantar um único erro.",
        ),
        "gaap_us": _node(
            "gaap_us", "Contabilidade americana", "Métricas",
            "As linhas vêm em US GAAP, que não casa linha a linha com o padrão brasileiro. "
            "O app trabalha com os conceitos da fonte, sem forçar equivalência.",
            (
                "Linhas em US GAAP, na moeda de reporte",
                "Sem tradução forçada para o plano de contas da B3",
                "Faixa de validação registra o valor recusado",
            ),
            "Forçar equivalência entre padrões contábeis cria comparação que parece válida "
            "e não é. Melhor duas réguas honestas que uma régua falsa.",
        ),
        "trilhas_us": _node(
            "trilhas_us", "Trilhas de fatores", "Métricas",
            "As métricas se agrupam em trilhas: qualidade, crescimento, solidez, eficiência "
            "de capital, valuation e retorno ao acionista. O score de entrada da Criação "
            "de Portfólio soma mais duas trilhas de estilo: momento de 12 meses e pesquisa "
            "e desenvolvimento.",
            (
                "Qualidade, crescimento e solidez",
                "Eficiência de capital e valuation",
                "Retorno ao acionista (dividendo e recompra)",
                "Momento 12-1 e P&D sobre valor de mercado, em percentil no universo "
                "(core/us_estilos.py)",
            ),
            "Agrupar evita que dez métricas correlacionadas da mesma família dominem o "
            "score só por serem muitas.",
        ),
        "crescimento_us": _node(
            "crescimento_us", "Crescimento por inclinação", "Métricas",
            "Crescimento é medido pela inclinação da regressão da série, não por CAGR de "
            "ponta a ponta — e a qualidade do ajuste é publicada junto.",
            (
                "Inclinação da regressão sobre a série inteira",
                "Qualidade do ajuste publicada ao lado",
                "Pesos ajustados para o setor financeiro",
            ),
            "CAGR usa dois pontos e ignora o caminho. Duas empresas com o mesmo CAGR podem "
            "ter uma série estável e outra totalmente errática.",
        ),
        "percentil_industria_us": _node(
            "percentil_industria_us", "Percentil na indústria", "Score",
            "A nota de cada métrica é o percentil dentro da indústria, não no universo "
            "inteiro. Qualidade é relativa ao segmento. Quando a indústria tem menos "
            "de quatro empresas com aquela métrica, ou a empresa não tem indústria, "
            "a métrica é ranqueada no universo: valor sem par não vira o melhor do grupo (0.9.2).",
            (
                "Percentil dentro da indústria",
                "Piso de quatro valores da métrica na indústria; abaixo dele, universo",
                "Menos de dois valores não ordenam: percentil neutro",
                "Substituição dentro do mesmo segmento",
            ),
            "Comparar margem de software com margem de varejo alimentar produz um ranking "
            "que só mede em que setor a empresa está.",
        ),
        "cobertura_us": _node(
            "cobertura_us", "Cobertura e confiança", "Score",
            "Mesma regra dos FIIs: a fração do peso efetivamente medida sai ao lado da nota, "
            "e ausência nunca vira zero.",
            (
                "Fração do peso medida por empresa",
                "Procedência por métrica",
                "Ausente fora da média, nunca zero",
            ),
            "Sem isso, a empresa com menos divulgação sobe no ranking por falta de "
            "informação contrária.",
        ),
        "piso_us": _node(
            "piso_us", "Piso de qualidade", "Score",
            "Empresas abaixo do piso de cobertura ou com sinal eliminatório saem do "
            "ranking — mas a tela diz quantas saíram e por que.",
            (
                "Piso de cobertura para entrar no ranking",
                "Sinais eliminatórios explícitos",
                "Contagem de excluídos visível",
            ),
            "Portão que só podia dar False nunca é revisto. No dia em que a fonte chega, "
            "ele promove a base inteira de uma vez.",
        ),
        "pit_us": _node(
            "pit_us", "Painel point-in-time", "Validação",
            "Safras reconstruídas com o dado conhecido na época, para medir se a ordenação "
            "do motor antecipou alguma coisa.",
            (
                "Safras com dado da época",
                "Poder de ordenação medido separado do excesso de retorno",
                "Republicado a cada mudança de versão",
            ),
            "Ordenar bem não é superar o mercado. São duas medidas diferentes, e dizer que "
            "o motor 'funciona' exige dizer qual das duas foi medida.",
        ),
        "saidas_us": _node(
            "saidas_us", "Saídas de bolsa", "Validação",
            "Empresas que saíram da bolsa entram no painel. Aquisição e falência são "
            "desfechos opostos e não podem receber o mesmo retorno.",
            (
                "Saídas lidas do item do 8-K",
                "Aquisição separada de falência",
                "Retorno publicado como banda, não como ponto",
            ),
            "Zero deslistagem em 16 anos não é limpeza: é assinatura de universo "
            "sobrevivente, e infla todo retorno histórico.",
        ),
        "setor_us": _node(
            "setor_us", "Subaba 🏢 Empresas por Setor", "Consulta",
            "Lista as ações americanas da vitrine em grade por setor, com busca por "
            "ticker, nome ou setor. Ticker exato, ou nome que aponta uma empresa só, abre "
            "direto a Análise de Empresa.",
            (
                "_tab_empresas_setor()",
                "core.us_data.companies()",
                "render_sector_grid()",
                "Busca aproximada quando o nome vem com erro de digitação",
            ),
            "É a porta de entrada do universo: mostra o que existe antes de qualquer "
            "ranking ou filtro de carteira.",
        ),
        "empresa_us": _node(
            "empresa_us", "Subaba 🔍 Análise de Empresa", "Consulta",
            "Análise de uma empresa pelo campo Ticker ou nome da empresa: Preço da Ação, "
            "Retorno Anual, CAGR, Último Exercício, Demonstrações Financeiras, Dividendos "
            "por ação, Múltiplos, Fluxo de Caixa, Estrutura de Capital e Dívida, "
            "Rentabilidade, Valuation, Score e o Relatório do analista.",
            (
                "_tab_empresa()",
                "core.us_data.scored_universe()",
                "Dossiê, classificação e critérios avançados (expander); na web, seção fechada "
                "sob o score, por rota própria (/empresa/{symbol}/dossie) e a mesma regra de selo "
                "(core.eua_dossie_empresa)",
                "Chat do ativo: render_chat_ativo() com build_us_ativo_context()",
                "O chat recebe o detalhe do armazém (preço diário, trimestres e proventos, "
                "get_warehouse_detail_context) e a VARREDURA DO ARMAZÉM LOCAL do símbolo, "
                "fonte por fonte, antes de afirmar lacuna (core/varredura_armazem.py)",
                "Ticker fora do universo publicado e dossiê fora da vitrine: a tela diz o que "
                "o armazém local tem do símbolo",
            ),
            "O relatório do analista lê o ativo como o portão da Inteligência dos Ativos "
            "lê: os dois chegam ao mesmo veredito.",
        ),
        "carteira_us": _node(
            "carteira_us", "Criação de portfólio", "Aplicação",
            "Transforma o ranking em carteira, com limites por setor e por ativo "
            "definidos por você. Os perfis prontos dividem o dinheiro em partes "
            "iguais; pesar pela nota segue como opção. O botão 💾 Salvar como carteira padrão grava no "
            "banco; é essa carteira que o Dashboard Geral, o Portfólio Global e a "
            "Avaliação de Portfólio usam. Quando nenhuma indústria é aprovada ou os "
            "tetos não fecham, a composição para revisão segue a mesma regra: os "
            "líderes de cada indústria, só as aprovadas quando existem (as demais, "
            "sem nenhuma aprovada, pela margem até a aprovação) e o mesmo alvo de "
            "pesos; o que não cabe nos tetos fica como capital não alocado. Abaixo "
            "dela vêm os mesmos gráficos de alocação por ativo e por setor da "
            "carteira normal, com essa sobra como \"Não alocado\". O site mostra só "
            "a alocação por setor e não traz a Auditoria por Indústria, os filtros "
            "do universo nem a Travessia de Recessão, que seguem no Streamlit. Desde "
            "30/12/2026, a aba oferece também a Carteira do estudo: 60% SPY, 20% IEFA e "
            "20% IEMG, três fundos de índice que podem ser salvos sem rodar a criação "
            "(core/us_lista_estudo.py). Eles não têm nota nem balanço, e IEFA e IEMG "
            "ainda não têm preço mensal no banco.",
            (
                "Limites por setor e por ativo",
                "Piso de liquidez",
                "Diagnóstico de restrição inalcançável",
                "Revisão: líderes por indústria e o alvo de pesos da carteira normal",
                "Nota 🧩 Onde este portfólio entra no seu patrimônio: quanto a estratégia "
                "(ou, sem ela, o estudo: 40%, em SPY, IEFA e IEMG) reserva para o exterior; "
                "o estudo não usou empresas uma a uma",
                "save_us_portfolio_model() → us_portfolio_models, no clique "
                "(on_click), antes do rerun da tela",
            ),
            "O ranking ordena; a carteira precisa caber em limites. São decisões diferentes.",
        ),
        "avaliacao_us": _node(
            "avaliacao_us", "Avaliação de portfólio", "Aplicação",
            "Espelho da Avaliação de Portfólio da B3: sobre a carteira "
            "salva, monta o Cenário Macroeconômico dos EUA, a Avaliação Quantitativa, a "
            "Análise Qualitativa via LLM, o Relatório Consolidado, a Alocação do Modelo "
            "(Quanti + Quali), os Relatórios por Empresa, a Conclusão Estratégica e o chat "
            "Tire Dúvidas sobre o Portfólio.",
            (
                "views/analise_portfolio_us.py",
                "Carteira salva: load_active_us_portfolio_model() (us_portfolio_models)",
                "Macro do Fed: juros, CPI, PIB real, desemprego, curva e crédito",
                "Benchmark S&P 500; custo de oportunidade: Treasury",
                "Sem RAG documental: a evidência é o dossiê determinístico e Piotroski, "
                "Altman e Sloan",
            ),
            "A avaliação roda sobre a carteira SALVA, não sobre uma seleção improvisada, e "
            "existe para mostrar concentração e adequação ANTES do aporte.",
        ),
    },
    notes=(
        "Na web, a tela de criação da carteira mostra um globo com o estado ou país da sede de cada empresa (SEC). "
        "Os lugares vêm de data/public/globo_empresas.json.gz, gerado do armazém local por "
        "scripts/gerar_globo_empresas.py e servido por GET /api/globo/{mercado}. Quem não tem lugar "
        "conhecido fica fora e é contado na tela; o globo não entra em nota nem peso.",
        "Na web, o botão Executar Análise LLM da Avaliação de Portfólio roda a mesma análise qualitativa (core/analise_portfolio_us_llm.py, a mesma função do Streamlit), no cenário macro escolhido na tela: relatório consolidado, alocação do modelo, relatório por empresa e conclusão. A LLM só é chamada no clique, uma análise por vez, por uma rota de escrita da API com o token de escrita.",
        "O relatório do analista da Análise de Empresa também está na tela web: GET /api/empresas-americanas/empresa/{symbol}/relatorio, entre o score e o chat, montado pelas mesmas regras e sem IA.",
        "O universo americano do app é de ações operacionais. REIT, fundo, SPAC e "
        "preferencial ficam de fora por regra, não por falta de dado.",
    ),
)


FLOW_PORTFOLIO_GLOBAL = FlowSpec(
    key="portfolio_global",
    title="Portfólio Global — o patrimônio organizado por assunto",
    subtitle=(
        "Junta B3, FIIs, renda fixa e exterior. Na tela web, as abas separam a visão geral, "
        "o risco e a estratégia, os aportes e os detalhes técnicos."
    ),
    tela="Portfólio Global",
    rows=(
        ("Visão geral", ("snapshots_pg", "alvos_pg", "cambio_pg", "concentracao_pg", "qualidade_pg")),
        ("Risco e estratégia", ("correlacao_pg", "fatores_pg", "risco_pg", "papeis_pg", "black_litterman_pg", "recomendacoes_pg")),
        ("Aportes", ("aporte_pg",)),
        ("Conversa", ("chat_pg",)),
    ),
    default="snapshots_pg",
    nodes={
        "snapshots_pg": _node(
            "snapshots_pg", "Consolidação das posições", "Consolidação",
            "Lê as posições de todas as classes e monta uma tabela única com classe, "
            "país, moeda, setor e símbolo.",
            (
                "Ações, FIIs, renda fixa e exterior na mesma tabela",
                "Classe, país, moeda, setor e símbolo por posição",
                "Aviso explícito para setor não mapeado",
            ),
            "Avaliar cada classe na sua própria tela esconde a concentração que só aparece "
            "quando tudo está junto.",
        ),
        "alvos_pg": _node(
            "alvos_pg", "Alocação-alvo", "Consolidação",
            "Você define o alvo por classe num editor, mais a fatia de renda fixa do "
            "patrimônio. O plano de aporte compara esse alvo com a carteira real da aba "
            "Investimentos e avisa quando existe alvo sem nenhuma posição correspondente.",
            (
                "Editor de alvo por classe e fatia de renda fixa",
                "Botão Usar a divisão do estudo: preenche 30/20/40/10 e não grava nada",
                "Desvio entre alvo e carteira real (Investimentos)",
                "Aviso de classe com alvo e sem posição",
            ),
            "Alvo sem posição costuma ser intenção esquecida. Vale aparecer como aviso, "
            "não sumir silenciosamente da conta.",
        ),
        "cambio_pg": _node(
            "cambio_pg", "Moeda", "Consolidação",
            "Posição em moeda estrangeira é convertida para comparar, mas a moeda de "
            "origem continua registrada como dimensão própria.",
            (
                "Conversão para moeda de referência",
                "Moeda de origem preservada como dimensão",
                "Exposição cambial medida separadamente",
            ),
            "Converter tudo e esquecer a moeda apaga um risco real: a carteira pode estar "
            "diversificada em ativo e concentrada em dólar.",
        ),
        "concentracao_pg": _node(
            "concentracao_pg", "Concentração", "Estrutura",
            "Índice de concentração e número efetivo de posições em cinco dimensões: "
            "classe, país, moeda, setor e ativo.",
            (
                "Concentração por classe, país, moeda, setor e ativo",
                "Número efetivo de posições",
                "Três pizzas na visão geral da web: por classe, setor e país",
                "Peso somado das 1, 3, 5 e 10 maiores posições",
            ),
            "Ter 30 ativos não significa ter 30 apostas. O número efetivo mostra quantas "
            "posições realmente independentes existem.",
        ),
        "correlacao_pg": _node(
            "correlacao_pg", "Correlação", "Estrutura",
            "Correlação calculada em janela comum entre os ativos, para não comparar "
            "séries de tamanhos diferentes.",
            (
                "Janela comum entre os ativos comparados",
                "Série mensal de retorno",
                "Ativo sem série suficiente fica de fora, declarado",
            ),
            "Correlação em janelas heterogêneas mistura regimes diferentes e produz um "
            "número que não descreve período nenhum.",
        ),
        "fatores_pg": _node(
            "fatores_pg", "Exposição a fatores", "Estrutura",
            "A carteira é projetada contra fatores representados por fundos negociados em "
            "bolsa: dólar, inflação, juros, mercado local, ouro e small cap.",
            (
                "Fatores representados por ETFs reais, não índices teóricos",
                "Small cap medido como diferença contra o mercado",
                "Exposição por fator e por ativo",
            ),
            "Usar ETF negociável como representante mantém o fator investível: é uma "
            "exposição que você poderia de fato ter.",
        ),
        "risco_pg": _node(
            "risco_pg", "Perda esperada na cauda", "Risco",
            "Risco calculado pelo percentil empírico da série observada — sem supor "
            "distribuição normal — com contribuição marginal por ativo.",
            (
                "VaR e CVaR históricos, por percentil empírico",
                "Contribuição marginal de cada ativo",
                "Pesos renormalizados sobre quem tem série",
            ),
            "Supor normalidade subestima a cauda justo onde ela importa. A série observada "
            "já carrega as crises que aconteceram.",
        ),
        "papeis_pg": _node(
            "papeis_pg", "Papel de cada ativo", "Risco",
            "Cada posição recebe um papel — renda, crescimento, hedge cambial, proteção "
            "contra inflação, reserva de valor, baixa volatilidade ou diversificação.",
            (
                "Papel atribuído com evidência numérica",
                "Indeterminado carrega a causa nomeada",
                "Cobertura de papéis na carteira",
            ),
            "Papel sem evidência é rótulo. Quando não dá para determinar, dizer POR QUE "
            "vale mais que chutar uma categoria.",
        ),
        "qualidade_pg": _node(
            "qualidade_pg", "Qualidade do retrato", "Risco",
            "Quanto da carteira tem série de preço, setor mapeado e papel determinado. "
            "O retrato declara a própria cobertura.",
            (
                "Fração com série de preço disponível",
                "Posições sem setor ou sem papel",
                "Impacto da lacuna sobre cada painel",
            ),
            "Uma medida de risco que cobre 60% da carteira não é a medida de risco da "
            "carteira — e precisa dizer isso.",
        ),
        "black_litterman_pg": _node(
            "black_litterman_pg", "Alocação Black-Litterman", "Alocação",
            "Parte da sua meta (prior de equilíbrio π = δΣw) e a inclina pelos scores dos "
            "três motores (B3, FII e EUA), cada um com a confiança que o próprio IC fora da "
            "amostra justifica. Mostra a tabela por ativo e por classe (Meta, "
            "Black-Litterman e Real) e a fronteira eficiente, marcada como TEÓRICA.",
            (
                "_painel_black_litterman() (views/portfolio_global.py)",
                "core/global_portfolio/alocacao_bl.py",
                "Cards: Aversão a risco (δ), Incerteza do prior (τ), Encolhimento Ledoit-Wolf, Janela comum",
                "Confiança por motor; sem IC medido e significante, a view anda 1% do caminho",
                "Restrições lidas da política de investimento (investment_policies)",
                "Radio Alvo do motor: Tilt por sinais (padrão) ou Black-Litterman",
            ),
            "O tilt por sinais dá o mesmo peso a um score com IC medido e a um sem medição. "
            "O Black-Litterman só sai da meta quando um motor com evidência empurra; "
            "escolhido como alvo do motor, ainda passa por custo, banda e tetos.",
        ),
        "recomendacoes_pg": _node(
            "recomendacoes_pg", "Recomendações", "Ação",
            "Os sinais viram inclinação no peso-alvo (ou o alvo vem do Black-Litterman, se "
            "você escolher), passam pelos tetos por ativo e por classe, e só então viram "
            "sugestão de movimento com custo estimado.",
            (
                "Sinal inclina o peso-alvo, não decide sozinho",
                "Teto por ativo e por classe sobre o resultado acumulado",
                "Custo de transação entra na decisão",
            ),
            "Movimento menor que o custo de fazer vira 'manter'. E quando o custo não está "
            "calibrado, a resposta também é 'manter'.",
        ),
        "aporte_pg": _node(
            "aporte_pg", "Aporte do mês", "Ação",
            "Responde a pergunta prática: com R$ X para aportar, onde o dinheiro vai? "
            "Converge para o alvo comprando, sem vender nada.",
            (
                "Só compra: nunca sugere venda para rebalancear",
                "Prioriza as classes mais abaixo do alvo",
                "Respeita lote e valor mínimo",
            ),
            "Rebalanceamento teórico vende para acertar o peso. Quem só aporta não faz "
            "isso — e a conta precisa ser a do aportador.",
        ),
        "chat_pg": _node(
            "chat_pg", "Conversa sobre a carteira", "Ação",
            "Por último, e de propósito: a conversa com o modelo recebe os painéis já "
            "calculados, em vez de recalcular por conta própria.",
            (
                "Recebe os números já apurados nos painéis",
                "Ações e FIIs da B3 chegam com os proventos publicados, mesmo com o armazém fora",
                "Lê também a estratégia salva e a carteira de verdade: quanto de bolsa combina "
                "com a queda tolerada (encaixe_llm.bloco()) e quanto o aporte e o tempo pesam "
                "(aporte_tempo_llm.bloco()), fora da nota de confiança",
                "Recebe também a distância até a divisão alvo e a divisão dos estudos, 30/20/40/10 "
                "(carteira_referencia_llm.py), só em porcentagens e como informação",
                "Fica por último na tela, depois da evidência",
                "Não substitui os painéis",
            ),
            "O modelo comenta o que foi medido. Se ele estivesse antes dos painéis, a "
            "conversa viraria a evidência — e ela não é.",
        ),
    },
    notes=(
        "Nenhum painel do Portfólio Global executa ordem. Tudo aqui termina em sugestão "
        "com custo estimado, para você decidir.",
        "Na web, a tela mostra um globo com o estado ou país da sede das empresas americanas (SEC), a cidade "
        "da sede das empresas da B3 (CVM) e o estado com mais imóveis de cada fundo. Os lugares vêm de "
        "data/public/globo_empresas.json.gz, servido por GET /api/globo/{mercado}. Quem não tem lugar conhecido "
        "fica fora e é contado na tela, e o mercado que não carregar é nomeado; o globo não entra em nota nem peso.",
        "Na web, os textos longos do método (como o score vira retorno esperado, por exemplo) não aparecem; "
        "continuam no Streamlit. Os avisos de resultado teórico e de dado ausente ficam nas duas versões.",
    ),
)


FLOW_QUALIDADE_DADOS = FlowSpec(
    key="qualidade_dados",
    title="Qualidade dos dados — de onde vem o número e quanto ele vale",
    subtitle=(
        "Como o app separa armazém local de vitrine publicada, mede a própria confiança "
        "por seção e recusa transformar o que não foi medido em nota cheia."
    ),
    rows=(
        ("Origem", ("armazem_local", "vitrine_publicada", "frescor")),
        ("Medição", ("confiabilidade", "abrangencia", "nao_medido")),
        ("Portões", ("gate_publicacao", "validacao_pit", "piso_qualidade")),
        ("Leitura", ("onde_ver", "limites")),
    ),
    default="armazem_local",
    nodes={
        "armazem_local": _node(
            "armazem_local", "Armazém local", "Origem",
            "O histórico pesado — séries de preço, observações de crédito, arquivos "
            "regulatórios — mora num banco local, fora da nuvem.",
            (
                "Séries diárias e mensais completas",
                "Arquivos brutos e observações de crédito",
                "Não é alcançável pelo app publicado",
            ),
            "O plano gratuito da nuvem tem limite de espaço. Guardar o histórico fora dela "
            "é o que permite manter série longa sem cortar ativo.",
        ),
        "vitrine_publicada": _node(
            "vitrine_publicada", "Vitrine publicada", "Origem",
            "Do armazém sai um resumo — a vitrine — que é publicado na nuvem. É ela que a "
            "tela lê. O cálculo pesado já aconteceu antes.",
            (
                "Resumo gerado a partir do armazém",
                "Publicado com data e versão de metodologia",
                "A tela lê a vitrine, não recalcula",
            ),
            "Separar geração de leitura deixa a tela rápida e torna auditável QUANDO cada "
            "número foi produzido.",
        ),
        "frescor": _node(
            "frescor", "Selo de frescor", "Origem",
            "Cada vitrine carrega uma cadência alvo e um limite de validade. O selo no "
            "topo da tela compara a data da publicação com esses dois prazos. Na B3 "
            "ele compara também a data do preço: uma publicação em dia pode trazer "
            "uma cotação que parou de chegar. Desde 15/11/2026 a B3 é lida do "
            "armazém local, e o selo mede o armazém; a cópia do Supabase, "
            "congelada naquela data, só aparece com aviso.",
            (
                "Cadência alvo: de quanto em quanto tempo deveria atualizar",
                "Limite de validade: a partir de quando está velho",
                "B3: preço com a data mediana da última cotação de cada ação ou unit ativa (FII fora)",
                "Selo visível na cabeça da tela",
            ),
            "Dado velho não levanta erro — ele só fica parado. Sem selo, parado é "
            "indistinguível de atualizado. Publicação em dia sobre preço parado "
            "também: por isso a B3 mede as duas datas.",
        ),
        "confiabilidade": _node(
            "confiabilidade", "Confiabilidade", "Medição",
            "Primeiro eixo, de peso alto: o quanto a fonte, a validação e a conciliação "
            "sustentam o número daquela seção.",
            (
                "Procedência da fonte por métrica",
                "Validação e conciliação entre fontes",
                "Idade do dado dentro da própria validade",
            ),
            "É a pergunta 'dá para confiar neste número?', separada da pergunta 'quantos "
            "ativos ele cobre?'.",
        ),
        "abrangencia": _node(
            "abrangencia", "Abrangência", "Medição",
            "Segundo eixo, de peso baixo: quantos ativos da seção estão efetivamente "
            "cobertos pela medição.",
            (
                "Fração do universo coberta",
                "Peso deliberadamente menor que o da confiabilidade",
                "Lacuna de ingestão aparece aqui primeiro",
            ),
            "Cobrir muito com fonte fraca é pior que cobrir menos com fonte forte. Por isso "
            "os dois eixos não têm o mesmo peso.",
        ),
        "nao_medido": _node(
            "nao_medido", "O que não foi medido", "Medição",
            "Critério sem medição sai como NÃO MEDIDO e fica de FORA da média ponderada. "
            "Nunca entra como zero nem como cem.",
            (
                "Não medido sai da média, e não vira nota",
                "A tela declara quantos critérios ficaram de fora",
                "Média renormalizada sobre o que sobrou",
            ),
            "Zero pune quem não mediu como se tivesse medido o pior. Cem premia a "
            "ignorância. As duas saídas mentem — a terceira é declarar.",
        ),
        "gate_publicacao": _node(
            "gate_publicacao", "Portão de publicação", "Portões",
            "Antes de chamar um resultado de recomendação, o app checa cobertura, confiança "
            "mediana e validação. Reprovou, o rótulo muda.",
            (
                "Cobertura mínima do universo",
                "Confiança mediana acima do piso",
                "Rótulo de diligência quando reprova",
            ),
            "Não é censura: o resultado continua visível. O que muda é a afirmação que o "
            "app faz sobre ele.",
        ),
        "validacao_pit": _node(
            "validacao_pit", "Validação point-in-time", "Portões",
            "As retrospectivas usam SÓ o que era conhecido em cada data. Versão de "
            "metodologia nova exige safra nova.",
            (
                "Safras reconstruídas com dado da época",
                "Mínimo de períodos para a validação valer",
                "Versão sem safra correspondente desliga o painel",
            ),
            "Backtest que lê o futuro aprova qualquer regra. E painel vazio precisa dizer "
            "o motivo, em vez de parecer 'sem dado'.",
        ),
        "piso_qualidade": _node(
            "piso_qualidade", "Pisos e faixas", "Portões",
            "Acima de 75 a seção é considerada de confiança alta; entre 55 e 75, média; "
            "abaixo disso, baixa — e a faixa aparece junto do número.",
            (
                "Faixa alta a partir de 75",
                "Faixa média a partir de 55",
                "Faixa exibida junto da nota",
            ),
            "Nota isolada não diz se é boa. A faixa dá a escala sem exigir que você decore "
            "o critério.",
        ),
        "onde_ver": _node(
            "onde_ver", "Onde ver isso", "Leitura",
            "A aba Grau de Confiança, dentro de Configurações, mostra a nota por seção e "
            "o detalhe critério a critério.",
            (
                "Configurações › 🎯 Grau de Confiança",
                "Nota por seção do app",
                "Detalhe por critério, com o que não foi medido",
            ),
            "Medida de qualidade que não tem porta de entrada é decoração. Ela precisa "
            "estar a um clique da tela que você usa.",
        ),
        "limites": _node(
            "limites", "Limitações declaradas", "Leitura",
            "Cada painel carrega as próprias limitações, derivadas da medição — não de um "
            "texto fixo que envelhece sem avisar.",
            (
                "Limitação derivada do que foi medido",
                "Texto revisto quando a medição muda",
                "Só Configurações não faz afirmação de confiança: aparece como 'não se aplica', que não é 0%",
                "Subabas fora da nota, declaradas no card: Carteira 20 (Empresas B3), "
                "Inteligência dos Ativos (Investimentos)",
            ),
            "Aviso escrito a mão envelhece invertido: vira falso e continua soando como "
            "rigor. Por isso a limitação sai da medição.",
        ),
    },
    notes=(
        "Regra que atravessa o app inteiro: o que não foi medido não vira 100 — e "
        "também não vira 0. Vira uma declaração.",
    ),
)


FLOW_CONFIGURACOES = FlowSpec(
    key="configuracoes",
    title="Configurações — o que você ajusta, o que você sobe e o que você audita",
    subtitle=(
        "A Central de Configurações reúne nove abas sob a mesma barra: preferências da "
        "conta, diagnóstico do app e do ambiente, entrada de arquivo, segurança e a "
        "referência do próprio app. Saber qual aba faz o quê evita procurar o upload no "
        "lugar errado. Esta documentação é a última aba da mesma barra."
    ),
    tela="Configurações",
    rows=(
        ("Preferências", ("cfg_tema", "cfg_secoes", "cfg_categorias", "cfg_orcamento",
                          "cfg_trocar_usuario", "cfg_memoria_llm")),
        ("Diagnóstico", ("cfg_confianca", "cfg_restricoes", "cfg_mercado", "cfg_banco")),
        ("Entrada de arquivo", ("cfg_fatura", "cfg_extrato", "cfg_carteira", "cfg_cnpj",
                                "cfg_planilha")),
        ("Segurança", ("cfg_conta", "cfg_sessao", "cfg_usuarios", "cfg_logados",
                       "cfg_excluir_conta")),
        ("Referência", ("cfg_mapa", "cfg_documentacao")),
    ),
    default="cfg_tema",
    nodes={
        "cfg_tema": _node(
            "cfg_tema", "Tema do aplicativo", "Preferências",
            "Escolha entre o tema escuro e o claro. O tema muda só quando você escolhe "
            "aqui — o app nunca troca sozinho, nem por falha do banco, sessão nova ou "
            "tema do sistema operacional. A escolha é gravada na conta e vale nas "
            "próximas aberturas, em qualquer tela; sem escolha, o app usa o escuro "
            "padrão e mostra o seletor vazio.",
            (
                "Aba ⚙️ Geral, a primeira da barra, bloco 01 (🎨 Tema do aplicativo)",
                "Escolha gravada por usuário, com o instante em que foi feita",
                "Vale a escolha mais recente, de qualquer aparelho",
                "O seletor morava na barra lateral até 21/09/2026",
            ),
            "O tema é preferência de quem usa, e preferência pertence à conta — não ao "
            "menu de navegação, onde disputava espaço com as rotas do app. Desde "
            "31/10/2026 só a escolha entra na memória do tema: a cor que a tela "
            "pintou por padrão nunca vira preferência.",
        ),
        "cfg_secoes": _node(
            "cfg_secoes", "Seções do aplicativo", "Preferências",
            "Escolhe quais telas aparecem no menu lateral desta conta. Desligar uma seção "
            "tira a porta de entrada dela e o bloco dela do Dashboard Geral; nada é apagado, "
            "e a seção volta inteira quando o interruptor é ligado de novo.",
            (
                "Aba ⚙️ Geral, bloco 02 (🧭 Seções do aplicativo), logo depois do tema",
                "Um interruptor por seção opcional: Controle Financeiro, Controle CNPJ, "
                "Investimentos, Empresas B3, Empresas Americanas, Seleção de FIIs e "
                "Portfólio Global",
                "Dashboard Geral e Configurações ficam sempre no menu, sem interruptor",
                "Conta criada desde 15/11/2026 começa só com Controle Financeiro e "
                "Investimentos ligados (core.secoes_app.VISIVEIS_CONTA_NOVA); as outras "
                "cinco se ligam aqui. Conta anterior não perdeu seção",
                "Botão 💾 Salvar seções; antes do clique, a contagem de ligadas e o que sai "
                "ou volta ao menu",
                "core.secoes_app: catálogo das seções, filtro do menu e cache da sessão",
                "Escolha gravada na conta: user_settings.extra_settings → "
                "app4_secoes_ocultas (lista dos módulos fora do menu), sem migration",
                "Falha ao ler a escolha mostra o menu completo e avisa aqui, com 🔄 Ler de novo",
            ),
            "Guardar o que SAIU, e não o que fica, faz uma tela nova do app aparecer para "
            "todas as contas sem editar a preferência de ninguém. E Configurações não sai "
            "nunca: é onde a escolha se desfaz, e quem escondesse tudo ficaria sem volta.",
        ),
        "cfg_categorias": _node(
            "cfg_categorias", "Categorias do Controle Financeiro", "Preferências",
            "Cria as categorias que aparecem ao lançar entrada, saída ou investimento no "
            "Controle Financeiro, retira do seu seletor as que você não usa — as de "
            "sistema também — e devolve as retiradas.",
            (
                "Aba ⚙️ Geral, bloco 03 (🏷️ Categorias do Controle Financeiro)",
                "Seletor Tipo: Entrada, Saída ou Investimento",
                "Campo Nova categoria e botão ➕ Criar categoria",
                "Retirar do seletor (várias de uma vez) e botão ➖ Retirar categoria; "
                "a última categoria do tipo não sai",
                "Retiradas do tipo e botão ↩️ Devolver ao seletor",
                "A retirada sai também dos 🎯 Limites de orçamento (bloco 03)",
                "core.categorias (listar, criar, retirar, devolver)",
                "Retiradas gravadas na conta: user_settings.extra_settings → "
                "cf_categorias_retiradas (lista de ids), sem migration",
                "Categoria que falta no banco vira aviso para rodar a migration 072 "
                "(supabase_unificado/schema/072_categorias.sql)",
            ),
            "Retirar, nunca apagar: a opção some do SEU seletor e os lançamentos antigos "
            "continuam classificados nela. A categoria de sistema é de todas as contas, "
            "por isso o que se retira é a preferência de quem pediu, não a linha do banco. "
            "Apagar levaria a classificação junto, sem volta.",
        ),
        "cfg_orcamento": _node(
            "cfg_orcamento", "Limites de orçamento", "Preferências",
            "Define o teto mensal de gasto de cada categoria de despesa, que os alertas e "
            "os painéis usam. Categoria retirada do seletor de lançamento não aparece.",
            (
                "Aba ⚙️ Geral, bloco 04 (🎯 Limites de orçamento)",
                "Um campo por categoria de despesa e botão Salvar limites",
                "O limite vale do mês atual em diante; zerar encerra sem mexer no passado",
                "Retirada com limite em vigor aparece marcada (retirada), para poder zerar",
                "Categoria de investimento fica de fora: aporte não é gasto",
                "core.controle (get_orcamentos_vigentes, salvar_orcamentos) → tabela budgets",
            ),
            "A aba Orçamento saiu do Controle Financeiro em 30/09/2026 e os limites seguiram "
            "valendo para os alertas, sem lugar para editá-los. O editor mora aqui desde "
            "31/10/2026. A retirada com limite continua visível porque escondê-la deixaria um "
            "alerta que ninguém mais consegue desligar.",
        ),
        "cfg_trocar_usuario": _node(
            "cfg_trocar_usuario", "Trocar de usuário", "Preferências",
            "Encerra a sessão deste navegador e devolve a tela de entrada. Exige marcar "
            "uma confirmação explícita antes do botão Sair / trocar usuário ficar disponível.",
            (
                "Aba ⚙️ Geral, bloco 05 (👤 Trocar de usuário)",
                "Confirmação obrigatória: Entendi que a sessão atual será encerrada",
                "Limpa a sessão inteira do navegador",
            ),
            "Sair apaga tudo o que a sessão guardava em memória, inclusive filtros e "
            "prévias ainda não gravadas. Por isso a saída pede confirmação em vez de "
            "acontecer num clique solto.",
        ),
        "cfg_memoria_llm": _node(
            "cfg_memoria_llm", "Memória da LLM", "Preferências",
            "Apaga o histórico de conversa com o assistente — de uma seção específica "
            "ou de todas. A contagem aparece antes do clique.",
            (
                "Aba ⚙️ Geral, bloco 06 (🧹 Limpar histórico da LLM)",
                "Contagem de conversas exibida antes de apagar",
                "Limpa o banco e também a sessão aberta",
            ),
            "Apagar só o banco deixaria a conversa viva na tela até o próximo recarregamento, "
            "e o usuário concluiria que a limpeza falhou. As duas cópias somem juntas.",
        ),
        "cfg_confianca": _node(
            "cfg_confianca", "Grau de Confiança", "Diagnóstico",
            "Mostra quanto o app confia em cada tela do menu e a evidência por trás de cada "
            "nota. A tela lê a última medição gravada e só remede quando você clica em "
            "🔄 Medir agora.",
            (
                "Aba 🎯 Grau de Confiança, a segunda da barra",
                "Última medição lida de confianca_snapshots",
                "Nota por seção, com o detalhe por critério; faixas Alta (≥ 75%), "
                "Média (55–75%) e Baixa (< 55%)",
                "Configurações não faz afirmação de confiança: aparece como 'não se aplica', "
                "que não é 0% (SECOES_SEM_AFIRMACAO)",
                "Subabas fora da nota, nomeadas no card da seção: Carteira 20 "
                "(Empresas B3), Inteligência dos Ativos (Investimentos)",
                "Empresas B3 e Seleção de FIIs medem também o 'Pregão diário (chat)': a "
                "idade dos pregões do COTAHIST que o chat do ativo cita (peso 0,05, "
                "tirado do bloco de frescor, que segue somando 0,25)",
                "Empresas B3, Seleção de FIIs e Investimentos medem os 'Proventos "
                "publicados (chat)': a idade da resposta da brapi no arquivo de "
                "proventos que os chats citam (peso 0,05; em B3 e FII também tirado do "
                "frescor; zero com 10 dias, quando o publicador recusa o arquivo)",
                "Investimentos e Portfólio Global declaram, sem medir, que o chat cita a "
                "estratégia salva e a carteira real (NOTA_ENCAIXE_DO_CHAT)",
            ),
            "Medir a cada abertura custava uma varredura inteira do banco por clique de menu. "
            "Ler a última medição e remedir sob comando deixa o custo onde a decisão está. "
            "E subaba que a nota não cobre é declarada, para que a nota não pareça falar dela.",
        ),
        "cfg_restricoes": _node(
            "cfg_restricoes", "Restrições", "Diagnóstico",
            "Desde 05/10/2026 nenhuma tela de uso mostra limitação técnica, fonte fora do ar "
            "ou procedência: tudo é registrado e aparece aqui, item a item, para decidir o "
            "que fazer com cada um. A aba é a mesma para toda conta desde 12/10/2026.",
            (
                "Aba 🧭 Restrições",
                "Painel lido de core.lacunas.painel, com cache de 5 minutos",
                "Três naturezas: Restrição, Erro e Detalhe técnico",
                "Tela lenta também entra, como Restrição: troca de página acima de 3 s, "
                "abertura do app ou clique acima de 10 s, uma vez por tela e tipo em cada "
                "sessão, com o tempo dividido entre banco, fora do banco e importação",
                "Filtros e decisão em caixas de seleção, sem pílulas: Natureza começa em "
                "Restrição e Erro; Situação, em Em aberto",
                "Decisão por item: Pendente, Em análise, Aceita ou Resolvida",
                "Aceita tira o item da fila do corretor diário; Resolvida reabre sozinha se o "
                "item voltar a aparecer",
                "Na versão web a decisão grava pela mesma função (painel.decidir), por uma "
                "rota com token, e a lista é lida de novo depois de gravar",
                "No fim, 'Corrigir com o Claude Code': sessão nova com o pedido já escrito "
                "(claude.ai/code) ou a sessão fixa, com o pedido para colar. O pedido sai de "
                "core/lacunas/claude_code.py, o mesmo no Streamlit e na versão web, que o lê "
                "por uma rota só de leitura e abre os links em nova aba",
            ),
            "Aviso técnico espalhado pelas telas atrapalha quem só quer ler o número. "
            "Reunido numa fila com decisão, ele vira trabalho rastreável em vez de ruído.",
        ),
        "cfg_mercado": _node(
            "cfg_mercado", "Dados de mercado", "Diagnóstico",
            "Acompanha cotações, fundamentos e indicadores macroeconômicos: quantas fontes "
            "estão em dia, quantas pedem atenção e quando foi a última atualização.",
            (
                "Aba 🔄 Dados de mercado",
                "Cotações e indicadores diários; macro consolidado mensal",
                "Documentos corporativos, semanais",
            ),
            "Transações, operações e proventos ficam de fora de propósito: eles vêm do arquivo "
            "que você sobe ou do lançamento manual, e não de coleta automática.",
        ),
        "cfg_banco": _node(
            "cfg_banco", "Banco de dados", "Diagnóstico",
            "Conexão, capacidade e schema do banco publicado. Diagnóstico técnico, sem "
            "conteúdo financeiro. Arquivos entram pela aba Atualização de dados.",
            (
                "Aba 🗄️ Banco de dados",
                "Estado da conexão e avisos de ambiente",
                "Uso do espaço e maiores tabelas",
                "Tabelas que o app espera e as que faltam",
            ),
            "O plano gratuito da nuvem tem teto de espaço, e estourar o teto derruba a leitura "
            "do app inteiro. Ver a margem antes de publicar carga nova é o que evita a parada.",
        ),
        "cfg_fatura": _node(
            "cfg_fatura", "Fatura do cartão", "Entrada de arquivo",
            "Sobe o CSV da fatura, confere vencimento, conta e lançamentos na prévia e só "
            "então grava. É a entrada do fluxo futuro do cartão.",
            (
                "Aba 🔁 Atualização de dados › 💳 Controle Financeiro",
                "Arquivo CSV, com prévia antes de gravar",
                "Alimenta a aba Cartão, não o fluxo do mês",
            ),
            "A fatura projeta o que ainda vai ser pago. Somá-la ao caixa do mês mistura duas "
            "linhas do tempo diferentes, e foi por isso que as duas entradas seguem separadas.",
        ),
        "cfg_extrato": _node(
            "cfg_extrato", "Extrato bancário", "Entrada de arquivo",
            "Sobe o PDF do extrato e revisa direção, valor e categoria de cada movimento "
            "antes da importação. Na seção 🔗 Conciliação, marca quais movimentos já foram "
            "lançados à mão — o previsto (conta a pagar ou a receber) que casa recebe a baixa — "
            "e compara o saldo final do banco com o saldo do app na mesma data.",
            (
                "Aba 🔁 Atualização de dados › 💳 Controle Financeiro",
                "Arquivo PDF, com revisão linha a linha",
                "Vínculo com lançamento manual e conferência de saldo",
                "Alimenta os movimentos do mês",
            ),
            "Extrato importado sem revisão inverte sinal e erra categoria em silêncio: o total "
            "fecha e a leitura por categoria fica errada. A conferência é parte da importação. "
            "O saldo é a prova do total: diferença diferente de zero quer dizer lançamento "
            "faltando ou sobrando, e a lista de últimas conferências recalcula isso a cada visita.",
        ),
        "cfg_cnpj": _node(
            "cfg_cnpj", "Extrato da empresa (CNPJ)", "Entrada de arquivo",
            "Sobe o OFX da conta da empresa, escolhe a categoria de cada movimento, marca o "
            "que já estava lançado à mão e confere o saldo antes de gravar no Controle CNPJ.",
            (
                "Aba 🔁 Atualização de dados › 🏢 CNPJ",
                "Arquivo OFX, com prévia e conciliação",
                "Alimenta a seção Controle CNPJ, nunca o financeiro pessoal",
            ),
            "Sub-aba própria porque o destino é outro: as tabelas da empresa.",
        ),
        "cfg_planilha": _node(
            "cfg_planilha", "Planilha própria (CSV/Excel)", "Entrada de arquivo",
            "Importa uma planilha sua com receitas e despesas, operações de compra e venda "
            "ou proventos. Mostra as colunas de cada tipo e oferece um modelo; 'Simular' "
            "confere linha a linha sem gravar, e 'Importar' pede confirmação.",
            (
                "Aba 🔁 Atualização de dados › 📄 Planilha",
                "CSV ou XLSX, até 5 MB e 5.000 linhas",
                "Receitas e despesas vão para a conta corrente; operações e proventos, "
                "para a carteira",
                "core/importacao_csv.py::importar_csv, o mesmo do app antigo",
            ),
            "Até 21/12/2026 esta importação gravava em tabelas antigas que nenhuma tela lia: "
            "o arquivo entrava e não aparecia em lugar nenhum. Agora grava nas mesmas tabelas "
            "das outras entradas e ganha chave própria, então reenviar não duplica.",
        ),
        "cfg_carteira": _node(
            "cfg_carteira", "Arquivos da carteira", "Entrada de arquivo",
            "Importa os extratos da B3, do Tesouro Direto, da Nomad e o Extrato da conta "
            "da Rico (deste, só os proventos pagos) — o tipo de cada arquivo sai do "
            "conteúdo, não da caixa escolhida — e atualiza a carteira consolidada.",
            (
                "Aba 🔁 Atualização de dados › 📈 Investimentos",
                "Formatos CSV, XLSX e PDF conforme a origem",
                "Exige banco conectado",
            ),
            "O nome do arquivo às vezes carrega parte da chave — a data do lote, por exemplo. "
            "Por isso a importação lê os arquivos um a um, e não como um bloco único de bytes.",
        ),
        "cfg_conta": _node(
            "cfg_conta", "Minha conta e cadastro", "Segurança",
            "Abre a aba Segurança. Em Minha conta, você troca a própria senha. Criar conta "
            "não é mais daqui: desde 14/11/2026 qualquer pessoa cria a própria conta na aba "
            "Criar conta da tela de login, e ela nasce com os próprios dados financeiros e a "
            "própria memória de conversas.",
            (
                "Aba 🔒 Segurança, Minha conta",
                "render_user_accounts() (design/user_accounts.py)",
                "Nova senha com exatamente 8 caracteres; a sessão é encerrada depois da troca",
                "Cadastro na tela de login: core/auth.py::_renderizar_cadastro chama "
                "core.user_accounts.cadastrar_usuario",
                "Conta nova mora no Supabase das contas novas (SUPABASE_NOVOS_URL); as contas "
                "anteriores continuam no Supabase principal",
                "scripts/preparar_supabase_novos.py leva ao banco das contas novas as tabelas "
                "de pessoa com as regras e os gatilhos do principal, inclusive as de imóveis e "
                "dívidas (migration 095), que só a versão web mostra",
                "Sem SUPABASE_NOVOS_URL, a aba Criar conta diz que o cadastro ainda não abriu",
                "A conta nasce com o menu enxuto: Dashboard Geral, Controle Financeiro, "
                "Investimentos e Configurações. O resto se liga em ⚙️ Geral → 🧭 Seções do "
                "aplicativo; a escolha inicial é gravada na mesma transação do cadastro",
            ),
            "O Supabase principal está no limite do plano gratuito. Conta nova ali cresceria "
            "justo o banco que não tem espaço; por isso o cadastro aberto grava só no banco "
            "novo, e recusa e-mail que já existe em qualquer um dos dois.",
        ),
        "cfg_sessao": _node(
            "cfg_sessao", "Proteção e sessão", "Segurança",
            "Confirma se o acesso está protegido por senha, se a sessão deste navegador está "
            "autenticada e gera o hash da credencial do aplicativo.",
            (
                "Aba 🔒 Segurança, blocos 01 e 02",
                "Hash gerado localmente, em SHA-256",
                "Somente o hash vai para o arquivo de segredos",
            ),
            "Senha em texto puro dentro da configuração vaza junto com qualquer cópia do "
            "ambiente. O aplicativo guarda o resumo criptográfico, e nunca a senha.",
        ),
        "cfg_usuarios": _node(
            "cfg_usuarios", "Usuários cadastrados", "Segurança",
            "Lista quem tem acesso ao aplicativo, com data de cadastro e situação. Somente "
            "leitura, e visível apenas para quem administra.",
            (
                "Aba 🔒 Segurança, bloco 03",
                "render_registered_users(); list_users chama require_admin",
                "Data de cadastro e situação por usuário",
                "Quem não administra vê o bloco e a razão, não a lista",
            ),
            "A lista fecha a página, e não abre: o administrador chega nela depois de conferir "
            "o estado da sessão e da credencial.",
        ),
        "cfg_logados": _node(
            "cfg_logados", "Usuários logados agora", "Segurança",
            "Mostra quantas pessoas estão com o aplicativo aberto neste momento, quantas abas "
            "do navegador isso soma, a hora da última atividade e o nome de cada uma, em "
            "cards KPI e numa tabela. Visível apenas para quem administra.",
            (
                "Aba 🔒 Segurança, bloco 04",
                "render_logged_users(); core.presenca.usuarios_logados chama require_admin",
                "Conta a sessão enquanto a aba está conectada e o login não expirou (12 h)",
                "Registro em memória do servidor, nada gravado no banco",
            ),
            "Presença é fato do servidor que está de pé, não dado a guardar. Gravar a cada "
            "clique disputaria a única conexão de banco do app. O limite é que, com mais de "
            "uma réplica do app, cada uma veria só as próprias sessões.",
        ),
        "cfg_excluir_conta": _node(
            "cfg_excluir_conta", "Excluir conta", "Segurança",
            "Apaga uma conta e todos os dados dela: lançamentos, contas, cartões, carteiras, "
            "importações, preferências e memória das conversas. Só quem administra, e a "
            "conta do próprio administrador não aparece na lista.",
            (
                "Aba 🔒 Segurança, bloco 05",
                "render_delete_user(); core.user_accounts.excluir_usuario chama require_admin",
                "Confirmação pelo e-mail da conta digitado por extenso",
                "Apaga no banco onde a conta mora, numa transação só",
                "Toda tabela com user_id entra na exclusão, inclusive as que surgirem depois",
            ),
            "A exclusão lê o catálogo do banco em vez de uma lista fixa de tabelas: tabela "
            "nova com user_id não fica para trás, e uma falha no meio desfaz tudo em vez de "
            "deixar meia conta.",
        ),
        "cfg_mapa": _node(
            "cfg_mapa", "Mapa do App", "Referência",
            "Fluxograma de todas as telas do app em linguagem simples: cada tela, aba e "
            "subaba vira um ramo com a explicação do que mostra.",
            (
                "Aba 🗺️ Mapa do App",
                "Uma área por tela em docs/mapa_app/areas/*.json",
                "scripts/montar_mapa_app.py junta as áreas em docs/mapa_app/mapa.json",
                "design/mapa_app.py::pagina_html(tema) junta o desenho (docs/mapa_app/modelo.html) "
                "e os dados",
                "Desenhado num iframe que segue o tema escolhido no app, não o do sistema",
                "tests/test_configuracoes_mapa_do_app.py falha se mapa.json ficar fora de sincronia",
            ),
            "Mapa que descreve um app que não existe mais não quebra nada na tela, só engana. "
            "Por isso ele sai de arquivos versionados, montados por script e cobrados por teste.",
        ),
        "cfg_documentacao": _node(
            "cfg_documentacao", "Documentação", "Referência",
            "Esta aba: um diagrama de como o app inteiro se encaixa e fluxogramas clicáveis "
            "das partes complexas, com objetivo, dados, regra, exemplo, interpretação e "
            "cuidados de cada etapa.",
            (
                "Aba 📚 Documentação, a nona da barra",
                "Era rota da barra lateral; virou aba de Configurações em 24/09/2026",
                "Abas: Visão geral do app (diagrama de como o app inteiro se encaixa), "
                "Dashboard Geral, Controle financeiro, Controle CNPJ, Carteira atual, "
                "Inteligência e IR, "
                "Empresas e Carteira 20 (B3), Criação de portfólio (B3), "
                "Simulação (B3), Avaliação de portfólio (B3), Empresas Americanas, Seleção de "
                "FIIs, Portfólio Global, Qualidade dos dados, Configurações e Indicadores",
                "render_corpo() desenha as abas; cada fluxo declara a tela e as subabas que explica",
            ),
            "Documentação que não acompanha a tela engana mais do que ajuda. Cada fluxo diz de "
            "que tela é e quais subabas cobre, e o teste cobra quando a tela muda.",
        ),
    },
    notes=(
        "A contagem de usuários logados fica no modo legado (Streamlit), aberto por scripts/abrir_streamlit_legado.bat. O Medir agora do Grau de Confiança e o atalho para o Claude Code das Restrições já rodam na tela nova.",
        "A tela é a mesma para todo mundo desde 12/10/2026: as nove abas aparecem para "
        "quem administra e para quem não administra. O que separa os dois é o dado que "
        "cada guarda entrega — a lista de usuários cadastrados, por exemplo, continua só "
        "do administrador, e o bloco diz isso em vez de desaparecer. O mesmo vale para quem está "
        "logado e para a exclusão de conta.",
        "As duas entradas do Controle Financeiro são irmãs na mesma sub-aba, mas nunca se "
        "somam: a fatura é fluxo futuro e o extrato é o mês corrente.",
    ),
)


FLOW_DASHBOARD_GERAL = FlowSpec(
    key="dashboard_geral",
    title="Dashboard Geral — fatos do período primeiro, referências depois",
    subtitle=(
        "A primeira tela do menu junta o caixa do Controle Financeiro e a carteira de "
        "Investimentos num painel só. A ordem é fixa: o que aconteceu de fato vem em cima, "
        "e as carteiras que o app recomenda fecham a página, marcadas como referência. "
        "Cada bloco pertence a uma seção do menu e sai junto com ela quando a conta a "
        "desliga em Configurações → Geral."
    ),
    tela="Dashboard Geral",
    rows=(
        ("Cabeçalho", ("dg_cabecalho", "dg_kpis")),
        ("Fatos do período", ("dg_leitura", "dg_resumo_areas", "dg_evolucao", "dg_raio_x")),
        ("Referência", ("dg_recomendadas",)),
    ),
    default="dg_cabecalho",
    nodes={
        "dg_cabecalho": _node(
            "dg_cabecalho", "Cabeçalho e origem dos dados", "Cabeçalho",
            "Abre com o título 'Seu dinheiro, em perspectiva.' e com chips que dizem de onde "
            "vêm os números, qual é o período, se o mês ainda está em curso e quando os dados "
            "foram atualizados.",
            (
                "render() (views/dashboard_geral.py)",
                "Chip de fonte: Dados reais, Fallback demonstrativo ou Dados de demonstração",
                "Chip Mês parcial · até dd/mm quando os números são do mês corrente, ainda aberto",
                "Chip Atualizado com a data",
                "Subtítulo conforme as seções no menu (_subtitulo_do_cabecalho); sem "
                "nenhuma seção com resumo, o aviso Painel sem seções aponta onde ligá-las",
                "Open Finance: o aviso não aparece na tela; vai para Configurações > Restrições: "
                "carga automática que falhou ou não rodou, conexão a refazer, autorização "
                "perto de vencer ou papel que a corretora deixou de listar sem venda, com a "
                "data das cotas mantidas (core/open_finance/saude.py lê open_finance.execucoes)",
                "O resumo agregado (get_visao_geral) junta caixa e carteira numa leitura só "
                "e é lido sempre que alguma seção com resumo está no menu; sem nenhuma, nem "
                "ele é consultado",
            ),
            "Número de demonstração com a mesma cara de número real engana. O chip de fonte "
            "diz, antes de qualquer cartão, se o que está na tela é o seu dado.",
        ),
        "dg_kpis": _node(
            "dg_kpis", "Indicadores do topo", "Cabeçalho",
            "Cinco cartões: Patrimônio investido, Saldo líquido do mês, Taxa de poupança "
            "(comparada à meta de 30%), Rentabilidade da carteira e Proventos recebidos.",
            (
                "_render_kpi_grid()",
                "Dados de get_visao_geral(), get_cashflow_mensal() e get_carteira()",
                "Saldo e Taxa de poupança saem com o Controle Financeiro fora do menu; "
                "Patrimônio, Rentabilidade e Proventos, com Investimentos fora; a grade "
                "ganha tantas colunas quantos cartões sobram",
                "Conta ou posição sem câmbio válido fica fora do patrimônio, e a tela nomeia "
                "o que ficou de fora",
            ),
            "Somar posição em moeda estrangeira sem câmbio válido distorceria o patrimônio sem "
            "aviso. Deixar de fora e nomear mantém o total honesto.",
        ),
        "dg_leitura": _node(
            "dg_leitura", "Leitura do mês", "Fatos do período",
            "Uma frase que classifica o caixa do período: déficit, aporte acima da sobra, "
            "equilíbrio ou sobra. Logo depois vem a ressalva de que metas e modelos mais "
            "abaixo são referências analíticas.",
            (
                "indicadores_caixa() (core.controle_indicadores)",
                "Situações: deficit, aportes_excedem_sobra e equilibrio; qualquer outra lê "
                "como sobra de caixa",
                "Receitas, despesas e investimentos do mês corrente",
                "Só com o Controle Financeiro no menu",
            ),
            "Aporte que passa da renda do mês não é consumo. Sem essa distinção, um mês de "
            "aporte grande pareceria um mês de gasto descontrolado.",
        ),
        "dg_resumo_areas": _node(
            "dg_resumo_areas", "Resumo por área", "Fatos do período",
            "Um cartão por área do app — Controle Financeiro, Investimentos, B3, EUA e FIIs — "
            "com os números principais de cada uma e o selo da carteira recomendada quando "
            "ela existe.",
            (
                "_secao_resumo_modulos()",
                "Faixa ◆ Mapa do aplicativo",
                "Controle Financeiro · Investimentos · B3 · EUA · FIIs",
                "Só as seções do menu, numeradas na ordem em que sobram (1, 2, 3...)",
            ),
            "Dá a volta pelo app inteiro sem abrir tela por tela e mostra onde está o número "
            "que pede atenção.",
        ),
        "dg_evolucao": _node(
            "dg_evolucao", "Evolução financeira", "Fatos do período",
            "Receitas, despesas e investimentos dos últimos 6 meses, as categorias de despesa "
            "que mais pesam no ano e o comparativo ano a ano. Tudo sai do caixa do Controle "
            "Financeiro.",
            (
                "Últimos 6 meses: get_cashflow_mensal()",
                "Despesas por categoria do ano: get_gastos_categoria_anual(), compras de "
                "cartão excluídas",
                "Comparativo Ano a Ano: get_historico_anual()",
                "Só com o Controle Financeiro no menu; sem ele, histórico, categorias e "
                "comparativo não são consultados",
            ),
            "O cartão é fluxo futuro e chega ao caixa pelo Pagamento de Cartão. Somar a "
            "compra de novo na despesa por categoria misturaria as duas linhas do tempo que "
            "o Controle Financeiro mantém separadas.",
        ),
        "dg_raio_x": _node(
            "dg_raio_x", "Raio X do portfólio investido", "Fatos do período",
            "Alocação, diversificação, concentração e evolução do patrimônio, apuradas sobre "
            "o que você tem de fato em carteira: rentabilidade, fatia no exterior, N efetivo, "
            "Top 5 com a maior posição, Brasil vs Exterior e a evolução.",
            (
                "_secao_raio_x_portfolio()",
                "Dados de get_carteira() e get_evolucao_patrimonial()",
                "N efetivo: ativos equivalentes por diversificação; abaixo de 10 sai em alerta",
                "Top 5 acima de 50% sai em alerta",
                "Só com Investimentos no menu; sem ele, a carteira detalhada e a evolução "
                "não são consultadas",
            ),
            "Contar ativos não mede diversificação: dez posições com uma pesando metade da "
            "carteira se comportam como poucas. O N efetivo e o Top 5 mostram isso direto.",
        ),
        "dg_recomendadas": _node(
            "dg_recomendadas", "Detalhes da carteira recomendada", "Referência",
            "Fecha a página com as carteiras que o app recomenda: Portfólio B3 padrão, "
            "Portfólio EUA padrão e Carteira-modelo de Fundos Imobiliários. São referências "
            "analíticas, não a sua posição investida.",
            (
                "_secao_sugestoes_carteira()",
                "Modelos salvos: load_active_b3_portfolio_model() e "
                "load_active_us_portfolio_model()",
                "FIIs: o modelo salvo em Seleção de FIIs (load_active_fii_portfolio_model()); "
                "sem ele, a sugestão é recalculada com 10 fundos, teto de 20% por FII e de 50% "
                "por tipo",
                "Falha ao ler o modelo de FIIs salvo vira aviso de sugestão recalculada",
                "Expander 🧭 Inteligência dos Ativos na criação desta carteira (render_salvo)",
                "Em modo de demonstração (MOCK_MODE) os modelos salvos não são carregados",
                "Tela de seleção fora do menu: o modelo dela não é lido e a faixa não a cita",
            ),
            "Peso sugerido lido como posição real leva a conclusão errada sobre a própria "
            "carteira. Por isso a recomendação vem por último, sob uma faixa que diz o que ela é.",
        ),
    },
    notes=(
        "A ordem das seções é regra da tela, registrada na docstring de "
        "views/dashboard_geral.py: fatos primeiro, referências depois.",
        "Desde 31/10/2026 a tela se monta com as seções do menu da conta "
        "(core.secoes_app). Esconder não apaga: o bloco volta com a seção.",
    ),
)


FLOW_EMPRESAS_B3_TELAS = FlowSpec(
    key="empresas_b3_telas",
    title="Empresas B3 — consulta e Carteira 20",
    subtitle=(
        "Empresas B3 tem cinco subabas. Criação de Portfólio e Avaliação de Portfólio "
        "têm fluxos próprios nesta documentação; este cobre as outras três: "
        "Empresas por Setor, Análise de Empresa e Carteira 20."
    ),
    tela="Empresas B3",
    abas=("Empresas por Setor", "Análise de Empresa", "Carteira 20"),
    rows=(
        ("Consulta", ("b3_fonte", "b3_setor", "b3_empresa", "b3_proventos", "b3_relatorio")),
        ("Registro", ("b3_c20_registro", "b3_c20_tela")),
    ),
    default="b3_setor",
    nodes={
        "b3_fonte": _node(
            "b3_fonte", "De onde a tela lê a B3", "Consulta",
            "Desde 15/11/2026 a B3 não é mais publicada no Supabase: a ingestão grava só no "
            "armazém local, e as subabas leem de lá. Se o armazém não responde, a tela lê a "
            "cópia do Supabase congelada naquela data e diz isso num aviso amarelo no topo.",
            (
                "core.fonte_b3.consultar(): banco do app local → papel só-leitura "
                "app4_leitura (ARMAZEM_SQL_DB_URL) → rota POST /sql do túnel → cópia congelada",
                "O degrau que falha não tenta o seguinte: a reserva é uma só e tem motivo",
                "Resposta cortada ou conexão caída no túnel tenta mais uma vez "
                "(core.armazem_remoto._buscar); tempo de leitura esgotado não repete, "
                "nem quando chega embrulhado num ConnectionError",
                "O aviso vale por até 12 h, o maior cache dos loaders da B3. Antes de cada "
                "tela, core.fonte_b3.conferir_volta() pergunta ao armazém, no máximo uma vez "
                "por minuto, se ele voltou: voltou, limpa o st.cache_data e tira o aviso",
                "Resultado guardado na sessão (Criação de Portfólio, Análise de Portfólio) "
                "gerado com a cópia avisa, depois da volta, que precisa ser gerado de novo",
                "Parecer por ativo guardado na sessão (portão da Inteligência dos Ativos e "
                "parecer de seleção; também em FIIs e EUA) usa core.fonte_b3.cache_de_sessao, "
                "que se esvazia na volta: gerar de novo refaz o parecer com o armazém",
                "O aviso é decidido depois que a subaba carrega: pega também a leitura "
                "que caiu na reserva no meio dela",
                "Motivo da reserva: Configurações → Restrições (detalhe.b3.fonte_reserva)",
                "O mesmo aviso, pela função única design.componentes.aviso_fonte_reserva_b3, "
                "sai no topo de Dashboard Geral, Seleção de FIIs e Portfólio Global "
                "(app.py::_ROTAS_QUE_LEEM_B3), que também leem a B3 por core.market_read",
                "Ficam no banco do app: public.macro e public.docs_corporativos, fora do papel",
            ),
            "O papel do túnel só enxerga market, market_us e public.setores: é ele, e não o "
            "filtro do texto, que impede o app publicado de ler finanças pessoais no armazém. "
            "Mostrar a cópia congelada sem aviso faria um dado parado parecer atual.",
        ),
        "b3_setor": _node(
            "b3_setor", "Subaba 🏢 Empresas por Setor", "Consulta",
            "Grade das empresas da B3 por setor, só com ações: FIIs, ETFs, BDRs e direitos de "
            "subscrição saem antes. O botão Analisar de cada card abre a Análise de Empresa.",
            (
                "_tab_empresas() (views/empresas_b3.py)",
                "_so_acoes() filtra o universo antes da grade",
                "normalize_b3_companies() e render_sector_grid()",
                "Sem campo de busca: a navegação é por setor",
            ),
            "FII e ETF não têm o balanço de empresa que as subabas seguintes leem. Misturá-los "
            "na grade abriria uma análise sem dado.",
        ),
        "b3_empresa": _node(
            "b3_empresa", "Subaba 🔍 Análise de Empresa", "Consulta",
            "Análise de uma empresa pelo campo Ticker ou nome da empresa: preço, retorno "
            "anual, CAGR, último exercício, demonstrações, dividendos por ação, múltiplos, "
            "fluxo de caixa, estrutura de capital e dívida, rentabilidade, valuation e o score. "
            "A cotação vale a mais nova entre a última barra de preço e o fechamento do pregão da "
            "B3 (COTAHIST, etapa de fechamento do pregão). P/L, P/VP e EV/EBIT usam "
            "o valor de mercado desse pregão. Para os 12 meses, a referência preferencial "
            "é o ITR/DFP da CVM com lucro e patrimônio dos controladores. EV usa dívida "
            "financeira de curto e longo prazo menos caixa e equivalentes. "
            "Indicadores correntes exigem competência rastreável. Quando o balanço novo "
            "aguarda recálculo, os múltiplos antigos ficam indisponíveis. Razões de preço "
            "exigem cotação vigente com até quatro dias corridos.",
            (
                "_tab_analise()",
                "buscar_empresas(): um candidato abre direto; vários viram escolha",
                "Seções, na ordem: Preço da Ação, Retorno Anual do Preço, CAGR, Último "
                "Exercício Disponível, Demonstrações Financeiras — Histórico, Dividendos por "
                "ação, Gráfico de Múltiplos, Fluxo de Caixa, Estrutura de Capital e Dívida, "
                "Rentabilidade, Valuation e Estrutura de Capital",
                "🏆 Score e critérios de avaliação",
            ),
            "Nome digitado com erro ou ticker de outra classe não pode abrir a empresa errada "
            "em silêncio: quando há mais de um candidato, quem escolhe é você.",
        ),
        "b3_proventos": _node(
            "b3_proventos", "Dividendos por ação: de onde vem a soma anual", "Consulta",
            "A seção Dividendos por ação soma os proventos de renda por ano de pagamento a "
            "partir da resposta mais nova da brapi, publicada em arquivo pela rotina noturna. "
            "A mesma soma alimenta o CAGR de proventos e o contexto das LLMs.",
            (
                "core.proventos_b3.renda_anual(), que lê data/public/proventos_b3.json.gz",
                "Publicador: scripts/publish_proventos_b3.py (armazém local → arquivo)",
                "Ticker que o arquivo não cobre: market.dividends pela regra renda_por_evento()",
                "Valor por ação na base da data: desde a coleta de 14/11/2026 a brapi divide o "
                "provento antigo pelos desdobramentos posteriores; a lista é a da resposta mais "
                "nova e o valor, o da última resposta antes de 14/11 "
                "(core.proventos_b3.eventos_na_base_da_data); o DY dos últimos 12 meses, que "
                "divide pelo preço de hoje, soma o valor da resposta mais nova (amount_hoje); "
                "o DY anual, que divide pelo fechamento do último pregão do ano, soma o valor "
                "na base desse pregão: um desdobramento, grupamento ou bonificação no mesmo "
                "ano, depois da data-ex, divide o provento (amount_ano, "
                "core.proventos_b3.valor_da_soma_anual), só quando a própria brapi aplicou "
                "esse fator ao provento; sem a confirmação, fica o valor da data; o ano sem "
                "o fechamento do COTAHIST divide pelo preço ajustado até hoje, e o DY dele "
                "soma o valor da resposta mais nova (o Payout segue na base da data)",
                "Cópias na base de hoje em market.dividends: 12.944 linhas movidas para "
                "market.dividends_quarentena em 30/11/2026; o gravador barra as próximas "
                "(core.proventos_b3.copias_de_evento_conhecido)",
                "Resposta com mais de 10 dias sem renovação: fila de Configurações → Restrições "
                "(Análise de Empresa, Comparação de DRE e Portfólio B3) e marca VELHA no "
                "bloco de demonstrações das LLMs",
                "Snapshots de carteira B3 e FII: history.proventos_resposta_em guarda o dia da "
                "resposta por trás dos dividendos",
                "Medição reproduzível: scripts/medir_proventos_b3.py",
            ),
            "Somar market.dividends direto contaria duas vezes cada revisão da brapi, porque "
            "o upsert não apaga a linha antiga. Medida contra a própria brapi, a soma crua "
            "bate em 60% dos ticker-anos e a regra de leitura em 86%, mas essa régua é "
            "circular. Diante da CVM, a única independente e só para FII, o arquivo fica de 8 "
            "a 9 pontos acima da soma crua e empata com a regra; a CVM também erra, e o "
            "desacordo com ela não mede o erro da brapi. Sem a base da data, o DY anual "
            "dividido pelo fechamento da época saía baixo: em 29/11/2026 só 67% dos "
            "ticker-anos de 2010 a 2025 batiam com o arquivo de outubro; com ela, 98%.",
        ),
        "b3_relatorio": _node(
            "b3_relatorio", "Relatório do analista e chat do ativo", "Consulta",
            "Fecha a Análise de Empresa com o Relatório do analista e com o chat do ativo, que "
            "recebe a empresa, os pares, os documentos da CVM, o macro, as notícias, os "
            "proventos por ação ano a ano com o DY de cinco anos e os pregões diários da B3 "
            "(COTAHIST) — o preço de agora, não só o fechamento do mês.",
            (
                "secao_relatorio(..., mercado=\"b3\") (design/relatorio_analista.py)",
                "render_chat_ativo() com build_b3_ativo_context()",
                "proventos_ativo([tk]) (core/llm_ferramentas.py): proventos de "
                "data/public/proventos_b3.json.gz e DY anual do histórico de valuation, com "
                "média e mediana de cinco anos; também é ferramenta de todos os chats",
                "bloco_contexto_mercado(tickers_movimento=[tk]): os pregões diários do ativo, "
                "do BOVA11 e do SMAL11, de data/public/pregoes_recentes_b3.json.gz",
                "VARREDURA DO ARMAZÉM LOCAL (core/varredura_armazem.py): quantas linhas e que "
                "período o armazém tem do ativo, fonte por fonte, antes de a LLM afirmar lacuna; "
                "direto no desenvolvimento, pela rota /ativo/inventario do túnel na produção",
                "Ticker fora do universo da vitrine: a tela mostra o que o armazém local tem dele",
                "O relatório entra cedo no contexto, para o corte de tamanho não alcançá-lo",
            ),
            "O relatório lê o ativo com o mesmo nome e setor que o portão da Inteligência dos "
            "Ativos usa: os dois chegam ao mesmo veredito.",
        ),
        "b3_c20_registro": _node(
            "b3_c20_registro", "Subaba 📒 Carteira 20: o registro", "Registro",
            "Carteira de 20 ações da B3 com revisão semestral, acompanhada ao vivo. Cada "
            "revisão é gravada antes de os retornos acontecerem, num registro que só cresce e "
            "é encadeado por hash.",
            (
                "core/carteira20.py",
                "data/public/carteira20_registro.jsonl, append-only, um registro por linha",
                "Cadeia SHA-256: cada registro carrega o hash do anterior (hash_anterior)",
                "Campo tipo (core/carteira20.py::TIPOS): protocolo, revisao ou correcao; "
                "correção é registro novo, nunca edição",
                "Formação no último pregão de abril e de outubro, execução no pregão seguinte",
            ),
            "No laboratório o sinal foi promissor, mas não comprovado. Só um registro feito "
            "antes dos retornos separa sinal de sorte, e a cadeia impede reescrevê-lo depois "
            "sem que se perceba.",
        ),
        "b3_c20_tela": _node(
            "b3_c20_tela", "Carteira 20: o que a tela mostra", "Registro",
            "O estado da cadeia, a revisão vigente, a próxima revisão, a carteira vigente, o "
            "desempenho contra BOVA11, CDI e pesos iguais do universo, a medição mensal do "
            "protocolo e o histórico do registro. Nada é calculado na aba.",
            (
                "views/carteira20_b3.py",
                "Lê o registro (escrito por scripts/carteira20_revisao.py), "
                "data/public/carteira20_desempenho.json (scripts/carteira20_desempenho.py) e "
                "data/public/carteira20_medicao.json (scripts/carteira20_medicao.py)",
                "Medição mensal: curva por aportes (R$ 1.000 + R$ 500 por fechamento) e teórica, "
                "em reais ou em reais do início pelo IPCA (core/carteira20_medicao.py)",
                "Card Revisões registradas: conclusão só com 12 meses; veredito com 24",
            ),
            "Desempenho de poucos meses é ruído. A tela diz quanto falta para concluir em vez "
            "de sugerir conclusão antes da hora.",
        ),
    },
    notes=(
        "O score com o dossiê e os critérios avançados da Análise de Empresa já está na tela nova: "
        "carrega à parte, por GET /api/empresas-b3/empresa/{ticker}/score, depois dos indicadores e antes do chat.",
        "O relatório do analista vem logo depois do score, por GET /api/empresas-b3/empresa/{ticker}/relatorio: o mesmo relatório por regras da tela legada, sem IA.",
    ),
)


FLOW_INTELIGENCIA_IR = FlowSpec(
    key="inteligencia_ir",
    title="Inteligência, Imposto de Renda e Imóveis — as três últimas subabas de Investimentos",
    subtitle=(
        "Investimentos tem sete subabas. Dashboard, Histórico, Proventos Rico e Análise estão no fluxo da "
        "carteira atual; este cobre as outras três. A Inteligência dos Ativos lê a carteira "
        "pela sua estratégia; o Imposto de Renda apura o imposto sobre renda variável; "
        "Imóveis e dívidas mostra o imóvel e o que falta pagar, fora do total da carteira."
    ),
    tela="Investimentos",
    abas=("Inteligência dos Ativos", "Imposto de Renda", "Imóveis e dívidas"),
    rows=(
        ("Portão", ("ia_portao",)),
        ("Painel", ("ia_painel", "ia_confronto", "ia_detalhe", "ia_referencia")),
        ("Apuração", ("ir_apuracao", "ir_cobertura")),
        ("Declaração", ("ir_darf", "ir_fichas")),
        ("Imóveis", ("iv_imoveis",)),
    ),
    default="ia_portao",
    nodes={
        "iv_imoveis": _node(
            "iv_imoveis", "Imóveis e dívidas", "Imóveis",
            "Só imóvel que não é moradia; a casa onde você mora fica em Controle Financeiro, na "
            "aba Casa financiada. Um cartão abre a aba com o anel de parcelas pagas e quatro números: saldo devedor, "
            "tempo para quitar, custo do mês e quanto sobra na venda. Embaixo, cada gráfico responde "
            "a uma pergunta: para onde vai o dinheiro, custo do mês por tipo, saldo devedor no tempo, "
            "parcelas por ano, se vender hoje e quanto foi pago por mês. Um quadro compara o preço "
            "pedido por lotes parecidos, se houver anúncio gravado. 'De onde vem' abre o grau de certeza, a "
            "fonte e a data. Preço e data da compra ficam embaixo do nome. A aba só mostra: ela se "
            "atualiza sozinha com o que está no banco. No fim fica uma conversa com IA sobre os "
            "imóveis e as dívidas.",
            (
                "Só na versão web; conta em core/imoveis_dividas.py; leitura em "
                "core/imoveis_dividas_banco.py; GET /api/imoveis-dividas",
                "Se vender hoje: mercado, dívida e sobra na mesma régua; a divisão de cada ponta da "
                "faixa (partes_do_valor) abre em tabela. Sobra pode ser negativa, e dado ausente "
                "tira as barras",
                "Para onde vai o dinheiro soma só as parcelas ligadas ao imóvel e diz quantas são; "
                "a entrada não está registrada",
                "Parcelas por ano é o calendário do contrato, contado do último saldo, e não o dos "
                "lançamentos",
                "Lotes parecidos: anúncios de real_asset_research, comparados por m². É preço "
                "pedido; visto há mais de 6 meses sai como desatualizado. O app não busca anúncio "
                "sozinho",
                "Valor de mercado: menor e maior preço por m² dos anúncios do mesmo condomínio, "
                "vezes a área. Enquanto a avaliação por anúncio vale, ela é a base, e anúncio "
                "tão novo quanto ela só pode alargar a faixa. Corretor, laudo e valor do dono valem mais até vencer. "
                "Lote parecido nunca entra. Imóvel sem área fica sem faixa por anúncio",
                "O saldo no tempo junta os saldos registrados e a previsão (caminho_ate_quitar), que "
                "parte do último saldo e não inclui a correção futura pelo índice; a tela avisa",
                "Mês sem pagamento ligado sai como 'sem registro', nunca como zero",
                "Com dívida e preço de compra, a taxa de venda incide sobre esse preço, corrigido "
                "na proporção das parcelas; sem um dos dois, sobre o valor de mercado. A tela diz "
                "qual base usou",
                "Sem imóvel cadastrado, a aba diz que não há nenhum; falha de leitura fica só nela",
                "Avaliação com mais de 6 meses ou saldo com mais de 45 dias sai como "
                "desatualizado; dado ausente sai como faltando, nunca R$ 0,00",
                "Pagamento novo conta sozinho (com_pagamentos_novos), em memória e a cada leitura: "
                "parcela que bate com o contrato e condomínio que repete o último, com até R$ 1,00 "
                "de diferença, ou a descrição de um pagamento já ligado com valor até 30% "
                "diferente (data e número da parcela não contam; número do lote conta). Condomínio "
                "lançado com atraso preenche o mês pulado, só pela descrição. IPTU e manutenção não entram sozinhos. O custo do mês com pagamento "
                "assim sai como estimativa, e a tela diz quantos são. Se serve a dois imóveis, "
                "ou a parcela e condomínio, ou se dois disputam o mesmo mês, "
                "a descrição de um pagamento confirmado decide; sem ela, fica sem ligação",
                "O lançamento em transactions não muda, e a parcela segue inteira como despesa",
                "Conversa com IA: core/chat_imoveis_fluxo.py; GET /api/chat/imoveis-dividas. Lê "
                "valores, compra, dívida, anúncios parecidos e pagamentos do imóvel, mais "
                "economia e notícias (core/contexto_mercado.py). Gasto sem ligação não vai para a "
                "IA, só a contagem. Os totais pagos saem do Python",
                "A IA não recomenda vender, manter ou quitar, não projeta valorização e não grava",
            ),
            "Os valores são estimativas e cobrem só os imóveis cadastrados. Por isso não entram "
            "no total da carteira, na alocação, no Portfólio Global nem na nota de saúde, e a "
            "tela avisa para não somá-los ao patrimônio.",
        ),
        "ia_portao": _node(
            "ia_portao", "Subaba Inteligência dos Ativos: o portão da estratégia", "Portão",
            "A aba só analisa depois que a sua Estratégia de Investimentos está concluída. Sem "
            "ela, a aba continua visível, com 🔒 no rótulo, e mostra o que falta, quanto já foi "
            "feito e um botão que abre a configuração ali mesmo.",
            (
                "views/inteligencia_ativos.py; o ícone sai de rotulo_aba(): 🧠 liberada, "
                "🔒 bloqueada",
                "A decisão é de portao.verificar(); banco fora do ar fecha a aba, nunca a abre",
                "Botões: Configurar minha estratégia, Continuar configuração ou Revisar minha "
                "estratégia",
                "Liberada, a aba termina com Minha estratégia, onde a configuração pode ser "
                "alterada",
                "Até 27/09/2026 a estratégia morava em Configurações → Geral",
                "A estratégia traz também o painel Quanto de bolsa combina com a queda que "
                "você aguenta? (views/estrategia_encaixe.py e a versão web, com os mesmos "
                "dados de encaixe_fluxo.py): o que oscila não deve passar da queda tolerada. "
                "Só avisa; não muda a divisão nem entra no portão. A conta "
                "(encaixe_queda.py) usa o maior tombo já visto no Brasil e em "
                "22 mercados; renda fixa que o app não reconhece nunca conta como segura, "
                "e posição sem valor (dólar sem cotação) deixa a carteira sem comparação",
                "Logo abaixo, o painel Quanto o aporte e o tempo pesam? "
                "(views/estrategia_aporte.py e a versão web, com os mesmos dados de "
                "aporte_tempo_fluxo.py) projeta três cenários acima da inflação "
                "(aporte_tempo.py) e compara aporte, tempo, custo e imposto com o que a "
                "pessoa não controla. É conta com hipóteses, não previsão. Compara o aporte "
                "com a sobra do mês no Controle Financeiro e fica fora da análise de cada "
                "ativo, porque não diz nada sobre um ativo",
                "Em seguida, o painel Sua carteira e a divisão alvo "
                "(views/estrategia_referencia.py e a versão web, com os mesmos dados de "
                "carteira_referencia_fluxo.py) compara a carteira com a divisão da estratégia e "
                "com a dos estudos: 30% ações da B3, 20% FIIs, 40% ETFs do exterior e 10% renda "
                "fixa (carteira_referencia.py). Adotar a dos estudos exige o clique, com rascunho "
                "aberto. É aceitável, não provada; os prompts a recebem como informação",
            ),
            "Análise sem a estratégia do usuário seria genérica e pareceria pessoal. Sem "
            "conseguir ler a política, não há premissa para a análise usar — por isso a falha "
            "fecha a aba em vez de liberá-la.",
        ),
        "ia_painel": _node(
            "ia_painel", "Painel da carteira", "Painel",
            "Liberada, a aba abre a página resumida — reserva, renda fixa e uma caixa por "
            "ativo —, logo abaixo o confronto 🌐 Sua carteira × Portfólio Global e, num "
            "expander, a 📊 Visão geral da carteira, com a premissa, os cálculos e a tabela dos "
            "ativos. O cenário econômico entra lido dos dados, sem pergunta.",
            (
                "views/inteligencia_ativos_resumida.py e views/inteligencia_ativos_painel.py",
                "A ação de cada caixa sai da árvore de core/inteligencia_ativos/resumida.py, "
                "sensível ao momento (core/inteligencia_ativos/momento.py, 08/11/2026): queda "
                "sem piora nos fundamentos não vira venda; com piora, a venda vai em etapas "
                "(cerca de 1/3), salvo alerta eliminatório do balanço, venda que nunca "
                "sai com certeza baixa (12/11/2026): nenhum ponto bom compensa o alerta",
                "Cenário lido por core/cenario/automatico.py desde 30/09/2026, quando o "
                "'Meu cenário' saiu",
                "A análise é refeita depois de 15 minutos, o mesmo prazo das fontes",
                "Cada foto é gravada no histórico, que não aparece na tela",
                "Cada caixa conversa em linguagem simples (core/inteligencia_ativos/"
                "linguagem_simples.py, 12/11/2026), curta e sem repetir os números de cima: por "
                "quê, o que foi visto na empresa, no preço e na bolsa, na prática, a favor e "
                "contra e o que mudaria a sugestão; o texto técnico, o mesmo que vai às LLMs, "
                "fica recolhido em 'Ver a análise técnica completa'",
                "Desde 13/11/2026 os cartões de baixo também falam simples: 'Como está a "
                "economia agora' (cada item com o que é, o número em frases comuns e se sobe "
                "ou cai), 'Como se compara com empresas parecidas' (mediana do grupo, nomes "
                "comuns com a sigla entre parênteses), 'Por que você tem este ativo', 'O que "
                "da economia mexe com este ativo' e 'Se vender, por qual trocar?', que mostra "
                "o que o substituto tem de melhor e de pior, com os números dos dois lados "
                "(recomendacao.diferencas, a mesma conta do confronto)",
                "Nas ações B3, o crescimento do lucro e da receita compara os últimos 12 meses "
                "com os 12 anteriores, somando trimestres de market.income_statements "
                "(core/inteligencia_ativos/fontes_fundamentos.py, 24/12/2026). Sem trimestres "
                "suficientes, compara o último ano fechado com o anterior; o cartão mostra o "
                "período usado, e base nula ou negativa fica sem valor",
                "Na versão web (etapa 4g2), a 📊 Visão geral da carteira vem recolhida logo "
                "depois do confronto, com o resumo, a premissa, os cálculos e a tabela dos "
                "ativos montados por core/inteligencia_ativos_tela.py::visao_geral; ela não "
                "grava a foto no histórico, e por isso não mostra o 'Desde a última análise'",
            ),
            "A primeira pergunta é 'como está a minha carteira?'. O resumo responde isso de "
            "cara; o detalhe fica fechado até ser pedido.",
        ),
        "ia_detalhe": _node(
            "ia_detalhe", "Análise detalhada e Portfolio Fit", "Painel",
            "O toggle 🔎 Análise detalhada (13 etapas e Portfolio Fit) abre a escolha de um "
            "ativo, as 13 etapas da análise, os relatórios e o Portfolio Fit, com três "
            "dimensões lado a lado, sem nota geral nem ranking.",
            (
                "core/inteligencia_ativos.py pergunta ao portão de novo antes de analisar",
                "Portfolio Fit (views/inteligencia_ativos_fit.py): pré-leitura pelas regras da "
                "política sempre; leitura por LLM só no botão",
                "Cada conclusão separa fato, interpretação, impacto na carteira e ação a "
                "considerar",
                "O cenário entra só como premissa; contradição vira aviso, e nada ali altera o "
                "cenário",
                "Na versão web (etapa 4g3), a 🔎 Análise detalhada vem recolhida depois da "
                "visão geral, montada por core/inteligencia_ativos_detalhe.py com as mesmas "
                "etapas da tela; o resumo dos relatórios com IA e a leitura de Portfolio Fit "
                "por LLM ainda não rodam na web e aparecem como aviso, sem chamar LLM",
                "Na etapa 4g4, o Portfolio Fit pelas regras da política e o aviso de revisão "
                "do cenário (só os sinais dos dados) chegam à web, pela mesma "
                "portfolio_fit.fit_por_regras da tela, sem LLM e sem gravar nada",
                "Na etapa 4g5, o botão Resumir os relatórios com IA chega à web: a API roda "
                "o mesmo leitura_relatorios da tela, um pedido por vez e só no clique, e "
                "devolve o cartão pronto; sem provedor de IA aparece o mesmo aviso de "
                "indisponível, e nada é gravado",
                "Na etapa 4g6, o botão Gerar leitura de Portfolio Fit chega à web: a API "
                "roda a mesma leitura_llm.gerar da tela, um pedido por vez e só no "
                "clique, e devolve os cartões prontos (três dimensões, conclusões, leitura "
                "completa e validação); a web não grava a foto da leitura no histórico nem "
                "registra lacuna, e as lacunas apontadas pela LLM aparecem como texto",
            ),
            "LLM chamada na renderização trava a tela. No botão, ela só roda quando alguém "
            "pede, e a pré-leitura pelas regras já está na tela antes disso.",
        ),
        "ia_confronto": _node(
            "ia_confronto", "Sua carteira × Portfólio Global", "Painel",
            "Confronta sempre a carteira com a carteira recomendada do Portfólio Global: a "
            "qualidade média dos dois lados (de 1, frágil, a 3, forte, ponderada pelo peso), o "
            "peso com alerta eliminatório, a aderência ao modelo e a distribuição por classe "
            "(real, modelo e a sua estratégia). Três expanders detalham as divergências de "
            "peso de cada ativo, as substituições sugeridas — quando um ativo do mesmo "
            "segmento é melhor que um da carteira — e os ativos do modelo que faltam na "
            "carteira, cada um "
            "com a conclusão e os motivos.",
            (
                "core/inteligencia_ativos/confronto_modelo.py (puro); a tela é "
                "views/inteligencia_ativos.py::_render_confronto e, na versão web, os mesmos "
                "textos saem de core/inteligencia_ativos_tela.py::confronto",
                "A qualidade dos dois lados usa a mesma régua: a avaliação por regras da "
                "Inteligência (veredito.avaliar_ativo); os 25 maiores pesos do modelo fora da "
                "carteira são avaliados",
                "Divergência acentuada: 3 pp ou mais no ativo, 5 pp ou mais na classe",
                "Ativo da carteira: a conclusão segue a decisão da Inteligência — nunca manda "
                "vender só porque o modelo pesa menos nem aportar quando ela barra o aporte",
                "Ativo do modelo vira candidato só com limite livre, qualidade forte ou "
                "adequada, sem perder para a média dos seus ativos da classe, e com a classe "
                "prevista na sua estratégia",
                "Classe: a sua estratégia é a premissa; perto dela, manter, longe dela, "
                "rebalancear pelos aportes",
                "Substituição: só dentro do mesmo segmento, pela régua do 'Se vender, por "
                "qual trocar?' (recomendacao.confrontar: melhor na qualidade e, no saldo "
                "de cada dimensão, não pior no preço nem no risco, com três métricas no "
                "mínimo; uma métrica pior pode ser compensada por outra da mesma dimensão). O substituto vem do "
                "Portfólio Global ou, sem equivalente lá, dos pares do ativo fora da carteira. "
                "Sem nenhum claramente superior, o ativo em pauta mostra as alternativas do "
                "segmento e o que cada uma perde. Uma troca por ativo, nunca para quem a "
                "Inteligência manda comprar",
                "A troca só vende (com o custo e o IR estimados) quando a Inteligência já "
                "indica vender, substituir ou reduzir; nos demais casos é pelos aportes, "
                "sem vender. No mesmo segmento, sem métricas para comparar, não há troca",
            ),
            "O modelo é montado em parte com o próprio veredito desta aba: usá-lo como "
            "argumento seria confirmação circular. Por isso o confronto compara a qualidade "
            "medida, não a presença no modelo, e explica a divergência em vez de mandar "
            "copiar o modelo.",
        ),
        "ia_referencia": _node(
            "ia_referencia", "Referência do Portfólio Global", "Painel",
            "A carteira recomendada do Portfólio Global aparece como referência comparativa: "
            "no confronto, para a carteira, e no detalhe, para o ativo escolhido, com a "
            "conclusão do confronto quando o ativo diverge do modelo.",
            (
                "core/inteligencia_ativos/referencia_modelo.py",
                "Fora das 13 etapas e da Ação a considerar",
                "Também entra no Portfolio Fit como contexto da LLM, com o confronto em "
                "app_model_reference.confronto",
            ),
            "Modelo é referência, não ordem. Fora das etapas, ele não pesa na conclusão sobre "
            "o ativo e ainda deixa a comparação à vista.",
        ),
        "ir_apuracao": _node(
            "ir_apuracao", "Subaba Imposto de Renda: a apuração mensal", "Apuração",
            "Apura mês a mês o imposto sobre ganho em renda variável da B3, por cesta: "
            "operações comuns a 15%, day trade a 20% e FII a 20%. O ano-calendário escolhido "
            "no topo recorta a tela inteira; a opção Visão geral junta todos os anos.",
            (
                "views/ir_renda_variavel.py; o cálculo é core/ir_renda_variavel.py::apurar()",
                "Isenção: ações vendidas até R$ 20.000 no mês (não vale para ETF, BDR, FII, day "
                "trade nem direito de subscrição)",
                "Prejuízo compensa só dentro da mesma cesta, sem prazo",
                "Custo pelo preço médio ponderado, com as mesmas regras de evento do preço "
                "médio da carteira",
                "IRRF estimado: 0,005% sobre a venda comum e de FII, 1% sobre o ganho do day trade",
            ),
            "O extrato da B3 não traz as notas de corretagem, então o IRRF é estimado e a tela "
            "diz isso. E o custo do IR segue as regras do preço médio exibido na carteira, para "
            "os dois números não divergirem.",
        ),
        "ir_cobertura": _node(
            "ir_cobertura", "Cobertura do extrato", "Apuração",
            "O extrato de Negociação da B3 começa em nov/2019. Venda de ativo comprado antes "
            "disso chega sem custo: a cesta do mês fica marcada como incompleta, e o prejuízo "
            "que ela carrega para a frente também.",
            (
                "Venda sem custo de aquisição: imposto desconhecido, nunca custo zero",
                "Direito de subscrição recebido da empresa tem custo zero de verdade",
                "Compra numa corretora e venda em outra no mesmo dia sai como day trade, com aviso",
            ),
            "Tratar custo desconhecido como zero inventaria imposto; tratá-lo como ganho zero "
            "esconderia imposto devido. Marcar a cesta como incompleta é a leitura que não mente.",
        ),
        "ir_darf": _node(
            "ir_darf", "DARF", "Declaração",
            "O imposto do mês vira DARF código 6015, com vencimento no último dia útil do mês "
            "seguinte. Abaixo de R$ 10 não se paga: o valor acumula para o próximo DARF.",
            (
                "CODIGO_DARF = 6015",
                "A Visão geral mostra a situação do DARF hoje",
                "Ano escolhido: apuração mês a mês daquele ano",
            ),
            "DARF pequeno não é emitido, mas o valor não some: carregá-lo adiante evita pagar a "
            "menos no mês seguinte.",
        ),
        "ir_fichas": _node(
            "ir_fichas", "Declaração ficha a ficha", "Declaração",
            "Mostra a declaração do ano escolhido ficha a ficha, com o nome das linhas e os "
            "códigos do programa IRPF (exercício 2026).",
            (
                "Layout das fichas em core/irpf_declaracao.py",
                "O IRRF que sobra em dezembro vai para a declaração",
                "Posição de 31/12: extrato importado ou Open Finance, o mais recente de dezembro; "
                "o custo vem do extrato com a mesma quantidade, senão fica em branco",
            ),
            "A tela só carrega, formata e explica: a declaração sai da mesma apuração mensal e "
            "não tem como divergir dela.",
        ),
    },
    notes=(
        "O confronto com o modelo, a visão geral e a análise detalhada, com o Portfolio Fit pelas regras, o resumo dos relatórios com IA e a leitura de Portfolio Fit por LLM já estão na versão web; o modo legado (Streamlit) abre por scripts/abrir_streamlit_legado.bat.",
    ),
)


FLOWS = (
    FLOW_DASHBOARD_GERAL,
    FLOW_EMPRESAS_B3_TELAS,
    FLOW_SIMULADOR,
    FLOW_CRIACAO_PORTFOLIO,
    FLOW_ANALISE_PORTFOLIO,
    FLOW_INVESTIMENTOS,
    FLOW_INTELIGENCIA_IR,
    FLOW_CONTROLE_FINANCEIRO,
    FLOW_CONTROLE_CNPJ,
    FLOW_SELECAO_FIIS,
    FLOW_EMPRESAS_EUA,
    FLOW_PORTFOLIO_GLOBAL,
    FLOW_QUALIDADE_DADOS,
    FLOW_CONFIGURACOES,
)


INDICADORES = [
    {
        "Grupo": "Rentabilidade",
        "Indicador": "ROE",
        "O que mede": ("Lucro líquido dividido pelo patrimônio líquido, os dois "
                        "dos controladores, sem a parte dos minoritários, como na "
                        "DFP e no Fundamentus, no Status Invest e no Investidor10."),
        "Importância": "Mostra quanto retorno a empresa gera sobre o capital dos acionistas.",
        "Leitura": "Maior costuma ser melhor, mas precisa ser sustentável e não vir apenas de alavancagem.",
        "Autores": "Graham e Buffett tratam retorno consistente sobre capital como sinal de qualidade; Lynch compara esse retorno com crescimento, dívida e preço.",
    },
    {
        "Grupo": "Rentabilidade",
        "Indicador": "ROIC",
        "O que mede": "Retorno sobre o capital investido na operação.",
        "Importância": "Ajuda a medir eficiência econômica do negócio independentemente da estrutura de financiamento.",
        "Leitura": "ROIC alto e recorrente sugere vantagem competitiva; ROIC em queda pode indicar perda de moat ou ciclo ruim.",
        "Autores": "Damodaran e Greenblatt dao grande peso ao retorno sobre capital para separar empresas excelentes de negócios medianos.",
    },
    {
        "Grupo": "Rentabilidade",
        "Indicador": "ROA",
        "O que mede": "Lucro líquido dividido pelos ativos totais.",
        "Importância": "Mostra eficiência no uso dos ativos, útil para empresas intensivas em capital.",
        "Leitura": "Deve ser comparado dentro do setor; bancos e indústrias tem bases de ativos muito diferentes.",
        "Autores": "Graham reforca comparação histórica e setorial para evitar conclusões por números isolados.",
    },
    {
        "Grupo": "Margens",
        "Indicador": "Margem Líquida",
        "O que mede": "Lucro líquido como percentual da receita.",
        "Importância": "Resume quanto da venda vira lucro depois de custos, despesas, juros e impostos.",
        "Leitura": "Margem alta e estável indica poder de precificação; margem volátil exige cautela.",
        "Autores": "Lynch procura entender a história operacional por trás das margens; Buffett valoriza negócios com poder de preço.",
    },
    {
        "Grupo": "Margens",
        "Indicador": "Margem Operacional",
        "O que mede": ("Resultado operacional (EBIT) dividido pela receita. Nos "
                        "bancos, que não têm EBIT, o resultado operacional é o "
                        "resultado antes dos tributos, como no Status Invest e no "
                        "Investidor10; nas seguradoras e nas financeiras de plano "
                        "antigo, é a conta antes do resultado financeiro ou antes "
                        "da tributação que o plano de contas da CVM traz."),
        "Importância": "Isola a qualidade da operação antes de efeitos financeiros e impostos.",
        "Leitura": "Boa para comparar eficiência entre pares do mesmo setor.",
        "Autores": "Damodaran usa margens e crescimento para estimar qualidade operacional e valor intrínseco.",
    },
    {
        "Grupo": "Dividendos",
        "Indicador": "DY",
        "O que mede": "Dividendos pagos nos últimos 12 meses divididos pelo preço.",
        "Importância": "Mostra a renda de dividendos em relação ao preço pago.",
        "Leitura": "DY alto pode ser oportunidade ou alerta de lucro não recorrente e preço deprimido.",
        "Autores": "Siegel destaca dividendos no retorno de longo prazo; Graham gostava de histórico consistente, não de yield isolado.",
    },
    {
        "Grupo": "Dividendos",
        "Indicador": "Payout",
        "O que mede": "Percentual do lucro distribuido como dividendos/JCP.",
        "Importância": "Mostra quanto lucro e retido para reinvestimento versus distribuido.",
        "Leitura": "Payout muito alto pode limitar crescimento ou ser insustentável; em utilities pode ser normal.",
        "Autores": "Lynch sugere olhar a capacidade de reinvestimento; Damodaran separa empresas maduras de empresas de crescimento.",
    },
    {
        "Grupo": "Valuation",
        "Indicador": "P/L",
        "O que mede": ("Preço do título dividido pelo lucro por título. O lucro é "
                        "o atribuído aos controladores, o mesmo do LPA da DFP. Na "
                        "unit, que carrega várias ações, o lucro por unit é o lucro "
                        "por ação vezes as ações que ela carrega, como no "
                        "Fundamentus, no Status Invest e no Investidor10."),
        "Importância": "Indica quantos anos de lucro o investidor esta pagando, em termos simplificados.",
        "Leitura": "Menor pode ser mais barato, mas também pode indicar risco, ciclo ou lucro temporário.",
        "Autores": "Graham usa múltiplos com margem de segurança; Lynch popularizou relacionar P/L com crescimento esperado.",
    },
    {
        "Grupo": "Valuation",
        "Indicador": "P/VP",
        "O que mede": ("Valor de mercado dividido pelo patrimônio líquido dos "
                        "controladores, sem a participação dos minoritários. O valor "
                        "de mercado é o preço da classe vezes as ações emitidas da "
                        "companhia (todas as classes), dividido pelas ações que "
                        "cada título carrega (1 na ação, k na unit)."),
        "Importância": "Ajuda a avaliar preço versus base contábil, especialmente bancos e negócios patrimoniais.",
        "Leitura": "Baixo pode indicar desconto ou baixa rentabilidade; alto exige ROE superior e sustentável.",
        "Autores": "Graham usava valor patrimonial como âncora defensiva; Buffett aceita pagar mais por negócios superiores.",
    },
    {
        "Grupo": "Valuation",
        "Indicador": "EV/EBIT",
        "O que mede": ("Valor da firma dividido pelo lucro operacional. Nos "
                        "bancos fica em branco: a captação (depósitos) é a "
                        "matéria-prima do negócio, não dívida, e o app não "
                        "inventa dívida líquida zero para fechar a conta."),
        "Importância": "Compara preço do negócio inteiro, incluindo dívida, com resultado operacional.",
        "Leitura": "Útil para comparar empresas com estruturas de capital diferentes.",
        "Autores": "Greenblatt usa rendimento operacional sobre valor da firma como uma de suas ideias centrais.",
    },
    {
        "Grupo": "Valuation",
        "Indicador": "P/FCO",
        "O que mede": "Preço dividido pelo fluxo de caixa operacional.",
        "Importância": "Avalia preço contra caixa gerado pela operação, reduzindo distorções contábeis do lucro.",
        "Leitura": "Pode ser mais robusto que P/L em empresas com lucro contabel volátil.",
        "Autores": "Buffett e Munger enfatizam caixa e economia real do negócio acima de lucro meramente contábil.",
    },
    {
        "Grupo": "Solvência",
        "Indicador": "Endividamento Total",
        "O que mede": "Dívida em relação a capital, patrimônio ou métrica equivalente usada no banco.",
        "Importância": "Mostra fragilidade financeira e sensibilidade a juros.",
        "Leitura": "Menor tende a ser melhor, mas concessões, utilities e bancos exigem leitura setorial.",
        "Autores": "Graham valorizava balanços fortes; Marks reforca que risco aparece quando dívida encontra ciclo adverso.",
    },
    {
        "Grupo": "Solvência",
        "Indicador": "Liquidez Corrente",
        "O que mede": ("Ativos circulantes divididos por passivos circulantes. "
                        "Nos bancos fica em branco: o balanço deles não separa "
                        "circulante de não circulante."),
        "Importância": "Indica folga de curto prazo para cumprir obrigações.",
        "Leitura": "Muito baixa pode sinalizar aperto; muito alta pode indicar capital parado.",
        "Autores": "Graham via liquidez como camada de proteção para o investidor defensivo.",
    },
]


DEMONSTRACOES = [
    {
        "Demonstração": "DRE",
        "Componentes": "Receita, custos, despesas, EBITDA, EBIT, lucro líquido.",
        "Importância": "Mostra a formação do lucro e a eficiência operacional.",
        "Cuidados": "Lucro pode ser afetado por não recorrentes, ciclo, câmbio e efeitos contábeis.",
    },
    {
        "Demonstração": "Balanço Patrimonial",
        "Componentes": "Ativos, passivos, patrimônio líquido, dívida, caixa e capital de giro.",
        "Importância": "Mostra estrutura financeira, solvência e base de capital.",
        "Cuidados": "Patrimônio contábil pode subestimar marcas fortes ou superestimar ativos ruins.",
    },
    {
        "Demonstração": "Fluxo de Caixa",
        "Componentes": "FCO, FCI, FCF, capex, variação de caixa.",
        "Importância": "Mostra se o lucro vira dinheiro e quanto sobra para crescer, pagar dívida ou distribuir.",
        "Cuidados": "Fluxo de um ano isolado pode ser distorcido por capital de giro ou eventos extraordinários.",
    },
    {
        "Demonstração": "Histórico de Dividendos",
        "Componentes": "Dividendos, JCP, frequência, yield on cost e payout.",
        "Importância": "Ajuda a medir disciplina de capital e retorno ao acionista.",
        "Cuidados": "Dividendos altos sem lucro e caixa recorrentes podem ser armadilha.",
    },
    {
        "Demonstração": "Contexto Macro",
        "Componentes": "Selic, IPCA, câmbio e PIB.",
        "Importância": "Ajusta a leitura de valuation, dívida, crescimento e atratividade relativa da renda fixa.",
        "Cuidados": "Macro não deve substituir a análise da empresa, mas pode mudar o preço justo e o risco.",
    },
]


AUTORES = [
    ("Benjamin Graham", "Margem de segurança, balanço forte, lucros consistentes e preço razoável antes de otimismo."),
    ("Warren Buffett e Charlie Munger", "Qualidade do negócio, retorno sobre capital, vantagem competitiva e caixa real no longo prazo."),
    ("Peter Lynch", "Entender a história da empresa, crescimento, P/L em relação ao crescimento, dívida e dividendos."),
    ("Aswath Damodaran", "Valor depende de fluxo de caixa, crescimento, risco e reinvestimento; múltiplos precisam de narrativa."),
    ("Joel Greenblatt", "Combinar qualidade do negócio com preço pago, usando retorno sobre capital e rendimento operacional."),
    ("Howard Marks", "Risco, ciclos, margem para erro e disciplina importam tanto quanto retorno projetado."),
    ("Jeremy Siegel", "Dividendos, reinvestimento e horizonte longo explicam parte importante do retorno das ações."),
]


_GROUP_ACCENTS = {
    "Rentabilidade": "#00C896",
    "Margens": "#4A9EFF",
    "Dividendos": "#F6C90E",
    # Roxo escurecido: os outros quatro sao tokens e acompanham o tema, este
    # nao tem token e ficava fixo. #B084F5 rendia 2,81:1 sobre a pagina clara
    # -- ilegivel -- contra 6,72:1 no escuro. #9B51E0 troca esse desequilibrio
    # por 4,52:1 no claro e 4,18:1 no escuro, legivel nos dois.
    "Valuation": "#9B51E0",
    "Solvência": "#FC5C7D",
}


def _flow_sequence(flow: FlowSpec) -> tuple[tuple[str, str], ...]:
    return tuple(
        (node_id, flow.nodes[node_id].title)
        for _, node_ids in flow.rows
        for node_id in node_ids
    )


_FLOW_DETAIL_OVERRIDES = {
    "b3_proventos": {
        "formula": (
            "Soma do ano = Σ proventos de renda (dividendo, JCP, rendimento) pagos no ano\n"
            "Amortização e restituição de capital ficam de fora\n"
            "Concordância medida = |a − b| / máx(a, b) ≤ 1% por ticker-ano"
        ),
        "exemplo": (
            "Dividendo de R$ 0,50 pago em março e JCP de R$ 0,20 pago em setembro\n"
            "Soma do ano = 0,50 + 0,20 = R$ 0,70 por ação\n"
            "A mesma declaração regravada com outra data de pagamento conta uma vez"
        ),
        "limitacao": (
            "Fonte única: a brapi. Na ação não há fonte independente para conferir. Nos FIIs "
            "a régua é a CVM (rendimento implícito do informe mensal): na medição de "
            "29/10/2026, de 3 a 4 em cada 10 ticker-anos ficaram a mais de 5% dela e de 2 a 3 "
            "em cada 10 a mais de 10%, conforme o mês em que se supõe pago o rendimento de "
            "cada competência. Só entra na medição o ano em que o informe traz as doze "
            "competências: um mês faltando deixaria o total da CVM baixo por falta de dado, "
            "e o desacordo pareceria maior do que é. A CVM também erra, ao deslocar valor entre dezembro e "
            "janeiro: o desacordo é entre duas fontes imperfeitas, não o erro da brapi nem "
            "um limite para ele, porque as duas podem errar no mesmo sentido.\n"
            "O ano civil em curso e os seguintes ficam fora do CAGR; na série por exercício, "
            "o ano civil ainda aberto fica vazio; no snapshot de FII da carteira, o ano da "
            "data de referência e os seguintes ficam fora dos proventos anuais.\n"
            "Empresa com exercício encerrado fora de dezembro (cinco em 29/10/2026, como "
            "RAIZ4 e SMTO3) tem os proventos lidos pelo ano civil: a coluna do exercício traz "
            "o que foi pago no ano civil de mesmo número.\n"
            "Valor por ação alto não é conferido contra o preço: um provento implausível da "
            "fonte passa adiante."
        ),
    },
    "aportes_sp": {
        "formula": "Capital novo do mês = aporte mensal configurado\nCotas compradas = aporte mensal / preço do ativo",
        "exemplo": "Aporte mensal = R$ 1.000\nPreço do ativo = R$ 25\nCotas compradas = 1.000 / 25 = 40 cotas",
        "interpretacao": "O simulador reproduz acumulação recorrente, aproximando a experiência de quem investe todo mês.",
    },
    "selic_sp": {
        "formula": "Valor acumulado = valor anterior x (1 + taxa Selic mensal) + aporte do mês",
        "exemplo": "Valor anterior = R$ 10.000\nSelic mensal = 0,80%\nAporte = R$ 1.000\nValor = 10.000 x 1,008 + 1.000 = R$ 11.080",
        "interpretacao": "A estratégia de ações precisa superar uma alternativa simples de renda fixa para justificar o risco.",
    },
    "montante_sp": {
        "formula": "Montante final = soma(cotas do ativo x preço final do ativo) + caixa residual",
        "exemplo": "Ativo A: 100 cotas x R$ 30 = R$ 3.000\nAtivo B: 80 cotas x R$ 25 = R$ 2.000\nMontante final = R$ 5.000",
        "interpretacao": "O montante mostra o patrimônio acumulado da carteira ao fim da simulação.",
    },
    "margem_sp": {
        "formula": "Margem vs benchmark = ((montante da estratégia - montante benchmark) / montante benchmark) x 100",
        "exemplo": "Estratégia = R$ 120.000\nSelic = R$ 100.000\nMargem = ((120.000 - 100.000) / 100.000) x 100 = 20%",
        "interpretacao": "A margem indica quanto a estratégia adicionou ou perdeu em relação a uma alternativa comparável.",
    },
    "backtest_cp": {
        "formula": "Retorno acumulado = ((valor final - total aportado) / total aportado) x 100",
        "exemplo": "Total aportado = R$ 60.000\nValor final = R$ 78.000\nRetorno acumulado = ((78.000 - 60.000) / 60.000) x 100 = 30%",
        "interpretacao": "O backtest traduz a seleção dos líderes em uma trilha histórica de patrimônio.",
    },
    "comparacao_cp": {
        "formula": "Alpha = retorno da estratégia - retorno do benchmark",
        "exemplo": "Retorno da estratégia = 18%\nRetorno Selic = 11%\nAlpha = 18% - 11% = 7 p.p.",
        "interpretacao": "A comparação mostra se a carteira criada gerou retorno adicional depois de considerar alternativas simples.",
    },
    "aprovacao_cp": {
        "formula": (
            "Rank-IC = correlação de Spearman entre a ordem do score no ano t e a "
            "ordem do retorno no ano t+1 (−1 a +1; 0 = ordem aleatória)\n"
            "Econômico (Brasil), padrão: margem vs Selic ≥ mínimo e Rank-IC ≥ −0,05\n"
            "Sinal fundamental (Rank-IC): Rank-IC > 0 em 2 anos ou mais e p-valor do IC significante\n"
            "Retorno de 24m (FDR): Rank-IC > 0 em 2 anos ou mais e q (FDR) ≤ 10%\n"
            "Todos: reprova se o intervalo de 90% do excesso sobre Pesos Iguais ficar inteiro abaixo de zero"
        ),
        "exemplo": "Margem mínima exigida = 5 p.p.\nMargem observada = 8 p.p.\nÚltima liderança recente = sim\nResultado: segmento aprovado",
        "interpretacao": (
            "A aprovação impede que um segmento entre na carteira apenas por um resultado "
            "isolado. O modo econômico pergunta se o segmento rendeu mais que a renda fixa; "
            "os estatísticos perguntam se a escolha das empresas tem habilidade. "
            "Como ler o Rank-IC: abaixo de −0,02 o score ordena ao contrário; perto de "
            "zero, não antecipa nada; de +0,05 a +0,10 já é um fator útil; acima de "
            "+0,10 é raro em ações. Ele não é retorno: +0,09 não quer dizer 9% a mais."
        ),
    },
    "pesos_cp": {
        "formula": "Peso do ativo = score relativo do ativo / soma dos scores selecionados",
        "exemplo": "Empresa A score 80, Empresa B score 70\nPeso A = 80 / (80 + 70) = 53,3%",
        "interpretacao": "Empresas mais fortes recebem mais peso, mas a carteira ainda respeita limites de concentração.",
    },
    "items_ap": {
        "formula": "Participação do ativo = valor de mercado do ativo / valor total do portfólio",
        "exemplo": "Valor do ativo = R$ 12.000\nPortfólio total = R$ 100.000\nParticipação = 12.000 / 100.000 = 12%",
        "interpretacao": "A participação mostra o tamanho real de cada tese dentro da carteira salva.",
    },
    "pesos_ap": {
        "formula": "Score combinado = (score quantitativo x 60%) + (score qualitativo x 40%)",
        "exemplo": "Score quanti = 80\nScore quali = 70\nScore combinado = 80 x 0,60 + 70 x 0,40 = 76",
        "interpretacao": "A redistribuição combina dados históricos do banco, leitura qualitativa da LLM "
                         "e uma segunda fonte na web (Fundamentus/Status Invest) para sugerir novos pesos. "
                         "Indicador em que as duas fontes divergem reduz o peso da empresa em até 10%.",
    },
    "snapshot_ai": {
        "formula": "Valor de mercado = quantidade consolidada x cotação atual",
        "exemplo": "Quantidade = 300\nCotação atual = R$ 18\nValor de mercado = 300 x 18 = R$ 5.400",
        "interpretacao": "O snapshot transforma operações dispersas em uma posição única e auditável. "
                         "No Tesouro Direto a cotação atual é o PU de recompra da curva oficial, e o "
                         "retorno da carteira é bruto e desde a compra; o 'Se vender hoje' do painel do "
                         "Tesouro é o mesmo valor já líquido de IR e IOF.",
    },
    "classes_ai": {
        "formula": "Peso da classe = valor da classe / valor total da carteira",
        "exemplo": "Ações BR = R$ 45.000\nCarteira total = R$ 150.000\nPeso = 45.000 / 150.000 = 30%",
        "interpretacao": "A leitura por classe revela a arquitetura da carteira antes da análise por ativo.",
    },
    "rentabilidade_ai": {
        "formula": "Rentabilidade = ((valor atual + proventos - custo total) / custo total) x 100",
        "exemplo": "Valor atual = R$ 11.000\nProventos = R$ 500\nCusto = R$ 10.000\nRentabilidade = ((11.000 + 500 - 10.000) / 10.000) x 100 = 15%",
        "interpretacao": "A rentabilidade considera ganho de capital e renda recebida quando os dados estão disponíveis.",
    },
    "risco_ai": {
        "formula": "Concentração Top 5 = soma dos pesos dos 5 maiores ativos",
        "exemplo": "Pesos dos 5 maiores = 18% + 14% + 10% + 8% + 6%\nConcentração Top 5 = 56%",
        "interpretacao": "Quanto maior a concentração, maior a dependência de poucas posições.",
    },
    "stress_ai": {
        "formula": "Perda estimada = valor atual da carteira x choque do cenário",
        "exemplo": "Carteira = R$ 200.000\nChoque = -18%\nPerda estimada = 200.000 x 18% = R$ 36.000",
        "interpretacao": "O stress test ajuda a medir se a carteira é compatível com o risco que o usuário suporta.",
    },
}


def _generic_flow_detail(flow: FlowSpec, node: FlowNode) -> dict[str, str]:
    dados = "\n".join(f"- {item}" for item in node.contains)
    formula = (
        "Saída da etapa = dados validados + regra da etapa + passagem para a próxima camada\n"
        f"Camada atual = {node.layer}"
    )
    exemplo = (
        f"Etapa: {node.title}\n"
        f"Entrada: informações da camada {node.layer}\n"
        f"Processamento: {node.summary}\n"
        "Saída: dado organizado para a próxima etapa do fluxo."
    )
    detail = {
        "titulo": node.title,
        "objetivo": node.summary,
        "dados": dados or "Dados consolidados da etapa anterior.",
        "formula": formula,
        "exemplo": exemplo,
        "interpretacao": node.why,
        "impacto": (
            "Define a qualidade da informação que avança no fluxo e influencia a confiabilidade "
            "das conclusões seguintes."
        ),
        "limitacao": (
            "Esta etapa deve ser lida dentro do contexto do fluxo completo. Dados incompletos, "
            "defasados ou muito concentrados podem distorcer a conclusão."
        ),
    }
    detail.update(_FLOW_DETAIL_OVERRIDES.get(node.id, {}))
    if flow.key == "simulador_portfolio":
        detail["impacto"] = "Afeta o patrimônio simulado, a comparação com benchmarks e a aprovação histórica da estratégia."
    elif flow.key == "criacao_portfolio":
        detail["impacto"] = "Afeta a seleção dos líderes, a distribuição de pesos e a carteira modelo que será salva."
    elif flow.key == "analise_portfolio":
        detail["impacto"] = "Afeta a leitura qualitativa, a redistribuição sugerida e o relatório final do portfólio."
    elif flow.key == "analise_investimentos":
        detail["impacto"] = "Afeta os KPIs, os gráficos, os alertas e a interpretação da carteira atual."
    elif flow.key == "selecao_fiis":
        detail["impacto"] = (
            "Afeta a nota do fundo, a cobertura declarada ao lado dela e se o resultado "
            "sai rotulado como Carteira-Modelo ou como Lista de Diligência."
        )
    elif flow.key == "empresas_eua":
        detail["impacto"] = (
            "Afeta o percentil da empresa dentro da indústria, a entrada dela no ranking "
            "e o que a retrospectiva point-in-time consegue medir."
        )
    elif flow.key == "portfolio_global":
        detail["impacto"] = (
            "Afeta o retrato consolidado da carteira, as medidas de concentração e risco "
            "e a sugestão de destino do próximo aporte."
        )
    elif flow.key == "qualidade_dados":
        detail["impacto"] = (
            "Afeta a nota de confiança da seção, o rótulo que o app usa para afirmar algo "
            "e as limitações que cada painel declara."
        )
    elif flow.key == "configuracoes":
        detail["impacto"] = (
            "Afeta o que entra no banco pela sua mão, a preferência gravada na conta e o "
            "diagnóstico que você consulta antes de confiar num painel."
        )
    elif flow.key == "dashboard_geral":
        detail["impacto"] = (
            "Afeta a primeira leitura que você faz do mês: o que é fato do período e o que é "
            "referência analítica das carteiras recomendadas."
        )
    elif flow.key == "empresas_b3_telas":
        detail["impacto"] = (
            "Afeta a empresa que você abre para analisar e o registro que permite medir a "
            "Carteira 20 sem reescrever o passado."
        )
    elif flow.key == "inteligencia_ir":
        detail["impacto"] = (
            "Afeta se a análise dos ativos libera, a premissa que ela usa e o imposto apurado "
            "mês a mês, com o que ele sabe e o que não sabe."
        )
    return detail


# Abas sem fluxograma: a tela desenha cada uma com o seu próprio componente.
VISAO_GERAL = "visao_geral"
DICIONARIO = "indicadores"

# Visão geral primeiro (o app inteiro num diagrama), depois as telas na
# ordem do menu lateral; Qualidade dos dados e Indicadores são transversais.
# Rótulo e conteúdo andam juntos: a versão numerada à mão (``with tabs[7]``)
# desalinhava rótulo e conteúdo a cada aba que entrava no meio.
ABAS: tuple[tuple[str, FlowSpec | str], ...] = (
    ("Visão geral do app", VISAO_GERAL),
    ("Dashboard Geral", FLOW_DASHBOARD_GERAL),
    ("Controle financeiro", FLOW_CONTROLE_FINANCEIRO),
    ("Controle CNPJ", FLOW_CONTROLE_CNPJ),
    ("Carteira atual", FLOW_INVESTIMENTOS),
    ("Inteligência e IR", FLOW_INTELIGENCIA_IR),
    ("Empresas e Carteira 20 (B3)", FLOW_EMPRESAS_B3_TELAS),
    ("Criação de portfólio (B3)", FLOW_CRIACAO_PORTFOLIO),
    ("Simulação (B3)", FLOW_SIMULADOR),
    ("Avaliação de portfólio (B3)", FLOW_ANALISE_PORTFOLIO),
    ("Empresas Americanas", FLOW_EMPRESAS_EUA),
    ("Seleção de FIIs", FLOW_SELECAO_FIIS),
    ("Portfólio Global", FLOW_PORTFOLIO_GLOBAL),
    ("Qualidade dos dados", FLOW_QUALIDADE_DADOS),
    ("Configurações", FLOW_CONFIGURACOES),
    ("Indicadores", DICIONARIO),
)

# Textos fixos das telas, os mesmos no Streamlit e na web.
INTRO_FLUXO = (
    "Cada bloco é clicável e atualiza o painel explicativo com objetivo, dados, "
    "regra de cálculo, exemplo, interpretação e cuidados de leitura."
)
INDICADORES_TITULO = "Dicionário de indicadores e demonstrações"
INDICADORES_INTRO = (
    "Esta aba traduz os indicadores usados no App 4 para uma linguagem prática: "
    "o que cada número mede, por que ele importa, como interpretar e que tipo de "
    "cuidado autores clássicos costumam recomendar."
)
NOTA_AUTORES = "As notas acima são sínteses interpretativas, não citações literais."
