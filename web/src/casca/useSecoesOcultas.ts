import { useEffect, useState } from "react"
import { buscarSecoes } from "@/telas/configuracoes/api"
import { EVENTO_SECOES } from "@/telas/configuracoes/eventos"

/**
 * As seções que o dono tirou do menu (⚙️ Configurações → Geral).
 *
 * Falha na leitura (ou leitura que a própria API marcou como falha) mostra
 * todas, como no Streamlit: esconder por engano some com uma tela inteira.
 * As fixas nunca saem, mesmo que a lista as traga. Relê quando a aba Geral
 * grava uma escolha nova.
 */
export function useSecoesOcultas(): ReadonlySet<string> {
  const [ocultas, setOcultas] = useState<ReadonlySet<string>>(new Set())
  useEffect(() => {
    let vivo = true
    const ler = () => {
      // Promise.resolve().then: até um erro síncrono vira "mostra todas", nunca derruba o menu.
      Promise.resolve()
        .then(buscarSecoes)
        .then((s) => {
          if (!vivo) return
          const fixas = new Set(s.fixas.map((f) => f.modulo))
          setOcultas(s.leitura_falhou ? new Set() : new Set(s.ocultas.filter((m) => !fixas.has(m))))
        })
        .catch(() => { if (vivo) setOcultas(new Set()) })
    }
    ler()
    window.addEventListener(EVENTO_SECOES, ler)
    return () => { vivo = false; window.removeEventListener(EVENTO_SECOES, ler) }
  }, [])
  return ocultas
}
