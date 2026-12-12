import type { GrupoSetor } from "@/kit/GradeSetores"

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
