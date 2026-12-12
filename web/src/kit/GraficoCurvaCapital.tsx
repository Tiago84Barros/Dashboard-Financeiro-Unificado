import { useState } from "react"
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { casasFixas, dataCompleta, mesAno } from "@/lib/format"

// Curva de capital (1 = valor inicial): cor por ativo, traço por tratamento. Os
// estilos e os valores (2 casas) chegam prontos da API; aqui só o desenho.

export interface SerieCurva { nome: string; cor: string; traco: "solid" | "dash" | "dot"; largura: number; visivel: boolean }
export interface PontoCurva { data: string; valores: Record<string, number | null> }

interface Props { series: SerieCurva[]; pontos: PontoCurva[]; rotulo: string; rotuloEixo?: string; altura?: number }

const TRACOS: Record<SerieCurva["traco"], string | undefined> = { solid: undefined, dash: "7 4", dot: "2 3" }

/** Capital no formato do Streamlit (`.2f×`), com vírgula decimal. */
const capital = (v: number | null | undefined): string => `${casasFixas(v, 2)}×`

const isoDeTempo = (t: number): string => new Date(t).toISOString().slice(0, 10)

interface ItemTooltip { payload?: { t: number } }
interface PropsTooltip { active?: boolean; payload?: ItemTooltip[]; pontos: PontoCurva[]; ativas: SerieCurva[] }

function TooltipCurva({ active, payload, pontos, ativas }: PropsTooltip) {
  const t = payload?.[0]?.payload?.t
  if (!active || t === undefined) return null
  const ponto = pontos.find((p) => Date.parse(p.data) === t)
  if (!ponto) return null
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      <div className="mb-1 font-semibold">{dataCompleta(ponto.data)}</div>
      {ativas.filter((s) => ponto.valores[s.nome] != null).map((s) => (
        <div key={s.nome} style={{ color: s.cor }}>{s.nome}: {capital(ponto.valores[s.nome])}</div>
      ))}
    </div>
  )
}

export function GraficoCurvaCapital({ series, pontos, rotulo, rotuloEixo, altura = 440 }: Props) {
  const [ligadas, setLigadas] = useState<Record<string, boolean>>(() => Object.fromEntries(series.map((s) => [s.nome, s.visivel])))
  const ligada = (s: SerieCurva) => ligadas[s.nome] ?? s.visivel
  const ativas = series.filter(ligada)
  const dados = pontos.map((p) => ({ t: Date.parse(p.data), ...p.valores }))
  if (pontos.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div>
      <div role="group" aria-label={`${rotulo} — legenda`} className="mb-2 flex flex-wrap items-center gap-1">
        {series.map((s) => (
          <button key={s.nome} type="button" aria-pressed={ligada(s)}
                  onClick={() => setLigadas((a) => ({ ...a, [s.nome]: !(a[s.nome] ?? s.visivel) }))}
                  className="inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-sm"
                  style={{ borderColor: ligada(s) ? "var(--cor-info)" : "var(--borda)", background: "var(--cartao)", color: "var(--texto)",
                           fontWeight: ligada(s) ? 600 : 400, opacity: ligada(s) ? 1 : 0.6 }}>
            <svg aria-hidden="true" width="22" height="8">
              <line x1="1" y1="4" x2="21" y2="4" stroke={s.cor} strokeWidth={s.largura} strokeDasharray={TRACOS[s.traco]} />
            </svg>
            {s.nome}
          </button>
        ))}
      </div>
      <div role="img" aria-label={rotulo} style={{ height: altura }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={dados} margin={{ top: 12, right: 16, left: 8, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
            <XAxis dataKey="t" type="number" scale="time" domain={["dataMin", "dataMax"]} stroke="var(--texto-suave)"
                   tickFormatter={(t: number) => mesAno(isoDeTempo(t))} />
            <YAxis stroke="var(--texto-suave)" domain={["auto", "auto"]} tickFormatter={(v: number) => casasFixas(v, 2)}
                   label={rotuloEixo ? { value: rotuloEixo, angle: -90, position: "insideLeft", fill: "var(--texto-suave)", fontSize: 11, dy: 70 } : undefined} />
            <Tooltip content={<TooltipCurva pontos={pontos} ativas={ativas} />} />
            {ativas.map((s) => (
              <Line key={s.nome} type="linear" dataKey={s.nome} name={s.nome} stroke={s.cor} strokeWidth={s.largura}
                    strokeDasharray={TRACOS[s.traco]} dot={{ r: 2.5, fill: s.cor, strokeWidth: 0 }}
                    connectNulls isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
