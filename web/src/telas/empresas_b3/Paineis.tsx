import { useState, type ReactNode } from "react"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { casasFixas, percentual, percentualDeFracao } from "@/lib/format"

type Grupo = { nome: string; valor: number }
type Empresa = { ticker: string; nome: string | null; setor: string | null; segmento: string | null }
const indicadores = {
  roic: "ROIC médio", dy: "DY médio", div_growth: "Cresc. anual dos dividendos",
  rec_growth: "Cresc. anual da receita", lucro_growth: "Cresc. anual do lucro",
  ret_12m: "Retorno do preço (12m)", price_growth_5y: "Cresc. anual do preço",
  vol_12m: "Volatilidade anualizada (12m)", max_drop_5y: "Queda máxima",
}
type Qualidade = Record<keyof typeof indicadores, number | null> & {
  ticker: string; debt_label: string; debt_ratio: number | null
}
export interface PainelB3 {
  ano: number | null
  empresas: (Empresa & { peso: number | null; logo: string; motivos: string[] })[]
  pizza: Grupo[]
  conviccao: Grupo[]
  setores: Grupo[]
  segmentos: Grupo[]
  qualidade: Qualidade[]
}

const caixa = { background: "var(--cartao)", borderColor: "var(--borda)" }
const suave = { color: "var(--texto-suave)" }

function Quadro({ titulo, children }: { titulo: string; children: ReactNode }) {
  const [aberto, abrir] = useState(false)
  return (
    <details className="rounded-xl border text-sm" style={caixa} onToggle={e => abrir(e.currentTarget.open)}>
      <summary className="cursor-pointer px-4 py-3 font-semibold">{titulo}</summary>
      {aberto && <div className="space-y-3 px-4 pb-4">{children}</div>}
    </details>
  )
}

function Barras({ dados, escala }: { dados: Grupo[]; escala?: number }) {
  if (!dados.length) return <p style={suave}>Sem dados disponíveis.</p>
  const max = escala ?? Math.max(...dados.map(d => d.valor))
  return (
    <ul className="space-y-2 text-xs">
      {dados.map(d => (
        <li key={d.nome} className="grid grid-cols-[minmax(5rem,30%)_1fr_3rem] items-center gap-2">
          <span className="break-words">{d.nome}</span>
          <div className="h-2 overflow-hidden rounded-full" style={{ background: "var(--borda)" }}>
            <div className="h-full rounded-full" style={{ width: `${100 * d.valor / max}%`, background: "var(--cor-info)" }} />
          </div>
          <span className="text-right tabular-nums">{casasFixas(d.valor, escala ? 1 : 0)}</span>
        </li>
      ))}
    </ul>
  )
}

function QualidadeEmpresas({ linhas }: { linhas: Qualidade[] }) {
  const [ticker, escolher] = useState("")
  const q = linhas.find(l => l.ticker === ticker) ?? linhas[0]
  if (!q) return <p>Indicadores indisponíveis.</p>
  return (
    <>
      <select aria-label="Empresa para análise de qualidade" className="rounded-md border p-2" style={caixa}
              value={q.ticker} onChange={e => escolher(e.target.value)}>
        {linhas.map(l => <option key={l.ticker}>{l.ticker}</option>)}
      </select>
      <dl className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {Object.entries(indicadores).map(([k, nome]) => (
          <div key={k} className="rounded-lg border p-3" style={caixa}>
            <dt className="text-xs" style={suave}>{nome}</dt>
            <dd className="mt-1 font-semibold">{percentualDeFracao(q[k as keyof typeof indicadores])}</dd>
          </div>
        ))}
        <div className="rounded-lg border p-3" style={caixa}>
          <dt className="text-xs" style={suave}>{q.debt_label}</dt>
          <dd className="mt-1 font-semibold">{q.debt_ratio === null ? "N/D" : casasFixas(q.debt_ratio, 2) + "×"}</dd>
        </div>
      </dl>
      <p className="text-xs" style={suave}>Fundamentos e preços da base B3. Médias, tendências e queda máxima usam até cinco anos de dados disponíveis. Dívida no último balanço disponível. N/D indica dados insuficientes.</p>
    </>
  )
}

export function Paineis({ p }: { p: PainelB3 }) {
  return (
    <div className="mt-6 space-y-3">
      <div>
        <h3 className="font-semibold">Empresas da carteira ({p.empresas.length}){p.ano && ` · ${p.ano}`}</h3>
        <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {p.empresas.map(c => (
            <li key={c.ticker} className="rounded-xl border p-4 text-sm" style={caixa}>
              <div className="flex items-center gap-2">
                {c.logo && <img src={c.logo} alt="" loading="lazy" className="size-8 rounded-md bg-white object-contain"
                                onError={e => { e.currentTarget.hidden = true }} />}
                <strong>{c.ticker}</strong>
                <span className="ml-auto font-semibold" style={{ color: "var(--cor-info)" }}>{percentualDeFracao(c.peso)}</span>
              </div>
              {c.nome !== c.ticker && <p className="mt-2 font-medium">{c.nome}</p>}
              <p className="mt-1 text-xs" style={suave}>{[c.setor, c.segmento].filter(Boolean).join(" · ")}</p>
              {c.motivos.map(m => <p className="mt-2 text-xs" key={m}>{m}</p>)}
            </li>
          ))}
        </ul>
      </div>
      <section className="rounded-xl border p-4" style={caixa}>
        <h3 className="mb-3 font-semibold">Distribuição setorial do portfólio sugerido</h3>
        <GraficoPizza rotulo="Peso da carteira por setor" dados={p.pizza} formatar={percentual} rosca={false} />
      </section>
      <Quadro titulo="🧩 Régua de Convicção">
        <p style={suave}>Nota da rota de valor, de 0 a 100.</p>
        <Barras dados={p.conviccao} escala={100} />
      </Quadro>
      <Quadro titulo="🧩 Diversificação e Concentração">
        <div className="grid gap-6 lg:grid-cols-2">
          <div><h4 className="mb-3 font-semibold">Empresas por setor</h4><Barras dados={p.setores} /></div>
          <div><h4 className="mb-3 font-semibold">Empresas por segmento · 12 maiores</h4><Barras dados={p.segmentos} /></div>
        </div>
      </Quadro>
      <Quadro titulo="🧩 Qualidade das Empresas">
        <QualidadeEmpresas linhas={p.qualidade} />
      </Quadro>
    </div>
  )
}
