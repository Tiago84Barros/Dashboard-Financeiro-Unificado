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

/** Fatia do valor do imóvel. A API manda o percentual pronto. */
export interface Parte { rotulo: string; tom: Tom; valor: number; pct: number }
export type NumeroComDetalhes = Numero & { detalhes: Numero[] }

export interface Imovel {
  id: string
  nome: string
  tipo: string
  area_m2: number | null
  tem_divida: boolean
  liquido: NumeroComDetalhes
  /** Vazia quando falta algum dado: sem ele não há divisão a mostrar. */
  barra: Parte[]
  numeros: NumeroComDetalhes[]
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
