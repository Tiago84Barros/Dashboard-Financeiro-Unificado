import { vi } from "vitest"
import type { ChatInfo } from "@/kit/Chat"
import type { Tom } from "@/types"
import type { EditorPosicaoAnteriorPayload, EditorPrecoMedioPayload } from "@/telas/investimentos/editoresApi"
import type { AnaliseAlertasPayload, AnaliseClassePayload, AnaliseExteriorPayload, CardFundamentos, AnaliseTesouroPayload, BaseInvest, CorrelacaoDados, DashboardInvest, DependenciasInvest, CardAtivo, GradeMedias, ClasseCards, DesempenhoInvest, GrupoPosicoes, HistoricoInvest, ImpostoRendaPayload, InteligenciaPayload, LinhaPosicao, MacroInvest, MetricaCard, PosicoesInvest, ProventosAtivo, StressDisponivel, StressInvest, ValuationPortfolioPayload, VisaoGeralInvest } from "@/telas/investimentos/tipos"

// Dados 100% sintéticos (repositório público): tickers AAA/BBB e valores redondos.
export const baseInvFixture: BaseInvest = {
  meta: { referencia: "2026-12-05", cotacoes: "Fechamento gravado", fonte_rotulo: "Dados reais", fonte_tom: "positivo" },
  selos: [
    { rotulo: "Dados reais", tom: "positivo" },
    { rotulo: "Fechamento gravado", tom: "positivo" },
    { rotulo: "4 proventos", tom: null },
  ],
  abas: [
    { id: "dashboard", rotulo: "📊 Dashboard", disponivel: true },
    { id: "historico", rotulo: "📈 Histórico", disponivel: true },
    { id: "proventos_rico", rotulo: "🏦 Proventos Rico", disponivel: true },
    { id: "analise", rotulo: "🔍 Análise", disponivel: true,
      subabas: [
        { id: "visao_geral", rotulo: "📋 Visão Geral", disponivel: true },
        { id: "acoes", rotulo: "📈 Ações", disponivel: true },
        { id: "fiis", rotulo: "🏢 FIIs", disponivel: true },
        { id: "tesouro", rotulo: "🏦 Tesouro", disponivel: true },
        { id: "exterior", rotulo: "🌎 Exterior", disponivel: true },
        { id: "alertas", rotulo: "🔔 Alertas", disponivel: true },
        { id: "stress", rotulo: "🌪️ Stress", disponivel: true },
      ],
      nota_subaba: "Esta subaba não está disponível nesta versão." },
    { id: "inteligencia", rotulo: "🧠 Inteligência", disponivel: true },
    { id: "imposto_renda", rotulo: "🧾 Imposto de Renda", disponivel: true },
    { id: "imoveis_dividas", rotulo: "🏠 Imóveis e dívidas", disponivel: true },
  ],
  avisos: [],
}

export const dashInvFixture: DashboardInvest = {
  kpis: [
    { id: "patrimonio", titulo: "Patrimônio Total", valor: 1000, formato: "moeda", detalhe: "2 posições ativas", tom: "texto" },
    { id: "brasil", titulo: "BR Brasil", valor: 800, formato: "moeda", detalhe: "80.00% do patrimônio", tom: "positivo" },
    { id: "exterior", titulo: "Exterior", valor: 200, formato: "moeda", detalhe: "20.00% do patrimônio", tom: "info" },
    { id: "resultado", titulo: "Resultado de Mercado", valor: 200, formato: "moeda_sinal", detalhe: "Mercado/custo: +25.00% · sem proventos", tom: "positivo" },
    { id: "renda", titulo: "Renda Recebida (12M)", valor: 50, formato: "moeda", detalhe: "Proventos dos últimos 12 meses", tom: "alerta" },
    { id: "dy", titulo: "Dividend Yield (12M)", valor: 5, formato: "percentual", detalhe: "Renda 12m / Patrimônio atual", tom: "invest" },
    { id: "ativos", titulo: "Nº de Ativos", valor: 2, formato: "inteiro", detalhe: "N efetivo: 2.0", tom: "texto" },
  ],
  estado: {
    itens: [
      { tipo: "positivo", titulo: "Diversificação", texto: "Carteira equilibrada entre AAA e BBB." },
      { tipo: "alerta", titulo: "Concentração", texto: "AAA concentra boa parte da carteira." },
    ],
    aviso: null,
  },
  evolucao: {
    tipo: "snapshots",
    nota: "Evolução baseada nos snapshots de posição importados (XP).",
    serie: [
      { rotulo: "Out/2026", mercado: 900, investido: 800, proventos: 20 },
      { rotulo: "Nov/2026", mercado: 1000, investido: 800, proventos: 50 },
    ],
  },
  radar: {
    eixos: [
      { rotulo: "Concentração Ativo Individual", nota: 5 },
      { rotulo: "Concentração Setorial", nota: 4 },
      { rotulo: "Exposição Cambial", nota: 6.5 },
      { rotulo: "Exposição FIIs", nota: 1 },
      { rotulo: "Diversificação", nota: 2 },
    ],
    legenda: "Quanto mais para fora, maior o risco naquele eixo.",
  },
  acoes: [
    { tag: "📋", titulo: "Revisar concentração", texto: "Avalie reduzir AAA.", tom: "info" },
    { tag: "⚡", titulo: "Renda baixa", texto: "O rendimento está abaixo da meta.", tom: "alerta" },
  ],
  distribuicao: [
    { nome: "Ações", valor: 600, cor: null },
    { nome: "FIIs", valor: 400, cor: null },
  ],
  avisos: [],
}

export const macroInvFixture: MacroInvest = {
  titulo: "🌐 Cenário Macroeconômico",
  subtitulo: "Dados atualizados a cada 15 minutos",
  kpis: [
    { id: "macro-selic", titulo: "SELIC", valor: 10.5, formato: "percentual", detalhe: "Meta SELIC a.a.", tom: "negativo" },
    { id: "macro-ipca_12m", titulo: "IPCA 12M", valor: 4.25, formato: "percentual", detalhe: "Acumulado 12 meses", tom: "alerta" },
    { id: "macro-cdi", titulo: "CDI", valor: null, formato: "percentual", detalhe: "CDI anualizado (base 252)", tom: "alerta" },
    { id: "macro-usdbrl", titulo: "USD / BRL", valor: 5.4322, formato: "cambio", detalhe: "Câmbio atual", tom: "info" },
    { id: "macro-ibovespa", titulo: "IBOVESPA", valor: 130250, formato: "milhares", detalhe: "Índice Bovespa (pts)", tom: "positivo" },
    { id: "macro-sp500", titulo: "S&P 500", valor: 6002, formato: "milhares", detalhe: "Índice S&P 500 (pts)", tom: "positivo" },
  ],
  fontes: "Fontes: BCB/SGS (SELIC, IPCA, CDI; PTAX como reserva do câmbio) · Yahoo Finance (câmbio, bolsas). Fonte fora do ar aparece como indisponível, nunca como valor fixo.",
  avisos: [],
}

const fator = (f: string, e: number, faixa: string, tom: "negativo" | "alerta" | "info") =>
  ({ fator: f, exposicao: e, faixa, tom, texto: `${e.toFixed(0)}/100 · ${faixa}` })
// (toFixed só para montar a fixture; o texto real vem do Python.)
const fatoresFixture = [
  fator("Brasil / Risco Fiscal", 76, "Alta", "negativo"),
  fator("Selic / CDI / Juros", 50, "Moderada", "alerta"),
  fator("Bolsa Brasil", 52.2, "Moderada", "alerta"),
  fator("Câmbio / Dólar", 7.2, "Baixa", "info"),
  fator("Renda Variável EUA", 7.2, "Baixa", "info"),
  fator("Inflação / IPCA", 44, "Baixa", "info"),
]

export const depsInvFixture: DependenciasInvest = {
  titulo: "📐 Dependências Macro do Portfólio",
  subtitulo: "Quanto a carteira reage a cada fator — seis medidas independentes, de 0 a 100 cada",
  fatores: fatoresFixture,
  soma: 236.6,
  explicacao: "**Cada fator tem escala própria, de 0 a 100.** As barras não são fatias da carteira e **não somam 100%**.",
  alerta: "⚠️ Sensibilidade alta a **Brasil / Risco Fiscal**: 76 de 100 — considere diversificar para reduzir a concentração nesse fator.",
  leitura: [...fatoresFixture].sort((a, b) => b.exposicao - a.exposicao),
  legenda_faixas: [
    { rotulo: "70–100 alta", tom: "negativo" }, { rotulo: "50–69 moderada", tom: "alerta" }, { rotulo: "0–49 baixa", tom: "info" },
  ],
  como_calcula: "Como é calculado: cada classe de ativo tem uma sensibilidade fixa (0 a 1) a cada fator.",
  dica_grafico: "escala própria deste fator — não é fatia da carteira",
  vazio: null,
  ativos: {
    titulo: "🧭 Ativos expostos aos fatores macro",
    subtitulo: "Quanto cada posição contribui, em pontos percentuais, para a sensibilidade do fator escolhido",
    fatores: fatoresFixture.map((f) => f.fator),
    fator_padrao: "Brasil / Risco Fiscal",
    por_fator: Object.fromEntries(fatoresFixture.map((f) => [f.fator, {
      total: f.exposicao,
      explicacao: `**Como ler os números:** a conta é \`peso do ativo na carteira × sensibilidade da classe\`. A soma dá **${f.exposicao.toFixed(0)} de 100**, a mesma barra de *${f.fator}*.`,
      linhas: [
        { ticker: "AAAA3", ativo: "AAAA3", rotulo: "AAAA3", classe: "Ações BR", peso: 60, sensibilidade: f.fator === "Bolsa Brasil" ? 85 : 90,
          contribuicao: f.fator === "Bolsa Brasil" ? 51 : 54, tom: "negativo" as const },
        { ticker: "TSELIC2029", ativo: "Tesouro Selic 2029", rotulo: "Tesouro Selic 2029", classe: "Tesouro Direto", peso: 40,
          sensibilidade: 55, contribuicao: 22, tom: "negativo" as const },
      ],
    }])),
    nota: "Sensibilidades são coeficientes fixos por classe de ativo — a mesma tabela que alimenta as barras da seção anterior.",
    ajuda: {
      peso: "Participação do ativo no valor de mercado.",
      sensibilidade: "O quanto a CLASSE do ativo reage a este fator, de 0 (indiferente) a 100 (reage integralmente).",
      contribuicao: "Peso × sensibilidade. Somando todos os ativos resulta na sensibilidade total do fator.",
    },
  },
  avisos: [],
}

export const corrInvFixture: CorrelacaoDados = {
  icone: "\u{1F9EC}",
  titulo: "Correlação entre ativos",
  subtitulo: "Retornos dos ativos negociáveis para medir a força da diversificação",
  matriz: {
    ativos: ["AAAA3", "BBBB4", "CCCC11"],
    valores: [[1, 0.5, -0.25], [0.5, 1, 0], [-0.25, 0, 1]],
  },
  escala: {
    claro: [[0, "#2563eb"], [0.5, "#ffffff"], [1, "#dc2626"]],
    escuro: [[0, "#1d4ed8"], [0.5, "#1e293b"], [1, "#b91c1c"]],
  },
  kpis: [
    { id: "dependencia", titulo: "Dependência ponderada", valor: 0.62, detalhe: "Média ponderada pelo peso", tom: "alerta" },
    { id: "maior_positiva", titulo: "Maior positiva", valor: 0.5, detalhe: "AAAA3 x BBBB4", tom: "info" },
    { id: "inversa_mais_forte", titulo: "Inversa mais forte", valor: -0.25, detalhe: "AAAA3 x CCCC11", tom: "positivo" },
  ],
  detalhe_ic: "IC de 95% por transformação de Fisher.",
  relacoes: "Relações entre os pares",
  grupos: [
    { id: "positivas", rotulo: "Positivas", pares: [
      { par: "AAAA3 x BBBB4", correlacao: 0.5, observacoes: 24, intervalo: "0,10 a 0,75", leitura: "Moderada" } ] },
    { id: "inversas", rotulo: "Inversas", pares: [
      { par: "CCCC11 x AAAA3", correlacao: -0.25, observacoes: 24, intervalo: "-0,60 a 0,20", leitura: "Fraca inversa" } ] },
    { id: "independentes", rotulo: "Independentes", pares: [
      { par: "BBBB4 x CCCC11", correlacao: 0, observacoes: null, intervalo: "N/D", leitura: "Nula" } ] },
  ],
  ajuda_intervalo: "Faixa em que a correlação verdadeira provavelmente está.",
  legenda_intervalo: "Intervalo 95%: Faixa em que a correlação verdadeira provavelmente está.",
  legenda_janela: "Janela comum de 24 meses.",
  metodologia: "Correlação de Pearson sobre retornos mensais.",
  avisos: ["Fora da matriz de correlação: DDDD3.", "Sem câmbio histórico e fora da matriz de correlação: EEEE."],
  vazio: null,
  indisponivel: null,
}

export const histInvFixture: HistoricoInvest = {
  evolucao: {
    vazio: null,
    cartoes: [
      { id: "mercado", titulo: "Valor de Mercado Atual", valor: 1000, formato: "moeda", detalhe: "Carteira consolidada atual", tom: "positivo" },
      { id: "crescimento_patrimonio", titulo: "Crescimento anual do patrimônio", valor: 0.125, formato: "pct_aa", detalhe: "Média de 2024 a 2026, aportes incluídos", tom: "positivo" },
      { id: "crescimento_proventos", titulo: "Crescimento anual dos proventos", valor: null, formato: "pct_aa", detalhe: "Menos de dois anos completos de proventos", tom: "neutro" },
    ],
    parcelas: {
      parcelas: [
        { id: "nao_realizado", titulo: "Ganho não realizado", valor: 200, detalhe: "Cobertura 100% do valor, com custo confiável", tom: "positivo" },
        { id: "realizado", titulo: "Ganho realizado em vendas", valor: null, detalhe: "Sem extrato de negociação.", tom: "neutro" },
        { id: "proventos", titulo: "Proventos recebidos", valor: 50, detalhe: "Classes com provento: 100% do patrimônio", tom: "info" },
      ],
      legenda: "Três parcelas, sem soma.",
      metodologia: { texto: "O realizado vem do extrato de negociação.", codigo: "x" },
    },
    periodos: {
      "Anos": [{ rotulo: "2025", mercado: 800, investido: 700, proventos: 10 }, { rotulo: "2026", mercado: 1000, investido: 800, proventos: 50 }],
      "12 M": [{ rotulo: "Nov/2026", mercado: 950, investido: 800, proventos: 40 }, { rotulo: "Dez/2026", mercado: 1000, investido: 800, proventos: 50 }],
      "Tudo": [{ rotulo: "Jan/2025", mercado: 700, investido: 700, proventos: 0 }, { rotulo: "Dez/2026", mercado: 1000, investido: 800, proventos: 50 }],
    },
    procedencia: { texto: "Remontado pelos extratos de Negociação.", codigo: "p" },
    legenda_crescimento: "Crescimento anual é a taxa por ano.",
    avisos: [{ codigo: "a", texto: "Exterior sem cotação na data.", legenda: "Em algumas datas o exterior ficou fora." }],
    posicao_anterior: {
      titulo: "🗂️ Posição anterior ao extrato da B3 · 1 ativo sem custo",
      explicacao: "Informe a quantidade e o custo total.",
      pendentes: [{ ativo: "AAAA3", quantidade: 100, valor: 5000, primeira_venda: "2020-03-10" }],
      nota_pendentes: "A quantidade vendida está nas unidades da data da venda.",
      declarados: [{ ativo: "BBBB4", quantidade: 200, custo_total: 3000, nota: null }],
    },
  },
  proventos: {
    mensal: { serie: [{ rotulo: "Out/2026", total: 10 }, { rotulo: "Nov/2026", total: 30 }], media: 20, rotulo_media: "Média R$ 20/mês",
              total: 40, resumo: "2 meses (últimos 12 com dados)", legenda_media: "Linha tracejada: média mensal." },
    anual: { serie: [{ rotulo: "2025", total: 100 }, { rotulo: "2026", total: 200 }], media: 150, rotulo_media: "Média R$ 150/ano",
             total: 300, resumo: "Histórico completo · 2025–2026 (2 anos).", legenda_media: "Linha tracejada: média anual." },
    vazio: "Sem histórico de proventos.",
  },
  por_ativo_base: {
    vazio: null, ordem: ["AAAA3", "BBBB4", "CCCC11"],
    cores: { AAAA3: "#4A9EFF", BBBB4: "#00C896", CCCC11: "#F6C90E" },
    anos: [2026, 2025], situacoes: ["Todos", "Na carteira", "Saíram da carteira"], carteira_indisponivel: false,
    opcoes: { "Todos": ["AAAA3", "BBBB4", "CCCC11"], "Na carteira": ["AAAA3", "BBBB4"], "Saíram da carteira": ["CCCC11"] },
  },
  avisos: [],
}

export const visaoGeralFixture: VisaoGeralInvest = {
  kpis: [
    { id: "investido", titulo: "Valor Total Investido", valor: "R$ 8.000,00", detalhe: "3 ativos · N efetivo: 2.5", tom: "texto" },
    { id: "mercado", titulo: "Valor de Mercado", valor: "R$ 10.000,00", detalhe: "3/3 cotações ao vivo", tom: "info" },
    { id: "retorno", titulo: "Retorno Mercado/Custo", valor: "▲ 25.0%",
      detalhe: "Mercado − Custo: +R$ 2.000,00 · sem proventos nem ajuste de aportes", tom: "positivo" },
    { id: "renda", titulo: "Renda Total Recebida (12M)", valor: "R$ 500,00", detalhe: "Dividendos + JCP + Rendimentos", tom: "alerta" },
  ],
  info_cotacoes: null,
  classes: [
    { id: "classe-0", titulo: "% Ações", valor: "60.0%", detalhe: "2 ativos · R$ 6k", tom: "texto", cor: "#4C9BE8" },
    { id: "classe-1", titulo: "% FIIs", valor: "40.0%", detalhe: "1 ativo · R$ 4k", tom: "texto", cor: "#E84C9B" },
  ],
  tem_posicoes: true,
  info_sem_posicoes: null,
  destaques: {
    valorizacao: [
      { nome: "AAAA3", valor: "R$ 5.000,00", selo: "▲ 50.0%", tom: "positivo" },
      { nome: "CCCC11", valor: "R$ 4.000,00", selo: "▲ 10.0%", tom: "positivo" },
    ],
    queda: [
      { nome: "BBBB4", valor: "R$ 1.000,00", selo: "▼ 20.0%", tom: "negativo" },
    ],
    peso: [
      { nome: "AAAA3", valor: "R$ 5.000,00", selo: "50.0%", tom: "negativo" },
      { nome: "BBBB4", valor: "R$ 1.000,00", selo: "10.0%", tom: "alerta" },
    ],
  },
  titulos_destaques: {
    valorizacao: "🏆 Maior valorização mercado/custo",
    queda: "📉 Maior queda mercado/custo",
    peso: "⚖️ Maior Peso",
  },
  alertas_concentracao: [
    { rotulo: "CONCENTRAÇÃO ELEVADA",
      texto: "AAAA3 (Ações) representa 50.0% da carteira. Posições acima de 10% ampliam o risco específico." },
  ],
  distribuicao: [
    { nome: "Ações", valor: 6000, cor: "#4C9BE8" },
    { nome: "FIIs", valor: 4000, cor: "#E84C9B" },
  ],
  top15: [
    { nome: "AAAA3", valor: 4000, tom: "texto", texto: "R$ 4.0k", cor: "#4C9BE8", detalhes: ["Custo: R$ 4.000"] },
    { nome: "CCCC11", valor: 3000, tom: "texto", texto: "R$ 3.0k", cor: "#E84C9B", detalhes: ["Custo: R$ 3.000"] },
  ],
  concentracao_classe: [
    { nome: "Ações", cor: "#4C9BE8", pct_texto: "60.0%", tom: "negativo", largura: 60, rodape: "R$ 6.000,00 · 2 ativos" },
    { nome: "FIIs", cor: "#E84C9B", pct_texto: "40.0%", tom: "alerta", largura: 40, rodape: "R$ 4.000,00 · 1 ativo" },
  ],
  concentracao_setor: [
    { nome: "Setor Alfa", pct_texto: "50.0%", tom: "negativo", largura: 50, rodape: "R$ 5.000,00" },
    { nome: "Setor Beta", pct_texto: "10.0%", tom: "info", largura: 10, rodape: "R$ 1.000,00" },
  ],
  vazios: { alocacao: "Sem dados de alocação.", posicoes: "Sem posições.", setor: "Sem dados de setor." },
  avisos: ["Proventos indisponíveis no momento."],
  detalhes: ["Sem cotações ao vivo: valores pelas cotações do snapshot XP."],
}

export const visaoGeralSemPosicoesFixture: VisaoGeralInvest = {
  ...visaoGeralFixture,
  info_cotacoes: "**Cotações não disponíveis no momento.**",
  classes: [],
  tem_posicoes: false,
  info_sem_posicoes: "Nenhuma posição encontrada.",
  destaques: null,
  alertas_concentracao: [],
  distribuicao: [],
  top15: [],
  concentracao_classe: [],
  concentracao_setor: [],
  avisos: ["Cotações não disponíveis: é preciso baixar cotações em Configurações > Atualização de Dados (yfinance)."],
  detalhes: ["Nenhuma posição encontrada: executar o ETL de posições."],
}

export const stressFixture: StressDisponivel = {
  disponivel: true,
  banner: {
    rotulo: "Cenário mais severo para esta carteira",
    partes: [
      { texto: "Se ", forte: false, tom: null },
      { texto: "Crise Alfa", forte: true, tom: null },
      { texto: " (2008) acontecesse hoje, a carteira cairia ", forte: false, tom: null },
      { texto: "30.0%", forte: true, tom: "negativo" },
      { texto: " — de R$ 10.000,00 para ", forte: false, tom: null },
      { texto: "R$ 7.000,00", forte: true, tom: null },
      { texto: ", uma perda de ", forte: false, tom: null },
      { texto: "R$ 3.000,00", forte: true, tom: "negativo" },
      { texto: ". ", forte: false, tom: null },
      { texto: "Historicamente, um evento desse porte levou cerca de ", forte: false, tom: null },
      { texto: "12 meses", forte: true, tom: "alerta" },
      { texto: " para ser recuperado.", forte: false, tom: null },
    ],
  },
  kpis: [
    { id: "queda", titulo: "Queda no pior cenário", valor: "-30.0%", detalhe: "R$ 3.000,00 a menos", tom: "negativo" },
    { id: "restante", titulo: "Valor restante", valor: "R$ 7.000,00", detalhe: "Quanto sobraria da carteira", tom: "info" },
    { id: "recuperacao", titulo: "Tempo de recuperação", valor: "12 meses", detalhe: "Mediana histórica do evento", tom: "alerta" },
  ],
  titulo_grafico: "📉 Queda estimada por crise",
  titulo_eixo: "Queda do valor de mercado da carteira atual",
  barras: [
    { nome: "Crise Alfa", valor: 30, tom: "negativo", texto: "-30.0%",
      detalhes: ["Choque alfa.", "Período: 2008", "Queda: 30.0%", "Perda: R$ 3.000", "Recuperação: 12 meses"] },
    { nome: "Crise Beta", valor: 10, tom: "info", texto: "-10.0%",
      detalhes: ["Período: 2026", "Queda: 10.0%", "Perda: R$ 1.000", "Recuperação: evento em curso, não medida"] },
  ],
  notas_em_curso: ["⏳ **Crise Beta** está em curso: choques observados até agora, sujeitos a revisão, e sem tempo de recuperação."],
  indexador: {
    titulo: "🏦 Renda fixa por indexador — Crise Alfa",
    linhas: [{ indexador: "IPCA+", valor_hoje: 2000, valor_pos: 1800, queda: 10, duration_anos: 3 }],
  },
  classes: {
    titulo: "🎯 Onde a perda se concentra — Crise Alfa",
    legenda: "**Queda** é o tombo da própria classe. **Contribuição** é quanto dessa classe representa da perda total da carteira.",
    linhas: [
      { classe: "Ações", valor_hoje: 6000, valor_pos: 4000, queda: 33.3, perda: 2000, contribuicao: 66.7 },
      { classe: "FIIs", valor_hoje: 4000, valor_pos: 3000, queda: 25, perda: 1000, contribuicao: 33.3 },
    ],
  },
  titulo_cenarios: "📋 Todos os cenários em números",
  cenarios: [
    { cenario: "Crise Alfa", periodo: "2008", valor_hoje: 10000, valor_pos: 7000, queda: 30, perda: 3000, recuperacao: 12 },
    { cenario: "Crise Beta", periodo: "2026", valor_hoje: 10000, valor_pos: 9000, queda: 10, perda: 1000, recuperacao: null },
  ],
  titulo_como: "ℹ️ Como estes números são calculados",
  como_calcula: [
    "Cada crise vira um **choque por classe de ativo** medido no evento real (Ações BR, FII, ETF, Tesouro, Renda Fixa). O choque é aplicado à carteira de **hoje**.",
    "Posições em dólar recebem também o efeito do câmbio do período, que costuma amortecer parte da queda.",
    "**Recuperação** é a mediana histórica de tempo até o portfólio voltar ao valor pré-choque (Ibovespa como proxy).",
    "Um evento **em curso** entra com o choque observado até agora e sem recuperação: ela ainda não aconteceu. A classe cujo choque ninguém mediu recebe o de um evento análogo, e a tela diz qual.",
    "É exercício de ordem de grandeza, não previsão: o modelo aplica choque uniforme por classe e não modela correlações de cauda entre ativos.",
  ],
  ajudas: {
    queda_classe: "Queda percentual da própria classe.",
    contribuicao: "Participação da classe na perda total da carteira.",
    recuperacao: "Vazio = evento em curso, recuperação não medida.",
  },
  avisos: ["TIPCA2029: sem vencimento legível, choque sem escala."],
  detalhes: ["Tesouro Selic recebe o choque de pós-fixado; IPCA+ e prefixado, o choque de juros longos escalado pela duration."],
}

export const stressIndisponivelFixture: StressInvest = {
  disponivel: false,
  texto: "Esta análise não está disponível no momento.",
  avisos: ["Fonte indisponível: stress tests (Erro)."],
}

export const provAtivoFixture: ProventosAtivo = {
  situacao: "Todos", periodo: "Todo o histórico", agrup: "Anual", ativos: ["AAAA3", "BBBB4", "CCCC11"],
  aviso: null, vazio: null, periodos: ["2025", "2026"],
  series: [
    { ticker: "AAAA3", cor: "#4A9EFF", valores: [10, 20] },
    { ticker: "BBBB4", cor: "#00C896", valores: [5, 5] },
    { ticker: "CCCC11", cor: "#F6C90E", valores: [0, 10] },
  ],
  ranking: [
    { ativo: "AAAA3", total: 30, pct: 60, media: 15, rentabilidade: 7.5, pagos: "2/2" },
    { ativo: "BBBB4", total: 10, pct: 20, media: 5, rentabilidade: null, pagos: "2/2" },
    { ativo: "CCCC11", total: 10, pct: 20, media: 5, rentabilidade: 4.2, pagos: "1/2" },
  ],
  rotulo_media: "Média por ano", rotulo_rentabilidade: "Rentabilidade em 12 meses", legenda: "Todo o histórico · 3 ativo(s) · total R$ 50,00.", avisos: [],
}

/** Troca o `fetch`: cada rota (último trecho do caminho) devolve o corpo dado (ou o status, se for número). */
/** Chat da Visão Geral (rota ``/api/chat/carteira/geral``): textos sintéticos. */
export const chatGeralFixture: ChatInfo = {
  titulo: "💬 Converse sobre a carteira", tem_posicoes: true, disponivel: true, mensagem_indisponivel: "Sem provedor.",
  sugestoes: ["Sugestão sintética"], placeholder: "Pergunte sobre a carteira", espera: "Consultando…",
  rotulo_reais: "Incluir valores em reais", ajuda_reais: "Ajuda sintética.",
  cartao: { percentual: { titulo: "Só percentuais", texto: "Sem reais." }, reais: { titulo: "Com reais", texto: "Com reais." } },
  lembradas: 0, aviso_memoria: null,
}

/** Chat de uma sub-aba de classe: mesmo contrato do geral, outro título. */
export const chatClasseFixture: ChatInfo = { ...chatGeralFixture, titulo: "💬 Converse sobre a classe", sugestoes: ["Sugestão da classe"] }

/** Corpos dos quatro chats de classe, pelas chaves que `mockarApi` dá às rotas do chat. */
export const chatsDeClasse = { "chat-acoes": chatClasseFixture, "chat-fiis": chatClasseFixture, "chat-tesouro": chatClasseFixture, "chat-exterior": chatClasseFixture }

/** Rota → corpo pelo último trecho do caminho; as do chat ganham o prefixo `chat-`
 *  (`/api/chat/carteira/tesouro` → `chat-tesouro`), para não colidir com a sub-aba da classe. */
export function mockarApi(corpos: Record<string, unknown>, status: Record<string, number> = {}) {
  vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
    const caminho = new URL(entrada).pathname
    const ultimo = caminho.split("/").pop() ?? ""
    const nome = caminho.startsWith("/api/chat/carteira/") && caminho.split("/").length === 5 ? `chat-${ultimo}` : ultimo
    if (status[nome]) return new Response(JSON.stringify({ detail: "Carteira indisponível." }), { status: status[nome] })
    if (!(nome in corpos)) return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
    return new Response(JSON.stringify(corpos[nome]), { status: 200 })
  }))
}

export const desempenhoFixture: DesempenhoInvest = {
  periodos: [{ chave: "6M", rotulo: "6M" }, { chave: "12M", rotulo: "12M" }, { chave: "24M", rotulo: "24M" },
             { chave: "5Y", rotulo: "5A" }, { chave: "YTD", rotulo: "No ano" }],
  periodo: "12M",
  titulo: "📈 Desempenho por Categoria",
  subtitulo: "Retorno de preço das posições atuais, por categoria.",
  tem_series: true,
  vazio: "Sem histórico de preços para as posições atuais.",
  cartoes: [
    { pos: 1, nome: "Ações Brasil", cor: "#4A9EFF", retorno: 20, retorno_texto: "+20,0%", tom: "positivo", meta: "desde 01/01/26 · 1/1 ativos",
      sparkline: { pontos: [[0, 28], [50, 15], [100, 2]], zero_y: null } },
    { pos: 2, nome: "FIIs", cor: "#00C896", retorno: -5, retorno_texto: "-5,0%", tom: "negativo", meta: "desde 01/01/26 · 1/1 ativos",
      sparkline: { pontos: [[0, 2], [50, 20], [100, 28]], zero_y: 10 } },
  ],
  series: [
    { nome: "Ações Brasil", cor: "#4A9EFF", visivel: true, final_texto: "+20,0%" },
    { nome: "FIIs", cor: "#00C896", visivel: true, final_texto: "-5,0%" },
  ],
  pontos: [
    { data: "2026-01-02", valores: { "Ações Brasil": 0, FIIs: 0 }, textos: { "Ações Brasil": "+0,00%", FIIs: "+0,00%" } },
    { data: "2026-06-01", valores: { "Ações Brasil": 10, FIIs: -2 }, textos: { "Ações Brasil": "+10,00%", FIIs: "-2,00%" } },
    { data: "2026-12-01", valores: { "Ações Brasil": 20, FIIs: -5 }, textos: { "Ações Brasil": "+20,00%", FIIs: "-5,00%" } },
  ],
  eventos: [
    { data: "2026-03-01", rotulo: "Evento A", descricao: "Evento A — descrição sintética A", tom: "alerta" },
    { data: "2026-09-01", rotulo: "Evento B", descricao: "Evento B — descrição sintética B", tom: "negativo" },
  ],
  eventos_titulo: "Eventos de mercado no período.",
  eventos_nota: "Linhas verticais no gráfico.",
  rodape: "Período: 12 meses, amostra semanal.",
  metodologia: {
    titulo: "Como é calculado",
    colunas: ["Categoria", "Retorno", "Início", "Ativos", "Moeda", "Fonte"],
    linhas: [
      { categoria: "Ações Brasil", retorno: "+20,00%", inicio: "01/01/2026", cobertos: "1/1", moeda: "BRL", fonte: "Preços diários" },
      { categoria: "FIIs", retorno: "-5,00%", inicio: "01/01/2026", cobertos: "1/1", moeda: "BRL", fonte: "Preços diários" },
    ],
    caption: "Retorno de preço, sem proventos.",
  },
  avisos: [],
}

export const desempenhoVazioFixture: DesempenhoInvest = {
  ...desempenhoFixture, tem_series: false, cartoes: [], series: [], pontos: [], eventos: [],
}

// ── Posições da Carteira (sintético) ──
const linhaPos = (o: Partial<LinhaPosicao> & { ticker: string }): LinhaPosicao => ({
  tag: null, nome: null, total_investido: 1000, quantidade_texto: "100", dividendos_12m: 50, preco_medio: 10, preco_medio_usd: null,
  valor_mercado: 1200, rentab_pct: 20, rentab_seta: "▲", rentab_texto: "20,0%", rentab_tom: "positivo",
  pct_patrimonio: 25, largura_peso: 100, pct_setor: 100, setor: "Bancos",
  aporte_texto: "01/01/2024", aporte_nota: "2 anos de carteira", corretoras: ["Corretora X"], ...o,
})
const grupoPos = (grupo: string, cor: string, icone: string, linhas: LinhaPosicao[]): GrupoPosicoes => ({
  grupo, cor, icone, rotulo_n: "1 ativo", total_investido: 1000, dividendos_12m: null, valor_mercado: 1200, pct_patrimonio: 25, linhas,
})
const metricasCard = (n: number): MetricaCard[] => Array.from({ length: n }, (_, i) => ({
  rotulo: `Métrica ${i + 1}`, valor: `valor ${i + 1}`, tom: (["muted", "positivo", "sem_base", "suave"] as const)[i % 4], eh_cotacao: i === n - 1, resumo: [0, 5, 7].includes(i),
}))
const cardPos = (ticker: string, cor: string): CardAtivo => ({
  ticker, nome_curto: `Empresa ${ticker}`, iniciais: ticker, classe: "x", cor, metricas: metricasCard(11),
  cotacao: { icone: "🟢", rotulo: "🟢 Cotação (mercado atual)", ponto_tom: "positivo" },
  logo: "https://exemplo.invalid/logos/" + ticker + ".png",
})
const classePos = (nome: string, cor: string, ticker: string): ClasseCards => ({
  cabecalho: { nome, cor, n: 1, rotulo_n: "1 ativo", valor_mercado: 1200, valor_mercado_texto: "R$ 1.200,00", pct_carteira: 25, pct_texto: "25.0%",
    retorno_pct: 20, retorno_texto: "20.00%", seta: "▲", tom: "positivo" },
  cards: [cardPos(ticker, cor)],
})

export const posicoesFixture: PosicoesInvest = {
  tem_posicoes: true,
  tabela: {
    titulo: "Posições por tipo de ativo", n_ativos: 4, n_tipos: 4, rotulo_tipos: "tipos",
    colunas: [
      { rotulo: "Ativo", alinhamento: "l", dica: "" }, { rotulo: "Valor investido", alinhamento: "r", dica: "Custo de aquisição em R$" },
      { rotulo: "Quantidade", alinhamento: "r", dica: "" }, { rotulo: "Dividendos 12M", alinhamento: "r", dica: "" },
      { rotulo: "Preço médio", alinhamento: "r", dica: "" }, { rotulo: "Valor de mercado", alinhamento: "r", dica: "" },
      { rotulo: "% patrimônio", alinhamento: "r", dica: "" }, { rotulo: "% do setor", alinhamento: "r", dica: "" },
      { rotulo: "1º aporte", alinhamento: "c", dica: "" }, { rotulo: "Corretora", alinhamento: "l", dica: "" },
    ],
    grupos: [
      grupoPos("Ações", "#4C9BE8", "📈", [linhaPos({ ticker: "AAAA3", nome: "Empresa A", dividendos_12m: null, preco_medio: null })]),
      grupoPos("FIIs", "#E84C9B", "🏢", [linhaPos({ ticker: "CCCC11", setor: "Logística", rentab_pct: -5, rentab_seta: "▼", rentab_texto: "5,0%", rentab_tom: "negativo" })]),
      grupoPos("Exterior", "#F5A623", "🌎", [linhaPos({ ticker: "ZZZZ34", tag: "USD", preco_medio: 2400, preco_medio_usd: 480, corretoras: [] })]),
      grupoPos("Renda Fixa", "#2ECC71", "🏦", [linhaPos({ ticker: "TIPCA2029", tag: "IPCA+", aporte_texto: null, aporte_nota: null })]),
    ],
    total: { n: 4, rotulo: "Total · 4 ativos", total_investido: 4000, dividendos_12m: 150, valor_mercado: 4800, pct_patrimonio: 100 },
    rodape: [["Valores em R$", "; ativo em dólar convertido pelo câmbio da carteira. "]],
    aviso_ausentes: "corretoras",
    aviso_ausentes_texto: ["Indisponível agora:", ' corretoras — as células que dependem disso ficam "—".'],
  },
  classes: [classePos("Ações", "#4C9BE8", "AAAA3"), classePos("FIIs", "#E84C9B", "CCCC11")],
  avisos: [], detalhes: [],
}
export const posicoesVaziaFixture: PosicoesInvest = { tem_posicoes: false, tabela: null, classes: [], avisos: [], detalhes: [] }

// ── Etapa 4e3a: Análise › Exterior (sintético) ──
const kpiExt = (id: string, titulo: string, valor: string, detalhe: string, tom: Tom = "texto") => ({ id, titulo, valor, detalhe, tom })
const gradeExt = (titulo: string, sub: string): GradeMedias => ({
  titulo, sub, info: null,
  cards: [{ chave: "pe", rotulo: "P/L", valor: "20.0" }, { chave: "pb", rotulo: "P/VP", valor: "—" }, { chave: "roe", rotulo: "ROE", valor: "15.0%" }],
})
export const exteriorFixture: AnaliseExteriorPayload = {
  tem_posicoes: true,
  titulo: "🌎 Exterior", subtitulo: "2 ativos · valores em R$",
  kpis: [
    kpiExt("investido", "Investido", "R$ 1.000,00", "custo"), kpiExt("mercado", "Valor de mercado", "R$ 1.200,00", "2 ativos"),
    kpiExt("retorno", "Retorno", "+20.0%", "sem custo", "positivo"), kpiExt("peso", "Peso na carteira", "25.0%", "do patrimônio", "info"),
    kpiExt("renda", "Renda 12M", "R$ 50,00", "proventos", "alerta"), kpiExt("dy", "DY", "4.2%", "renda / mercado"),
  ],
  titulo_posicoes: "🗂️ Posições do Exterior",
  cards: [cardPos("USAA", "#F5A623"), cardPos("USBB", "#4C9BE8")],
  valuations: {
    titulo: "📊 Médias de valuation", disponivel: true, info: null, colunas: 3,
    grades: [gradeExt("Simples", "Média simples"), gradeExt("Ponderada", "Média ponderada")],
    legenda: "Médias sobre os ativos com dado.",
  },
  confronto: {
    titulo: "🆚 Confronto com o universo dos EUA", estado: "ok", mensagem: null, rodape: "Nota de 0 a 100.",
    linhas: [
      { ticker: "USAA", subtitulo: "Empresa <b>&", nota: "72.5", badge: "sucesso", tom: "positivo", extras: ["Setor X", "Porte Y"] },
      { ticker: "USBB", subtitulo: "Empresa B", nota: "40.0", badge: "erro", tom: "negativo", extras: [] },
    ],
  },
  avisos: [], detalhes: ["Fonte: universo dos EUA."],
}
export const exteriorSemPosicoesFixture: AnaliseExteriorPayload = {
  tem_posicoes: false, mensagem: "Nenhuma posição no exterior.", avisos: [], detalhes: ["Sem posições."],
}

const celulaT = (rotulo: string, valor: string, tom: Tom | null = null) => ({ rotulo, valor, tom })
const cardT = (ticker: string, titulo: string, retorno: string, tom: Tom) => ({
  ticker, titulo, sub: `${ticker} · vence em 3 anos`, retorno, tom,
  celulas: [celulaT("CUSTO", "R$ 1.000,00"), celulaT("MERCADO", "R$ 1.100,00"), celulaT("RESULTADO", "+R$ 100,00", "positivo"),
            celulaT("% NA CARTEIRA", "11.00%")],
  suficiencia: { icone: "ℹ️", label: "Dado insuficiente", msg: "Falta a taxa contratada <b>do lote</b>." },
})
export const tesouroFixture: AnaliseTesouroPayload = {
  tem_titulos: true, painel_venda: false, painel: null,
  pobre: {
    titulo: "Tesouro Direto — Retorno e Marcação a Mercado", subtitulo: "2 títulos",
    kpis: [kpiExt("valor_mercado", "Valor de Mercado", "R$ 2.000,00", "2 títulos"), kpiExt("custo", "Custo Investido", "R$ 2.000,00", "aportes", "info"),
           kpiExt("resultado", "Resultado de Mercado", "+R$ 0,00", "mercado − custo", "positivo"), kpiExt("retorno", "Retorno Mercado/Custo", "+0.00%", "acumulado", "positivo")],
    alerta: "Sem o Extrato Analítico não há marcação.", titulo_cards: "Análise por Título",
    cards: [cardT("TIPCA2029", "Tesouro IPCA+ 2029", "+10.00%", "info"), cardT("TPRE2028", "Tesouro Prefixado 2028", "-10.00%", "alerta")],
    nota_cards: "💡 Retorno acumulado, não taxa ao ano.",
  },
  medias: {
    titulo: "📐 Médias do Tesouro Direto na carteira", nota: "Renda fixa não tem P/L.",
    cards: [{ titulo: "Títulos distintos", valor: "2", detalhe: "posições agregadas por código", tom: "texto" },
            { titulo: "Prazo médio", valor: "2.5 anos", detalhe: "ponderado pelo valor", tom: "texto" },
            { titulo: "Retorno mercado/custo", valor: "+0.00%", detalhe: "acumulado", tom: "positivo" },
            { titulo: "Maior indexador", valor: "55%", detalhe: "IPCA", tom: "info" }],
    composicao: "Composição por indexador: IPCA 55% · Prefixado 45%",
  },
  conjuntura: {
    titulo: "🏦 Conjuntura no banco", erro: null,
    cards: [{ rotulo: "Selic", valor: "10.50", ano: "2025" }, { rotulo: "IPCA", valor: "4.00", ano: "2025" },
            { rotulo: "Juro real ex post", valor: "6.25", ano: "2025" }, { rotulo: "Câmbio", valor: "5.50", ano: "2025" }],
    anos: [{ ano: 2024, selic: 10, ipca: 4.5, juros_real_ex_ante: 5.5, cambio: null }, { ano: 2025, selic: 10.5, ipca: 4, juros_real_ex_ante: 6.25, cambio: 5.5 }],
    nota: "Conjuntura lida do banco.",
  },
  avisos: ["Sem marcação a mercado."], detalhes: ["Fonte: public.macro."],
}
export const tesouroPainelFixture: AnaliseTesouroPayload = {
  ...tesouroFixture, painel_venda: true, pobre: null,
  painel: {
    titulo: "Tesouro Direto — levar até o vencimento ou vender antes", subtitulo: "2 títulos com a taxa de cada compra",
    chips: [{ tom: "primario", antes: "Preço do dia ", negrito: "01/12/2026", depois: "" },
            { tom: "alerta", antes: "Posição de ", negrito: "20/11/2026", depois: " <b>sem</b> recálculo" }],
    hero: {
      veredito: "VENDER", pergunta: "Levar até o vencimento ou vender antes?", manchete: "Venda 1 dos 2 títulos",
      frase: "O ágio do TPRE2028 paga a troca.",
      kpis: [{ rotulo: "Investido", valor: "R$ 2.000,00", nota: "2 títulos" }, { rotulo: "Vendendo hoje", valor: "R$ 2.100,00", nota: "líquido" },
             { rotulo: "No vencimento", valor: "R$ 2.400,00", nota: "líquido" }, { rotulo: "Ágio", valor: "+R$ 100,00", nota: "sobre a curva" }],
    },
    titulo_cards: "Veredito por título",
    cards: [
      { titulo: "TIPCA2029", vencimento: "vence em 15/05/2029", veredito: "LEVAR", icone: "✓", selo: "Leve até o vencimento",
        motivo: "A taxa contratada segue acima da oferta.", celulas: [{ rotulo: "Hoje", valor: "R$ 1.000,00", nota: "líquido" }, { rotulo: "No fim", valor: "R$ 1.300,00", nota: "líquido" }] },
      { titulo: "TPRE2028", vencimento: "vence em 01/01/2028", veredito: "VENDER", icone: "↗", selo: "Vale vender",
        motivo: "O ágio <b>paga</b> a troca.", celulas: [{ rotulo: "Hoje", valor: "R$ 1.100,00", nota: "líquido" }, { rotulo: "No fim", valor: "R$ 1.100,00", nota: "líquido" }] },
    ],
    barras: [{ nome: "TIPCA2029", investido: 1000, liquido_hoje: 1000, liquido_vencimento: 1300, texto_vencimento: "R$ 1.300,00" },
             { nome: "TPRE2028", investido: 1000, liquido_hoje: 1100, liquido_vencimento: null, texto_vencimento: "" }],
    graficos: {
      titulo: "Cada título até o vencimento", nota: "O futuro é aritmética, não observação.", pergunta: "Qual título você quer ver no gráfico",
      destaque: 1, frase_destaque: "O TPRE2028 é o mais vantajoso de vender.",
      itens: [
        { rotulo: "TIPCA2029 · vence em 15/05/2029", nome: "TIPCA2029", prazo: "vence em 15/05/2029", titulo_reais: "Em reais (depende do IPCA)", titulo_oscilacao: null,
          mercado: [{ data: "2026-11-01", valor: 1000 }], curva: [], trajetoria: [{ data: "2026-12-01", valor: 1000 }, { data: "2029-05-15", valor: 1300 }],
          final: { data: "2029-05-15", valor: 1300, texto: "R$ 1.300,00" }, oscilacao: [] },
        { rotulo: "TPRE2028 · vence em 01/01/2028", nome: "TPRE2028", prazo: "vence em 01/01/2028", titulo_reais: "Em reais", titulo_oscilacao: "Marcação em %",
          mercado: [{ data: "2026-11-01", valor: 1050 }, { data: "2026-12-01", valor: 1100 }], curva: [{ data: "2026-11-01", valor: 1000 }, { data: "2026-12-01", valor: 1010 }],
          trajetoria: [{ data: "2026-12-01", valor: 1100 }, { data: "2028-01-01", valor: 1150 }], final: null,
          oscilacao: [{ data: "2026-11-01", pct: 5 }, { data: "2026-12-01", pct: 8.9 }] },
      ],
    },
  },
}
export const tesouroSemTitulosFixture: AnaliseTesouroPayload = {
  tem_titulos: false, mensagem: "Sem títulos do Tesouro Direto na carteira.", avisos: [], detalhes: [],
}

// ── Etapa 4e4: Análise › Ações, FIIs e Alertas (dados sintéticos) ──
const cardFund = (ticker: string, extra: Partial<CardFundamentos> = {}): CardFundamentos => ({
  ticker, nome: `Empresa ${ticker} <b>&`, logo_url: `https://cdn.exemplo/${ticker}.png`, preco_texto: "R$ 10,00",
  variacao: { tom: "positivo", texto: "▲ 1.00% hoje" },
  variacao_custo: { tom: "negativo", texto: "▼ 20.00% vs. preço médio" },
  chips: [{ texto: "Revisar", cor: "yellow" }, { texto: "Setor X", cor: "blue" }],
  secoes: [
    { titulo: "Posição", linhas: [{ chave: "Peso", valor: "10.0%", tom: "neutro" }, { chave: "Resultado", valor: "+10.0%", tom: "positivo" }] },
    { titulo: "Valuation", linhas: [{ chave: "P/L", valor: "25.0x", tom: "atencao" }, { chave: "P/VP", valor: "0.80x", tom: "negativo" }] },
    { titulo: "Demonstrativos LTM", linhas: [] },
  ],
  ...extra,
})
export const acoesFixture: AnaliseClassePayload = {
  tem_posicoes: true,
  cards: [cardFund("AAAA3"), cardFund("BBBB4", { logo_url: "", variacao: { tom: "negativo", texto: "▼ 2.00% hoje" } })],
  valuations: exteriorFixture.tem_posicoes ? exteriorFixture.valuations : null,
  confronto: {
    titulo: "🆚 Confronto com o universo B3", estado: "ok", mensagem: null, rodape: "Nota de 0 a 100.",
    linhas: [{ ticker: "AAAA3", subtitulo: "Empresa A", nota: "60.0", badge: "sucesso", tom: "positivo", extras: [] }],
  },
  avisos: ["Fonte indisponível: Fundamentus (Erro)."], detalhes: ["Fonte: Fundamentus."],
}
export const fiisFixture: AnaliseClassePayload = {
  tem_posicoes: true, cards: [cardFund("CCCC11"), cardFund("DDDD11")], valuations: null, confronto: null,
  avisos: [], detalhes: [],
}
export const acoesSemPosicoesFixture: AnaliseClassePayload = {
  tem_posicoes: false, mensagem: "Nenhuma ação na carteira.", avisos: [], detalhes: ["Sem posições."],
}
const titulosNivel = { red: "Risco", yellow: "Atenção", green: "Oportunidade", blue: "Informação" } as const
export const alertasFixture: AnaliseAlertasPayload = {
  alertas: [
    { nivel: "red", classe_rotulo: "danger", rotulo: "Vacância alta", mensagem: "CCCC11 com vacância de 20% <b>." },
    { nivel: "yellow", classe_rotulo: "warn", rotulo: "Concentração elevada", mensagem: "AAAA3 pesa 30% da carteira." },
    { nivel: "green", classe_rotulo: "opp", rotulo: "P/L baixo — possível desconto", mensagem: "BBBB4 com P/L 5x." },
  ],
  titulos_nivel: titulosNivel,
  mensagem_vazia: "Nenhum alerta identificado — portfólio dentro dos parâmetros.", cobertura_completa: true,
  avisos: [], detalhes: ["Fonte: fundamentos."],
}
export const alertasVazioFixture: AnaliseAlertasPayload = { ...alertasFixture, alertas: [], detalhes: [] }
export const alertasIncompletoFixture: AnaliseAlertasPayload = {
  ...alertasVazioFixture, cobertura_completa: false,
  mensagem_vazia: "Nenhum alerta nos ativos com fundamentos — a avaliação está incompleta.",
  avisos: ["Sem fundamentos para CCCC11, DDDD11: os alertas não cobrem esses ativos."],
}

export const valuationPortfolioFixture: ValuationPortfolioPayload = {
  titulo: "Valuation médio do portfólio", aplicavel: true, info: null,
  cards: [
    { chave: "dy", rotulo: "DY", valor: "8.00%", sub: "média ponderada pelo valor", aplicavel: true },
    { chave: "pl", rotulo: "P/L", valor: "8.00x", sub: "média ponderada pelo valor", aplicavel: true },
    { chave: "pvp", rotulo: "P/VP", valor: "<b>1.00x</b>", sub: "média ponderada pelo valor", aplicavel: true },
    { chave: "psr", rotulo: "PSR", valor: "—", sub: "média ponderada pelo valor", aplicavel: true },
    { chave: "p_ebit", rotulo: "P/EBIT", valor: "—", sub: "não se aplica aos ativos da carteira", aplicavel: false },
  ],
  legenda: "Médias aritméticas ponderadas pelo valor de mercado em BRL dos ativos com dado válido.",
  avisos: ["Fonte de valuation indisponível: FIIs."],
  detalhes: ["Consulta: 11/12/2026 10:00 UTC · cache de até 1 hora."],
}
export const valuationPortfolioSemAtivosFixture: ValuationPortfolioPayload = {
  titulo: "Valuation médio do portfólio", aplicavel: false,
  info: "Sem ações ou FIIs brasileiros na carteira — é a eles que este resumo se aplica.",
  cards: [], legenda: null, avisos: [], detalhes: [],
}

/** Aba 🧾 Imposto de Renda: payload sintético no formato de `/api/investimentos/ir` (ano 2025). */
export const impostoRendaFixture: ImpostoRendaPayload = {
  titulo: "Imposto de Renda — renda variável",
  subtitulo: "Apuração mensal e roteiro da declaração, a partir das negociações importadas.",
  info: null,
  anos: [{ valor: "2026", rotulo: "2026 · declaração 2027" }, { valor: "2025", rotulo: "2025 · declaração 2026" },
         { valor: "geral", rotulo: "Visão geral (todos os anos)" }],
  ano: "2025",
  tela: {
    info: null, vazio: null,
    cards: [
      { id: "darf", titulo: "DARFs de 2025", valor: "R$ 150,00", detalhe: "2 mês(es) com imposto", ajuda: "Soma dos DARFs do ano.", tom: "neutro" },
      { id: "isento", titulo: "Ganho isento", valor: "R$ 1.000,00", detalhe: "vendas de ações até R$ 20 mil", ajuda: null, tom: "positivo" },
    ],
    declaracao: {
      titulo: "Declaração IRPF 2026", subtitulo: "Roteiro ficha a ficha.", aviso_falha: null,
      abas: [
        { id: "renda_variavel", rotulo: "Renda variável", blocos: [
          { tipo: "legenda", texto: "Valores por mês, como no programa da Receita." },
          { tipo: "tabela", colunas: ["Mês", "Resultado comum"], larga: null,
            linhas: [{ "Mês": "jan", "Resultado comum": "1.000,00" }, { "Mês": "fev", "Resultado comum": "-200,00" }] },
        ] },
        { id: "bens", rotulo: "Bens e Direitos", blocos: [
          { tipo: "subtitulo", texto: "Ações" },
          { tipo: "tabela", colunas: ["Código", "Discriminação", "Situação em 31/12"], larga: "Discriminação",
            linhas: [{ "Código": "31", "Discriminação": "100 ações AAAA3, CNPJ 11.111.111/0001-11", "Situação em 31/12": "1.500,00" }] },
          { tipo: "lista", itens: ["Confira **AAAA3** no informe <img src=x onerror=alert(1)>"] },
        ] },
      ],
      rodape: ["* Código a conferir no programa da Receita."],
    },
    apuracao: {
      titulo: "Apuração mensal de 2025", subtitulo: "Um mês por linha.",
      colunas: ["Mês", "Vendas de ações", "DARF", "Situação"],
      colunas_moeda: ["Vendas de ações", "DARF"],
      linhas: [
        { "Mês": "mar/2025", "Vendas de ações": 30000, "DARF": 100, "Situação": "Completo" },
        { "Mês": "jun/2025", "Vendas de ações": 1000, "DARF": null, "Situação": "Incompleto: venda sem custo" },
      ],
      vazio: null, resumo: null,
      regras_titulo: "Como o cálculo é feito", regras: "- **Ações:** isenção até R$ 20 mil de vendas no mês.",
    },
  },
  avisos: ["1 venda sem custo de aquisição."],
  detalhes: ["Negociações lidas: 4."],
}

// ── 4g1: Inteligência dos Ativos (sintético) ──
const baseIA = {
  titulo: "🧠 Inteligência dos Ativos",
  nota: "A estratégia se configura aqui mesmo.",
  avisos: [] as string[], detalhes: [] as string[],
}

export const inteligenciaOnboardingFixture: InteligenciaPayload = {
  ...baseIA, liberada: false, info: null, resumida: null, visao_geral: null, confronto: null, detalhada: null,
  onboarding: {
    kicker: "Primeiro passo", titulo: "Configure sua estratégia",
    paragrafos: ["A análise compara cada ativo com a sua estratégia."],
    onde: "Configure aqui mesmo, logo abaixo.",
    para_liberar: "Para liberar:",
    checklist: [{ rotulo: "Objetivo definido", feito: true }, { rotulo: "Metas por classe", feito: false }],
    liberado: "Depois disso a análise abre sozinha.", pct: 50, progresso: "1 de 2 passos",
  },
}

const qIA = (rotulo: string, nota: string | null, tom: "bom" | "info" | "atencao" | "mudo") => ({ rotulo, nota, tom })
/** 4g2: Sua carteira × Portfólio Global, com uma troca, um sem substituto e um candidato. */
export const confrontoFixture: InteligenciaPayload["confronto"] = {
  titulo_secao: "🌐 Sua carteira × Portfólio Global",
  titulo: "Sua carteira × carteira recomendada do Portfólio Global", disponivel: true,
  kpis: [
    { rotulo: "Qualidade média · sua carteira", qualidade: qIA("adequada", "2,1", "info"), valor: null, sub: "Cobertura: 90,0% do peso", tom: "info" },
    { rotulo: "Qualidade média · modelo", qualidade: qIA("forte", "2,6", "bom"), valor: null, sub: "Cobertura: 100,0% do peso", tom: "bom" },
    { rotulo: "Peso com alerta eliminatório", qualidade: null, valor: "5,0%", sub: "No modelo: 0,0%", tom: "atencao" },
    { rotulo: "Aderência ao modelo", qualidade: null, valor: "60,0%", sub: "da base já em ativos do modelo", tom: "info" },
  ],
  nota_qualidade: "Qualidade de 1 (frágil) a 3 (forte).",
  qualidade_por_classe: [{ rotulo: "Ações", carteira: qIA("adequada", "2,0", "info"), modelo: qIA("sem leitura", null, "mudo") }],
  distribuicao: [
    { rotulo: "Ações", valores: { real: 90, modelo: 60, estrategia: 80 }, real: "90,0%", modelo: "60,0%", estrategia: "80,0%", diferenca: "+30,0 pp", acentuada: true },
    { rotulo: "Renda fixa", valores: { real: 10, modelo: 40, estrategia: 20 }, real: "10,0%", modelo: "40,0%", estrategia: "20,0%", diferenca: "-30,0 pp", acentuada: false },
  ],
  leituras: [{ rotulo: "Ações", chip: { rotulo: "Mudar", tom: "atencao" }, texto: "Ações acima do modelo." }],
  avisos: ["Um ativo sem leitura de qualidade."],
  nota_base: "Base dos pesos: carteira inteira.",
  secoes: [
    { titulo: "⚖️ Divergências de peso e o porquê (0)", aberta: false, itens: [], subtitulo: null, itens_extra: [], notas: [],
      vazio: "Nenhum ativo da sua carteira diverge do modelo em 5 pp ou mais." },
    { titulo: "🔁 Substituições sugeridas no mesmo segmento (1)", aberta: true, vazio: null,
      itens: [{ ticker: "AAAA3", entra: "CCCC3", nome: "Empresa C", chip: { rotulo: "Troca gradual", tom: "info" },
                pesos: "Sai AAAA3: 9,0% da base · entra CCCC3: 3,0% no modelo · mesmo segmento", texto: "CCCC3 é melhor na qualidade.", motivos: ["Margem maior"] }],
      subtitulo: "Sem substituto claramente superior no segmento",
      itens_extra: [{ ticker: "BBBB4", entra: null, nome: "Empresa B", chip: { rotulo: "Sem avaliação", tom: "mudo" }, pesos: null,
                      texto: "Nenhum par supera BBBB4.", motivos: ["DDDD3: pior no preço"] }],
      notas: ["Troca só dentro do mesmo segmento."] },
    { titulo: "➕ Ativos do modelo fora da sua carteira (1 candidato)", aberta: false, vazio: null, subtitulo: null, itens_extra: [], notas: [],
      itens: [{ ticker: "EEEE3", entra: null, nome: "Empresa E", chip: { rotulo: "Incluir", tom: "bom" }, pesos: "Peso no modelo 4,0% · qualidade forte",
                texto: "EEEE3 passa no crivo.", motivos: [] }] },
  ],
}

/** 4g2: 📊 Visão geral da carteira, com um alerta, um evento, um ativo em revisão e a tabela. */
export const visaoGeralIAFixture: InteligenciaPayload["visao_geral"] = {
  titulo: "📊 Visão geral da carteira",
  resumo: {
    titulo: "Resumo da carteira",
    kpis: [
      { rotulo: "Patrimônio", valor: "R$ 10.000,00", detalhe: "3 ativos" },
      { rotulo: "Rentabilidade (12 meses)", valor: "8,0%", detalhe: "" },
      { rotulo: "Renda gerada (12 meses)", valor: "R$ 120,00", detalhe: "desde o início R$ 480,00" },
      { rotulo: "Ativos que merecem revisão", valor: "1", detalhe: "" },
    ],
    alocacao: { linhas: [
      { rotulo: "Ações", atual: "50,0%", alvo: "40%", desvio: "+10,0 pp", tom: "atencao" },
      { rotulo: "FIIs", atual: "30,0%", alvo: "30%", desvio: "+0,0 pp", tom: "bom" },
    ], fora: null, vazio: null },
    concentracoes: [{ dimensao: "Setor", chave: "Logística", peso: "30,0%", base: "carteira" }],
    concentracoes_vazio: null,
    objetivo: "Renda", estrategia: "Dividendos", horizonte: "Longo prazo", perfil: "Moderado",
    cenario: { texto: "Juros em queda.", tom: "atencao", revisao: "Existem mudanças relevantes que podem justificar revisão do cenário." },
    alertas: [{ tom: "ruim", texto: "CCCC11 acima do limite por ativo." }], alertas_vazio: null,
    eventos: [{ data: "15/01/2027", ticker: "AAAA3", rotulo: "Resultado trimestral" }], eventos_vazio: null,
    revisao: [{ ticker: "BBBB4", rotulo: "Reavaliar tese", tom: "atencao", motivo: "Margem caiu" }], revisao_vazio: null,
    comparacao: [],
  },
  premissa: {
    titulo: "Premissa de toda análise",
    grade: [{ rotulo: "Objetivo", valor: "Renda" }, { rotulo: "Limite por ativo", valor: "20%" }],
    classes: [{ rotulo: "Ações", atual: "50,0%", alvo: "alvo 40%" }],
    fora: null,
  },
  calculos: {
    titulo: "Cálculos da carteira · feitos pelo sistema, não pela IA",
    alertas: [], alertas_vazio: "Nenhum limite ou faixa da sua estratégia foi ultrapassado.",
    alocacao: [{ rotulo: "Ações", atual: "50,0%", alvo: "40%", faixa: "35,0% a 45,0%", diferenca: "+10,0 pp",
                 overweight: "+5,0 pp", underweight: "—", status: "Acima", tom: "atencao" }],
    concentracao: [{ rotulo: "Setor", valor: "Logística 30,0%", detalhe: "HHI 0,30 · ≈ 3,3 iguais · base carteira" }],
  },
  tabela: [
    { ativo: "AAAA3", papel: "Crescimento", peso: "50,0%", classe_vs_alvo: "+10,0 pp", acao: "Manter", tom: "bom" },
    { ativo: "BBBB4", papel: "—", peso: "20,0%", classe_vs_alvo: "+10,0 pp", acao: "Reavaliar tese", tom: "atencao" },
  ],
}

/** 4g3: 🔎 Análise detalhada de dois ativos; o primeiro tem relatórios (botão da IA entre as etapas, 4g5). */
export const detalhadaIAFixture: InteligenciaPayload["detalhada"] = {
  titulo: "🔎 Análise detalhada (13 etapas e Portfolio Fit)",
  relatorios_ia: {
    titulo: "10 · O que os relatórios mostram (IA)", botao: "Resumir os relatórios com IA",
    botao_de_novo: "Tentar de novo", espera: "Lendo os relatórios…", disponivel: true,
    indisponivel: "O resumo dos relatórios por IA não está disponível no momento.",
  },
  fit_ia: {
    titulo: "Leitura de Portfolio Fit por LLM", botao: "Gerar leitura de Portfolio Fit",
    botao_de_novo: "Gerar de novo", espera: "Lendo o ativo dentro da sua carteira…", disponivel: true,
    indisponivel: "A leitura por LLM não está disponível no momento.",
  },
  aviso_cenario: {
    frase: "Existem mudanças relevantes que podem justificar revisão do cenário.",
    motivos: ["Selic publicada acima da premissa"],
    nota: "O cenário é lido dos dados e se atualiza sozinho quando as séries mudam; nada foi alterado.",
  },
  ativos: [
    {
      ticker: "AAAA3", rotulo: "AAAA3 · Empresa A",
      questoes: [
        { pergunta: "O que mudou?", resposta: "Margem caiu no trimestre.", disponivel: true },
        { pergunta: "O preço está justo?", resposta: "Sem dado de preço.", disponivel: false },
      ],
      etapas: [
        { numero: 1, titulo: "Fundamentos", pendente: false, tom: null, blocos: [
          { tipo: "grade", itens: [{ rotulo: "ROE", valor: "12,0%" }, { rotulo: "Margem", valor: "8,0%" }] },
          { tipo: "subtitulo", texto: "Histórico" },
          { tipo: "tabela", cabecalho: ["Ano", "Lucro"], linhas: [[
            { texto: "2025", tom: "normal", forte: true, url: null, sub: null, sub_url: null, span: 1 },
            { texto: "R$ 10,00", tom: "ruim", forte: false, url: "javascript:alert(1)", sub: "fonte", sub_url: "https://exemplo.test/f", span: 1 },
          ]] },
        ] },
        { numero: 2, titulo: "Relatórios", pendente: false, tom: null, blocos: [
          { tipo: "citacoes", itens: [{ texto: "Receita cresceu.", fonte: "Release 3T" }] },
        ] },
        { numero: 3, titulo: "Pares", pendente: true, tom: null, blocos: [
          { tipo: "pares", itens: [{ ticker: "CCCC3", nome: "Empresa C", motivo: "mesmo segmento" }] },
          { tipo: "gatilhos", itens: [{ marca: "⚠", tom: "ruim", texto: "Dívida — acima do limite" }] },
          { tipo: "frases", itens: ["Tese em revisão."] },
        ] },
        { numero: 13, titulo: "Ação a considerar", pendente: false, tom: "atencao", blocos: [
          { tipo: "destaque", texto: "Reavaliar tese", tom: "atencao" },
          { tipo: "lista", itens: ["Margem em queda"] },
        ] },
      ],
      corte: 2, relatorios_ia: true, relatorios_versao: "0123456789abcdef", fit_versao: "fedcba9876543210",
      referencia: { titulo: "Referência · carteira recomendada do Portfólio Global", blocos: [
        { tipo: "frases", itens: ["AAAA3 está no modelo."] },
        { tipo: "grade", itens: [{ rotulo: "Peso no modelo", valor: "5,0%" }] },
      ] },
      divergencia: null,
      substituicao: { titulo: "Substituição sugerida · AAAA3", item: {
        ticker: "AAAA3", entra: "CCCC3", nome: "Empresa C", chip: { rotulo: "Troca gradual", tom: "info" },
        pesos: "Sai AAAA3: 9,0% da base", texto: "CCCC3 é melhor na qualidade.", motivos: ["Margem maior"] } },
      fit_regras: {
        titulo: "Portfolio Fit pelas regras da sua política",
        sub: "Leitura determinística: limites, alvo da classe e papel do ativo. Não olha fundamentos nem preço.",
        rotulo: "Baixo", tom: "ruim", bloqueios: ["Peso do ativo acima do limite"],
        a_favor: [], contra: ["Classe acima do alvo"], vazio: "Dado não disponível.",
      },
      avisos: ["Preço: sem cotação recente"], detalhes: ["Base dos pesos: carteira inteira"],
    },
    {
      ticker: "BBBB4", rotulo: "BBBB4 · Empresa B", questoes: [],
      etapas: [{ numero: 1, titulo: "Fundamentos", pendente: false, tom: null, blocos: [{ tipo: "vazio", texto: "Não disponível." }] }],
      corte: 1, relatorios_ia: false, relatorios_versao: null, fit_versao: null,
      referencia: { titulo: "Referência · carteira recomendada do Portfólio Global", blocos: [
        { tipo: "paragrafos", itens: ["BBBB4 não foi identificado na carteira nem no modelo."], lead: false },
      ] },
      divergencia: null, substituicao: null, fit_regras: null, avisos: [], detalhes: [],
    },
  ],
}

export const inteligenciaFixture: InteligenciaPayload = {
  ...baseIA, liberada: true, info: null, onboarding: null, confronto: confrontoFixture, visao_geral: visaoGeralIAFixture,
  detalhada: detalhadaIAFixture,
  resumida: {
    cenario: { aviso: false, blocos: [
      { tipo: "titulo", texto: "Cenário de agora" },
      { tipo: "cenario", itens: [
        { rotulo: "Juros", o_que_e: "Taxa básica", valor: "Selic em 10,00% ao ano.", destaque: { valor: "10,00% ao ano", compara: "era 12,00% em 2025" }, tendencia: "queda", seta: "▼ caindo" },
        { rotulo: "Inflação", o_que_e: null, valor: null, tendencia: null, seta: null },
      ] },
    ] },
    panorama: [
      { chave: "renda_fixa", rotulo: "Renda fixa", peso: 10, peso_texto: "10,0%", reserva: null, reserva_texto: null, alvo: 20, alvo_texto: "20,0%" },
      { chave: "acoes", rotulo: "Ações", peso: 90, peso_texto: "90,0%", reserva: null, reserva_texto: null, alvo: null, alvo_texto: null },
    ],
    grupos: [
      { chave: "renda_fixa", rotulo: "Renda fixa", icone: "🏦", valor: "R$ 1.000,00", peso: "10,0%",
        meta: "meta da renda fixa: 20,0%", lista: true, vazio: null, ativos: [],
        titulos: [{ ticker: "TIPCA2029", nome: "Tesouro IPCA+ 2029", peso: "10,0%", valor: "R$ 1.000,00", parte: 100, parte_texto: "100% do grupo" }] },
      { chave: "acoes", rotulo: "Ações", icone: "📈", valor: "R$ 9.000,00", peso: "90,0%", meta: null,
        lista: false, titulos: [], vazio: null, ativos: [{
          ticker: "AAAA3", nome: "Empresa A", rotulo: "AAAA3 · Empresa A — Manter", decisao: "manter", decisao_rotulo: "Manter",
          posicao: [
            { rotulo: "Hoje", valor: "90,0%", detalhe: "R$ 9.000,00", acao: false },
            { rotulo: "Alvo", valor: "80,0%", detalhe: "", acao: false },
            { rotulo: "O que fazer", valor: "Manter", detalhe: "sem pressa", acao: true },
            { rotulo: "Certeza", valor: "Média", detalhe: "sinais mistos", acao: false },
          ],
          visual: {
            peso: 90, ideal: 80, limite: null, certeza: 2,
            porque: ["A empresa segue dentro do esperado."], pratica: ["Não precisa vender."],
            dimensoes: [
              { chave: "qualidade", rotulo: "Saúde da empresa", leitura: "Boa", tom: "bom", sem_dado: false, favor: 2, contra: 1 },
              { chave: "valuation", rotulo: "Preço", leitura: "Barato", tom: "bom", sem_dado: false, favor: 1, contra: 0 },
              { chave: "mercado", rotulo: "Na bolsa e no noticiário", leitura: "Sem dados suficientes", tom: "mudo", sem_dado: true, favor: 0, contra: 0 },
            ],
            saude: [
              { chave: "crescimento_lucro", rotulo: "Lucro: variação", valor: -20, texto: "-20,0%", referencia: "2025" },
              { chave: "roe", rotulo: "Retorno dos sócios (ROE)", valor: 20, texto: "20,0%", referencia: null },
            ],
            preco: [{ chave: "p_l", rotulo: "Preço ÷ lucro (P/L)", ativo: { valor: 10, texto: "10,00x" }, historico: { valor: 20, texto: "20,00x" }, pares: null }],
            mercado: [{ chave: "retorno_12m", rotulo: "Rendeu em 12 meses", ativo: { valor: -10, texto: "-10,0%" }, historico: null, pares: { valor: 10, texto: "10,0%" } }],
            noticias: { positivas: 1, neutras: 0, negativas: 2 },
          },
          cartoes: [
            { aviso: false, id: "explicacao", blocos: [
              { tipo: "titulo", texto: "Em poucas palavras" },
              { tipo: "paragrafos", itens: ["A empresa segue dentro do esperado."], lead: true },
              { tipo: "pesos", itens: [{ rotulo: "A favor", texto: "Lucro estável" }, { rotulo: "Contra", texto: "Dívida alta" }] },
            ] },
            { aviso: false, id: "pares", blocos: [
              { tipo: "titulo", texto: "Como se compara com empresas parecidas" },
              { tipo: "legenda", itens: [{ ticker: "AAAA3", nome: null, ativo: true }, { ticker: "BBBB4", nome: null, ativo: false }], tipico: "Típico dos pares" },
              { tipo: "metricas", comparar: true, itens: [{
                rotulo: "P/L", o_que_mede: "Preço sobre lucro", leitura: "Na média", texto_ativo: "10,0", posicao: "na média dos pares",
                referencia: null, mediana_pos: 50, tipico: "Típico dos pares: 10,0 (entre 1 empresa)", pares: "BBBB4 12,0",
                pontos: [{ ticker: "AAAA3", texto: "10,0", posicao: 40, eh_ativo: true }, { ticker: "BBBB4", texto: "12,0", posicao: 60, eh_ativo: false }],
              }] },
            ] },
            { aviso: false, id: "noticias", blocos: [
              { tipo: "titulo", texto: "Notícias" },
              { tipo: "manchetes", itens: [
                { meta: "01/01 · Fonte A", titulo: "Manchete com link", url: "https://exemplo.test/a" },
                { meta: "02/01 · Fonte B", titulo: "Manchete sem link seguro", url: "javascript:alert(1)" },
              ] },
            ] },
          ],
          tecnico: [{ aviso: true, blocos: [
            { tipo: "alertas", itens: [{ rotulo: "Concentração", texto: "Peso acima do alvo", critico: false }] },
            { tipo: "dimensoes", itens: [{ rotulo: "Qualidade", leitura: "Boa", tom: "bom", contagem: "2 de 3",
              criterios: [{ sinal: "✓", tom: "bom", texto: "Margem estável" }] }] },
          ] }],
        }] },
    ],
  },
}

/** Editor de preço médio: um ativo pela fonte da B3, outro já declarado. */
export const editorPrecoMedioFixture: EditorPrecoMedioPayload = {
  titulo: "✏️ Preço médio informado por você · 1 ativo(s)",
  explicacao: "Use quando nem as notas nem o extrato souberem o preço médio.",
  ativos: [
    { ticker: "AAAA3", preco_medio: 12.5, fonte: "as notas de negociação importadas", declarado: null },
    { ticker: "BBBB4", preco_medio: 20, fonte: null, declarado: { preco_medio: 20, nota: "nota sintética" } },
  ],
  declarados: [{ ticker: "BBBB4", preco_medio: 20, nota: "nota sintética" }],
}

/** Editor da posição anterior: o bloco do Histórico e os ativos do formulário. */
export const editorPosicaoAnteriorFixture: EditorPosicaoAnteriorPayload = {
  bloco: histInvFixture.evolucao.posicao_anterior,
  ativos: [
    { ticker: "AAAA3", quantidade_sugerida: 100, declarado: null },
    { ticker: "BBBB4", quantidade_sugerida: null, declarado: { quantidade: 200, custo_total: 3000, nota: "" } },
  ],
}
