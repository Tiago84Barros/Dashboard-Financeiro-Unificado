import type { GrupoSetor } from "@/kit/GradeSetores"
import type { Tom } from "@/types"

/** Contrato de `/api/empresas-b3/setores` (api/empresas_b3_payload.py). */
export interface SetoresB3 {
  titulo: string
  subtitulo: string
  nota: string
  metadados: { rotulo: string; valor: string }[]
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  total: number
  mostradas: number
  restantes: number
  limite: number
  pagina: number
  setores: GrupoSetor[]
}

/** Um cartão da análise: valor e legenda já formatados pela API. */
export interface CardB3 { rotulo: string; valor: string; legenda: string; tom: Tom }

/** Série por data (`data` = AAAA-MM-DD): opções do seletor, escolha padrão e linhas. */
export interface SerieB3 {
  opcoes: { chave: string; rotulo: string }[]
  padrao: string[]
  linhas: Record<string, string | number | null>[]
}

/** Contrato de `/api/empresas-b3/empresa?busca=` (api/empresas_b3_payload.py::buscar_empresa). */
export interface BuscaEmpresaB3 {
  busca: string
  candidatos: { ticker: string; nome: string; rotulo: string }[]
  legenda: string | null
  abrir: string | null
  aviso: string | null
  detalhes: string[]
}

/** Contrato de `/api/empresas-b3/empresa/{ticker}` (api/empresas_b3_payload.py::montar_empresa). */
export interface AnaliseEmpresaB3 {
  ticker: string
  encontrada: boolean
  vazio: string | null
  fora: { erro: string; sugestoes: string[]; varredura: string } | null
  avisos: string[]
  detalhes: string[]
  nota_streamlit: string
  nome?: string
  setor?: string
  subsetor?: string
  logo?: string
  cotacao?: { texto: string; legenda: string }
  legenda_indicadores?: string | null
  precos?: { data: string; preco: number }[]
  periodos?: { rotulo: string; inicio: string | null }[]
  periodo_padrao?: string
  retornos?: { ano: string; retorno: number; texto: string; alta: number | null; queda: number | null }[]
  sem_precos?: { info: string; varredura: string } | null
  fundamentos?: boolean
  cagr?: CardB3[]
  ultimo?: CardB3[]
  titulo_dre?: boolean
  dre?: SerieB3 | null
  dividendos?: { data: string; valor: number }[]
  titulo_multiplos?: boolean
  multiplos?: SerieB3 | null
  fluxo?: { cards: CardB3[]; serie: SerieB3 | null } | null
  capital?: { cards: CardB3[]; serie: SerieB3 | null } | null
  indicadores?: { grupo: string; titulo: string; colunas: number; cards: CardB3[]; legenda: string | null }[]
}
