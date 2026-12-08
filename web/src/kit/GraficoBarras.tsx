import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, moedaCompacta } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { TooltipMoeda } from "./TooltipMoeda"

export interface Serie { chave: string; nome: string; cor?: string }

interface Props {
  rotulo: string
  dados: Record<string, number | string | null>[]
  categoria: string
  series: Serie[]
  formatar?: (v: number | null) => string
  formatarEixo?: (v: number) => string
  empilhado?: boolean
  altura?: number
}

export function GraficoBarras({ rotulo, dados, categoria, series, formatar = moeda, formatarEixo = moedaCompacta, empilhado = false, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={dados}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis dataKey={categoria} stroke="var(--texto-suave)" />
          <YAxis stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <Tooltip content={<TooltipMoeda formatar={formatar} />} />
          <Legend />
          {series.map((s, i) => (
            <Bar key={s.chave} dataKey={s.chave} name={s.nome} fill={s.cor ?? corCategoria(i)}
                 stackId={empilhado ? "pilha" : undefined} isAnimationActive={!menosMovimento} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
