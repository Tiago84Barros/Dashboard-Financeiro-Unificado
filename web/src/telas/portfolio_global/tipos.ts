// Espelha api/portfolio_global_payload.py::montar_portfolio_global (etapa 4h1).
// Todo número chega formatado pela API; o front só exibe. Sem regra financeira aqui.

export interface CartaoPg { id: string; titulo: string; valor: string; cor: string; detalhe?: string | null; ajuda?: string }

export interface AtivoPg { symbol: string; peso: string; apoio: string; logo: string | null }
export interface ClassePg { id: string; titulo: string; ativos: AtivoPg[] }
/** Linha de "Por setor"/"Por país": `peso` em % (0–100), arredondado na API. */
export interface LinhaDimensao { rotulo: string | null; peso: number | null; n_ativos: number }

export interface LeituraPg {
  concentracao: CartaoPg[]
  top_n: CartaoPg[]
  metricas: { cartoes: CartaoPg[]; nota: string }
  qualidade: { nota: string; itens: CartaoPg[]; vazio: string | null }
  composicao: { classes: ClassePg[]; setores: LinhaDimensao[]; paises: LinhaDimensao[] }
}

export interface AlocacaoPg {
  alvos: { id: string; titulo: string; valor: string }[]
  total: string | null
  renda_fixa: string | null
}

export interface PortfolioGlobal {
  titulo: string
  subtitulo: string
  nota: string
  info: string | null
  avisos: string[]
  detalhes: string[]
  alocacao: AlocacaoPg | null
  leitura: LeituraPg | null
}
