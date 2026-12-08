import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { decimal } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { TooltipMoeda } from "./TooltipMoeda"

interface Ponto { x: number; y: number; nome?: string }
interface Props {
  rotulo: string
  pontos: Ponto[]
  rotuloX: string
  rotuloY: string
  formatar?: (v: number | null) => string
  formatarEixo?: (v: number) => string
  altura?: number
}

export function GraficoDispersao({ rotulo, pontos, rotuloX, rotuloY, formatar = decimal, formatarEixo = decimal, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (pontos.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis type="number" dataKey="x" name={rotuloX} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <YAxis type="number" dataKey="y" name={rotuloY} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <Tooltip cursor={{ strokeDasharray: "3 3" }} content={<TooltipMoeda formatar={formatar} />} />
          <Scatter data={pontos} fill={corCategoria(0)} isAnimationActive={!menosMovimento} />
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
