import { useCallback, useEffect, useState } from "react"
import { buscarSessao, sair as sairDaApi, SESSAO_EXPIROU, type Sessao } from "@/lib/api"

export type EstadoSessao =
  | { fase: "carregando" }
  | { fase: "falhou"; erro: string }
  | { fase: "pronta"; sessao: Sessao }
  | { fase: "saindo" }
  | { fase: "saidaFalhou"; erro: string }

const FORA: Sessao = { logado: false, nome: null }
const mensagem = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** Quem está na web: lê a sessão ao abrir e volta para a entrada a cada 401 das telas. */
export function useSessao() {
  const [estado, setEstado] = useState<EstadoSessao>({ fase: "carregando" })

  const buscar = useCallback(() => {
    buscarSessao()
      .then((sessao) => setEstado({ fase: "pronta", sessao }))
      .catch((e: unknown) => setEstado({ fase: "falhou", erro: mensagem(e) }))
  }, [])

  /** "Tentar de novo" depois de a leitura falhar. */
  const ler = useCallback(() => {
    setEstado({ fase: "carregando" })
    buscar()
  }, [buscar])

  useEffect(() => {
    buscar() // o estado inicial já é "carregando"
    const expirou = () => setEstado({ fase: "pronta", sessao: FORA })
    window.addEventListener(SESSAO_EXPIROU, expirou)
    return () => window.removeEventListener(SESSAO_EXPIROU, expirou)
  }, [buscar])

  const entrou = useCallback((sessao: Sessao) => setEstado({ fase: "pronta", sessao }), [])

  /** A tela some na hora; a entrada só volta quando a API confirma que a sessão acabou.
   * Se o pedido não chegar, o cookie segue valendo: a tela diz isso e oferece tentar de novo. */
  const sair = useCallback(async () => {
    setEstado({ fase: "saindo" })
    try {
      await sairDaApi()
    } catch (e) {
      try {
        // Um 401 aqui quer dizer que a sessão já tinha acabado: a API confirma.
        if (!(await buscarSessao()).logado) {
          setEstado({ fase: "pronta", sessao: FORA })
          return
        }
      } catch { /* sem resposta: a sessão pode seguir aberta */ }
      setEstado({ fase: "saidaFalhou", erro: mensagem(e) })
      return
    }
    setEstado({ fase: "pronta", sessao: FORA })
  }, [])

  return { estado, ler, entrou, sair }
}
