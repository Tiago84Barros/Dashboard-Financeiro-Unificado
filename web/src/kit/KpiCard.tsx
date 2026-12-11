import { Card } from "@/components/ui/card"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

interface Props { id: string; titulo: string; valor: string; detalhe: string; tom: Tom; atrasoMs?: number; quebraValor?: boolean; cor?: string }

/**
 * Card de indicador. `valor` chega formatado; a cor vem do tom decidido na API.
 * `cor`: realce opcional (borda esquerda); o valor segue na cor do tom.
 * `quebraValor`: para valor que é texto livre (ex.: nome de categoria); em vez de ficar numa linha
 * e estourar o card, o texto quebra (inclusive palavra longa sem espaço).
 */
export function KpiCard({ id, titulo, valor, detalhe, tom, atrasoMs = 0, quebraValor = false, cor }: Props) {
  return (
    <Card data-testid={`kpi-${id}`} className="entrada p-4 transition-transform hover:-translate-y-0.5"
          style={{ background: "var(--cartao)", borderColor: "var(--borda)", animationDelay: `${atrasoMs}ms`, ...(cor ? { borderLeft: `4px solid ${cor}` } : {}) }}>
      <div className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>{titulo}</div>
      <div className={`mt-1 text-2xl font-bold ${quebraValor ? "break-words [overflow-wrap:anywhere]" : "whitespace-nowrap"}`} style={{ color: corDoTom(tom) }}>{valor}</div>
      <div className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{detalhe}</div>
    </Card>
  )
}
