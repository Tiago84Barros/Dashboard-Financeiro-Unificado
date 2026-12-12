import { CartesianGrid, Legend, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { decimal } from "@/lib/format"
import { corCategoria } from "@/lib/tons"

/** Um ponto: `nome` diz qual item ele é; `grupo` dá a cor (uma série por grupo); `tamanho`, o raio. */
interface Ponto { x: number; y: number; nome?: string; grupo?: string; tamanho?: number }
type Formatar = (v: number | null) => string
interface Props {
  rotulo: string
  pontos: Ponto[]
  rotuloX: string
  rotuloY: string
  rotuloGrupo?: string
  rotuloTamanho?: string
  formatar?: Formatar
  formatarEixo?: (v: number) => string
  formatarTamanho?: Formatar
  altura?: number
}

interface DicaProps {
  active?: boolean
  payload?: { payload?: Partial<Ponto> }[]
  rotuloX: string
  rotuloY: string
  rotuloGrupo?: string
  rotuloTamanho?: string
  formatar?: Formatar
  formatarTamanho?: Formatar
}

const numero = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null)

/** A dica de um ponto: o nome dele no topo, depois as coordenadas, o grupo e o tamanho. */
export function TooltipDispersao({ active, payload, rotuloX, rotuloY, rotuloGrupo, rotuloTamanho,
                                   formatar = decimal, formatarTamanho = decimal }: DicaProps) {
  const p = payload?.[0]?.payload
  if (!active || !p) return null
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      {p.nome && <div className="mb-1 font-semibold">{p.nome}</div>}
      <div>{rotuloX}: {formatar(numero(p.x))}</div>
      <div>{rotuloY}: {formatar(numero(p.y))}</div>
      {p.grupo && <div style={{ color: "var(--texto-suave)" }}>{rotuloGrupo ?? "Grupo"}: {p.grupo}</div>}
      {p.tamanho !== undefined && (
        <div style={{ color: "var(--texto-suave)" }}>{rotuloTamanho ?? "Tamanho"}: {formatarTamanho(numero(p.tamanho))}</div>
      )}
    </div>
  )
}

/** Grupos na ordem em que aparecem; pontos sem grupo ficam numa série só. */
function agrupar(pontos: Ponto[]): { nome: string | undefined; pontos: Ponto[] }[] {
  const grupos = new Map<string | undefined, Ponto[]>()
  for (const p of pontos) {
    const lista = grupos.get(p.grupo)
    if (lista) lista.push(p)
    else grupos.set(p.grupo, [p])
  }
  return [...grupos].map(([nome, lista]) => ({ nome, pontos: lista }))
}

export function GraficoDispersao({ rotulo, pontos, rotuloX, rotuloY, rotuloGrupo, rotuloTamanho, formatar = decimal,
                                   formatarEixo = decimal, formatarTamanho = decimal, altura = 300 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (pontos.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  const series = agrupar(pontos)
  const comGrupo = series.some((s) => s.nome !== undefined)
  const comTamanho = pontos.some((p) => p.tamanho !== undefined)
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis type="number" dataKey="x" name={rotuloX} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <YAxis type="number" dataKey="y" name={rotuloY} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          {comTamanho && <ZAxis type="number" dataKey="tamanho" range={[40, 400]} />}
          <Tooltip cursor={{ strokeDasharray: "3 3" }}
                   content={<TooltipDispersao rotuloX={rotuloX} rotuloY={rotuloY} rotuloGrupo={rotuloGrupo}
                                              rotuloTamanho={rotuloTamanho} formatar={formatar}
                                              formatarTamanho={formatarTamanho} />} />
          {comGrupo && <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} />}
          {series.map((s, i) => (
            <Scatter key={s.nome ?? "-"} name={s.nome ?? rotulo} data={s.pontos} fill={corCategoria(i)}
                     isAnimationActive={!menosMovimento} />
          ))}
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
