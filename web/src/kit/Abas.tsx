import { useRef } from "react"
import type { KeyboardEvent, ReactNode } from "react"
import { useRota } from "@/lib/rota"

export interface Aba { id: string; rotulo: string; conteudo: ReactNode }

/** Ícone no começo do rótulo ("📊 Dashboard"): sai da vista; o nome acessível (aria-label) segue inteiro. */
const ICONE_INICIAL = /^\p{Extended_Pictographic}[\u{FE0F}\u{200D}\p{Extended_Pictographic}]*\s+/u
const semIcone = (texto: string) => texto.replace(ICONE_INICIAL, "")

/**
 * Abas com a escolha na URL (`?aba=<id>`). Subabas: outro `Abas` com `nome="subaba"`.
 * O primeiro nível (`nome="aba"`) é um botão segmentado, com fundo só na aba
 * escolhida; os demais níveis são etiquetas pequenas. Sem linha embaixo.
 */
export function Abas({ rotulo, abas, nome = "aba" }: { rotulo: string; abas: Aba[]; nome?: string }) {
  const { params, mudarParams } = useRota()
  const botoes = useRef<Record<string, HTMLButtonElement | null>>({})
  const ativa = abas.find((a) => a.id === params.get(nome)) ?? abas[0]

  /** Seleciona a aba `destino` pelo teclado e leva o foco até ela (padrão WAI-ARIA). */
  const irPara = (e: KeyboardEvent, destino: number) => {
    e.preventDefault()
    const alvo = abas[(destino + abas.length) % abas.length]
    mudarParams({ [nome]: alvo.id })
    botoes.current[alvo.id]?.focus()
  }

  const teclado = (e: KeyboardEvent) => {
    const i = abas.findIndex((a) => a.id === ativa.id)
    if (e.key === "ArrowRight") irPara(e, i + 1)
    else if (e.key === "ArrowLeft") irPara(e, i - 1)
    else if (e.key === "Home") irPara(e, 0)
    else if (e.key === "End") irPara(e, abas.length - 1)
  }

  if (!ativa) return null

  const principal = nome === "aba"
  return (
    <div>
      <div role="tablist" aria-label={rotulo} data-nivel={principal ? "principal" : "secundario"}
           className={principal ? "abas-segmentadas" : "abas-etiquetas"}>
        {abas.map((a) => (
          <button key={a.id} type="button" role="tab" id={`${nome}-${a.id}`} aria-selected={a.id === ativa.id}
                  aria-controls={`${nome}-painel`} tabIndex={a.id === ativa.id ? 0 : -1}
                  onClick={() => mudarParams({ [nome]: a.id })}
                  aria-label={a.rotulo} onKeyDown={teclado} ref={(el) => { botoes.current[a.id] = el }}>
            {semIcone(a.rotulo)}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${nome}-painel`} aria-labelledby={`${nome}-${ativa.id}`} className={principal ? "pt-5" : "pt-4"}>
        {ativa.conteudo}
      </div>
    </div>
  )
}
