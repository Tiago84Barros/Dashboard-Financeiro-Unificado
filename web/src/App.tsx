import { useEffect, useState } from "react"
import { Avisos } from "@/components/Avisos"
import { Cabecalho } from "@/components/Cabecalho"
import { Cartao } from "@/components/Cartao"
import { GraficoAnoAno } from "@/components/GraficoAnoAno"
import { GraficoCategorias } from "@/components/GraficoCategorias"
import { GraficoHistorico } from "@/components/GraficoHistorico"
import { KpiGrid } from "@/components/KpiGrid"
import { RaioX } from "@/components/RaioX"
import { Secao } from "@/components/Secao"
import { useTema } from "@/hooks/useTema"
import { buscarDashboard } from "@/lib/api"
import type { Dashboard } from "@/types"

export default function App() {
  const { tema, alternar } = useTema()
  const [dados, setDados] = useState<Dashboard | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    buscarDashboard().then(setDados).catch((e: Error) => setErro(e.message))
  }, [])

  return (
    <main className="mx-auto max-w-6xl p-6">
      {erro && <p role="alert" style={{ color: "var(--cor-negativo)" }}>Não foi possível carregar: {erro}</p>}
      {!dados && !erro && <p style={{ color: "var(--texto-suave)" }}>Carregando…</p>}
      {dados && (
        <>
          <Cabecalho meta={dados.meta} tema={tema} alternar={alternar} />
          <KpiGrid kpis={dados.kpis} meta={dados.meta} />
          {dados.leitura_mes && (
            <p className="mt-4 rounded-md border p-3 text-sm" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
              <strong>Leitura do mês.</strong> {dados.leitura_mes} Os valores acima são fatos do período.
            </p>
          )}
          {dados.meta.tem_caixa && (
            <Secao titulo="Evolução financeira"
                   subtitulo="Receitas, despesas e investimentos dos últimos 6 meses, as categorias que mais pesam no ano e o comparativo ano a ano.">
              <Cartao><GraficoHistorico dados={dados.historico_6m} /></Cartao>
              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <Cartao titulo={`Despesas por categoria (${dados.categorias_ano.ano})`}>
                  <GraficoCategorias ano={dados.categorias_ano.ano} itens={dados.categorias_ano.itens} />
                </Cartao>
                <Cartao titulo="Comparativo ano a ano"><GraficoAnoAno dados={dados.ano_a_ano} /></Cartao>
              </div>
            </Secao>
          )}
          {dados.meta.tem_carteira && <RaioX dados={dados.raio_x} />}
          <Avisos avisos={dados.avisos} />
        </>
      )}
    </main>
  )
}
