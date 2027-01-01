import { useEffect, useRef, useState } from "react"
import { useRota } from "@/lib/rota"

/** Card de empresa, como `core.empresas_por_setor.card`. */
export interface CardEmpresa { ticker: string; nome: string; tag: string; logo: string }

/** Um setor da grade: `total` conta a lista inteira, `cards` só os visíveis. */
export interface GrupoSetor { titulo: string; classificado: boolean; total: number; cards: CardEmpresa[] }

/** O que a grade lê do payload de setores (B3 e EUA têm o mesmo formato). */
export interface DadosGrade {
  vazio: string | null
  total: number
  mostradas: number
  restantes: number
  limite: number
  pagina: number
  setores: GrupoSetor[]
}

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

/** "N empresa(s)", como `rotulo_total` do core. */
const rotuloTotal = (n: number) => `${n} ${n === 1 ? "empresa" : "empresas"}`

function Card({ c }: { c: CardEmpresa }) {
  // Abre a análise da empresa: a aba 🔍 lê o ticker do endereço, como o ticker escolhido do Streamlit.
  const { mudarParams } = useRota()
  return (
    <button type="button" data-testid={`card-${c.ticker}`} onClick={() => mudarParams({ aba: "empresa", ticker: c.ticker })}
            aria-label={`Analisar ${c.ticker} — ${c.nome}`}
            className="flex items-center gap-3 rounded-lg border p-3 text-left transition-transform hover:-translate-y-0.5"
            style={{ background: "var(--cartao)", ...borda }}>
      <span className="relative inline-flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg text-sm font-bold"
            style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
        {c.ticker.slice(0, 1)}
        {c.logo && (
          <img src={c.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
               onError={(e) => { e.currentTarget.style.display = "none" }} />
        )}
      </span>
      <div className="min-w-0">
        <div className="text-sm font-extrabold">{c.ticker}</div>
        <div className="truncate text-sm" title={c.nome}>{c.nome}</div>
        <div className="truncate text-xs" style={suave} title={c.tag}>{c.tag}</div>
      </div>
    </button>
  )
}

function Setor({ g }: { g: GrupoSetor }) {
  return (
    <section aria-label={g.titulo} className="space-y-2">
      <div className="flex items-baseline justify-between border-b pb-1" style={borda}>
        <h4 className="font-semibold" style={g.classificado ? undefined : suave}>{g.titulo}</h4>
        <span className="text-xs" style={suave}>{rotuloTotal(g.total)}</span>
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 min-[112.5rem]:grid-cols-6">
        {g.cards.map((c) => <Card key={c.ticker} c={c} />)}
      </div>
    </section>
  )
}

/**
 * Grade de empresas por setor com "Mostrar mais", como `render_sector_grid` do Streamlit. `maisCards` pede de novo
 * à API com o limite novo; a lista fica na tela enquanto espera. A resposta nova sobe por `aoCarregar`: a tela
 * guarda a resposta inteira (`useRespostaAtual`), e avisos e detalhes acompanham os cards.
 */
export function GradeSetores<T extends DadosGrade>({ dados: d, aoCarregar, maisCards }: {
  dados: T
  aoCarregar: (nova: T) => void
  maisCards: (limite: number) => Promise<T>
}) {
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  // Resposta que chega depois de a grade sair da tela (uma busca nova) não sobe.
  const viva = useRef(true)
  useEffect(() => {
    viva.current = true
    return () => { viva.current = false }
  }, [])

  const mostrarMais = () => {
    setCarregando(true)
    setErro(null)
    maisCards(d.limite + d.pagina)
      .then((nova) => { if (viva.current) aoCarregar(nova) })
      .catch((e: unknown) => { if (viva.current) setErro(e instanceof Error ? e.message : String(e)) })
      .finally(() => { if (viva.current) setCarregando(false) })
  }

  if (d.vazio) return <p style={suave}>{d.vazio}</p>
  return (
    <div className="space-y-5">
      <p className="text-xs" style={suave}>Mostrando {d.mostradas} de {rotuloTotal(d.total)}.</p>
      {d.setores.map((g) => <Setor key={g.titulo} g={g} />)}
      {d.restantes > 0 && (
        <button type="button" onClick={mostrarMais} disabled={carregando}
                className="w-full rounded-md border px-3 py-2 text-sm" style={{ ...borda, background: "var(--cartao)" }}>
          {carregando ? "Carregando…" : `Mostrar mais empresas (${d.restantes} restantes)`}
        </button>
      )}
      {erro && <p role="alert" style={{ color: "var(--cor-negativo)" }}>Não foi possível carregar: {erro}</p>}
    </div>
  )
}
