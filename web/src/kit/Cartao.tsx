import type { ReactNode } from "react"
import { Card } from "@/components/ui/card"

export function Cartao({ titulo, children }: { titulo?: string; children: ReactNode }) {
  return (
    <Card className="entrada p-4" style={{ background: "var(--cartao)", borderColor: "var(--borda)" }}>
      {titulo && <h3 className="mb-2 text-sm font-semibold">{titulo}</h3>}
      {children}
    </Card>
  )
}
