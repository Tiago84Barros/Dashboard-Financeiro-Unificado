import { vi } from "vitest"
import type { BaseInvest, DashboardInvest } from "@/telas/investimentos/tipos"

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
  nota: "Cenário macroeconômico, dependências e correlação ainda estão no Streamlit.",
  avisos: [],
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
