import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { moeda, moedaCompacta } from "@/lib/format"
import type { AnoAno } from "@/types"
import { TooltipMoeda } from "@/kit/TooltipMoeda"

export function GraficoAnoAno({ dados }: { dados: AnoAno[] }) {
  const semAnimacao = useMenosMovimento()
  if (dados.length === 0) return <p className="text-sm">Sem histórico anual disponível.</p>
  const serie = dados.map((d) => ({ ...d, rotulo: String(d.ano) }))
  return (
    <div>
      <div style={{ width: "100%", height: 240 }} role="img"
           aria-label="Barras agrupadas de receitas, despesas e investimentos por ano">
        <ResponsiveContainer>
          <BarChart data={serie} margin={{ top: 10, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--borda)" vertical={false} />
            <XAxis dataKey="rotulo" stroke="var(--texto-suave)" fontSize={12} />
            <YAxis stroke="var(--texto-suave)" fontSize={12} tickFormatter={moedaCompacta} width={70} />
            <Tooltip content={<TooltipMoeda />} cursor={{ fill: "rgba(128,128,128,0.08)" }} />
            <Legend itemSorter={({ dataKey }) => ["receitas", "despesas", "investimentos"].indexOf(String(dataKey))} />
            <Bar dataKey="receitas" name="Receitas" fill="var(--cor-positivo)" radius={[4, 4, 0, 0]}
                 isAnimationActive={!semAnimacao} animationDuration={700} />
            <Bar dataKey="despesas" name="Despesas" fill="var(--cor-negativo)" radius={[4, 4, 0, 0]}
                 isAnimationActive={!semAnimacao} animationDuration={700} />
            <Bar dataKey="investimentos" name="Investimentos" fill="var(--cor-invest)" radius={[4, 4, 0, 0]}
                 isAnimationActive={!semAnimacao} animationDuration={700} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="mt-3 w-full text-sm">
        <thead><tr style={{ color: "var(--texto-suave)" }}>
          <th className="text-left">Ano</th><th className="text-right">Receitas</th>
          <th className="text-right">Despesas</th><th className="text-right">Investimentos</th>
        </tr></thead>
        <tbody>
          {dados.map((d) => (
            <tr key={d.ano} data-testid={`ano-${d.ano}`}>
              <td>{d.ano}</td><td className="text-right">{moeda(d.receitas)}</td>
              <td className="text-right">{moeda(d.despesas)}</td><td className="text-right">{moeda(d.investimentos)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
