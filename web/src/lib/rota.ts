import { useCallback, useMemo, useSyncExternalStore } from "react"

export interface Rota { tela: string; params: URLSearchParams }

export function lerHash(hash: string): Rota {
  const bruto = hash.replace(/^#\/?/, "")
  const i = bruto.indexOf("?")
  const tela = i < 0 ? bruto : bruto.slice(0, i)
  const consulta = i < 0 ? "" : bruto.slice(i + 1)
  return { tela, params: new URLSearchParams(consulta) }
}

export function montarHash(tela: string, params?: URLSearchParams): string {
  const consulta = params?.toString() ?? ""
  return `#/${tela}${consulta ? `?${consulta}` : ""}`
}

function assinar(aoMudar: () => void): () => void {
  window.addEventListener("hashchange", aoMudar)
  return () => window.removeEventListener("hashchange", aoMudar)
}

export function useRota() {
  const hash = useSyncExternalStore(assinar, () => window.location.hash, () => "")
  const rota = useMemo(() => lerHash(hash), [hash])

  const ir = useCallback((tela: string, params?: URLSearchParams) => {
    window.location.hash = montarHash(tela, params)
  }, [])

  const mudarParams = useCallback((mudancas: Record<string, string | null>) => {
    const atual = lerHash(window.location.hash)
    const novos = new URLSearchParams(atual.params)
    for (const [chave, valor] of Object.entries(mudancas)) {
      if (valor === null || valor === "") novos.delete(chave)
      else novos.set(chave, valor)
    }
    window.location.hash = montarHash(atual.tela, novos)
  }, [])

  return { ...rota, ir, mudarParams }
}
