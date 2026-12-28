import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, moedaCompacta } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import type { Serie } from "./GraficoBarras"
import { LEGENDA_COMPACTA } from "./legenda"
import { type ExtraTooltip, TooltipMoeda } from "./TooltipMoeda"

interface Props {
  rotulo: string
  dados: Record<string, number | string | null>[]
  categoria: string
  series: Serie[]
  formatar?: (v: number | null) => string
  formatarEixo?: (v: number) => string
  altura?: number
  /** Valores da linha de dados mostrados só na dica, sem virar série. */
  extrasTooltip?: ExtraTooltip[]
  /** Linha horizontal tracejada de referência (ex.: a volatilidade do IFIX), com rótulo. */
  referencia?: { valor: number; rotulo: string; cor?: string }
  /** Legenda menor (letra e quadradinho), para gráficos com muitas séries. */
  legendaCompacta?: boolean
  /** Largura do eixo de valores. O padrão corta rótulos longos, como "R$ 120 mil". */
  larguraEixo?: number
}

export function GraficoLinha({ rotulo, dados, categoria, series, formatar = moeda, formatarEixo = moedaCompacta, altura = 300, extrasTooltip, referencia, legendaCompacta = false, larguraEixo = 60 }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={dados}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          <XAxis dataKey={categoria} stroke="var(--texto-suave)" />
          <YAxis width={larguraEixo} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
          <Tooltip content={<TooltipMoeda formatar={formatar} extras={extrasTooltip} />} />
          <Legend {...(legendaCompacta ? LEGENDA_COMPACTA : {})} />
          {referencia && (
            <ReferenceLine y={referencia.valor} ifOverflow="extendDomain" strokeDasharray="6 4" stroke={referencia.cor ?? "var(--texto-suave)"}
                           label={{ value: referencia.rotulo, fill: referencia.cor ?? "var(--texto-suave)", position: "insideTopRight" }} />
          )}
          {series.map((s, i) => {
            const cor = s.cor ?? corCategoria(i)
            return s.area ? (
              <Area key={s.chave} type="linear" dataKey={s.chave} name={s.nome} stroke={cor} fill={cor}
                    fillOpacity={0.18} strokeWidth={2} dot={s.pontos ? { r: 3 } : false} connectNulls={s.ligar} isAnimationActive={!menosMovimento} />
            ) : (
              <Line key={s.chave} dataKey={s.chave} name={s.nome} stroke={cor}
                    dot={s.pontos ? { r: 3 } : false} strokeWidth={2} connectNulls={s.ligar} isAnimationActive={!menosMovimento} />
            )
          })}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
