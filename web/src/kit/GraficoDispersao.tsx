import { CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis, usePlotArea, useXAxisScale, useYAxisScale } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { decimal } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { posicionarNomes, type PontoNaTela } from "./nomesNoGrafico"

/** Um ponto: `nome` diz qual item ele é; `grupo` dá a cor (uma série por grupo); `tamanho`, o raio. */
interface Ponto { x: number; y: number; nome?: string; grupo?: string; tamanho?: number }
type Formatar = (v: number | null) => string
/** Linha de comparação: um valor fixo num dos eixos, com o nome escrito ao lado. */
export interface Referencia { eixo: "x" | "y"; valor: number; rotulo: string }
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
  /** Só quando os dois eixos têm unidades diferentes; sem eles, valem `formatar` e `formatarEixo`. */
  formatarX?: Formatar
  formatarEixoX?: (v: number) => string
  altura?: number
  referencias?: Referencia[]
  /** Cor fixa por grupo; grupo sem cor usa a ordem de aparição. */
  cores?: Record<string, string>
  /** Grupo cujos pontos levam o nome escrito ao lado. */
  grupoComNome?: string
}

interface DicaProps {
  active?: boolean
  payload?: { payload?: Partial<Ponto> }[]
  rotuloX: string
  rotuloY: string
  rotuloGrupo?: string
  rotuloTamanho?: string
  formatar?: Formatar
  formatarX?: Formatar
  formatarTamanho?: Formatar
}

const numero = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null)

/** A dica de um ponto: o nome dele no topo, depois as coordenadas, o grupo e o tamanho. */
export function TooltipDispersao({ active, payload, rotuloX, rotuloY, rotuloGrupo, rotuloTamanho,
                                   formatar = decimal, formatarX = formatar,
                                   formatarTamanho = decimal }: DicaProps) {
  const p = payload?.[0]?.payload
  if (!active || !p) return null
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      {p.nome && <div className="mb-1 font-semibold">{p.nome}</div>}
      <div>{rotuloX}: {formatarX(numero(p.x))}</div>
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

const LARGURA_MINIMA_PARA_NOMES = 480

/** Os nomes do grupo escolhido, cada um num lugar livre perto do seu ponto. */
function Nomes({ comNome, outros }: { comNome: Ponto[]; outros: Ponto[] }) {
  const area = usePlotArea()
  const escalaX = useXAxisScale()
  const escalaY = useYAxisScale()
  // Em tela estreita não cabem: o nome segue na dica de cada ponto.
  if (!area || !escalaX || !escalaY || area.width < LARGURA_MINIMA_PARA_NOMES) return null
  const naTela = (p: Ponto): PontoNaTela[] => {
    const x = escalaX(p.x)
    const y = escalaY(p.y)
    return x === undefined || y === undefined ? [] : [{ x, y, nome: p.nome }]
  }
  return (
    <g style={{ pointerEvents: "none" }}>
      {posicionarNomes(comNome.flatMap(naTela), outros.flatMap(naTela), area).map((n) => (
        <g key={n.nome}>
          {n.ligado && <line x1={n.deX} y1={n.deY} x2={n.x} y2={n.y} stroke="var(--texto-suave)" strokeWidth={1} />}
          <text x={n.x} y={n.y} textAnchor={n.ancora} dominantBaseline="central" fontSize={11} fill="var(--texto)"
                stroke="var(--cartao)" strokeWidth={3} paintOrder="stroke">{n.nome}</text>
        </g>
      ))}
    </g>
  )
}

export function GraficoDispersao({ rotulo, pontos, rotuloX, rotuloY, rotuloGrupo, rotuloTamanho, formatar = decimal,
                                   formatarEixo = decimal, formatarTamanho = decimal, formatarX = formatar,
                                   formatarEixoX = formatarEixo, altura = 300, referencias = [], cores = {},
                                   grupoComNome }: Props) {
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
          <XAxis type="number" dataKey="x" name={rotuloX} stroke="var(--texto-suave)" tickFormatter={formatarEixoX} />
          <YAxis type="number" dataKey="y" name={rotuloY} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          {comTamanho && <ZAxis type="number" dataKey="tamanho" range={[40, 400]} />}
          <Tooltip cursor={{ strokeDasharray: "3 3" }}
                   content={<TooltipDispersao rotuloX={rotuloX} rotuloY={rotuloY} rotuloGrupo={rotuloGrupo}
                                              rotuloTamanho={rotuloTamanho} formatar={formatar} formatarX={formatarX}
                                              formatarTamanho={formatarTamanho} />} />
          {comGrupo && <Legend itemSorter={null} wrapperStyle={{ fontSize: 12 }} />}
          {referencias.map((r) => (
            <ReferenceLine key={r.rotulo} {...{ [r.eixo]: r.valor }} ifOverflow="extendDomain" strokeDasharray="6 4"
                           stroke="var(--texto-suave)"
                           label={{ value: r.rotulo, fill: "var(--texto-suave)", fontSize: 11,
                                    position: r.eixo === "y" ? "insideBottomRight" : "insideTopRight" }} />
          ))}
          {series.map((s, i) => (
            <Scatter key={s.nome ?? "-"} name={s.nome ?? rotulo} data={s.pontos} isAnimationActive={!menosMovimento}
                     fill={(s.nome !== undefined ? cores[s.nome] : undefined) ?? corCategoria(i)} />
          ))}
          {grupoComNome !== undefined && (
            <Nomes comNome={pontos.filter((p) => p.grupo === grupoComNome)}
                   outros={pontos.filter((p) => p.grupo !== grupoComNome)} />
          )}
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  )
}
