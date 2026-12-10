import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"

interface Eixo { rotulo: string; nota: number }
interface Props { rotulo: string; eixos: Eixo[]; altura?: number }

const nota = (v: unknown) => `${Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}/10`

export function GraficoRadar({ rotulo, eixos, altura = 320 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (eixos.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={eixos}>
          <PolarGrid stroke="var(--borda)" />
          <PolarAngleAxis dataKey="rotulo" stroke="var(--texto-suave)" />
          <PolarRadiusAxis domain={[0, 10]} stroke="var(--texto-suave)" />
          <Tooltip formatter={(v) => nota(v)}
                   contentStyle={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }} />
          <Radar name="Nota" dataKey="nota" stroke="var(--cor-info)" fill="var(--cor-info)" fillOpacity={0.15}
                 isAnimationActive={!menosMovimento} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  )
}
