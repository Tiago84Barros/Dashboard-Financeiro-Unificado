import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { TooltipMoeda } from "./TooltipMoeda"

interface Fatia { nome: string; valor: number; cor?: string | null }
interface Props { rotulo: string; dados: Fatia[]; formatar?: (v: number | null) => string; rosca?: boolean; altura?: number }

export function GraficoPizza({ rotulo, dados, formatar = moeda, rosca = true, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={dados} dataKey="valor" nameKey="nome" innerRadius={rosca ? "55%" : 0} outerRadius="85%"
               isAnimationActive={!menosMovimento}>
            {dados.map((f, i) => <Cell key={f.nome} fill={f.cor ?? corCategoria(i)} stroke="var(--cartao)" />)}
          </Pie>
          <Tooltip content={<TooltipMoeda formatar={formatar} />} />
          <Legend />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )
}
