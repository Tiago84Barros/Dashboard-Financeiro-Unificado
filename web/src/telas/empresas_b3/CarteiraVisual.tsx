import { useState, type ReactNode } from "react"
import { LogoAtivo } from "@/kit/LogoAtivo"
import { decimal, percentual, valido } from "@/lib/format"
import type { CelulaB3, TabelaB3 } from "./tipos"

// A carteira a comprar em desenho: uma linha por empresa, com a nota em anel, o
// valor justo sobre o preço e a folga de solvência em barras. Os dados são os da
// tabela da API (api/empresas_b3_criacao._COLUNAS_ROTA); nada é recalculado aqui.

type Linha = Record<string, CelulaB3>
/** Nome e logo da empresa, que a tabela não traz. */
export interface IdentidadeB3 { ticker: string; nome: string | null; logo: string }

const TICKER = "Ticker"
const NOTA = "Nota da rota"
const MARGEM = "Valor justo acima do preço (%)"
const FOLGA = "Folga de solvência"
const MOTIVO = "Por quê"
/** Separa o motivo das ressalvas no texto de core/b3_value_route. */
const MARCA_ATENCAO = " — atenção: "

const suave = { color: "var(--texto-suave)" }
const caixa = { background: "var(--cartao)", borderColor: "var(--borda)" }
const grade = "grid grid-cols-2 items-center gap-x-4 gap-y-3 lg:grid-cols-[11rem_4.5rem_minmax(0,1.5fr)_minmax(0,1fr)_minmax(0,1.5fr)]"

const numero = (v: CelulaB3 | undefined) => (typeof v === "number" && valido(v) ? v : null)
const limitar = (v: number) => Math.min(100, Math.max(0, v))

function separarMotivo(texto: string): { motivo: string; ressalvas: string[] } {
  const [motivo, resto] = texto.split(MARCA_ATENCAO)
  return { motivo, ressalvas: resto ? resto.split("; ").map((r) => r.charAt(0).toUpperCase() + r.slice(1)) : [] }
}

function ordenar(linhas: Linha[], chave: string, crescente: boolean): Linha[] {
  const sinal = crescente ? 1 : -1
  return [...linhas].sort((x, y) => {
    if (chave === TICKER) return sinal * String(x[TICKER]).localeCompare(String(y[TICKER]), "pt-BR")
    const a = numero(x[chave])
    const b = numero(y[chave])
    if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1
    return sinal * (a - b)
  })
}

function Anel({ nota }: { nota: number | null }) {
  return (
    <div className="relative size-14">
      <svg viewBox="0 0 56 56" aria-hidden className="size-full -rotate-90">
        <circle cx="28" cy="28" r="24" fill="none" stroke="var(--borda)" strokeWidth="5" />
        {nota !== null && nota > 0 && (
          <circle cx="28" cy="28" r="24" fill="none" stroke="var(--cor-info)" strokeWidth="5" strokeLinecap="round"
                  pathLength={100} strokeDasharray={`${limitar(nota)} 100`} />
        )}
      </svg>
      <span className="absolute inset-0 flex items-center justify-center text-sm font-semibold tabular-nums">{decimal(nota)}</span>
    </div>
  )
}

/** Rótulo da medida: visível no celular; na tela larga quem mostra é o cabeçalho. */
function Medida({ rotulo, className = "", children }: { rotulo: string; className?: string; children: ReactNode }) {
  return (
    <div className={`min-w-0 ${className}`}>
      <span className="mb-1 block text-xs lg:sr-only" style={suave}>{rotulo}</span>
      {children}
    </div>
  )
}

function Empresa({ linha, quem, escala, rotulo }: {
  linha: Linha; quem?: IdentidadeB3; escala: number; rotulo: (chave: string) => string
}) {
  const ticker = String(linha[TICKER])
  const margem = numero(linha[MARGEM])
  const folga = numero(linha[FOLGA])
  const { motivo, ressalvas } = separarMotivo(String(linha[MOTIVO] ?? ""))
  return (
    <li data-testid={`empresa-${ticker}`} className={`${grade} border-t py-3`} style={{ borderColor: "var(--borda)" }}>
      <div className="flex min-w-0 items-center gap-2">
        <LogoAtivo symbol={ticker} logo={quem?.logo} />
        <div className="min-w-0">
          <strong className="block text-sm">{ticker}</strong>
          {quem?.nome && quem.nome !== ticker && (
            <span className="block truncate text-xs" style={suave} title={quem.nome}>{quem.nome}</span>
          )}
        </div>
      </div>
      <Medida rotulo={rotulo(NOTA)} className="justify-self-end lg:justify-self-auto"><Anel nota={numero(linha[NOTA])} /></Medida>
      <Medida rotulo={rotulo(MARGEM)} className="col-span-2 lg:col-span-1">
        <div className="flex items-center gap-3">
          <div aria-hidden className="flex h-3 min-w-0 flex-1 gap-0.5">
            {margem !== null && (
              <>
                <div className="rounded-l-sm" style={{ width: `${(100 * 100) / escala}%`, background: "var(--texto-suave)", opacity: 0.45 }} />
                <div className="rounded-r-sm" style={{ width: `${(100 * Math.max(0, margem)) / escala}%`, background: "var(--cor-positivo)" }} />
              </>
            )}
          </div>
          <span className="w-16 shrink-0 text-right text-sm font-semibold tabular-nums">{percentual(margem, true)}</span>
        </div>
      </Medida>
      <Medida rotulo={rotulo(FOLGA)} className="col-span-2 lg:col-span-1">
        <div className="flex items-center gap-3">
          <div aria-hidden className="h-3 min-w-0 flex-1 overflow-hidden rounded-sm" style={{ background: "var(--borda)" }}>
            {folga !== null && <div className="h-full rounded-sm" style={{ width: `${limitar(folga)}%`, background: "var(--cor-invest)" }} />}
          </div>
          <span className="w-10 shrink-0 text-right text-sm font-semibold tabular-nums">{decimal(folga)}</span>
        </div>
      </Medida>
      <Medida rotulo={rotulo(MOTIVO)} className="col-span-2 text-xs lg:col-span-1">
        <p style={suave}>{motivo}</p>
        {ressalvas.map((r) => (
          <p key={r} className="mt-1 flex w-fit items-start gap-1.5 rounded-md px-2 py-1"
             style={{ background: "color-mix(in srgb, var(--cor-alerta) 14%, var(--cartao))" }}>
            <span aria-hidden style={{ color: "var(--cor-alerta)" }}>▲</span>
            <span><span className="sr-only">Atenção: </span>{r}</span>
          </p>
        ))}
      </Medida>
    </li>
  )
}

export function CarteiraVisual({ rotulo, tabela, empresas = [] }: {
  rotulo: string; tabela: TabelaB3; empresas?: IdentidadeB3[]
}) {
  const [chave, setChave] = useState(NOTA)
  const [crescente, setCrescente] = useState(false)
  const nomeDe = (c: string) => tabela.colunas.find((x) => x.chave === c)?.rotulo ?? c
  const ajudaDe = (c: string) => tabela.colunas.find((x) => x.chave === c)?.ajuda ?? undefined
  // O preço vale 100 em toda linha; a maior margem define o fim da barra.
  const escala = 100 + Math.max(0, ...tabela.linhas.map((l) => numero(l[MARGEM]) ?? 0))
  const quem = new Map(empresas.map((e) => [e.ticker, e]))
  return (
    <section className="rounded-xl border p-4" style={caixa}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 pb-3 text-xs">
        <label className="flex items-center gap-2">
          <span style={suave}>Ordenar por</span>
          <select value={chave} className="rounded-md border px-2 py-1.5" style={caixa}
                  onChange={(e) => { setChave(e.target.value); setCrescente(e.target.value === TICKER) }}>
            {[NOTA, MARGEM, FOLGA, TICKER].map((c) => <option key={c} value={c}>{nomeDe(c)}</option>)}
          </select>
        </label>
        <button type="button" className="rounded-md border px-2 py-1.5" style={caixa} onClick={() => setCrescente((v) => !v)}>
          {chave === TICKER ? (crescente ? "De A a Z" : "De Z a A") : crescente ? "Menor primeiro" : "Maior primeiro"}
        </button>
        <span className="flex items-center gap-3 lg:ml-auto" style={suave}>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2.5 rounded-sm" style={{ background: "var(--texto-suave)", opacity: 0.45 }} />Preço
          </span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2.5 rounded-sm" style={{ background: "var(--cor-positivo)" }} />Valor justo acima do preço
          </span>
        </span>
      </div>
      <div aria-hidden className={`${grade} max-lg:hidden pb-2 text-xs font-semibold`}>
        {[TICKER, NOTA, MARGEM, FOLGA, MOTIVO].map((c) => <span key={c} title={ajudaDe(c)}>{nomeDe(c)}</span>)}
      </div>
      <ul aria-label={rotulo}>
        {ordenar(tabela.linhas, chave, crescente).map((l) => (
          <Empresa key={String(l[TICKER])} linha={l} quem={quem.get(String(l[TICKER]))} escala={escala} rotulo={nomeDe} />
        ))}
      </ul>
    </section>
  )
}
