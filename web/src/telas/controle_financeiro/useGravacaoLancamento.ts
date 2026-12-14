import { useState } from "react"
import type { RecadoEditor } from "@/telas/investimentos/useAcaoEditor"
import type { RespostaLancamento } from "./tipos"

/**
 * Uma gravação por vez. A API responde `ok: false` com a mensagem do banco (lançamento recusado) e
 * levanta erro HTTP para pedido inválido; os dois viram recado de erro e não disparam `aoGravar`.
 */
export function useGravacaoLancamento(aoGravar: (mensagem: string) => void) {
  const [ocupado, setOcupado] = useState(false)
  const [recado, setRecado] = useState<RecadoEditor>(null)

  async function rodar(acao: () => Promise<RespostaLancamento>): Promise<boolean> {
    if (ocupado) return false
    setOcupado(true)
    setRecado(null)
    try {
      const r = await acao()
      setRecado({ tom: r.ok ? "ok" : "erro", texto: r.mensagem })
      if (r.ok) aoGravar(r.mensagem)
      return r.ok
    } catch (e) {
      setRecado({ tom: "erro", texto: e instanceof Error ? e.message : String(e) })
      return false
    } finally {
      setOcupado(false)
    }
  }

  return { ocupado, recado, setRecado, rodar }
}
