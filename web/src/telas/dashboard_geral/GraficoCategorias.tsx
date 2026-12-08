import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, percentual } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import type { Categoria } from "@/types"
import { TooltipMoeda } from "@/kit/TooltipMoeda"

export function GraficoCategorias({ ano, itens }: { ano: number; itens: Categoria[] }) {
  const semAnimacao = useMenosMovimento()
  if (itens.length === 0) return <p className="text-sm">Sem despesas registradas em {ano}.</p>
  const rosca = itens.slice(0, 8)
  const restante = itens.slice(5).reduce((soma, c) => soma + c.gasto, 0)
  return (
    <div>
      <div style={{ width: "100%", height: 240 }} role="img" aria-label={`Rosca das maiores categorias de despesa em ${ano}`}>
        <ResponsiveContainer>
          <PieChart>
            <Pie data={rosca} dataKey="gasto" nameKey="nome" innerRadius="58%" outerRadius="90%"
                 paddingAngle={2} stroke="var(--cartao)" isAnimationActive={!semAnimacao} animationDuration={800}>
              {rosca.map((c, i) => <Cell key={c.nome} fill={corCategoria(i)} />)}
            </Pie>
            <Tooltip content={<TooltipMoeda />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2">
        {itens.slice(0, 5).map((c, i) => (
          <li key={c.nome} data-testid={`categoria-${c.nome}`}
              className="flex justify-between gap-2 border-b py-1 text-sm" style={{ borderColor: "var(--borda)" }}>
            <span className="flex items-center gap-2" style={{ color: "var(--texto-suave)" }}>
              <span aria-hidden className="inline-block size-2.5 rounded-full" style={{ background: corCategoria(i) }} />
              {c.nome}
            </span>
            <span className="font-semibold">{moeda(c.gasto)} <span className="text-xs" style={{ color: "var(--texto-suave)" }}>{percentual(c.pct)}</span></span>
          </li>
        ))}
      </ul>
      {itens.length > 5 && (
        <p className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>
          + {itens.length - 5} outras categorias · {moeda(restante)}
        </p>
      )}
    </div>
  )
}
