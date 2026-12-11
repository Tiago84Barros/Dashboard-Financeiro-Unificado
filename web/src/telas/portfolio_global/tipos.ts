// Espelha api/portfolio_global_payload.py::montar_portfolio_global (etapas 4h1 e 4h2).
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

/** Par de ativos com correlação acima do limiar; `correlacao` já arredondada (2 casas) na API. */
export interface ParRedundante { ativo1: string; ativo2: string; correlacao: number }
/** Exposição a um fator; números já arredondados na API, como no Streamlit. */
export interface ExposicaoFator {
  fator: string; beta: number; erro_padrao: number; r2: number; n_obs: number; significativo: string
}
export type TomLinha = "positivo" | "negativo" | "alerta" | "neutro"
export interface LinhaPapel { icone: string; titulo: string; detalhe: string; tom: TomLinha }
export interface CardPapel {
  symbol: string; rotulo: string; cumpre: boolean; procedencia: string; linhas: LinhaPapel[]; justificativa: string
}

export interface AnalisePg {
  correlacao: { info: string | null; cartoes: CartaoPg[]; titulo_pares: string; pares: ParRedundante[]; sem_pares: string | null }
  fatores: { info: string | null; linhas: ExposicaoFator[]; nota: string | null }
  risco: { info: string | null; cartoes: CartaoPg[] }
  papeis: {
    info: string | null
    sem_papel: CartaoPg | null
    por_papel: CartaoPg[]
    aviso_sem_papel: string | null
    classes: { id: string; titulo: string; cards: CardPapel[] }[]
  }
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
  analise: AnalisePg | null
}
