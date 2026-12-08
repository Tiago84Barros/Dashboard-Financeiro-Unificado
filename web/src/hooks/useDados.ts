import { useCallback, useEffect, useState } from "react"

export type Estado<T> =
  | { tipo: "carregando" }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "ok"; dados: T }

/** `buscar` precisa ter identidade estável: função de módulo ou `useCallback`. */
export function useDados<T>(buscar: () => Promise<T>) {
  const [estado, setEstado] = useState<Estado<T>>({ tipo: "carregando" })
  const [tentativa, setTentativa] = useState(0)

  useEffect(() => {
    let ativo = true
    buscar().then(
      (dados) => { if (ativo) setEstado({ tipo: "ok", dados }) },
      (e: unknown) => { if (ativo) setEstado({ tipo: "erro", mensagem: e instanceof Error ? e.message : String(e) }) },
    )
    return () => { ativo = false }
  }, [buscar, tentativa])

  const recarregar = useCallback(() => {
    setEstado({ tipo: "carregando" })
    setTentativa((t) => t + 1)
  }, [])

  return { estado, recarregar }
}
