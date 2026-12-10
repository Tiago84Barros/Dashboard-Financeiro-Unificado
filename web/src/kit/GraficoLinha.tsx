import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, moedaCompacta } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import type { Serie } from "./GraficoBarras"
import { TooltipMoeda } from "./TooltipMoeda"

interface Props {
  rotulo: string
  dados: Record<string, number | string | null>[]
  categoria: string
  series: Serie[]
  formatar?: (v: number | null) => string
  formatarEixo?: (v: number) => string
  altura?: number
}

export function GraficoLinha({ rotulo, dados, categoria, series, formatar = moeda, formatarEixo = moedaCompacta, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={dados}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis dataKey={categoria} stroke="var(--texto-suave)" />
          <YAxis stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <Tooltip content={<TooltipMoeda formatar={formatar} />} />
          <Legend />
          {series.map((s, i) => (
            <Line key={s.chave} dataKey={s.chave} name={s.nome} stroke={s.cor ?? corCategoria(i)}
                  dot={s.pontos ? { r: 3 } : false} strokeWidth={2} isAnimationActive={!menosMovimento} />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
