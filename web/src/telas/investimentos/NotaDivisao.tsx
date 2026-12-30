import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { casasFixas } from "@/lib/format"
import { estiloSuave } from "@/telas/configuracoes/estilos"
import { buscarNotaCriacao } from "./estrategiaApi"

const TITULO = "🧩 Onde este portfólio entra no seu patrimônio"

/** Situa a criação de um portfólio de uma classe só na divisão do patrimônio todo. Só informa; não muda a montagem. */
export function NotaDivisao({ mercado }: { mercado: "b3" | "fii" | "us" }) {
  const { estado } = useDados(() => buscarNotaCriacao(mercado), mercado)
  if (estado.tipo === "carregando") return null
  if (estado.tipo === "erro") {
    return <p className="mt-3 text-xs" style={estiloSuave}>Não foi possível ler a divisão do patrimônio agora.</p>
  }
  const n = estado.dados
  return (
    <section aria-label={TITULO} className="mt-4 space-y-2 rounded-md border border-l-4 px-3 py-3 text-sm"
             style={{ borderColor: "var(--borda)", borderLeftColor: "var(--cor-info)" }}>
      <h3 className="font-semibold">{TITULO}</h3>
      <Avisos avisos={n.aviso ? [n.aviso] : []} />
      <p>{n.texto}</p>
      {n.hoje && <p>{n.hoje}</p>}
      {n.etfs.length > 0 && (
        <ul className="list-disc space-y-1 pl-5" aria-label="Fundos de índice">
          {n.etfs.map((e) => (
            <li key={e.ticker}><strong>{e.ticker}</strong> ({e.nome}): {casasFixas(e.pct_total, 1)}% do patrimônio</li>
          ))}
        </ul>
      )}
      <DetalhesTecnicos detalhes={n.detalhes} />
    </section>
  )
}
