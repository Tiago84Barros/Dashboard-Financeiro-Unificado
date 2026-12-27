import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, percentual } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { rotuloPercentual } from "./rotuloPizza"
import { TooltipMoeda } from "./TooltipMoeda"

interface Fatia { nome: string; valor: number; cor?: string | null }
interface Props { rotulo: string; dados: Fatia[]; formatar?: (v: number | null) => string; rosca?: boolean; altura?: number; legenda?: boolean }

/**
 * Pizza (ou rosca) com o percentual de cada fatia escrito dentro dela e a
 * legenda ao lado, com nome e percentual. Em tela estreita a legenda desce.
 * O percentual é a parte da fatia na soma das fatias positivas, o mesmo nas
 * duas posições. `legenda={false}` é para quem desenha a própria legenda.
 */
export function GraficoPizza({ rotulo, dados, formatar = moeda, rosca = true, altura = 300, legenda = true }: Props) {
  const menosMovimento = useMenosMovimento()
  if (dados.length === 0) return <p style={{ color: "var(--texto-suave)" }}>Sem dados para mostrar.</p>
  const soma = dados.reduce((s, f) => s + (f.valor > 0 ? f.valor : 0), 0)
  const fatias = dados.map((f, i) => ({
    ...f, cor: f.cor ?? corCategoria(i), pct: soma > 0 && f.valor > 0 ? (f.valor / soma) * 100 : null,
  }))
  return (
    <div className="flex flex-wrap items-center gap-4">
      <div role="img" aria-label={rotulo} style={{ height: altura, flex: "1 1 240px", minWidth: 200 }}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={fatias} dataKey="valor" nameKey="nome" innerRadius={rosca ? "55%" : 0} outerRadius="90%"
                 isAnimationActive={!menosMovimento} label={rotuloPercentual("pct")} labelLine={false}>
              {fatias.map((f) => <Cell key={f.nome} fill={f.cor} stroke="var(--cartao)" />)}
            </Pie>
            <Tooltip content={<TooltipMoeda formatar={formatar} />} />
          </PieChart>
        </ResponsiveContainer>
      </div>
      {legenda && <ul aria-label={`Legenda: ${rotulo}`} className="text-sm" style={{ flex: "1 1 160px", minWidth: 150 }}>
        {fatias.map((f) => (
          <li key={f.nome} data-testid={`fatia-${f.nome}`} className="flex items-center justify-between gap-2 py-0.5">
            <span className="flex min-w-0 items-center gap-2">
              <span aria-hidden className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: f.cor }} />
              <span className="truncate" title={f.nome}>{f.nome}</span>
            </span>
            <span className="shrink-0 font-semibold" style={{ color: "var(--texto-suave)" }}>{percentual(f.pct)}</span>
          </li>
        ))}
      </ul>}
    </div>
  )
}
