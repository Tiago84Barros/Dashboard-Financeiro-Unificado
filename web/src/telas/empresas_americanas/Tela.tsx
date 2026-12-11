import { useEffect, useRef, useState } from "react"
import type { FormEvent } from "react"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { useRota } from "@/lib/rota"
import { DetalhesTecnicos } from "@/telas/investimentos/Risco"
import { buscarSetores } from "./api"
import { AbaCriacao } from "./Criacao"
import { AbaEmpresa } from "./Empresa"
import type { CardEmpresa, GrupoSetor, SetoresEua } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const NA_STREAMLIT = "Esta aba ainda está no Streamlit."

/** "N empresa(s)", como `rotulo_total` do core. */
const rotuloTotal = (n: number) => `${n} ${n === 1 ? "empresa" : "empresas"}`

/** Abre a análise da empresa: a aba 🔍 lê o ticker do endereço, como o `us_selected_ticker` do Streamlit. */
function useAbrirAnalise() {
  const { mudarParams } = useRota()
  return (ticker: string) => mudarParams({ aba: "empresa", ticker })
}

function Card({ c }: { c: CardEmpresa }) {
  const abrir = useAbrirAnalise()
  return (
    <button type="button" data-testid={`card-${c.ticker}`} onClick={() => abrir(c.ticker)}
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
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {g.cards.map((c) => <Card key={c.ticker} c={c} />)}
      </div>
    </section>
  )
}

function Lista({ inicial }: { inicial: SetoresEua }) {
  const [d, setD] = useState(inicial)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  // "Mostrar mais" busca de novo com mais cards, sem tirar a lista da tela enquanto espera.
  const mostrarMais = () => {
    setCarregando(true)
    setErro(null)
    buscarSetores(d.busca, d.limite + d.pagina)
      .then(setD)
      .catch((e: unknown) => setErro(e instanceof Error ? e.message : String(e)))
      .finally(() => setCarregando(false))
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

function Busca({ valor, aoBuscar }: { valor: string; aoBuscar: (b: string) => void }) {
  const [texto, setTexto] = useState(valor)
  const enviar = (e: FormEvent) => {
    e.preventDefault()
    aoBuscar(texto.trim())
  }
  return (
    <form role="search" onSubmit={enviar} className="flex gap-2">
      <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} maxLength={120}
             aria-label="Buscar empresa" placeholder="Ticker, nome ou setor"
             className="min-w-0 flex-1 rounded-md border px-3 py-2 text-sm" style={{ ...borda, background: "var(--cartao)" }} />
      <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ ...borda, background: "var(--cartao)" }}>
        Buscar
      </button>
    </form>
  )
}

function Conteudo({ d, aoBuscar }: { d: SetoresEua; aoBuscar: (b: string) => void }) {
  const abrir = useAbrirAnalise()
  // Ticker exato na busca abre a análise, uma vez por resposta (como o Streamlit troca de aba no rerun).
  const aberto = useRef<SetoresEua | null>(null)
  useEffect(() => {
    if (d.abrir && aberto.current !== d) {
      aberto.current = d
      abrir(d.abrir)
    }
  }, [d, abrir])
  const naStreamlit = <p style={suave}>{NA_STREAMLIT}</p>
  const setores = (
    <div className="space-y-4 pt-4">
      <Busca valor={d.busca} aoBuscar={aoBuscar} />
      {d.nota_abrir && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{d.nota_abrir}</p>}
      {d.nota_busca && <p className="text-sm" style={suave}>{d.nota_busca}</p>}
      <Lista key={`${d.busca}|${d.limite}`} inicial={d} />
    </div>
  )
  return (
    <div className="space-y-4">
      <header>
        <h2 className="text-xl font-semibold">{d.titulo}</h2>
        <p className="text-sm" style={suave}>{d.subtitulo}</p>
        <div className="mt-2 flex flex-wrap gap-2 text-xs">
          {d.metadados.filter((m) => m.valor).map((m) => (
            <span key={m.rotulo} className="rounded-full border px-3 py-1" style={borda}>
              {m.rotulo}: <strong>{m.valor}</strong>
            </span>
          ))}
        </div>
        <p className="mt-2 text-xs" style={suave}>{d.nota}</p>
      </header>
      <Avisos avisos={d.avisos} />
      <Abas rotulo="Empresas Americanas" abas={[
        { id: "setores", rotulo: "🏢 Empresas por Setor", conteudo: setores },
        { id: "empresa", rotulo: "🔍 Análise de Empresa", conteudo: <AbaEmpresa /> },
        { id: "criacao", rotulo: "🚀 Criação de Portfólio", conteudo: <AbaCriacao /> },
        { id: "avaliacao", rotulo: "🧠 Avaliação de Portfólio", conteudo: naStreamlit },
      ]} />
      <DetalhesTecnicos detalhes={d.detalhes} />
    </div>
  )
}

/**
 * Tela 🌎 Empresas Americanas (etapas 5a, 5b e 5c): só leitura — a lista de empresas por setor, com busca, a
 * análise de uma empresa e a criação de portfólio (sem salvar). Buscar pede a lista de novo à API, como o rerun
 * do Streamlit; a avaliação de portfólio segue lá.
 */
export function TelaEmpresasAmericanas() {
  const [busca, setBusca] = useState("")
  return (
    <CarregaDados buscar={() => buscarSetores(busca)} chave={busca}>
      {(d) => <Conteudo d={d} aoBuscar={setBusca} />}
    </CarregaDados>
  )
}
