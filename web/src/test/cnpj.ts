import { vi } from "vitest"
import type { Balanco, Base, Dre, Impostos, Lancamentos, OpcoesCnpj, Previstos, VisaoGeral } from "@/telas/controle_cnpj/tipos"

// Dados 100% sintéticos (repositório público): empresa, CNPJ e valores inventados.
export const baseFixture: Base = {
  empresa: { razao_social: "Empresa Exemplo Ltda", cnpj: "11222333000181", cnpj_formatado: "11.222.333/0001-81", anexo_simples: "III" },
  n_lancamentos: 3,
  periodos: [
    { ano: 2026, mes: 12, rotulo: "Dezembro/2026" },
    { ano: 2026, mes: 11, rotulo: "Novembro/2026" },
    { ano: 2026, mes: 10, rotulo: "Outubro/2026" },
  ],
  mensagem_sem_lancamentos: null,
  avisos: [],
}

export const visaoGeralFixture: VisaoGeral = {
  periodo_rotulo: "Janeiro–Dezembro/2026",
  kpis: { receita_bruta_ano: 120000, resultado_ano: 30000, margem: 0.25, saldo: 45000.5, sem_categoria_n: 2, sem_categoria_total: 800 },
  kpis_tom: { resultado_ano: "positivo", sem_categoria: "negativo" },
  nota_sem_categoria: "Movimento sem categoria fica fora da DRE até ser classificado.",
  serie: [
    { ano: 2026, mes: 11, rotulo: "Nov", entradas: 10000, saidas: 7000, resultado: 3000 },
    { ano: 2026, mes: 12, rotulo: "Dez", entradas: 12000, saidas: 8000, resultado: 4000 },
  ],
  conferencia: { tom: "positivo", texto: "Conferência: o saldo do app fecha com o do banco.", data: "2026-12-01", saldo_banco: 45000.5, saldo_app: 45000.5, diferenca: 0 },
  avisos: [],
}

export const lancamentosFixture: Lancamentos = {
  linhas: [
    { id: 1, data: "2026-12-03", descricao: "Cliente Alfa", categoria_rotulo: "Receita de serviços", categoria: "receita_servicos", valor: 5000, situacao: "pago", origem: "extrato" },
    { id: 2, data: "2026-12-05", descricao: "Fornecedor Beta", categoria_rotulo: "Sem categoria", categoria: null, valor: -300.25, situacao: "pago", origem: "manual" },
  ],
  resumo_filtro: null,
  mensagem_vazio: null,
  pendentes_n: 1,
  pendentes: [{ id: 2, data: "2026-12-05", descricao: "Fornecedor Beta", valor: -300.25 }],
  categorias_opcoes: [
    { codigo: "-", nome: "Sem categoria" },
    { codigo: "receita_servicos", nome: "Receita de serviços" },
    { codigo: "aluguel", nome: "Aluguel" },
  ],
  avisos: [],
}

export const previstosFixture: Previstos = {
  vazio: false, mensagem_vazio: null, tem_projecao: true,
  kpis: { vencidos_n: 1, vencidos_total: 900, a_pagar_30d: 1500, a_receber_30d: 4000, saldo_hoje: 10000, saldo_90d: 12600 },
  kpis_tom: { vencidos: "negativo", saldo_90d: "positivo" },
  linhas: [
    { id: 10, vencimento: "2026-12-01", descricao: "Aluguel (1/3)", categoria_rotulo: "Aluguel", valor: -900, situacao: "vencido", vencido: true, saldo_apos: 9100 },
    { id: 11, vencimento: "2026-12-20", descricao: "Cliente Gama", categoria_rotulo: "Receita de serviços", valor: 4000, situacao: "a vencer", vencido: false, saldo_apos: 13100 },
  ],
  para_baixa: [
    { id: 10, vencimento: "2026-12-01", descricao: "Aluguel", valor: -900 },
    { id: 11, vencimento: "2026-12-20", descricao: "Cliente Gama", valor: 4000 },
    { id: 12, vencimento: "2027-06-01", descricao: "Fornecedor Beta", valor: -250.5 },
  ],
  data_padrao: "2026-12-14",
  avisos: [],
}

export const dreFixture: Dre = {
  linhas: [
    { chave: "receita_bruta", rotulo: "Receita bruta", valor: 10000, tipo: "total" },
    { chave: "receita_servicos", rotulo: "Receita de serviços", valor: 10000, tipo: "categoria" },
    { chave: "resultado", rotulo: "= Resultado do período", valor: 2500, tipo: "total" },
  ],
  fora_do_resultado: [{ rotulo: "Aporte dos sócios", valor: 5000 }],
  nota_fora_do_resultado: "Mexem no caixa, não no lucro.",
  margem: 0.25,
  nota_regime: "Margem do período: 25,0% da receita bruta. Regime de caixa.",
  sem_categoria_n: 1, sem_categoria_total: 300.25,
  aviso_sem_categoria: "1 lançamento(s) sem categoria ficaram fora desta DRE.",
  avisos: [],
}

export const balancoFixture: Balanco = {
  data: "2026-12-08",
  datas: [{ valor: "2026-12-08", rotulo: "Hoje (08/12/2026)" }, { valor: "2026-11-30", rotulo: "Fim de Novembro/2026" }],
  balanco: {
    total_ativo: 20000, total_passivo: 5000, total_pl: 15000, total_passivo_mais_pl: 20000,
    ativo: [{ nome: "Caixa", valor: 20000 }],
    passivo: [{ nome: "Contas a pagar", valor: 5000 }],
    patrimonio_liquido: [{ nome: "Capital e lucros", valor: 15000 }],
    contas_em_aberto: true,
  },
  balanco_tom: "positivo",
  notas: ["Balanço gerencial, montado com o que o app tem."],
  avisos: [],
}

export const impostosFixture: Impostos = {
  periodo_rotulo: "Dezembro/2026",
  kpis: { receita_mes: 12000, rbt12: 100000, rbt12_proporcional: false, rbt12_detalhe: "12 meses anteriores", aliquota_efetiva: 0.0603, anexo_aplicado: "III", faixa: 2, das_estimado: 723.6, vencimento_rotulo: "Janeiro/2027" },
  empresa_anexo: "III",
  aviso_estimativa: null,
  fator_r: 0.3,
  nota_fator_r: "Fator R: 30,0% (folha de 12 meses ÷ RBT12).",
  das_pago: null, das_diferenca: null, nota_das_pago: null,
  nota_estimativa: "Estimativa. O valor oficial é o do PGDAS-D.",
  avisos: [],
}

export const opcoesFixture: OpcoesCnpj = {
  categorias: [
    { codigo: "receita_servicos", nome: "Receita de serviços", grupo: "receita" },
    { codigo: "aluguel", nome: "Aluguel", grupo: "despesa_operacional" },
    { codigo: "custom_teste", nome: "Comissões Teste", grupo: "despesa_operacional" },
  ],
  grupos: [
    { valor: "receita", rotulo: "Receita", efeito: "soma na receita bruta" },
    { valor: "despesa_operacional", rotulo: "Despesa operacional", efeito: "reduz o resultado" },
  ],
  grupo_padrao: "despesa_operacional",
  proprias: [{ codigo: "custom_teste", nome: "Comissões Teste", grupo_rotulo: "Despesa operacional", usos: 0 }],
  manuais: [{ id: 7, data: "2026-12-03", descricao: "LOJA TESTE", valor: -120 }],
  anexos: [{ valor: "III", rotulo: "Anexo III" }, { valor: "V", rotulo: "Anexo V" }],
  empresa: { cnpj: "", razao_social: "Empresa Exemplo Ltda", anexo: "III" },
  max_repeticoes: 60,
  max_pendentes: 40,
  valor_maximo: 1e9,
  data_padrao: "2026-12-14",
}

/** Troca o `fetch`: cada rota (último trecho do caminho) devolve o corpo dado; devolve as URLs chamadas. */
export function mockarApi(dados: Record<string, unknown>) {
  const chamadas: URL[] = []
  vi.stubGlobal("fetch", vi.fn(async (entrada: string) => {
    const url = new URL(entrada)
    chamadas.push(url)
    const nome = url.pathname.split("/").pop() ?? ""
    // As abas do CNPJ que gravam leem também as opções do formulário. O padrão vale só para a
    // rota do CNPJ: este mock é compartilhado e outra tela tem a sua própria rota "opcoes".
    const corpos = url.pathname.endsWith("/controle-cnpj/opcoes") ? { opcoes: opcoesFixture, ...dados } : dados
    if (!(nome in corpos)) return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
    return new Response(JSON.stringify(corpos[nome]), { status: 200 })
  }))
  return {
    chamadas,
    /** Parâmetros da última chamada à rota. */
    ultima: (nome: string) => [...chamadas].reverse().find((u) => u.pathname.endsWith(`/${nome}`)),
  }
}
