import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, percentual } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import type { Categoria } from "@/types"
import { TooltipMoeda } from "@/kit/TooltipMoeda"
import { rotuloPercentual } from "@/kit/rotuloPizza"

export function GraficoCategorias({ ano, itens }: { ano: number; itens: Categoria[] }) {
  const semAnimacao = useMenosMovimento()
  if (itens.length === 0) return <p className="text-sm">Sem despesas registradas em {ano}.</p>
  const rosca = itens.slice(0, 8)
  const restante = itens.slice(5).reduce((soma, c) => soma + c.gasto, 0)
  return (
    <div className="flex flex-wrap items-center gap-4">
      <div style={{ height: 240, flex: "1 1 220px", minWidth: 200 }} role="img" aria-label={`Rosca das maiores categorias de despesa em ${ano}`}>
        <ResponsiveContainer>
          <PieChart>
            <Pie data={rosca} dataKey="gasto" nameKey="nome" innerRadius="58%" outerRadius="90%"
                 paddingAngle={2} stroke="var(--cartao)" isAnimationActive={!semAnimacao} animationDuration={800}
                 label={rotuloPercentual("pct")} labelLine={false}>
              {rosca.map((c, i) => <Cell key={c.nome} fill={corCategoria(i)} />)}
            </Pie>
            <Tooltip content={<TooltipMoeda />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div style={{ flex: "1 1 250px", minWidth: 0 }}>
      <ul>
        {itens.slice(0, 5).map((c, i) => (
          <li key={c.nome} data-testid={`categoria-${c.nome}`}
              className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 border-b py-1.5 text-sm" style={{ borderColor: "var(--borda)" }}>
            <span className="flex items-center gap-2 [overflow-wrap:anywhere]" style={{ color: "var(--texto-suave)" }}>
              <span aria-hidden className="size-2.5 shrink-0 rounded-full" style={{ background: corCategoria(i) }} />
              {c.nome}
            </span>
            <span className="text-right whitespace-nowrap tabular-nums">
              <span className="block font-semibold">{moeda(c.gasto)}</span>
              <span className="block text-xs" style={{ color: "var(--texto-suave)" }}>{percentual(c.pct)}</span>
            </span>
          </li>
        ))}
      </ul>
      {itens.length > 5 && (
        <p className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>
          + {itens.length - 5} outras categorias · {moeda(restante)}
        </p>
      )}
      </div>
    </div>
  )
}
