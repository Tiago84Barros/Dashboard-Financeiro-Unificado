import type { Dashboard } from "@/types"

// Dados 100% sintéticos (repositório público): nenhum número real do usuário.
export const dashboardFixture: Dashboard = {
  meta: {
    periodo: "Dez 2026", data_source: "real", fonte_rotulo: "Dados reais", fonte_tom: "positivo",
    parcial_ate: "2026-12-07", tem_caixa: true, tem_carteira: true,
  },
  kpis: {
    patrimonio_investido: { valor: 1000, num_ativos: 3 },
    saldo_mes: { valor: 4000, status: "superavit", rotulo_status: "positivo", tom: "positivo" },
    taxa_poupanca: {
      valor: 55, meta: 30, sobra: 4000, aportes: 1500, no_teto: false,
      rotulo_status: "atingida", tom: "positivo",
    },
    rentabilidade: { valor: 8.5, tom: "positivo" },
    proventos: { mes: 12.5, ano: 300 },
  },
  alertas_open_finance: [],
  leitura_mes: "As despesas ficaram abaixo das receitas: sobrou caixa no mês.",
  historico_6m: [7, 8, 9, 10, 11, 12].map((m) => ({
    rotulo: `${["Jul", "Ago", "Set", "Out", "Nov", "Dez"][m - 7]}/26`, ano: 2026, mes: m,
    receitas: 1000 * m, despesas: 400 * m, investimentos: 100 * m,
  })),
  categorias_ano: {
    ano: 2026,
    itens: [
      { nome: "Moradia", gasto: 300, pct: 75 },
      { nome: "Mercado", gasto: 100, pct: 25 },
    ],
  },
  ano_a_ano: [
    { ano: 2025, receitas: 90000, despesas: 50000, investimentos: 10000 },
    { ano: 2026, receitas: 100000, despesas: 60000, investimentos: 12000 },
  ],
  raio_x: {
    metricas: {
      rentabilidade: 8.5, pct_exterior: 20, valor_exterior: 200, n_efetivo: 2.3, top5_pct: 100,
      maior_posicao: { rotulo: "AAA3", pct: 60 },
    },
    classes: [
      { nome: "Ações", valor: 600, pct: 60, cor: "#4C9BE8" },
      { nome: "FIIs", valor: 200, pct: 20, cor: "#E84C9B" },
      { nome: "ETF Exterior", valor: 200, pct: 20, cor: "#F5A623" },
    ],
    br_ext: { brasil: 800, exterior: 200 },
    top_posicoes: [
      { rotulo: "AAA3", ticker: "AAA3", classe: "Ações", valor: 600, pct: 60, cor: "#4C9BE8" },
      { rotulo: "BBB11", ticker: "BBB11", classe: "FIIs", valor: 200, pct: 20, cor: "#E84C9B" },
      { rotulo: "VOO", ticker: "VOO", classe: "ETF Exterior", valor: 200, pct: 20, cor: "#F5A623" },
    ],
    evolucao: [
      { rotulo: "Jan/26", mercado: 900, investido: 800 },
      { rotulo: "Fev/26", mercado: 950, investido: 850 },
    ],
  },
  avisos: ["Fora do patrimônio por falta de câmbio válido: Conta X (sem câmbio)."],
}
