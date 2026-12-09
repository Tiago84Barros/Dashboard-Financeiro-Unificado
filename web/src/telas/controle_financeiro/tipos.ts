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
  valor: number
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
  historico_6m: { ano: number; mes: number; rotulo: string; receitas: number; despesas: number; investimentos: number }[]
  lancamentos: { linhas: Lancamento[]; total: number; limite: number }
  avisos: string[]
}
