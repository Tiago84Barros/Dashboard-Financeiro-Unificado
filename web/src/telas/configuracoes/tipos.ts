/** Um nó do Mapa do App (`docs/mapa_app/mapa.json`, via `/api/configuracoes/mapa`). */
export interface NoMapa {
  nome: string
  resumo?: string
  explicacao?: string
  so_admin: boolean
  /** Funciona por trás, sem tela própria (caixa tracejada). Vale para o ramo inteiro. */
  bastidores: boolean
  /** Rampa de cor da tela do menu (0–9); os filhos herdam a da tela. */
  cor?: number
  grupo?: string
  filhos: NoMapa[]
}

export interface Mapa {
  raiz: NoMapa
  data_mapa: string | null
  numeros: { telas: number; partes: number; so_admin: number }
}

/** Faixa do Grau de Confiança (`core.confianca_secao.faixa_do_pct`). */
export type Faixa = "Alta" | "Media" | "Baixa" | "Nao medido"

export interface ComponenteConfianca {
  nome: string
  /** `null` = não medido (nunca zero). */
  pct: number | null
  evidencia: string
}

export interface SecaoConfianca {
  secao: string
  pct: number | null
  faixa: Faixa
  /** Fração (0–1) do peso que pôde ser medido. */
  cobertura: number
  componentes: ComponenteConfianca[]
  notas: string[]
  fora_da_nota: string[]
}

export interface CelulaRigor {
  /** `true` vencida, `false` reprovada, `null` não apurada/declarada. */
  ok: boolean | null
  detalhe: string
}

export interface Rigor {
  dimensoes: string[]
  motores: Record<string, Record<string, CelulaRigor>>
}

export interface MedicaoConfianca {
  medido_em: string
  medido_em_texto: string
  idade: string
  vencida: boolean
  secoes_medidas: number
  secoes_total: number
  geral: { pct: number | null; faixa: Faixa }
  contagem_faixas: Partial<Record<Faixa, number>>
  secoes: SecaoConfianca[]
  rigor: Rigor | null
}

/** Última medição gravada (`/api/configuracoes/confianca`). */
export interface Confianca {
  faixas: { alta: number; media: number }
  validade_dias: number
  sem_afirmacao: string[]
  medicao: MedicaoConfianca | null
}
