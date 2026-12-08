import type { ReactNode } from "react"

export function Secao({ titulo, subtitulo, children }: { titulo: string; subtitulo?: string; children: ReactNode }) {
  return (
    <section className="entrada mt-8">
      <h2 className="text-lg font-semibold">{titulo}</h2>
      {subtitulo && <p className="mb-3 text-sm" style={{ color: "var(--texto-suave)" }}>{subtitulo}</p>}
      {children}
    </section>
  )
}
