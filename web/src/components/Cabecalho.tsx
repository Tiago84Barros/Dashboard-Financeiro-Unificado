import { Badge } from "@/components/ui/badge"
import { dataCurta } from "@/lib/format"
import { SeloFonte } from "@/kit/SeloFonte"
import type { Dashboard } from "@/types"

interface Props { meta: Dashboard["meta"]; tema: "claro" | "escuro"; alternar: () => void }

export function Cabecalho({ meta, tema, alternar }: Props) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">Dashboard Geral</h1>
        <div className="mt-2 flex flex-wrap gap-2">
          <SeloFonte rotulo={meta.fonte_rotulo} tom={meta.fonte_tom} />
          <Badge variant="outline">Período · {meta.periodo}</Badge>
          {meta.parcial_ate && <Badge variant="outline">Mês parcial · até {dataCurta(meta.parcial_ate)}</Badge>}
        </div>
      </div>
      <button
        type="button" onClick={alternar} data-testid="alternar-tema"
        className="rounded-md border px-3 py-1.5 text-sm"
        style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}
      >
        {tema === "claro" ? "🌙 Escuro" : "☀️ Claro"}
      </button>
    </header>
  )
}
