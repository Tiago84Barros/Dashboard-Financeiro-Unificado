import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { percentual } from "@/lib/format"

export interface PontoFronteira { x: number; y: number }
export interface MarcadorGrafico extends PontoFronteira { nome: string; cor: string }

interface Props {
  rotulo: string
  /** Curva (x = risco, y = retorno), já em % e em ordem de risco, vinda da API. */
  pontos: PontoFronteira[]
  /** Pontos destacados, cada um com a sua cor (decidida na API). */
  marcadores: MarcadorGrafico[]
  cor: string
  rotuloX: string
  rotuloY: string
  altura?: number
}

interface ItemTooltip { payload?: { x?: number; y?: number; nome?: string } }

function TooltipFronteira({ active, payload, rotuloX, rotuloY }: { active?: boolean; payload?: ItemTooltip[]; rotuloX: string; rotuloY: string }) {
  const p = payload?.[0]?.payload
  if (!active || p?.x === undefined || p.y === undefined) return null
  return (
    <div role="tooltip" className="rounded-md border px-3 py-2 text-xs shadow-lg"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }}>
      {p.nome && <div className="mb-1 font-semibold">{p.nome}</div>}
      <div>{rotuloX}: {percentual(p.x)}</div>
      <div>{rotuloY}: {percentual(p.y)}</div>
    </div>
  )
}

/** Curva de risco × retorno com marcadores nomeados (ex.: fronteira eficiente). Só desenha. */
export function GraficoFronteira({ rotulo, pontos, marcadores, cor, rotuloX, rotuloY, altura = 360 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (pontos.length === 0 && marcadores.length === 0) {
    return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  }
  return (
    <figure className="m-0">
      <div role="img" aria-label={rotulo} style={{ height: altura }}>
        <ResponsiveContainer width="100%" height="100%">
          <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
            <XAxis type="number" dataKey="x" domain={["auto", "auto"]} stroke="var(--texto-suave)"
                   tickFormatter={(v: number) => percentual(v)} />
            <YAxis type="number" dataKey="y" domain={["auto", "auto"]} stroke="var(--texto-suave)"
                   tickFormatter={(v: number) => percentual(v)} />
            <ZAxis range={[24, 24]} />
            <Tooltip content={<TooltipFronteira rotuloX={rotuloX} rotuloY={rotuloY} />} />
            {/* Curva como Scatter com linha: no ScatterChart cada ponto e cada marcador tem o seu tooltip. */}
            <Scatter name={rotulo} data={pontos} fill={cor} line={{ stroke: cor, strokeWidth: 2 }} lineJointType="monotoneX"
                     isAnimationActive={!menosMovimento} />
            {marcadores.map((m) => (
              <Scatter key={m.nome} name={m.nome} data={[m]} fill={m.cor} shape="diamond" legendType="diamond"
                       isAnimationActive={!menosMovimento} />
            ))}
          </ScatterChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs" style={{ color: "var(--texto-suave)" }}>
        <span><span aria-hidden="true" style={{ color: cor }}>━ </span>{rotulo}</span>
        {marcadores.map((m) => (
          <span key={m.nome} data-testid="marcador-fronteira">
            <span aria-hidden="true" style={{ color: m.cor }}>◆ </span>{m.nome} ({percentual(m.x)}; {percentual(m.y)})
          </span>
        ))}
        <span>Eixos: {rotuloX} × {rotuloY}</span>
      </figcaption>
    </figure>
  )
}
