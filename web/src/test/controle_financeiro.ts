import type {
  Analises, Base, Cartao, Conciliacao, Dashboard, Extratos, IpcaPessoalV2, OpcoesCartao, OpcoesExtrato, OpcoesLancamento, RetrospectivaIpca, Tabelas,
} from "@/telas/controle_financeiro/tipos"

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
    { id: "cartao_credito", rotulo: "💳 Cartão de Crédito", disponivel: true },
    { id: "ipca_pessoal_v2", rotulo: "🧺 Inflação pessoal", disponivel: true },
    { id: "casa_financiada", rotulo: "🏠 Casa financiada", disponivel: true },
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
  historico_12m: [
    { ano: 2026, mes: 11, rotulo: "Nov/26", receitas: 9000, despesas: 5000, investimentos: 1000 },
    { ano: 2026, mes: 12, rotulo: "Dez/26", receitas: 10000, despesas: 6000.5, investimentos: 1200 },
  ],
  lancamentos: {
    linhas: [
      { id: 1, data: "2026-12-05", descricao: "Salário exemplo", categoria: "Renda", tipo: "entrada", tom: "positivo", valor: 10000, conta: "Conta A", categoria_id: "c-sal", conta_id: "k-a", origem: "Banco", editavel: true },
      { id: 2, data: "2026-12-04", descricao: "Aluguel exemplo", categoria: "Moradia", tipo: "saída", tom: "negativo", valor: -3000, conta: "Conta A", categoria_id: "c-alu", conta_id: "k-a", origem: "Manual", editavel: true },
      { id: 3, data: "2026-12-03", descricao: "Aporte exemplo", categoria: "Investimentos", tipo: "investimento", tom: "info", valor: 1200, conta: "Conta A", origem: "Manual", editavel: true },
      { id: 4, data: "2026-12-02", descricao: "Transferência exemplo", categoria: "Transferência", tipo: "Transferência", tom: "neutro", valor: 500, conta: "Conta B", origem: "Extrato", editavel: true },
      { id: 5, data: "2026-12-01", descricao: "Estorno exemplo", categoria: "Outros", tipo: "entrada", tom: "positivo", valor: 40, conta: "Cartão exemplo", origem: "Banco", editavel: false },
    ],
    total: 5,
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
    media: 1266.92,
  },
  renda_12m: {
    meses: [
      { ano: 2026, mes: 10, rotulo: "Out/26", valor: 9000 },
      { ano: 2026, mes: 11, rotulo: "Nov/26", valor: null },
      { ano: 2026, mes: 12, rotulo: "Dez/26", valor: 10000.5 },
    ],
    media: 9500.25,
    indisponivel: false,
    descricao: "Entradas liquidadas do mês. A linha tracejada é a média dos meses mostrados.",
  },
  investimentos_12m: {
    meses: [
      { ano: 2026, mes: 10, rotulo: "Out/26", valor: 0 },
      { ano: 2026, mes: 11, rotulo: "Nov/26", valor: null },
      { ano: 2026, mes: 12, rotulo: "Dez/26", valor: 1500.5 },
    ],
    media: 750.25,
    indisponivel: false,
    descricao: "Dinheiro enviado para investimentos no mês. A linha tracejada é a média dos meses mostrados.",
  },
  despesa_12m: {
    meses: [
      { ano: 2026, mes: 9, rotulo: "Set/26", valor: 0 },
      { ano: 2026, mes: 10, rotulo: "Out/26", valor: 4500 },
      { ano: 2026, mes: 11, rotulo: "Nov/26", valor: null },
      { ano: 2026, mes: 12, rotulo: "Dez/26", valor: 7515.75 },
    ],
    media: 4005.25,
    indisponivel: false,
    descricao: "Despesas liquidadas do mês. A linha tracejada é a média dos meses mostrados.",
  },
  despesa_dia_12m: {
    meses: [
      { ano: 2026, mes: 10, rotulo: "Out/26", valor: 150 },
      { ano: 2026, mes: 11, rotulo: "Nov/26", valor: null },
      { ano: 2026, mes: 12, rotulo: "Dez/26", valor: 250.5 },
    ],
    media: 200.25,
    indisponivel: false,
    descricao: "Despesa liquidada do mês dividida por 30 dias. A linha tracejada é a média dos meses mostrados.",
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
    { id: "e1", data: "2026-12-02", banco: "Banco A", descricao: "PAGAMENTO EXEMPLO 1", direcao: "saida", categoria: "Moradia", categoria_id: "x-mor", status: "confirmada", valor: -50 },
    { id: "e2", data: "2026-12-01", banco: "Banco B", descricao: "DEPÓSITO EXEMPLO 2", direcao: "entrada", categoria: "Pendente", categoria_id: null, status: "pendente", valor: 120.75 },
    { id: "e3", data: null, banco: null, descricao: null, direcao: null, categoria: "Pendente", status: null, valor: null },
  ],
  total: 3,
  limite: 400,
}

const CATEGORIAS_CARTAO = ["Mercado", "Restaurante", "Transporte", "Saúde", "Lazer", "Casa", "Educação", "Viagem", "Outros itens"]

export const cartaoSintetica: Cartao = {
  meta: { fonte_rotulo: "Modo mock", fonte_tom: "alerta" },
  vazio: false,
  a_revisar: 0,
  a_revisar_linhas: [],
  filtros: { ano: 2026, mes: 12, final: "Todos", categoria: "Todas", tipo: "Todos", texto: "", parceladas: false, valor_minimo: 0 },
  padroes: { ano: 2026, mes: 12 },
  opcoes: {
    anos: [2026, 2025],
    finais: ["1111", "2222"],
    categorias: CATEGORIAS_CARTAO,
    tipos: ["Todos", "compra", "tarifa", "estorno", "pagamento", "ajuste"],
    meses: Array.from({ length: 12 }, (_, i) => ({ valor: i + 1, rotulo: `${String(i + 1).padStart(2, "0")} - Mês ${i + 1}` })),
  },
  sem_resultado: false,
  kpis: {
    total_compras: { valor: 3200.5, descricao: "12 compra(s) no filtro.", tom: "negativo" },
    total_liquido: { valor: 2900, descricao: "Compras + tarifas - estornos - pagamentos.", tom: "negativo" },
    ticket_medio: { valor: 266.71, descricao: "Exclui pagamentos, estornos e tarifas.", tom: "info" },
    maior_compra: { valor: 900, descricao: "LOJA EXEMPLO ELETRO", tom: "alerta", estabelecimento: "LOJA EXEMPLO ELETRO" },
    parceladas: { valor: 1200.25, descricao: "3 lançamento(s) parcelado(s).", tom: "info" },
    tarifas: { valor: 45.9, descricao: "Anuidade, IOF, juros, multa e tarifas.", tom: "alerta" },
    estornos: { valor: 80, descricao: "Créditos abatidos na fatura.", tom: "positivo" },
    categoria_dominante: { valor: "Mercado", descricao: "31.2% das compras reais.", tom: "info" },
  },
  categorias: CATEGORIAS_CARTAO.map((categoria, i) => ({
    categoria, total: 1000 - i * 100, transacoes: 9 - i, ticket_medio: 100 + i, pct: 30 - i * 3,
    media_12m: [800, 1000, 0][i] ?? null, dif_pct: [25, -10][i] ?? null,
  })),
  estabelecimentos: [
    { estabelecimento: "LOJA EXEMPLO ELETRO", categoria: "Casa", total: 900, transacoes: 1, maior: 900, pct: 28.1, recorrencia: "—", meses_recorrentes: 0 },
    { estabelecimento: "MERCADO EXEMPLO", categoria: "Mercado", total: 640.5, transacoes: 4, maior: 200, pct: 20, recorrencia: "Recorrente", meses_recorrentes: 3 },
    { estabelecimento: "APP EXEMPLO TRANSPORTE", categoria: "Transporte", total: 300, transacoes: 6, maior: 80, pct: 9.4, recorrencia: "Possível", meses_recorrentes: 2 },
  ],
  parcelas: {
    linhas: [
      { estabelecimento: "LOJA EXEMPLO ELETRO", categoria: "Casa", final: "1111", parcela_atual: 3, total_parcelas: 10, valor_mes: 90, restantes: 7, pendente: 630 },
      { estabelecimento: "CURSO EXEMPLO", categoria: "Educação", final: "2222", parcela_atual: 1, total_parcelas: 4, valor_mes: 150.5, restantes: 3, pendente: 451.5 },
    ],
    grafico: [
      { estabelecimento: "LOJA EXEMPLO ELETRO", pendente: 630 },
      { estabelecimento: "CURSO EXEMPLO", pendente: 451.5 },
    ],
    projecao: [
      { mes: "Jan/2027", ano_mes: "2027-01", valor: 240.5, parcelas: 2 },
      { mes: "Fev/2027", ano_mes: "2027-02", valor: 240.5, parcelas: 2 },
    ],
  },
  fora_do_consumo: {
    por_tipo: [{ tipo: "Estorno", total: 80 }, { tipo: "Tarifa", total: 45.9 }],
    linhas: [
      { data: "2026-12-03", tipo: "Tarifa", descricao: "ANUIDADE EXEMPLO", categoria: "Tarifas", valor: 45.9 },
      { data: "2026-12-05", tipo: "Estorno", descricao: "ESTORNO EXEMPLO", categoria: "Casa", valor: 80 },
      { data: null, tipo: "Ajuste", descricao: "AJUSTE EXEMPLO", categoria: "Outros", valor: null },
    ],
  },
  evolucao: [
    { ano_mes: "2026-11", rotulo: "Nov/2026", total: 2800 },
    { ano_mes: "2026-12", rotulo: "Dez/2026", total: 3200.5 },
  ],
  lancamentos: {
    linhas: [
      { id: 11, vencimento: "2026-12-10", compra: "2026-11-28", final: "1111", tipo: "Compra", descricao: "MERCADO EXEMPLO", categoria: "Mercado", parcela: "", recorrencia: "Recorrente", valor_fatura: 200, origem: "fatura",
        edicao: { descricao: "MERCADO EXEMPLO", categoria_id: "c1", conta_id: "k1", conta: "Cartão Teste", valor: 200, parcela_atual: 1, parcela_total: 1, status: "settled" } },
      { id: 12, vencimento: "2026-12-10", compra: "2026-12-02", final: "2222", tipo: "Estorno", descricao: "ESTORNO EXEMPLO", categoria: "Casa", parcela: "", recorrencia: "—", valor_fatura: -80, origem: "fatura",
        edicao: { descricao: "ESTORNO EXEMPLO", categoria_id: "c2", conta_id: "k1", conta: "Cartão Teste", valor: 80, parcela_atual: 1, parcela_total: 1, status: "settled" } },
      { id: 13, vencimento: null, compra: null, final: "1111", tipo: "Compra", descricao: "LOJA EXEMPLO ELETRO", categoria: "Casa", parcela: "3/10", recorrencia: "—", valor_fatura: null, origem: "manual",
        edicao: { descricao: "LOJA EXEMPLO ELETRO", categoria_id: null, conta_id: null, conta: "Sem cartão", valor: null, parcela_atual: 3, parcela_total: 10, status: "pending" } },
    ],
    total: 3,
    limite: 500,
  },
  insights: [
    { tom: "alerta", texto: "Insight de alerta exemplo." },
    { tom: "positivo", texto: "Insight positivo exemplo." },
    { tom: "info", texto: "Insight informativo exemplo." },
  ],
  comparativo: {
    ano_mes: "2026-12", rotulo: "Dez/2026", total: 3200.5, compras_novas: 2500.5, parcelas_antigas: 700,
    anterior_ano_mes: "2026-11", anterior_rotulo: "Nov/2026", anterior: 2800, variacao_anterior_pct: 14.3,
    media: 2900, meses_media: 11, janela: 12, dif_media_pct: 10.4,
  },
  compromisso: { pendente: 1081.5, compras: 2 },
  avisos: [],
}

/** Sem conciliação por padrão no teste de Tela: os três corpos da aba Tabelas. */
export const corposTabelas = {
  tabelas: tabelasSintetica,
  conciliacao: { ...conciliacaoSintetica, pares: [], total: 0 },
  extratos: extratosSintetica,
}

const preregistro = {
  mes_base: "2021-12", area: "Brasil", convencoes_candidatas: ["peso_mes_t", "peso_mes_t_1", "deriva"],
  janela_calibracao: ["2022-01", "2022-12"], janela_teste: ["2023-01", "2024-12"], tolerancia_pp: "0.01",
}

export const ipcaOkSintetica: IpcaPessoalV2 = {
  meta: { fonte_rotulo: "Dados de demonstração", fonte_tom: "alerta" },
  estado: "ok", mensagem: null,
  aviso_beta: "⚠️ **Validação pendente.** Texto de teste do aviso.",
  explicacao: "**Como os números são calculados**\n\n1. **IPCA oficial** — índice geral.\n2. **Sua cesta** — pesos pessoais.\n\n**Limitações conhecidas**\n- **Viés** — tende a superestimar.",
  preregistro, ultimo_ibge: "2022-02-01",
  cesta: { base: "2021-12-01", valid_from: "2022-01-01", criada_em: "2021-12-31T00:00:00+00:00", n_subitens: 2 },
  janela: { inicio: "2022-01-01", fim: "2022-02-01" },
  kpis: { pessoal: { valor: 0.0462, tom: "info" }, oficial: { valor: 0.0302, tom: "info" }, diferenca: { valor: 0.016, tom: "alerta" } },
  serie: [{ competencia: "2022-01-01", pessoal: 0.02, oficial: 0.01 }, { competencia: "2022-02-01", pessoal: 0.0462, oficial: 0.0302 }],
  avisos: [],
}

export const ipcaSemCestaSintetica: IpcaPessoalV2 = {
  ...ipcaOkSintetica, estado: "sem_cesta", cesta: null, janela: null, kpis: null, serie: [],
  mensagem: { texto: "Nenhuma cesta criada ainda. Crie a sua no formulário abaixo.", tom: "info" },
}

/** Opções do lançamento manual e da edição (contas, categorias e textos sintéticos). */
export const opcoesLancamentoSintetica: OpcoesLancamento = {
  tipos: [
    { valor: "entrada", rotulo: "Entrada" },
    { valor: "saida", rotulo: "Saída" },
    { valor: "investimento", rotulo: "Investimento" },
  ],
  categorias: {
    entrada: { opcoes: [{ id: "c-sal", nome: "Salário" }], sem_banco: [] },
    saida: { opcoes: [{ id: "c-alu", nome: "Aluguel" }, { id: "c-mer", nome: "Mercado" }], sem_banco: ["Lazer"] },
    investimento: { opcoes: [{ id: "c-apo", nome: "Aporte" }], sem_banco: [] },
  },
  aviso_sem_banco: "Categorias sem cadastro no banco não aparecem na lista.",
  conta_padrao: { id: "k-a", nome: "Conta A", tipo: "checking" },
  aviso_sem_conta: null,
  aviso_cartao: "Compra no cartão de crédito entra pela fatura importada, não por aqui.",
  data_padrao: "2026-12-10",
  valor_maximo: 1e9,
  edicao: {
    tipos: ["entrada", "saída", "investimento", "transferência"],
    categorias: [
      { id: "c-sal", nome: "Salário", tipo: "income" },
      { id: "c-alu", nome: "Aluguel", tipo: "expense" },
      { id: "c-apo", nome: "Aporte", tipo: "investment" },
      { id: "c-tra", nome: "Transferência", tipo: "transfer" },
    ],
    contas: [
      { id: "k-a", nome: "Conta A", tipo: "checking" },
      { id: "k-b", nome: "Conta B", tipo: "savings" },
      { id: "k-c", nome: "Cartão Teste", tipo: "credit_card" },
    ],
  },
}

/** Opções da revisão de extrato: rótulos únicos (as duas "Outros" desambiguadas pelo tipo, como no Streamlit). */
export const opcoesExtratoSintetica: OpcoesExtrato = {
  disponivel: true,
  aviso: null,
  rotulo_pendente: "Pendente",
  categorias: [
    { id: "x-mer", rotulo: "Mercado" },
    { id: "x-mor", rotulo: "Moradia" },
    { id: "x-out-d", rotulo: "Outros (despesa)" },
    { id: "x-out-r", rotulo: "Outros (receita)" },
  ],
  direcoes: ["entrada", "saida"],
  status_revisaveis: ["pendente", "sugerida"],
  valor_maximo: 1_000_000_000,
}

/** Opções sintéticas do editor da fatura: ids e nomes inventados. */
export const opcoesCartaoSintetica: OpcoesCartao = {
  categorias: [{ id: "c1", nome: "Mercado" }, { id: "c2", nome: "Casa" }],
  cartoes: [{ id: "k1", nome: "Cartão Teste" }, { id: "k2", nome: "Cartão Teste 2" }],
  aviso_sem_cartao: null,
  status: ["pending", "settled"],
  rotulo_revisao: "A revisar",
  categorias_revisao: ["Casa", "Mercado"],
  valor_maximo: 1e9,
}

export const retrospectivaSintetica: RetrospectivaIpca = {
  estado: "ok",
  mensagem: null,
  aviso: "Simulação para trás (teste).",
  janela: { inicio: "2025-12-01", fim: "2026-11-01" },
  janela_gastos: { inicio: "2025-12-01", fim: "2026-12-01" },
  pessoal: 0.0511,
  oficial: 0.0482,
  diferenca: 0.0029,
  grupos: [
    { nome: "Grupo A teste", peso: 0.6, variacao: 0.075 },
    { nome: "Grupo B teste", peso: 0.4, variacao: 0.03 },
  ],
  serie: [
    { competencia: "2025-12-01", pessoal: 0.002, oficial: 0.001 },
    { competencia: "2026-01-01", pessoal: 0.0511, oficial: 0.0482 },
  ],
}
