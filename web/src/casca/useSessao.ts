import { useCallback, useEffect, useState } from "react"
import { buscarSessao, sair as sairDaApi, SESSAO_EXPIROU, type Sessao } from "@/lib/api"

export type EstadoSessao =
  | { fase: "carregando" }
  | { fase: "falhou"; erro: string }
  | { fase: "pronta"; sessao: Sessao }

/** Quem está na web: lê a sessão ao abrir e volta para a entrada a cada 401 das telas. */
export function useSessao() {
  const [estado, setEstado] = useState<EstadoSessao>({ fase: "carregando" })

  const buscar = useCallback(() => {
    buscarSessao()
      .then((sessao) => setEstado({ fase: "pronta", sessao }))
      .catch((e: unknown) => setEstado({ fase: "falhou", erro: e instanceof Error ? e.message : String(e) }))
  }, [])

  /** "Tentar de novo" depois de a leitura falhar. */
  const ler = useCallback(() => {
    setEstado({ fase: "carregando" })
    buscar()
  }, [buscar])

  useEffect(() => {
    buscar() // o estado inicial já é "carregando"
    const expirou = () => setEstado({ fase: "pronta", sessao: { logado: false, nome: null } })
    window.addEventListener(SESSAO_EXPIROU, expirou)
    return () => window.removeEventListener(SESSAO_EXPIROU, expirou)
  }, [buscar])

  const entrou = useCallback((sessao: Sessao) => setEstado({ fase: "pronta", sessao }), [])

  const sair = useCallback(async () => {
    try {
      await sairDaApi()
    } finally {
      // Mesmo se a API falhar, a tela some: quem clicou em Sair não quer ver mais nada.
      setEstado({ fase: "pronta", sessao: { logado: false, nome: null } })
    }
  }, [])

  return { estado, ler, entrou, sair }
}
