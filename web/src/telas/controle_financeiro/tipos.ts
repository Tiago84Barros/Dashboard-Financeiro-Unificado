// Espelha api/controle_financeiro_payload.py. Números crus e datas ISO; a
// formatação pt-BR é só do front (lib/format.ts). Sem regra financeira aqui.
import type { Tom } from "@/types"

export interface OpcaoMes { ano: number; mes: number; rotulo: string }
export interface Secao { id: string; rotulo: string; disponivel: boolean }

export interface Base {
  opcoes_mes: OpcaoMes[]
  mes_padrao: { ano: number; mes: number }
  secoes: Secao[]
  avisos: string[]
}

/** `neutro` existe só no tom do lançamento (transferência); fora do tipo global `Tom`. */
export type TomLancamento = Tom | "neutro"

export interface Lancamento {
  id: number | string
  data: string | null
  descricao: string
  categoria: string
  tipo: string
  tom: TomLancamento
  valor: number | null
  conta: string
}

export interface Dashboard {
  meta: { fonte_rotulo: string; fonte_tom: Tom; aviso_periodo: string | null }
  kpis: {
    renda: { valor: number | null; descricao: string }
    despesas: { valor: number | null; descricao: string }
    saldo: { valor: number | null; status: string | null; tom: Tom; descricao: string }
    comprometido: { valor: number | null; tom: Tom; descricao: string }
  }
  categorias: {
    mostrar_pct_renda: boolean
    itens: { nome: string; gasto: number; pct_renda: number | null }[]
  }
  historico_6m: { ano: number; mes: number; rotulo: string; receitas: number | null; despesas: number | null; investimentos: number | null }[]
  lancamentos: { linhas: Lancamento[]; total: number; limite: number }
  avisos: string[]
}

export interface ItemCategoriaAno { nome: string; gasto: number; pct_total: number | null }

export interface AnoComparativo {
  ano: number
  receitas: number | null
  investimentos: number | null
  despesas: number | null
}

export interface MesCartao { mes: number; rotulo: string; total: number }
export interface AnoPatrimonio { ano: number; investido: number; acumulado: number }

/** Status do saldo de caixa; `null` quando o aporte do mês é desconhecido. */
export type StatusSaldo = "deficit" | "aportes_excedem_sobra" | "superavit" | "equilibrio"

export interface Analises {
  meta: { fonte_rotulo: string; fonte_tom: Tom }
  kpis: {
    poupanca: { valor: number | null; tom: Tom; descricao: string }
    despesa_dia: { valor: number; descricao: string }
    maior_categoria: { nome: string | null; valor: number | null; descricao: string; tom: Tom }
    saldo: { valor: number; status: StatusSaldo | null; tom: Tom; descricao: string }
  }
  categorias_ano: {
    ano: number
    anos_disponiveis: number[]
    /** true só quando a leitura deste bloco falhou (vazio + indisponivel != "sem despesas"). */
    indisponivel: boolean
    itens: ItemCategoriaAno[]
    grafico: { nome: string; gasto: number }[]
  }
  comparativo: { anos: AnoComparativo[]; aviso: string | null }
  cartao: {
    ano: number
    anos_disponiveis: number[]
    /** true só quando a leitura do ano exibido falhou. */
    indisponivel: boolean
    meses: MesCartao[]
  }
  patrimonio: AnoPatrimonio[]
  avisos: string[]
}

export type TipoConsulta = "Todos" | "Receitas" | "Despesas" | "Investimentos"

export interface Tabelas {
  /** O que a API aplicou de fato (`null` = Todos): valor fora das opções já vem normalizado. */
  filtros: {
    tipo: TipoConsulta
    categoria: string
    ano: number | null
    mes: number | null
    dia: number | null
    texto: string
    incluir_fatura: boolean
  }
  opcoes: { categorias: string[]; anos: number[]; dias: number[] }
  kpis: {
    total_filtrado: { valor: number; quantidade: number }
    entradas: number
    saidas: number
    investimentos: number
  }
  /** No máximo `limite` linhas; `total` é a contagem do tipo antes do corte. */
  linhas: Lancamento[]
  total: number
  limite: number
  /** Procedência dos lançamentos: dado de demonstração vem rotulado, nunca como real. */
  meta: { fonte_rotulo: string; fonte_tom: Tom }
  avisos: string[]
}

export interface ParConciliacao {
  valor: number
  conta: string | null
  dias: number
  manual: { data: string | null; descricao: string | null }
  importado: { data: string | null; descricao: string | null }
}

export interface Conciliacao {
  pares: ParConciliacao[]
  /** Soma em R$ dos valores dos pares, não a contagem (a contagem é `pares.length`). */
  total: number
  tolerancia_dias: number
  meta: { fonte_rotulo: string; fonte_tom: Tom }
  avisos: string[]
}

export type StatusExtrato = "Todos" | "pendente" | "sugerida" | "confirmada"

export interface LinhaExtrato {
  id: number | string | null
  data: string | null
  banco: string | null
  descricao: string | null
  direcao: string | null
  categoria: string
  status: string | null
  valor: number | null
}

export interface Extratos {
  /** `false` quando o módulo de extratos não carrega: `aviso` explica e as listas vêm vazias. */
  disponivel: boolean
  aviso: string | null
  filtros: { status: StatusExtrato; banco: string; direcao: string; categoria: string }
  opcoes: { bancos: string[]; direcoes: string[]; categorias: string[] }
  linhas: LinhaExtrato[]
  /** No máximo `limite` (tamanho da leitura limitada): não é a contagem real de movimentos. */
  total: number
  limite: number
}
