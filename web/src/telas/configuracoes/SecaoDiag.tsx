import type { ReactNode } from "react"
import type { Tom } from "@/types"

const estiloSuave = { color: "var(--texto-suave)" }

/** Seção com cabeçalho e selo, usada em 🔄 Dados de mercado e 🗄️ Banco de dados. */
export function Secao({ titulo, texto, selo, children }: { titulo: string; texto: string; selo: string; children: ReactNode }) {
  return (
    <section className="space-y-3 rounded-xl border p-4" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h3 className="text-lg font-semibold">{titulo}</h3>
          <p className="text-sm" style={estiloSuave}>{texto}</p>
        </div>
        <span className="rounded-full border px-2 py-0.5 text-xs" style={{ borderColor: "var(--borda)", ...estiloSuave }}>{selo}</span>
      </header>
      {children}
    </section>
  )
}

export function Aviso({ tom, children }: { tom: Tom; children: ReactNode }) {
  return (
    <p role="note" className="rounded-md border px-3 py-2 text-sm"
       style={{ borderColor: `var(--cor-${tom})`, color: "var(--texto)" }}>
      {children}
    </p>
  )
}
