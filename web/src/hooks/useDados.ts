import { useCallback, useEffect, useRef, useState } from "react"

export type Estado<T> =
  | { tipo: "carregando" }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "ok"; dados: T }

/**
 * Busca `buscar()` ao montar e a cada `recarregar()`.
 *
 * `buscar` pode ser uma lambda inline: o hook guarda sempre a mais recente num
 * ref e NÃO refaz a busca quando a identidade dela muda (isso gerava loop de
 * fetch). O que dispara nova busca é `chave`: quando muda, a tela volta a
 * "carregando" e busca de novo. Se a busca depende de algo (ano, ticker),
 * ponha esse algo na `chave`. Omitida, busca uma vez.
 */
export function useDados<T>(buscar: () => Promise<T>, chave?: string) {
  const [resultado, setResultado] = useState<{ id: string; estado: Estado<T> } | null>(null)
  const [tentativa, setTentativa] = useState(0)
  const buscarAtual = useRef(buscar)

  useEffect(() => { buscarAtual.current = buscar })

  const id = `${chave ?? ""}#${tentativa}`

  useEffect(() => {
    let ativo = true
    buscarAtual.current().then(
      (dados) => { if (ativo) setResultado({ id, estado: { tipo: "ok", dados } }) },
      (e: unknown) => {
        if (ativo) setResultado({ id, estado: { tipo: "erro", mensagem: e instanceof Error ? e.message : String(e) } })
      },
    )
    return () => { ativo = false }
  }, [id])

  const recarregar = useCallback(() => setTentativa((t) => t + 1), [])

  // Resultado de outra chave/tentativa não vale: a tela mostra "carregando".
  const estado: Estado<T> = resultado?.id === id ? resultado.estado : { tipo: "carregando" }
  return { estado, recarregar }
}
