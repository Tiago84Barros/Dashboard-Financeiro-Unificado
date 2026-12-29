// Espelha api/portfolio_global_payload.py::montar_portfolio_global (etapas 4h1, 4h2 e 4h3a).
import type { PontoTempo, SerieTempo } from "@/kit/GraficoLinhasTempo"

// Todo número chega formatado pela API; o front só exibe. Sem regra financeira aqui.

export interface CartaoPg { id: string; titulo: string; valor: string; cor: string; detalhe?: string | null; ajuda?: string }

export interface AtivoPg { symbol: string; peso: string; peso_num: number | null; apoio: string; logo: string | null }
/** Logo por código do ativo, tirado da composição. */
export type Logos = Map<string, string | null>

export interface ClassePg { id: string; titulo: string; ativos: AtivoPg[] }
/** Linha de "Por setor"/"Por país": `peso` em % (0–100), arredondado na API. */
export interface LinhaDimensao { rotulo: string | null; peso: number | null; n_ativos: number }

/** Uma pizza da visão geral; `id` casa com o cartão "efetivo" da mesma dimensão. Pesos em %. */
export interface DivisaoPg { id: string; titulo: string; fatias: { nome: string; valor: number; cor?: string }[] }

export interface LeituraPg {
  concentracao: CartaoPg[]
  top_n: CartaoPg[]
  metricas: { cartoes: CartaoPg[]; nota: string }
  qualidade: { nota: string; itens: CartaoPg[]; vazio: string | null }
  composicao: { classes: ClassePg[]; setores: LinhaDimensao[]; paises: LinhaDimensao[] }
  divisao: DivisaoPg[]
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

/** Cartão do Black-Litterman: `ajuda` vira o `title`; `delta`/`positivo` só no benchmark e na confiança. */
export interface CartaoBl {
  id: string; titulo: string; valor: string; ajuda: string
  cor?: string; positivo?: boolean | null; delta?: string | null; motor?: string; fonte?: string
}
export interface TextosBl { meta: string; bl: string; real: string; diferenca?: string; z?: string; alpha?: string; pi?: string; mu?: string }
/** Linha por ativo; números em % (0–100) só para ordenar, o texto exibido vem em `textos`. */
export interface LinhaBl {
  ativo: string; classe: string; meta: number | null; bl: number | null; real: number | null; diferenca: number | null
  z: number | null; alpha: number | null; pi: number | null; mu: number | null; textos: TextosBl
}
export interface LinhaClasseBl { classe: string; meta: number | null; bl: number | null; real: number | null; textos: TextosBl }
export interface PontoXY { x: number; y: number }
export interface MarcadorFronteira extends PontoXY { nome: string; cor: string }
export interface FronteiraBl {
  rotulo: string; cor: string; eixo_x: string; eixo_y: string
  pontos: PontoXY[]; marcadores: MarcadorFronteira[]; nota: string
}
export interface BenchmarkBl {
  titulo: string; info: string | null; pesos: string | null; cartoes: CartaoBl[]
  series: SerieTempo[]; pontos: PontoTempo[]; eixo_y: string; nota: string | null
}
export interface BlackLittermanPg {
  titulo: string; intro: string; info: string | null; aviso_teorico: string | null
  parametros: CartaoBl[]; confianca: CartaoBl[]; tabela: LinhaBl[]; por_classe: LinhaClasseBl[]
  nota_por_classe: string | null; fronteira: FronteiraBl | null
  como_score: { titulo: string; texto: string } | null; benchmark: BenchmarkBl | null
}

export interface ResumoRec { id: string; titulo: string; valor: string; accent: string }
export interface NaoCalibradoRec { titulo: string; valor: string; positivo: boolean; accent: string; ajuda: string }
export interface CardRec {
  symbol: string; acao: string; rotulo: string; accent: string; pesos: string; custo: string
  score: string | null; componentes: { nome: string; valor: string }[]
  macro: { texto: string; tom: "positivo" | "negativo" } | null; aviso_nao_calibrado: string | null
}
export type AlvoMotor = "tilt" | "bl"
export interface EscolhaAlvo { rotulo: string; ajuda: string; escolhido: AlvoMotor; opcoes: { id: AlvoMotor; titulo: string }[] }
export interface RecomendacoesPg {
  titulo: string; caption: string | null; alvo: EscolhaAlvo | null; info: string | null; limiares: string | null
  resumo: ResumoRec[]; nao_calibrado: NaoCalibradoRec | null; cards: CardRec[]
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
  black_litterman: BlackLittermanPg | null
  recomendacoes: RecomendacoesPg | null
  /** Chave da conversa do chat, derivada das posições mostradas; `null` sem patrimônio. */
  conversa: string | null
  /** Impressão digital de pesos, valores e alocação mostrados; o chat recusa uma tela velha. */
  versao: string | null
}

// Plano de aporte (etapa 4h3c): rota própria, refeita a cada valor confirmado.
export interface CampoAporte { rotulo: string; ajuda: string; passo: number; minimo: number; maximo: number; valor: number }
export interface CardAporte { id: string; titulo: string; valor: string; positivo: boolean | null; ajuda: string | null }
export interface LinhaAporte {
  classe: string; peso_atual: number; alvo: number; diferenca: number; aportar: number; peso_depois: number
  textos: { peso_atual: string; alvo: string; diferenca: string; aportar: string; peso_depois: string }
}
export interface PlanoAportePg {
  titulo: string; caption: string; info: string | null; captions: string[]; campo: CampoAporte | null
  cards: CardAporte[]; alerta: { nivel: "warning" | "info"; texto: string } | null
  colunas: { classe: string; peso_atual: string; alvo: string; diferenca: string; aportar: string; peso_depois: string }
  linhas: LinhaAporte[]; nota: string | null; avisos: string[]; detalhes: string[]
}
