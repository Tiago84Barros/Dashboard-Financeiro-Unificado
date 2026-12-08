import { moeda } from "@/lib/format"

interface Item { name?: string | number; value?: number | string; color?: string; payload?: { fill?: string } }
interface Props { active?: boolean; payload?: Item[]; label?: string | number }

export function TooltipMoeda({ active, payload, label }: Props) {
  if (!active || !payload?.length) return null
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      {label !== undefined && label !== "" && <div className="mb-1 font-semibold">{label}</div>}
      {payload.map((p, i) => (
        <div key={`${p.name}-${i}`} style={{ color: p.color ?? p.payload?.fill ?? "var(--texto)" }}>
          {p.name}: {moeda(typeof p.value === "number" ? p.value : Number(p.value))}
        </div>
      ))}
    </div>
  )
}
