import { useEffect, useState } from "react"
import { Avisos } from "@/components/Avisos"
import { Cabecalho } from "@/components/Cabecalho"
import { KpiGrid } from "@/components/KpiGrid"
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
          <Avisos avisos={dados.avisos} />
        </>
      )}
    </main>
  )
}
