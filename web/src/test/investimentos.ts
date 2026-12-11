import { vi } from "vitest"
import type { AtribuicaoDisponivel, AtribuicaoInvest, BaseInvest, CorrelacaoDados, DashboardInvest, DependenciasInvest, HistoricoInvest, MacroInvest, ProventosAtivo, RiscoDisponivel, RiscoInvest } from "@/telas/investimentos/tipos"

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
    { id: "analise", rotulo: "🔍 Análise", disponivel: false },
    { id: "inteligencia", rotulo: "🧠 Inteligência", disponivel: false },
    { id: "imposto_renda", rotulo: "🧾 Imposto de Renda", disponivel: false },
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
  avisos: ["Ativo fora da matriz: DDDD3."],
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

export const riscoFixture: RiscoDisponivel = {
  disponivel: true,
  cartoes: [
    { id: "twr", titulo: "Rendimento · TWR", valor: "+10,00%", detalhe: "o CDI rendeu 8,00% no mesmo período", tom: "positivo" },
    { id: "volatilidade", titulo: "Oscilação · volatilidade anual", valor: "12,0%", detalhe: "o quanto o valor sobe e desce", tom: "texto" },
    { id: "drawdown", titulo: "Queda máxima · drawdown", valor: "5,0%", detalhe: "hoje 1,0% abaixo do pico · tolerância 20%", tom: "texto" },
    { id: "var", titulo: "Perda em dia ruim · VaR 95%", valor: "1,50%", detalhe: "só 1 dia em cada 20 perde mais · 1 mês: 4,00%", tom: "texto" },
    { id: "sharpe", titulo: "Retorno por risco · Sharpe", valor: "0,50", detalhe: "acima do CDI na média dos dias, mas pouco para o risco", tom: "texto" },
    { id: "beta", titulo: "Sensibilidade à bolsa · beta", valor: "0,80", detalhe: "Ibovespa ±10% → carteira ±8,0%, em média", tom: "texto" },
  ],
  legenda: "Os números medem só o desempenho dos investimentos.",
  alerta: { texto: "A queda máxima ficou dentro da tolerância de 20%.", tom: "positivo" },
  explicacoes: [
    { titulo: "Rendimento (TWR)", texto: "Quanto o dinheiro rendeu. **Na sua carteira:** +10,00%, ou seja, cada R$ 100 viraram R$ 110." },
    { titulo: "Oscilação (volatilidade)", texto: "O quanto o valor sobe e desce. **Na sua carteira:** 12,0% ao ano." },
  ],
  serie: [
    { data: "2026-01-02", twr: 0, queda: 0 },
    { data: "2026-01-05", twr: 0.02, queda: 0 },
    { data: "2026-01-06", twr: 0.01, queda: -0.01 },
  ],
  avisos: ["AAAA3 ficou fora da série: sem cotação diária."],
  detalhes: ["Série de 02/01/2026 a 06/01/2026.", "Fórmulas: TWR é o produto de (1 + retorno diário)."],
}

export const riscoIndisponivelFixture: RiscoInvest = {
  disponivel: false,
  texto: "Esta análise não está disponível no momento.",
  avisos: ["Risco da carteira indisponível: sem série diária."],
}

export const atribuicaoFixture: AtribuicaoDisponivel = {
  disponivel: true,
  legenda: "Efeitos por mês fechado contra a meta de alocação da política: Classe A 50%, Classe B 50%.",
  efeitos: [
    { nome: "Alocação", texto: "ganho ou perda por pesar a classe acima ou abaixo da meta." },
    { nome: "Seleção", texto: "ganho ou perda por os ativos escolhidos renderem mais ou menos." },
    { nome: "Interação", texto: "o cruzamento dos dois." },
  ],
  resumo: "No acumulado, a carteira ficou +1,00 p.p. acima da meta. Carteira 3,00% contra 2,00% da meta.",
  info: null,
  grafico: [
    { mes: "01/2026", alocacao: 0.005, selecao: 0.004, interacao: 0.001, excesso: 0.01 },
    { mes: "03/2026", alocacao: -0.002, selecao: 0.002, interacao: 0, excesso: 0 },
  ],
  acumulado: [
    { classe: "Classe A", alocacao: "+0,30 p.p.", selecao: "+0,40 p.p.", interacao: "+0,10 p.p.", total: "+0,80 p.p." },
    { classe: "Classe B", alocacao: "+0,20 p.p.", selecao: "+0,00 p.p.", interacao: "+0,00 p.p.", total: "+0,20 p.p." },
  ],
  meses: [
    {
      rotulo: "01/2026", completo: true, titulo: "01/2026 · excesso +1,00 p.p. (carteira 2,00%, meta 1,00%)",
      linhas: [
        { classe: "Classe A", peso_real: "60,0%", meta: "50%", retorno: "3,00%", referencia: "2,00%", medido: "100%",
          alocacao: "+0,30 p.p.", selecao: "+0,40 p.p.", interacao: "+0,10 p.p.", total: "+0,80 p.p." },
        { classe: "Classe B", peso_real: "40,0%", meta: "50%", retorno: "1,00%", referencia: "1,00%", medido: "90%",
          alocacao: "+0,20 p.p.", selecao: "+0,00 p.p.", interacao: "+0,00 p.p.", total: "+0,20 p.p." },
      ],
      notas: ["01/2026: CCCC11 contra o índice spot."],
    },
    { rotulo: "02/2026", completo: false, texto: "sem dados suficientes, fora do acumulado." },
  ],
  avisos: ["02/2026 incompleto, fora do acumulado: sem cotação de CCCC11."],
  detalhes: ["Brinson-Fachler por mês fechado.", "Retorno da classe = só a parte com preço diário (coluna **Medido**)."],
}

export const atribuicaoSemMesFixture: AtribuicaoDisponivel = {
  ...atribuicaoFixture,
  resumo: null,
  info: "Esta análise não está disponível no momento.",
  grafico: [],
  acumulado: [],
  avisos: ["Nenhum mês completo."],
}

export const atribuicaoIndisponivelFixture: AtribuicaoInvest = {
  disponivel: false,
  texto: "Esta análise não está disponível no momento.",
  avisos: ["Atribuição indisponível: sem meta de alocação."],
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
    { ativo: "AAAA3", total: 30, pct: 60, media: 15, pagos: "2/2" },
    { ativo: "BBBB4", total: 10, pct: 20, media: 5, pagos: "2/2" },
    { ativo: "CCCC11", total: 10, pct: 20, media: 5, pagos: "1/2" },
  ],
  rotulo_media: "Média por ano", legenda: "Todo o histórico · 3 ativo(s) · total R$ 50,00.", avisos: [],
}

/** Troca o `fetch`: cada rota (último trecho do caminho) devolve o corpo dado (ou o status, se for número). */
export function mockarApi(corpos: Record<string, unknown>, status: Record<string, number> = {}) {
  vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
    const nome = new URL(entrada).pathname.split("/").pop() ?? ""
    if (status[nome]) return new Response(JSON.stringify({ detail: "Carteira indisponível." }), { status: status[nome] })
    if (!(nome in corpos)) return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
    return new Response(JSON.stringify(corpos[nome]), { status: 200 })
  }))
}
