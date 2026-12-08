import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moedaCompacta } from "@/lib/format"
import type { PontoHistorico } from "@/types"
import { TooltipMoeda } from "@/kit/TooltipMoeda"

export function GraficoHistorico({ dados }: { dados: PontoHistorico[] }) {
  const semAnimacao = useMenosMovimento()
  if (dados.length === 0) return <p className="text-sm">Sem histórico disponível.</p>
  return (
    <div style={{ width: "100%", height: 320 }} role="img"
         aria-label="Gráfico dos últimos meses: barras de receitas e despesas e linha de investimentos">
      <ResponsiveContainer>
        <ComposedChart data={dados} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--borda)" vertical={false} />
          <XAxis dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} />
          <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
          <Tooltip content={<TooltipMoeda />} cursor={{ fill: "rgba(128,128,128,0.08)" }} />
          <Legend />
          <Bar dataKey="receitas" name="Receitas" fill="var(--cor-positivo)" radius={[4, 4, 0, 0]}
               isAnimationActive={!semAnimacao} animationDuration={700} />
          <Bar dataKey="despesas" name="Despesas" fill="var(--cor-negativo)" radius={[4, 4, 0, 0]}
               isAnimationActive={!semAnimacao} animationDuration={700} />
          <Line dataKey="investimentos" name="Investimentos" type="monotone" stroke="var(--cor-invest)"
                strokeWidth={2.5} dot={{ r: 4 }} isAnimationActive={!semAnimacao} animationDuration={900} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
