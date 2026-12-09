import type { Analises, Base, Dashboard } from "@/telas/controle_financeiro/tipos"

export { mockarApi } from "./cnpj"

// Dados 100% sintéticos (repositório público).
const MESES = ["Dez", "Nov", "Out", "Set", "Ago", "Jul", "Jun", "Mai", "Abr", "Mar", "Fev", "Jan"]

export const baseFixture: Base = {
  opcoes_mes: MESES.map((m, i) => ({ ano: 2026, mes: 12 - i, rotulo: `${m}/2026` })),
  mes_padrao: { ano: 2026, mes: 12 },
  secoes: [
    { id: "dashboard", rotulo: "📊 Dashboard", disponivel: true },
    { id: "analises", rotulo: "📈 Análises", disponivel: true },
    { id: "tabelas", rotulo: "📋 Tabelas", disponivel: false },
    { id: "a_pagar_e_receber", rotulo: "📅 A pagar e receber", disponivel: false },
    { id: "cartao_credito", rotulo: "💳 Cartão de Crédito", disponivel: false },
    { id: "ipca_pessoal", rotulo: "📉 IPCA Pessoal", disponivel: false },
    { id: "ipca_pessoal_v2", rotulo: "📉 IPCA Pessoal v2", disponivel: false },
  ],
  avisos: [],
}

export const dashboardFixture: Dashboard = {
  meta: { fonte_rotulo: "Dados reais", fonte_tom: "positivo", aviso_periodo: null },
  kpis: {
    renda: { valor: 10000, descricao: "Receitas liquidadas no mês." },
    despesas: { valor: 6000.5, descricao: "Despesas liquidadas no mês." },
    saldo: { valor: 4000, status: "superavit", tom: "positivo", descricao: "Receitas − despesas; aportes não são despesas." },
    comprometido: { valor: 60, tom: "alerta", descricao: "Despesas sobre a renda do mês." },
  },
  categorias: {
    mostrar_pct_renda: true,
    itens: [
      { nome: "Moradia", gasto: 3000, pct_renda: 30 },
      { nome: "Mercado", gasto: 1500.25, pct_renda: 15.0025 },
    ],
  },
  historico_6m: [
    { ano: 2026, mes: 11, rotulo: "Nov/26", receitas: 9000, despesas: 5000, investimentos: 1000 },
    { ano: 2026, mes: 12, rotulo: "Dez/26", receitas: 10000, despesas: 6000.5, investimentos: 1200 },
  ],
  lancamentos: {
    linhas: [
      { id: 1, data: "2026-12-05", descricao: "Salário exemplo", categoria: "Renda", tipo: "entrada", tom: "positivo", valor: 10000, conta: "Conta A" },
      { id: 2, data: "2026-12-04", descricao: "Aluguel exemplo", categoria: "Moradia", tipo: "saída", tom: "negativo", valor: -3000, conta: "Conta A" },
      { id: 3, data: "2026-12-03", descricao: "Aporte exemplo", categoria: "Investimentos", tipo: "investimento", tom: "info", valor: 1200, conta: "Conta A" },
      { id: 4, data: "2026-12-02", descricao: "Transferência exemplo", categoria: "Transferência", tipo: "Transferência", tom: "neutro", valor: 500, conta: "Conta B" },
    ],
    total: 4,
    limite: 30,
  },
  avisos: [],
}

export const analisesSintetica: Analises = {
  meta: { fonte_rotulo: "Dados reais", fonte_tom: "positivo" },
  kpis: {
    poupanca: {
      valor: 20, tom: "alerta",
      descricao: "(Sobra do mês R$ 600,00 + aportes R$ 400,00) / renda, com teto na renda · meta de referência: 30%.",
    },
    despesa_dia: { valor: 200.02, descricao: "Baseado em 30 dias · 12 lançamentos" },
    maior_categoria: { nome: "Moradia", valor: 3000, descricao: "R$ 3.000,00 (75% do orçamento)", tom: "alerta" },
    saldo: { valor: 4000, status: "superavit", tom: "positivo", descricao: "Receitas − despesas no período; aportes não reduzem este saldo." },
  },
  categorias_ano: {
    ano: 2026,
    anos_disponiveis: [2026, 2025],
    indisponivel: false,
    itens: [
      { nome: "Moradia", gasto: 36000, pct_total: 60 },
      { nome: "Mercado", gasto: 18000.5, pct_total: 30.0008 },
      { nome: "Lazer", gasto: 6000, pct_total: 9.9992 },
    ],
    grafico: [
      { nome: "Moradia", gasto: 36000 },
      { nome: "Mercado", gasto: 18000.5 },
      { nome: "Outros", gasto: 6000 },
    ],
  },
  comparativo: {
    anos: [
      { ano: 2025, receitas: 100000, investimentos: 10000, despesas: 70000 },
      { ano: 2026, receitas: 120000, investimentos: 15000.5, despesas: 80000 },
    ],
    aviso: null,
  },
  cartao: {
    ano: 2026,
    anos_disponiveis: [2026, 2025],
    indisponivel: false,
    meses: [
      { mes: 1, rotulo: "01/2026", total: 1500 },
      { mes: 2, rotulo: "02/2026", total: 0 },
      { mes: 3, rotulo: "03/2026", total: 2300.75 },
    ],
  },
  patrimonio: [
    { ano: 2025, investido: 10000, acumulado: 10000 },
    { ano: 2026, investido: 15000.5, acumulado: 25000.5 },
  ],
  avisos: [],
}
