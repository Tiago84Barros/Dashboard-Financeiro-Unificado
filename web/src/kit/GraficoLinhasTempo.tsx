import { useState } from "react"
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { dataCompleta, mesAno, percentual } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

export interface SerieTempo { nome: string; cor: string; visivel: boolean; final_texto: string }
export interface PontoTempo { data: string; valores: Record<string, number | null>; textos: Record<string, string> }
export interface MarcoTempo { data: string; rotulo: string; descricao: string; tom: string }

interface Props { series: SerieTempo[]; pontos: PontoTempo[]; marcos?: MarcoTempo[]; altura?: number; rotulo: string }

const isoDeTempo = (t: number): string => new Date(t).toISOString().slice(0, 10)

interface RotuloMarcoProps { viewBox?: { x?: number; y?: number }; marco: MarcoTempo; nivel: number; direita: boolean }

function RotuloMarco({ viewBox, marco, nivel, direita }: RotuloMarcoProps) {
  const x = viewBox?.x ?? 0
  const y = (viewBox?.y ?? 0) + 10 + nivel * 12
  return (
    <text x={x + (direita ? -3 : 3)} y={y} textAnchor={direita ? "end" : "start"} fontSize={10} fill={corDoTom(marco.tom as Tom)}>
      <title>{marco.descricao}</title>
      {marco.rotulo}
    </text>
  )
}

interface ItemTooltip { payload?: { t: number } }
interface PropsTooltip { active?: boolean; payload?: ItemTooltip[]; pontos: PontoTempo[]; ativas: SerieTempo[] }

function TooltipTempo({ active, payload, pontos, ativas }: PropsTooltip) {
  const t = payload?.[0]?.payload?.t
  if (!active || t === undefined) return null
  const ponto = pontos.find((p) => Date.parse(p.data) === t)
  if (!ponto) return null
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      <div className="mb-1 font-semibold">{dataCompleta(ponto.data)}</div>
      {ativas.filter((s) => ponto.valores[s.nome] != null && ponto.textos[s.nome]).map((s) => (
        <div key={s.nome} style={{ color: s.cor }}>{s.nome}: {ponto.textos[s.nome]}</div>
      ))}
    </div>
  )
}

export function GraficoLinhasTempo({ series, pontos, marcos = [], altura = 320, rotulo }: Props) {
  const [ligadas, setLigadas] = useState<Record<string, boolean>>(() => Object.fromEntries(series.map((s) => [s.nome, s.visivel])))
  const ativas = series.filter((s) => ligadas[s.nome] ?? s.visivel)
  const dados = pontos.map((p) => ({ t: Date.parse(p.data), ...p.valores }))
  const tMin = dados.length ? dados[0].t : 0
  const tMax = dados.length ? dados[dados.length - 1].t : 0
  const alternar = (nome: string) => setLigadas((a) => ({ ...a, [nome]: !(a[nome] ?? true) }))
  if (pontos.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div>
      <div role="group" aria-label={`${rotulo} — legenda`} className="mb-2 flex flex-wrap items-center gap-1">
        {series.map((s) => {
          const ligada = ligadas[s.nome] ?? s.visivel
          return (
            <button key={s.nome} type="button" aria-pressed={ligada} onClick={() => alternar(s.nome)}
                    className="inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-sm"
                    style={{ borderColor: ligada ? "var(--cor-info)" : "var(--borda)", background: "var(--cartao)", color: "var(--texto)",
                             fontWeight: ligada ? 600 : 400, opacity: ligada ? 1 : 0.6 }}>
              <span aria-hidden="true" className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: s.cor }} />
              {s.nome} {s.final_texto}
            </button>
          )
        })}
      </div>
      <div role="img" aria-label={rotulo} style={{ height: altura }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={dados} margin={{ top: 28, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
            <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} stroke="var(--texto-suave)"
                   tickFormatter={(t: number) => mesAno(isoDeTempo(t))} />
            <YAxis stroke="var(--texto-suave)" tickFormatter={(v: number) => percentual(v)} />
            <ReferenceLine y={0} stroke="var(--texto-suave)" strokeDasharray="4 4" />
            <Tooltip content={<TooltipTempo pontos={pontos} ativas={ativas} />} />
            {marcos.map((m, i) => {
              const t = Date.parse(m.data)
              const direita = tMax > tMin && (t - tMin) / (tMax - tMin) > 0.8
              return (
                <ReferenceLine key={`${m.data}-${m.rotulo}-${i}`} x={t} stroke={corDoTom(m.tom as Tom)} strokeDasharray="2 3"
                               label={<RotuloMarco marco={m} nivel={i % 2} direita={direita} />} />
              )
            })}
            {ativas.map((s) => (
              <Line key={s.nome} type="monotone" dataKey={s.nome} name={s.nome} stroke={s.cor} strokeWidth={2}
                    dot={false} connectNulls isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
