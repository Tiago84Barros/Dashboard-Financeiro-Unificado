import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, moedaCompacta } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { type ExtraTooltip, TooltipMoeda } from "./TooltipMoeda"

export interface Serie { chave: string; nome: string; cor?: string; pontos?: boolean; area?: boolean }

interface Props {
  rotulo: string
  dados: Record<string, number | string | null>[]
  categoria: string
  series: Serie[]
  formatar?: (v: number | null) => string
  formatarEixo?: (v: number) => string
  empilhado?: boolean
  altura?: number
  /** Barras deitadas: nomes longos (estabelecimentos) ficam legíveis no eixo vertical. */
  horizontal?: boolean
  /** Linha tracejada num valor (ex.: a média); o valor vem pronto da API. */
  referencia?: { valor: number; rotulo: string }
  /** Com `empilhado`: positivos empilham acima de zero e negativos abaixo. */
  sinal?: boolean
  /** Valores da linha de dados mostrados só na dica, sem virar série. */
  extrasTooltip?: ExtraTooltip[]
}

export function GraficoBarras({ rotulo, dados, categoria, series, formatar = moeda, formatarEixo = moedaCompacta, empilhado = false, altura = 300, horizontal = false, referencia, sinal = false, extrasTooltip }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  return (
    <div role="img" aria-label={rotulo} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={dados} layout={horizontal ? "vertical" : "horizontal"}
                  stackOffset={empilhado && sinal ? "sign" : undefined}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" />
          {horizontal ? (
            <>
              <XAxis type="number" stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
              <YAxis type="category" dataKey={categoria} width={150} interval={0} stroke="var(--texto-suave)" />
            </>
          ) : (
            <>
              <XAxis dataKey={categoria} stroke="var(--texto-suave)" />
              <YAxis stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
            </>
          )}
          <Tooltip content={<TooltipMoeda formatar={formatar} extras={extrasTooltip} />} />
          <Legend />
          {referencia && !horizontal && (
            <ReferenceLine y={referencia.valor} ifOverflow="extendDomain" strokeDasharray="6 4" stroke="var(--texto-suave)"
                           label={{ value: referencia.rotulo, fill: "var(--texto-suave)", position: "insideTopRight" }} />
          )}
          {series.map((s, i) => (
            <Bar key={s.chave} dataKey={s.chave} name={s.nome} fill={s.cor ?? corCategoria(i)}
                 stackId={empilhado ? "pilha" : undefined} isAnimationActive={!menosMovimento} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
