import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"

interface Eixo { rotulo: string; nota: number }
/** `maximo`: topo da escala das notas (10 por padrão; a pontuação americana vai até 100). */
interface Props { rotulo: string; eixos: Eixo[]; altura?: number; maximo?: number }

const nota = (v: unknown, maximo: number) =>
  `${Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}/${maximo}`

// Quebra o rótulo em linhas de até ~13 caracteres, por palavra: rótulos longos
// ("Concentração Ativo Individual") saíam cortados na borda do cartão.
function linhas(texto: string, max = 13): string[] {
  const saida: string[] = []
  for (const palavra of texto.split(" ")) {
    const ultima = saida[saida.length - 1]
    if (ultima !== undefined && (ultima + " " + palavra).length <= max) saida[saida.length - 1] = `${ultima} ${palavra}`
    else saida.push(palavra)
  }
  return saida
}

interface PropsRotulo { x?: number | string; y?: number | string; textAnchor?: string; payload?: { value?: unknown } }

function RotuloEixo({ x = 0, y = 0, textAnchor = "middle", payload }: PropsRotulo) {
  const partes = linhas(String(payload?.value ?? ""))
  const ny = Number(y)
  // Linhas centradas no ponto do eixo: sobe metade do bloco.
  const inicio = ny - ((partes.length - 1) * 12) / 2
  return (
    <text x={Number(x)} y={inicio} textAnchor={textAnchor as "start" | "middle" | "end"} fontSize={11}
          fill="var(--texto-suave)" dominantBaseline="central">
      {partes.map((p, i) => <tspan key={i} x={Number(x)} dy={i === 0 ? 0 : 12}>{p}</tspan>)}
    </text>
  )
}

export function GraficoRadar({ rotulo, eixos, altura = 320, maximo = 10 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (eixos.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <RadarChart data={eixos} outerRadius="58%">
          <PolarGrid stroke="var(--borda)" />
          <PolarAngleAxis dataKey="rotulo" stroke="var(--texto-suave)" tick={(p: PropsRotulo) => <RotuloEixo {...p} />} />
          <PolarRadiusAxis domain={[0, maximo]} tick={false} axisLine={false} />
          <Tooltip formatter={(v) => nota(v, maximo)}
                   contentStyle={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }} />
          <Radar name="Nota" dataKey="nota" stroke="var(--cor-info)" fill="var(--cor-info)" fillOpacity={0.15}
                 isAnimationActive={!menosMovimento} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  )
}
