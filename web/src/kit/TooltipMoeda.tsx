import { moeda } from "@/lib/format"

// null, undefined e texto vazio viram null (N/D no tooltip): Number(null) seria 0 e mostraria "R$ 0,00".
function comoNumero(v: number | string | null | undefined): number | null {
  if (typeof v === "number") return v
  if (typeof v === "string" && v.trim() !== "") return Number(v)
  return null
}

interface Item { name?: string | number; value?: number | string | null; color?: string; payload?: { fill?: string } & Record<string, unknown> }
/** Linha a mais na dica, lida da própria linha de dados (sem desenhar série). */
export interface ExtraTooltip { chave: string; nome: string }
interface Props { active?: boolean; payload?: Item[]; label?: string | number; formatar?: (v: number | null) => string; extras?: ExtraTooltip[] }

export function TooltipMoeda({ active, payload, label, formatar = moeda, extras = [] }: Props) {
  if (!active || !payload?.length) return null
  const linha = payload[0]?.payload
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      {label !== undefined && label !== "" && <div className="mb-1 font-semibold">{label}</div>}
      {payload.map((p, i) => (
        <div key={`${p.name}-${i}`} style={{ color: p.color ?? p.payload?.fill ?? "var(--texto)" }}>
          {p.name}: {formatar(comoNumero(p.value))}
        </div>
      ))}
      {extras.map((x) => {
        const v = linha?.[x.chave]
        return (
          <div key={`extra-${x.chave}`} style={{ color: "var(--texto-suave)" }}>
            {x.nome}: {formatar(comoNumero(typeof v === "number" || typeof v === "string" ? v : null))}
          </div>
        )
      })}
    </div>
  )
}
