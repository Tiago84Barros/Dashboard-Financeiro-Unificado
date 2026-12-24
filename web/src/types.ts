// Espelha api/dashboard_payload.py::montar_dashboard. A API manda números crus;
// a formatação pt-BR é só do front (lib/format.ts). Sem regra financeira aqui.

export type Tom = "positivo" | "alerta" | "negativo" | "info" | "texto" | "neutro" | "invest"

export interface Kpis {
  patrimonio_investido: { valor: number | null; num_ativos: number }
  saldo_mes: { valor: number; status: string | null; rotulo_status: string; tom: Tom }
  taxa_poupanca: {
    valor: number | null; meta: number; sobra: number; aportes: number | null
    no_teto: boolean; rotulo_status: string; tom: Tom
  }
  rentabilidade: { valor: number | null; tom: Tom }
  proventos: { mes: number | null; ano: number | null }
}

export interface PontoHistorico {
  rotulo: string; ano: number; mes: number
  receitas: number; despesas: number; investimentos: number
}
export interface Categoria { nome: string; gasto: number; pct: number }
export interface AnoAno { ano: number; receitas: number; despesas: number; investimentos: number }
export interface Classe { nome: string; valor: number; pct: number; cor: string | null }
export interface Posicao {
  rotulo: string; ticker: string; classe: string; valor: number; pct: number; cor: string | null
}
export interface PontoEvolucao { rotulo: string | null; mercado: number; investido: number | null }

export interface RaioX {
  metricas: {
    rentabilidade: number | null; pct_exterior: number; valor_exterior: number
    n_efetivo: number; top5_pct: number
    maior_posicao: { rotulo: string; pct: number } | null
  }
  classes: Classe[]
  br_ext: { brasil: number; exterior: number }
  top_posicoes: Posicao[]
  evolucao: PontoEvolucao[]
}

export interface Dashboard {
  meta: {
    periodo: string; data_source: string; fonte_rotulo: string; fonte_tom: Tom
    parcial_ate: string | null; tem_caixa: boolean; tem_carteira: boolean
  }
  kpis: Kpis
  leitura_mes: string | null
  alertas_open_finance: string[]
  historico_6m: PontoHistorico[]
  categorias_ano: { ano: number; itens: Categoria[] }
  ano_a_ano: AnoAno[]
  raio_x: RaioX
  avisos: string[]
}
