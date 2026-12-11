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
