import type { Analises, Base, Conciliacao, Dashboard, Extratos, Tabelas } from "@/telas/controle_financeiro/tipos"

export { mockarApi } from "./cnpj"

// Dados 100% sintéticos (repositório público).
const MESES = ["Dez", "Nov", "Out", "Set", "Ago", "Jul", "Jun", "Mai", "Abr", "Mar", "Fev", "Jan"]

export const baseFixture: Base = {
  opcoes_mes: MESES.map((m, i) => ({ ano: 2026, mes: 12 - i, rotulo: `${m}/2026` })),
  mes_padrao: { ano: 2026, mes: 12 },
  secoes: [
    { id: "dashboard", rotulo: "📊 Dashboard", disponivel: true },
    { id: "analises", rotulo: "📈 Análises", disponivel: true },
    { id: "tabelas", rotulo: "🧾 Tabelas", disponivel: true },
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

export const tabelasSintetica: Tabelas = {
  filtros: { tipo: "Todos", categoria: "Todas", ano: 2026, mes: null, dia: null, texto: "", incluir_fatura: false },
  opcoes: { categorias: ["Aluguel", "Aporte", "Mercado", "Salário"], anos: [2026, 2025], dias: [] },
  kpis: { total_filtrado: { valor: 14700.5, quantidade: 4 }, entradas: 10000, saidas: 3200.5, investimentos: 1500 },
  linhas: [
    { id: "l1", data: "2026-12-05", descricao: "Salário exemplo", categoria: "Salário", tipo: "entrada", tom: "positivo", valor: 10000, conta: "Conta A" },
    { id: "l2", data: "2026-12-04", descricao: "Aluguel exemplo com uma descrição bem longa que a tela corta por CSS", categoria: "Aluguel", tipo: "saída", tom: "negativo", valor: -3200.5, conta: "Conta A" },
    { id: "l3", data: "2026-12-03", descricao: "Aporte exemplo", categoria: "Aporte", tipo: "investimento", tom: "info", valor: 1500, conta: "Conta A" },
    { id: "l4", data: null, descricao: "Transferência exemplo", categoria: "Transferência", tipo: "Transferência", tom: "neutro", valor: null, conta: "Conta B" },
  ],
  total: 4,
  limite: 200,
  meta: { fonte_rotulo: "Modo mock", fonte_tom: "alerta" as const },
  avisos: [],
}

export const conciliacaoSintetica: Conciliacao = {
  pares: [
    { valor: 250, conta: "Conta A", dias: 1,
      manual: { data: "2026-12-03", descricao: "Mercado manual exemplo" },
      importado: { data: "2026-12-04", descricao: "MERCADO EXTRATO EXEMPLO" } },
    { valor: 99.9, conta: null, dias: 0,
      manual: { data: "2026-12-10", descricao: "Farmácia manual exemplo" },
      importado: { data: null, descricao: null } },
  ],
  total: 349.9,
  tolerancia_dias: 3,
  meta: { fonte_rotulo: "Modo mock", fonte_tom: "alerta" as const },
  avisos: [],
}

export const extratosSintetica: Extratos = {
  disponivel: true,
  aviso: null,
  filtros: { status: "Todos", banco: "Todos", direcao: "Todos", categoria: "Todas" },
  opcoes: { bancos: ["Banco A", "Banco B"], direcoes: ["entrada", "saida"], categorias: ["Mercado", "Moradia", "Pendente"] },
  linhas: [
    { id: "e1", data: "2026-12-02", banco: "Banco A", descricao: "PAGAMENTO EXEMPLO 1", direcao: "saida", categoria: "Moradia", status: "confirmada", valor: -50 },
    { id: "e2", data: "2026-12-01", banco: "Banco B", descricao: "DEPÓSITO EXEMPLO 2", direcao: "entrada", categoria: "Pendente", status: "pendente", valor: 120.75 },
    { id: "e3", data: null, banco: null, descricao: null, direcao: null, categoria: "Pendente", status: null, valor: null },
  ],
  total: 3,
  limite: 400,
}

/** Sem conciliação por padrão no teste de Tela: os três corpos da aba Tabelas. */
export const corposTabelas = {
  tabelas: tabelasSintetica,
  conciliacao: { ...conciliacaoSintetica, pares: [], total: 0 },
  extratos: extratosSintetica,
}
