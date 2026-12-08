import { useRef } from "react"
import type { KeyboardEvent, ReactNode } from "react"
import { useRota } from "@/lib/rota"

export interface Aba { id: string; rotulo: string; conteudo: ReactNode }

/** Abas com a escolha na URL (`?aba=<id>`). Subabas: outro `Abas` com `nome="subaba"`. */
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

  return (
    <div>
      <div role="tablist" aria-label={rotulo} className="flex flex-wrap gap-1 border-b" style={{ borderColor: "var(--borda)" }}>
        {abas.map((a) => (
          <button key={a.id} type="button" role="tab" id={`${nome}-${a.id}`} aria-selected={a.id === ativa.id}
                  aria-controls={`${nome}-painel`} tabIndex={a.id === ativa.id ? 0 : -1}
                  onClick={() => mudarParams({ [nome]: a.id })}
                  onKeyDown={teclado} ref={(el) => { botoes.current[a.id] = el }}
                  className="px-3 py-2 text-sm"
                  style={a.id === ativa.id ? { fontWeight: 600, borderBottom: "2px solid var(--cor-info)" } : { color: "var(--texto-suave)" }}>
            {a.rotulo}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`${nome}-painel`} aria-labelledby={`${nome}-${ativa.id}`} className="pt-4">
        {ativa.conteudo}
      </div>
    </div>
  )
}
