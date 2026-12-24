// Correlação, fatores, risco e papéis (etapa 4h2). Todo texto e número vem
// pronto de core.portfolio_global_analise via API; aqui só se exibe.
import { KpiCard } from "@/kit/KpiCard"
import { LogoAtivo } from "@/kit/LogoAtivo"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Coluna } from "@/kit/Tabela"
import { casasFixas } from "@/lib/format"
import type { AnalisePg, CardPapel, CartaoPg, ExposicaoFator, Logos, ParRedundante, TomLinha } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

const COR_DO_TOM: Record<TomLinha, string> = {
  positivo: "var(--cor-positivo)",
  negativo: "var(--cor-negativo)",
  alerta: "var(--cor-alerta)",
  neutro: "var(--texto-suave)",
}

/** Mesmo desenho dos cartões da leitura: a ajuda do Streamlit vira o `title`. */
export function Cartoes({ id, cartoes, colunas }: { id: string; cartoes: CartaoPg[]; colunas: string }) {
  return (
    <div data-testid={id} className={`grid gap-3 ${colunas}`}>
      {cartoes.map((c, i) => (
        <div key={c.id} title={c.ajuda}>
          <KpiCard id={`${id}-${c.id}`} titulo={c.titulo} valor={c.valor} detalhe={c.detalhe ?? ""} tom="texto"
                   cor={c.cor} atrasoMs={i * 40} />
        </div>
      ))}
    </div>
  )
}

function Indisponivel({ texto }: { texto: string }) {
  return <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{texto}</p>
}

const COLUNAS_PARES: Coluna<ParRedundante>[] = [
  { chave: "ativo1", rotulo: "Ativo 1", valor: (p) => p.ativo1, alinhar: "esq" },
  { chave: "ativo2", rotulo: "Ativo 2", valor: (p) => p.ativo2, alinhar: "esq" },
  { chave: "correlacao", rotulo: "Correlação", valor: (p) => p.correlacao,
    formatar: (v) => casasFixas(typeof v === "number" ? v : null, 2) },
]

function Correlacao({ c }: { c: AnalisePg["correlacao"] }) {
  return (
    <Secao titulo="Correlação e diversificação">
      {c.info ? <Indisponivel texto={c.info} /> : (
        <>
          <Cartoes id="correlacao" cartoes={c.cartoes} colunas="sm:grid-cols-3" />
          <div className="mt-3">
            {c.sem_pares
              ? <p className="text-sm" style={suave}>{c.sem_pares}</p>
              : (
                <>
                  <h4 className="mb-2 text-sm font-semibold">{c.titulo_pares}</h4>
                  <Tabela rotulo="Pares redundantes" colunas={COLUNAS_PARES} linhas={c.pares}
                          idLinha={(p) => `${p.ativo1}-${p.ativo2}`} />
                </>
              )}
          </div>
        </>
      )}
    </Secao>
  )
}

const num = (casas: number) => (v: number | string | null) => casasFixas(typeof v === "number" ? v : null, casas)

const COLUNAS_FATORES: Coluna<ExposicaoFator>[] = [
  { chave: "fator", rotulo: "Fator", valor: (l) => l.fator, alinhar: "esq" },
  { chave: "beta", rotulo: "Beta", valor: (l) => l.beta, formatar: num(3) },
  { chave: "erro_padrao", rotulo: "Erro-padrão", valor: (l) => l.erro_padrao, formatar: num(3) },
  { chave: "r2", rotulo: "R²", valor: (l) => l.r2, formatar: num(2) },
  { chave: "n_obs", rotulo: "Observações", valor: (l) => l.n_obs, formatar: (v) => String(v ?? "N/D") },
  { chave: "significativo", rotulo: "Significativo", valor: (l) => l.significativo, alinhar: "esq" },
]

function Fatores({ f }: { f: AnalisePg["fatores"] }) {
  // A API manda a nota sempre que há linhas; ela só vale para os fatores marcados com ⚠️.
  const semEvidencia = f.linhas.some((l) => l.significativo.startsWith("⚠️"))
  return (
    <Secao titulo="Exposição a fatores de risco">
      {f.info ? <Indisponivel texto={f.info} /> : (
        <>
          <Tabela rotulo="Exposição a fatores" colunas={COLUNAS_FATORES} linhas={f.linhas} idLinha={(l) => l.fator} />
          {f.nota && semEvidencia && (
            <div className="mt-2 text-xs" style={suave}>
              ⚠️ marca o fator sem evidência de exposição real: pode ser só ruído da amostra.
            </div>
          )}
        </>
      )}
    </Secao>
  )
}

function Risco({ r }: { r: AnalisePg["risco"] }) {
  return (
    <Secao titulo="Risco do patrimônio">
      {r.info ? <Indisponivel texto={r.info} /> : <Cartoes id="risco" cartoes={r.cartoes} colunas="sm:grid-cols-2 lg:grid-cols-4" />}
    </Secao>
  )
}

function Papel({ c, logo }: { c: CardPapel; logo?: string | null }) {
  const destaque = c.cumpre ? "var(--cor-info)" : "var(--cor-negativo)"
  return (
    <article data-testid={`papel-${c.symbol}`} aria-label={`Papel de ${c.symbol}`} className="rounded-md border p-3"
             style={{ background: "var(--cartao)", ...borda, borderLeft: `3px solid ${destaque}` }}>
      <details>
        <summary className="cursor-pointer list-none">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2">
              <LogoAtivo symbol={c.symbol} logo={logo} />
              <span className="font-extrabold">{c.symbol}</span>
            </span>
            <span className="text-[0.62rem] font-extrabold uppercase tracking-wider" style={{ color: destaque }}>{c.rotulo}</span>
          </div>
          {c.procedencia && <div className="mt-1 text-[0.63rem]" style={suave}>{c.procedencia}</div>}
          <span className="mt-1 block text-[0.65rem]" style={suave}>Ver detalhes</span>
        </summary>
        <div className="mt-3">
          <ul className="space-y-1">
            {c.linhas.map((l) => (
              <li key={l.titulo}>
                <div className="text-xs font-semibold" style={{ color: COR_DO_TOM[l.tom] }}>{l.icone} {l.titulo}</div>
                {l.detalhe && <div className="ml-4 text-[0.68rem]" style={suave}>{l.detalhe}</div>}
              </li>
            ))}
          </ul>
          {c.justificativa && (
            <p className="mt-2 border-t pt-2 text-[0.66rem]" style={{ ...suave, ...borda }}>{c.justificativa}</p>
          )}
        </div>
      </details>
    </article>
  )
}

function Papeis({ p, logos }: { p: AnalisePg["papeis"]; logos?: Logos }) {
  return (
    <Secao titulo="Papel estratégico por ativo">
      {p.info ? <Indisponivel texto={p.info} /> : (
        <div className="space-y-4">
          <Cartoes id="papeis" cartoes={[...(p.sem_papel ? [p.sem_papel] : []), ...p.por_papel]}
                   colunas="sm:grid-cols-3 lg:grid-cols-4" />
          {p.classes.map((cl) => (
            <section key={cl.id} aria-label={`Papéis — ${cl.titulo}`}>
              <h4 className="mb-2 text-sm font-semibold">{cl.titulo}</h4>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {cl.cards.map((c) => <Papel key={c.symbol} c={c} logo={logos?.get(c.symbol)} />)}
              </div>
            </section>
          ))}
        </div>
      )}
    </Secao>
  )
}

export function Analise({ a, logos }: { a: AnalisePg; logos?: Logos }) {
  return (
    <>
      <Correlacao c={a.correlacao} />
      <Fatores f={a.fatores} />
      <Risco r={a.risco} />
      <Papeis p={a.papeis} logos={logos} />
    </>
  )
}
