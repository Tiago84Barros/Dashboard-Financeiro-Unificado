import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { corDoTom } from "@/lib/tons"
import { buscarDossie } from "./api"
import type { DossieEua } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

function Lista({ titulo, itens }: { titulo: string; itens: string[] }) {
  return (
    <div>
      <p className="text-sm font-semibold">{titulo}</p>
      {itens.length > 0
        ? <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">{itens.map((t) => <li key={t}>{t}</li>)}</ul>
        : <p className="mt-1 text-sm" style={suave}>—</p>}
    </div>
  )
}

/** Conteúdo do dossiê: selo, motivo, bandeiras por severidade e as duas listas das notas. */
export function ConteudoDossieEua({ d }: { d: DossieEua }) {
  if (d.vazio || !d.disponivel) {
    return (
      <div className="space-y-3">
        <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{d.vazio}</p>
        <Avisos avisos={d.avisos} />
        <DetalhesTecnicos detalhes={d.detalhes} />
      </div>
    )
  }
  return (
    <div className="space-y-4">
      {d.selo && (
        <span data-testid="selo-dossie" className="inline-block rounded-full border px-3 py-1 text-xs font-semibold"
              style={{ borderColor: corDoTom(d.selo.tom), color: corDoTom(d.selo.tom) }}>
          {d.selo.rotulo}
        </span>
      )}
      {d.classificacao && <p className="text-xs" style={suave}>{d.classificacao}</p>}
      {d.flags.risco.map((f) => (
        <p key={f} role="alert" className="rounded-md border px-3 py-2 text-sm"
           style={{ borderColor: "var(--cor-alerta)", color: "var(--cor-alerta)" }}>{f}</p>
      ))}
      {d.flags.contexto.map((f) => (
        <p key={f} className="rounded-md border px-3 py-2 text-sm"
           style={{ borderColor: "var(--cor-info)", color: "var(--cor-info)" }}>{f}</p>
      ))}
      <Avisos avisos={d.avisos} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Lista titulo="Tese / pontos fortes" itens={d.tese} />
        <Lista titulo="Condições de invalidação" itens={d.invalidacao} />
      </div>
      <DetalhesTecnicos detalhes={d.detalhes} />
    </div>
  )
}

/**
 * "📄 Dossiê, classificação e critérios avançados": fechado ao abrir, como o expander do Streamlit.
 * O dossiê só é pedido à API quando a pessoa abre a seção.
 */
export function DossieEmpresaEua({ symbol }: { symbol: string }) {
  const [aberto, setAberto] = useState(false)
  return (
    <details data-testid="dossie-eua" className="rounded-md border px-3 py-2" style={borda}
             onToggle={(e) => setAberto(e.currentTarget.open)}>
      <summary className="cursor-pointer text-sm font-semibold">📄 Dossiê, classificação e critérios avançados</summary>
      {aberto && (
        <div className="mt-3">
          <CarregaDados discreto buscar={() => buscarDossie(symbol)} chave={`dossie-eua-${symbol}`}>
            {(d) => <ConteudoDossieEua d={d} />}
          </CarregaDados>
        </div>
      )}
    </details>
  )
}
