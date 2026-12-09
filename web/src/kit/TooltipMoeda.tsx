import { moeda } from "@/lib/format"

// null, undefined e texto vazio viram null (N/D no tooltip): Number(null) seria 0 e mostraria "R$ 0,00".
function comoNumero(v: number | string | null | undefined): number | null {
  if (typeof v === "number") return v
  if (typeof v === "string" && v.trim() !== "") return Number(v)
  return null
}

interface Item { name?: string | number; value?: number | string | null; color?: string; payload?: { fill?: string } }
interface Props { active?: boolean; payload?: Item[]; label?: string | number; formatar?: (v: number | null) => string }

export function TooltipMoeda({ active, payload, label, formatar = moeda }: Props) {
  if (!active || !payload?.length) return null
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      {label !== undefined && label !== "" && <div className="mb-1 font-semibold">{label}</div>}
      {payload.map((p, i) => (
        <div key={`${p.name}-${i}`} style={{ color: p.color ?? p.payload?.fill ?? "var(--texto)" }}>
          {p.name}: {formatar(comoNumero(p.value))}
        </div>
      ))}
    </div>
  )
}
