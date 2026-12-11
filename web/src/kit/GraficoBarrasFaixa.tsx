import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

export interface BarraFaixa { nome: string; valor: number; tom: Tom; texto: string; cor?: string; detalhes?: string[] }

interface Props {
  rotulo: string
  dados: BarraFaixa[]
  /** Eixo fixo (ex.: [0, 128] para deixar espaço ao texto depois de 100). Sem ele, 0 a 130% do maior valor. */
  dominio?: [number, number]
  marcas?: number[]
  /** Frase extra no passar do mouse. */
  dica?: string
  /** Formata os números do eixo (vem de lib/format). */
  formatarEixo?: (v: number) => string
  maxCaracteres?: number
  larguraCategoria?: number
  altura?: number
}

const cortar = (s: string, max: number) => (s.length <= max ? s : `${s.slice(0, max - 1).trimEnd()}…`)

function Dica({ active, payload, dica }: { active?: boolean; payload?: readonly { payload?: BarraFaixa }[]; dica?: string }) {
  const b = payload?.[0]?.payload
  if (!active || !b) return null
  return (
    <div className="rounded-md border px-3 py-2 text-xs shadow"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      <div className="font-semibold">{b.nome}</div>
      <div style={{ color: corDoTom(b.tom) }}>{b.texto}</div>
      {dica && <div style={{ color: "var(--texto-suave)" }}>{dica}</div>}
      {b.detalhes?.map((l, i) => <p key={i} className="mt-1" style={{ color: "var(--texto-suave)" }}>{l}</p>)}
    </div>
  )
}

/** Barras horizontais, uma cor por tom e o texto pronto (vindo da API) ao lado de cada barra. */
export function GraficoBarrasFaixa({ rotulo, dados, dominio, marcas, dica, formatarEixo, maxCaracteres = 28, larguraCategoria = 170, altura }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  const maior = Math.max(...dados.map((d) => d.valor), 0)
  const eixo: [number, number] = dominio ?? [0, maior > 0 ? maior * 1.3 : 1]
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura ?? Math.max(220, 32 * dados.length + 60) }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={dados} layout="vertical" margin={{ top: 4, right: 12, bottom: 4, left: 4 }}>
          <CartesianGrid horizontal={false} stroke="var(--borda)" />
          <XAxis type="number" domain={eixo} ticks={marcas} allowDataOverflow tickFormatter={formatarEixo} tick={{ fill: "var(--texto-suave)", fontSize: 11 }} />
          <YAxis type="category" dataKey="nome" width={larguraCategoria} interval={0}
                 tickFormatter={(s: string) => cortar(s, maxCaracteres)} tick={{ fill: "var(--texto)", fontSize: 12 }} />
          <Tooltip cursor={{ fill: "var(--borda)", opacity: 0.3 }} content={(p) => <Dica {...p} dica={dica} />} />
          <Bar dataKey="valor" isAnimationActive={!menosMovimento} radius={[0, 4, 4, 0]}>
            {dados.map((d, i) => <Cell key={i} fill={d.cor ?? corDoTom(d.tom)} />)}
            <LabelList dataKey="texto" position="right" style={{ fill: "var(--texto)", fontSize: 11 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
