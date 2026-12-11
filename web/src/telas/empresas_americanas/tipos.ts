import type { Tom } from "@/types"

/** Contrato de `/api/empresas-americanas/setores` (api/empresas_americanas_payload.py). */
export interface CardEmpresa { ticker: string; nome: string; tag: string; logo: string }

export interface GrupoSetor { titulo: string; classificado: boolean; total: number; cards: CardEmpresa[] }

export interface SetoresEua {
  titulo: string
  subtitulo: string
  nota: string
  metadados: { rotulo: string; valor: string }[]
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  busca: string
  nota_busca: string | null
  abrir: string | null
  nota_abrir: string | null
  total: number
  mostradas: number
  restantes: number
  limite: number
  pagina: number
  setores: GrupoSetor[]
}

/** Contrato de `/api/empresas-americanas/empresa?busca=` (botão Analisar). */
export interface Candidato { ticker: string; nome: string; rotulo: string }

export interface BuscaEmpresa {
  busca: string
  candidatos: Candidato[]
  abrir: string | null
  aviso: string | null
  vazio: string | null
  detalhes: string[]
}

/** Card de indicador: valor e legenda já formatados; o tom vem do core. */
export interface CardAnalise { rotulo: string; valor: string; legenda: string; tom: Tom }

/** Série com seletor: opções, escolha padrão e uma linha por ano fiscal. */
export interface SerieAnual {
  opcoes: { chave: string; rotulo: string }[]
  padrao: string[]
  linhas: Record<string, number | null>[]
}

export interface ScoreEmpresa {
  selo: { rotulo: string; tipo: string; tom: Tom }
  principais: { rotulo: string; valor: string }[]
  acionista: { rotulo: string; valor: string }[]
  diluicao: string | null
  radar: { rotulo: string; nota: number }[]
}

/** Contrato de `/api/empresas-americanas/empresa/{symbol}`. */
export interface AnaliseEmpresa {
  symbol: string
  encontrada: boolean
  vazio: string | null
  avisos: string[]
  detalhes: string[]
  nota_streamlit: string
  aviso_escala: string
  nome?: string
  setor?: string
  industria?: string
  logo?: string
  preco_texto?: string
  precos?: { data: string; preco: number }[]
  periodos?: { rotulo: string; inicio: string | null }[]
  periodo_padrao?: string
  retornos?: { ano: string; retorno: number; texto: string; alta: number | null; queda: number | null }[]
  cagr?: CardAnalise[]
  ultimo?: CardAnalise[]
  demonstracoes?: SerieAnual | null
  dividendos?: { ano: number; valor: number }[]
  multiplos?: SerieAnual | null
  caixa?: CardAnalise[]
  fluxo?: SerieAnual | null
  capital?: CardAnalise[]
  capital_grafico?: SerieAnual | null
  rentabilidade?: CardAnalise[]
  valuation?: CardAnalise[]
  estrutura?: CardAnalise[]
  score?: ScoreEmpresa
}
