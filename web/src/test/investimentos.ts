import { vi } from "vitest"
import type { BaseInvest, CorrelacaoDados, DashboardInvest, DependenciasInvest, MacroInvest } from "@/telas/investimentos/tipos"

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
    { id: "historico", rotulo: "📈 Histórico", disponivel: false },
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

/** Troca o `fetch`: cada rota (último trecho do caminho) devolve o corpo dado (ou o status, se for número). */
export function mockarApi(corpos: Record<string, unknown>, status: Record<string, number> = {}) {
  vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
    const nome = new URL(entrada).pathname.split("/").pop() ?? ""
    if (status[nome]) return new Response(JSON.stringify({ detail: "Carteira indisponível." }), { status: status[nome] })
    if (!(nome in corpos)) return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
    return new Response(JSON.stringify(corpos[nome]), { status: 200 })
  }))
}
