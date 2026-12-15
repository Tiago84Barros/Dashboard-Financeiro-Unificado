import { TextoSimples } from "@/kit/TextoSimples"

const suave = { color: "var(--texto-suave)" }

/** "Detalhe técnico" de um bloco: no Streamlit vai para o registro; aqui fica recolhido. */
export function DetalhesTecnicos({ detalhes }: { detalhes: string[] }) {
  if (detalhes.length === 0) return null
  return (
    <details className="mt-3 text-xs" style={suave}>
      <summary className="cursor-pointer">Detalhe técnico</summary>
      <div className="mt-1 space-y-1 [&_div]:text-xs">
        {detalhes.map((d, i) => <TextoSimples key={i} texto={d} />)}
      </div>
    </details>
  )
}
