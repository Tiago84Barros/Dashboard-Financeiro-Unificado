import type { Base, Dashboard } from "@/telas/controle_financeiro/tipos"

export { mockarApi } from "./cnpj"

// Dados 100% sintéticos (repositório público).
const MESES = ["Dez", "Nov", "Out", "Set", "Ago", "Jul", "Jun", "Mai", "Abr", "Mar", "Fev", "Jan"]

export const baseFixture: Base = {
  opcoes_mes: MESES.map((m, i) => ({ ano: 2026, mes: 12 - i, rotulo: `${m}/2026` })),
  mes_padrao: { ano: 2026, mes: 12 },
  secoes: [
    { id: "dashboard", rotulo: "📊 Dashboard", disponivel: true },
    { id: "analises", rotulo: "📈 Análises", disponivel: false },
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
