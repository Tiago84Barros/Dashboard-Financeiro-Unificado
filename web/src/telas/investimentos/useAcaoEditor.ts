import { useState } from "react"
import type { RespostaEditor } from "./editoresApi"

export type RecadoEditor = { tom: "ok" | "erro"; texto: string } | null

/** Uma gravação por vez; o recado (sucesso ou erro da API) fica ao lado do botão. */
export function useAcaoEditor(aoGravar: () => void) {
  const [ocupado, setOcupado] = useState(false)
  const [recado, setRecado] = useState<RecadoEditor>(null)

  async function rodar(acao: () => Promise<RespostaEditor>): Promise<boolean> {
    if (ocupado) return false
    setOcupado(true)
    setRecado(null)
    try {
      const r = await acao()
      setRecado({ tom: "ok", texto: r.mensagem })
      aoGravar()
      return true
    } catch (e) {
      setRecado({ tom: "erro", texto: e instanceof Error ? e.message : String(e) })
      return false
    } finally {
      setOcupado(false)
    }
  }

  return { ocupado, recado, rodar }
}

export type AcaoEditor = ReturnType<typeof useAcaoEditor>
