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
