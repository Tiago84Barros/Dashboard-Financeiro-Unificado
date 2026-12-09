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
