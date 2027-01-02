import { Bar, BarChart, CartesianGrid, Cell, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, moedaCompacta } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { LEGENDA_COMPACTA } from "./legenda"
import { type ExtraTooltip, TooltipMoeda } from "./TooltipMoeda"

export interface Serie {
  chave: string; nome: string; cor?: string; pontos?: boolean; area?: boolean
  /** Na linha, liga dois pontos separados por meses sem dado. O padrão deixa o buraco. */
  ligar?: boolean
}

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
  /** Uma série só: cada barra com a cor da sua linha (`cor` do dado ou a da
   *  posição), a mesma regra da GraficoPizza, para os dois gráficos lado a
   *  lado falarem a mesma língua. A legenda some: a cor já nomeia a barra. */
  coresPorCategoria?: boolean
  /** Legenda menor (letra e quadradinho), para gráficos com muitas séries. */
  legendaCompacta?: boolean
  /** Largura do eixo de valores: "R$ 2,2 mil" não cabe nos 60 px de fábrica. */
  larguraEixo?: number
  /** Categoria em destaque: as barras das outras ficam apagadas. Nula ou fora dos dados, nada muda. */
  destaque?: string | null
}

export function GraficoBarras({ rotulo, dados, categoria, series, formatar = moeda, formatarEixo = moedaCompacta, empilhado = false, altura = 300, horizontal = false, referencia, sinal = false, extrasTooltip, coresPorCategoria = false, legendaCompacta = false, larguraEixo = 60, destaque = null }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  const temDestaque = destaque !== null && dados.some((d) => String(d[categoria]) === destaque)
  const apagada = (d: Record<string, number | string | null>) => temDestaque && String(d[categoria]) !== destaque
  return (
    <div role="img" aria-label={rotulo} aria-description={!horizontal ? referencia?.rotulo : undefined} style={{ height: altura }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={dados} layout={horizontal ? "vertical" : "horizontal"}
                  margin={referencia && !horizontal ? { top: 22, right: 5, bottom: 5, left: 5 } : undefined}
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
              <YAxis width={larguraEixo} stroke="var(--texto-suave)" tickFormatter={formatarEixo} />
            </>
          )}
          <Tooltip content={<TooltipMoeda formatar={formatar} extras={extrasTooltip} />} />
          {!coresPorCategoria && <Legend {...(legendaCompacta ? LEGENDA_COMPACTA : {})} />}
          {referencia && !horizontal && (
            <ReferenceLine y={referencia.valor} ifOverflow="extendDomain" strokeDasharray="6 4" stroke="var(--texto-suave)"
                           label={{ value: referencia.rotulo, position: "insideBottomRight", fontSize: 12, fontWeight: 600,
                                    fill: "var(--texto)", stroke: "var(--cartao)", strokeWidth: 4, paintOrder: "stroke" }} />
          )}
          {series.map((s, i) => (
            <Bar key={s.chave} dataKey={s.chave} name={s.nome} fill={s.cor ?? corCategoria(i)}
                 stackId={empilhado ? "pilha" : undefined} isAnimationActive={!menosMovimento}>
              {coresPorCategoria && i === 0 ? dados.map((d, j) => (
                <Cell key={String(d[categoria] ?? j)} fill={typeof d.cor === "string" && d.cor ? d.cor : corCategoria(j)}
                      fillOpacity={apagada(d) ? 0.2 : 1} />
              )) : temDestaque && dados.map((d, j) => (
                <Cell key={String(d[categoria] ?? j)} fillOpacity={apagada(d) ? 0.2 : 1} />
              ))}
            </Bar>
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
