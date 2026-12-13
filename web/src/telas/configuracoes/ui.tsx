/** Peças visuais comuns das abas de Configurações que gravam (Geral, Segurança). */
import type { ReactNode } from "react"
import type { Tom } from "@/types"
import { estiloSuave } from "./estilos"

export type Recado = { tom: Tom; texto: string } | null

export function Bloco({ indice, titulo, descricao, recado, children }: {
  indice: string; titulo: string; descricao: string; recado?: Recado; children: ReactNode
}) {
  return (
    <section className="space-y-3 rounded-xl border p-4" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <header>
        <p className="text-xs font-semibold" style={estiloSuave}>{indice}</p>
        <h3 className="text-lg font-semibold">{titulo}</h3>
        <p className="text-sm" style={estiloSuave}>{descricao}</p>
      </header>
      <MostraRecado recado={recado ?? null} />
      {children}
    </section>
  )
}

export function MostraRecado({ recado }: { recado: Recado }) {
  if (!recado) return null
  return (
    <p role={recado.tom === "negativo" ? "alert" : "status"} className="rounded-md border px-3 py-2 text-sm"
       style={{ borderColor: `var(--cor-${recado.tom})`, color: "var(--texto)" }}>
      {recado.texto}
    </p>
  )
}
