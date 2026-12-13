import type { CardIntegrada } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" }

/** Linha de cartões do core de FII (`_card`: rótulo, valor, nota e cor de destaque), como o `_kpi_do_card` do Streamlit. */
export function CardsFii({ id, cards, colunas = "sm:grid-cols-2 lg:grid-cols-3" }: {
  id: string; cards: CardIntegrada[]; colunas?: string
}) {
  return (
    <div className={`grid gap-3 ${colunas}`} data-testid={`cards-${id}`}>
      {cards.map((c) => (
        <div key={c.label} data-testid={`card-${c.label}`} className="rounded-lg border p-3"
             style={{ ...caixa, borderLeft: `4px solid ${c.accent}` }}>
          <p className="text-xs" style={suave}>{c.label}</p>
          <p className="text-xl font-semibold">{c.value}</p>
          {c.sub && <p className="text-xs" style={{ color: c.sub_color }}>{c.sub}</p>}
        </div>
      ))}
    </div>
  )
}
