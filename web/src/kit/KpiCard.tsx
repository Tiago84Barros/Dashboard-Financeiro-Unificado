import { Card } from "@/components/ui/card"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

interface Props { id: string; titulo: string; valor: string; detalhe: string; tom: Tom; atrasoMs?: number }

/** Card de indicador. `valor` chega formatado; a cor vem do tom decidido na API. */
export function KpiCard({ id, titulo, valor, detalhe, tom, atrasoMs = 0 }: Props) {
  return (
    <Card data-testid={`kpi-${id}`} className="entrada p-4 transition-transform hover:-translate-y-0.5"
          style={{ background: "var(--cartao)", borderColor: "var(--borda)", animationDelay: `${atrasoMs}ms` }}>
      <div className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>{titulo}</div>
      <div className="mt-1 whitespace-nowrap text-2xl font-bold" style={{ color: corDoTom(tom) }}>{valor}</div>
      <div className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{detalhe}</div>
    </Card>
  )
}
