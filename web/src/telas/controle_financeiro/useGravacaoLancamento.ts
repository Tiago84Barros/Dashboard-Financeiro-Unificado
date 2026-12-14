import { useRef, useState } from "react"
import type { RecadoEditor } from "@/telas/investimentos/useAcaoEditor"
import type { RespostaLancamento } from "./tipos"

/** Trava de "uma gravação por vez", que vários formulários do mesmo painel podem dividir. */
export interface TravaGravacao {
  ocupado: boolean
  /** Toma a trava; `false` se outra gravação já a tem (a ref decide, sem esperar o render). */
  tomar: () => boolean
  soltar: () => void
}

export function useTravaGravacao(): TravaGravacao {
  const [ocupado, setOcupado] = useState(false)
  const tomada = useRef(false)
  return {
    ocupado,
    tomar: () => {
      if (tomada.current) return false
      tomada.current = true
      setOcupado(true)
      return true
    },
    soltar: () => {
      tomada.current = false
      setOcupado(false)
    },
  }
}

/**
 * Uma gravação por vez. A API responde `ok: false` com a mensagem do banco (lançamento recusado) e
 * levanta erro HTTP para pedido inválido; os dois viram recado de erro e não disparam `aoGravar` — salvo
 * `gravou`, quando parte foi gravada: aí `aoGravar` roda com o tom de erro.
 *
 * `trava`: passe a mesma a formulários que gravam o MESMO registro (editar e confirmar um movimento),
 * para que um não grave enquanto o outro ainda grava. Sem ela, cada formulário tem a sua.
 */
export type TomGravacao = "ok" | "erro"

export function useGravacaoLancamento(aoGravar: (mensagem: string, tom: TomGravacao) => void, trava?: TravaGravacao) {
  const propria = useTravaGravacao()
  const t = trava ?? propria
  const [recado, setRecado] = useState<RecadoEditor>(null)
  // `ocupado` trava os campos (qualquer gravação da trava); `gravando` diz se é ESTE formulário que grava.
  const [gravando, setGravando] = useState(false)

  async function rodar(acao: () => Promise<RespostaLancamento>): Promise<boolean> {
    if (!t.tomar()) return false
    setGravando(true)
    setRecado(null)
    try {
      const r = await acao()
      setRecado({ tom: r.ok ? "ok" : "erro", texto: r.mensagem })
      // Gravação parcial (`gravou` com `ok` falso) também recarrega: o que gravou não pode voltar no próximo envio.
      if (r.ok || r.gravou) aoGravar(r.mensagem, r.ok ? "ok" : "erro")
      return r.ok
    } catch (e) {
      setRecado({ tom: "erro", texto: e instanceof Error ? e.message : String(e) })
      return false
    } finally {
      setGravando(false)
      t.soltar()
    }
  }

  return { ocupado: t.ocupado, gravando, recado, setRecado, rodar }
}
