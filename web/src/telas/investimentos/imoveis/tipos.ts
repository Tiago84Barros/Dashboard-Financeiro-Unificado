import type { Tom } from "@/types"

/** Um número do bloco. `alto` só existe nas faixas; `baixo` nulo é dado que falta, nunca zero. */
export interface Numero {
  rotulo: string
  baixo: number | null
  alto: number | null
  tom: Tom
  selo: { rotulo: string; tom: Tom }
  desatualizado: boolean
  falta: string | null
  nota: string | null
  aviso: string | null
}

export interface Sugestao {
  lancamento_id: string
  papel: string
  rotulo: string
  data: string
  descricao: string | null
  valor: number
}

export type ChaveParte = "divida" | "taxa" | "liquido" | "coberto" | "descoberto" | "patrimonio" | "custo"
/** Fatia de um valor. A API manda o percentual pronto; a cor sai da chave. */
export interface Parte { chave: ChaveParte; rotulo: string; valor: number; pct: number }
/** Uma ponta da faixa de preço. `largura` compara as barras entre si. */
export interface Preco { preco: number; largura: number; partes: Parte[] }
export type NumeroComDetalhes = Numero & { detalhes: Numero[] }

export interface PontoDaDivida { mes: string; hoje: number; juros: number | null }
export type Quitacao = Numero & {
  quitada: boolean
  fim: string | null
  pagas: number | null
  total: number | null
  caminho: PontoDaDivida[]
  aviso_caminho: string
}

export type Papel = "parcela" | "condominio" | "iptu" | "manutencao"
/** Mês sem registro vem nulo: não é zero. */
export type MesPago = { mes: string } & Partial<Record<Papel, number | null>>
export interface Pagos { series: { chave: Papel; nome: string }[]; meses: MesPago[]; sem_registro: string[] }

/** Um lote à venda. O preço é o pedido no anúncio, não o de venda. */
export interface Anuncio {
  chave: string
  nome: string
  proprio: boolean
  preco: number
  area_m2: number | null
  preco_m2: number | null
  /** Compara as barras entre si. Nula sem área. */
  largura: number | null
  parcelado: boolean | null
  /** Preço deduzido, não lido no anúncio. */
  estimado: boolean
  fonte: string
  url: string | null
  visto_em: string
  data_da_fonte: string | null
  desatualizado: boolean
  observacao: string | null
}
export interface Anuncios {
  aviso: string
  faixas: { rotulo: string; proprio: boolean; baixo: number; alto: number; estimado: boolean }[]
  itens: Anuncio[]
}

export interface Imovel {
  id: string
  nome: string
  tipo: string
  area_m2: number | null
  tem_divida: boolean
  liquido: NumeroComDetalhes
  /** Vazia quando falta algum dado: sem ele não há divisão a mostrar. */
  precos: Preco[]
  valor: NumeroComDetalhes
  saldo: NumeroComDetalhes
  /** Nula sem dívida cadastrada. */
  quitacao: Quitacao | null
  /** Nulo quando nenhum anúncio foi gravado. */
  anuncios: Anuncios | null
  custo: NumeroComDetalhes
  /** O custo do mês dividido em dois. Vazio se falta dado. */
  destino: Parte[]
  pagos: Pagos
  /** Um saldo registrado por data. */
  saldos: { em: string; valor: number }[]
  /** Calendário do contrato, não dos lançamentos. */
  por_ano: { ano: number; pagas: number; restantes: number }[]
  /** Só as parcelas ligadas a este imóvel. */
  ja_pago: { parcelas: number; valor: number } | null
  custo_partes: { chave: Papel; nome: string; valor: number }[]
  sugestoes: Sugestao[]
}

export interface Pagamento { id: string; data: string; descricao: string | null; valor: number }
export interface Opcao { valor: string; rotulo: string }

export interface ImoveisDividas {
  aviso: string
  avisos: string[]
  imoveis: Imovel[]
  gravacao_desligada: string | null
  pagamentos: Pagamento[]
  fontes: Opcao[]
  papeis: Opcao[]
}

export interface RespostaImovel { ok: boolean; mensagem: string; pode_aceitar: boolean }
