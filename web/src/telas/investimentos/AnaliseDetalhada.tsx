import { type ReactNode, useState } from "react"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { COR_TOM_IA as COR } from "./coresIA"
import { Item } from "./Confronto"
import { Bloco } from "./Inteligencia"
import { ResumoRelatoriosIA } from "./ResumoRelatoriosIA"
import type {
  AnaliseDetalhadaIA, AtivoDetalhadoIA, AvisoCenarioIA, BlocoDetalheIA, CelulaIA, ConfrontoAtivoIA, EtapaIA, FitRegrasIA,
  ResumoRelatoriosIA as ResumoIA,
} from "./tipos"

// 🔎 Análise detalhada por ativo (etapa 4g3). Só desenha o que a API manda
// (core.inteligencia_ativos_detalhe): nenhuma regra de decisão mora aqui. O resumo dos
// relatórios por IA (4g5) roda pelo botão; a leitura de Portfolio Fit por LLM fica no modo
// legado: aqui, só a nota.
// O Portfolio Fit pelas regras da política (4g4) vem pronto da API, com o tom de cada nível.

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const

/** Só http(s) vira link (a API já filtra; a web confere de novo). */
const linkSeguro = (url: string | null) => (url && /^https?:\/\//i.test(url) ? url : null)

function Link({ url, children }: { url: string | null; children: ReactNode }) {
  const u = linkSeguro(url)
  return u
    ? <a href={u} target="_blank" rel="noopener noreferrer" className="underline-offset-2 hover:underline"
         style={{ color: "var(--cor-info)" }}>{children}</a>
    : <>{children}</>
}

function Celula({ c }: { c: CelulaIA }) {
  return (
    <td className="px-2 py-1 align-top tabular-nums" colSpan={c.span > 1 ? c.span : undefined}>
      <span style={{ color: COR[c.tom] }} className={c.forte ? "font-semibold" : undefined}>
        <Link url={c.url}>{c.texto}</Link>
      </span>
      {c.sub && <div className="text-xs" style={suave}><Link url={c.sub_url}>{c.sub}</Link></div>}
    </td>
  )
}

function BlocoDetalhe({ b }: { b: BlocoDetalheIA }): ReactNode {
  switch (b.tipo) {
    case "grade":
      return (
        <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {b.itens.map((x, i) => (
            <div key={i} className="rounded-md border p-2" style={borda}>
              <dt className="text-xs" style={suave}>{x.rotulo}</dt>
              <dd className="text-sm font-semibold tabular-nums">{x.valor}</dd>
            </div>
          ))}
        </dl>
      )
    case "subtitulo": return <h6 className="pt-1 text-xs font-semibold uppercase tracking-wide" style={suave}>{b.texto}</h6>
    case "frases": return <div className="space-y-0.5">{b.itens.map((t, i) => <p key={i} className="text-sm font-semibold">{t}</p>)}</div>
    case "tabela":
      return (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            {b.cabecalho.length > 0 && (
              <thead><tr className="border-b" style={borda}>
                {b.cabecalho.map((h, i) => <th key={i} className="px-2 py-1 text-left text-xs font-semibold">{h}</th>)}
              </tr></thead>
            )}
            <tbody>
              {b.linhas.map((l, i) => <tr key={i} className="border-b" style={borda}>{l.map((c, j) => <Celula key={j} c={c} />)}</tr>)}
            </tbody>
          </table>
        </div>
      )
    case "pares":
      return (
        <ul className="space-y-1 text-sm">
          {b.itens.map((p, i) => (
            <li key={i}><b>{p.ticker}</b>{p.nome && <span style={suave}> · {p.nome}</span>} — {p.motivo}</li>
          ))}
        </ul>
      )
    case "citacoes":
      return (
        <div className="space-y-2">
          {b.itens.map((q, i) => (
            <blockquote key={i} className="border-l-2 pl-3 text-sm" style={borda}>
              <p>{q.texto}</p>
              <footer className="text-xs" style={suave}>— {q.fonte}</footer>
            </blockquote>
          ))}
        </div>
      )
    case "gatilhos":
      return (
        <ul className="space-y-1 text-sm">
          {b.itens.map((g, i) => (
            <li key={i}><b style={{ color: COR[g.tom] }} aria-hidden="true">{g.marca}</b> {g.texto}</li>
          ))}
        </ul>
      )
    case "destaque":
      return <p className="text-base font-semibold" style={{ color: COR[b.tom] }}>{b.texto}</p>
    default:
      return <Bloco b={b} />
  }
}

function Blocos({ blocos }: { blocos: BlocoDetalheIA[] }) {
  return <div className="space-y-2">{blocos.map((b, i) => <BlocoDetalhe key={i} b={b} />)}</div>
}

function Etapa({ e }: { e: EtapaIA }) {
  return (
    <section aria-label={`Etapa ${e.numero}`} className="rounded-lg border p-3"
             style={{ ...borda, background: "var(--cartao)", opacity: e.pendente ? 0.75 : undefined,
                      ...(e.tom ? { borderLeft: `4px solid ${COR[e.tom]}` } : {}) }}>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h5 className="text-sm font-semibold">{e.numero}. {e.titulo}</h5>
        {e.pendente && <span className="rounded-full border px-2 py-0.5 text-xs" style={{ ...borda, ...suave }}>em preparação</span>}
      </div>
      <Blocos blocos={e.blocos} />
    </section>
  )
}

function NotaLegado({ texto }: { texto: string }) {
  return <p role="note" className="rounded-md border border-dashed p-2 text-sm" style={{ ...borda, ...suave }}>{texto}</p>
}

function ListaFit({ titulo, itens, cor, vazio }: { titulo: string; itens: string[]; cor: string; vazio: string }) {
  return (
    <div className="mt-2">
      <div className="text-xs font-bold" style={{ color: cor }}>{titulo}</div>
      {itens.length > 0
        ? <ul className="list-disc space-y-0.5 pl-5 text-sm">{itens.map((x, i) => <li key={i}>{x}</li>)}</ul>
        : <p className="text-sm" style={suave}>{vazio}</p>}
    </div>
  )
}

/** "Portfolio Fit pelas regras da sua política": o mesmo cartão do Streamlit, sem LLM. */
function FitRegras({ f }: { f: FitRegrasIA }) {
  return (
    <section aria-label={f.titulo} className="rounded-lg border p-3" style={{ ...borda, background: "var(--cartao)" }}>
      <h5 className="text-sm font-bold">{f.titulo}</h5>
      <p className="text-xs" style={suave}>{f.sub}</p>
      <div className="mt-1 text-base font-bold" style={{ color: COR[f.tom] }}>{f.rotulo}</div>
      {f.bloqueios.length > 0 && <ListaFit titulo="Limites da política violados" itens={f.bloqueios} cor={COR.ruim} vazio={f.vazio} />}
      <ListaFit titulo="A favor" itens={f.a_favor} cor={COR.bom} vazio={f.vazio} />
      <ListaFit titulo="Contra" itens={f.contra} cor={COR.atencao} vazio={f.vazio} />
    </section>
  )
}

/** Aviso de revisão do cenário (só os sinais dos dados). Só avisa: nada muda. */
function AvisoCenario({ c }: { c: AvisoCenarioIA }) {
  return (
    <section role="status" className="rounded-lg border p-3" style={{ borderColor: COR.atencao, background: "var(--cartao)" }}>
      <div className="text-sm font-bold" style={{ color: COR.atencao }}>{c.frase}</div>
      <ListaFit titulo="Por quê" itens={c.motivos} cor="var(--texto)" vazio="" />
      <p className="mt-1.5 text-xs" style={suave}>{c.nota}</p>
    </section>
  )
}

function ConfrontoAtivo({ c }: { c: ConfrontoAtivoIA }) {
  return (
    <div className="space-y-1">
      <h5 className="text-sm font-semibold">{c.titulo}</h5>
      <ul><Item x={c.item} /></ul>
    </div>
  )
}

interface PropsAtivo {
  a: AtivoDetalhadoIA; d: AnaliseDetalhadaIA; resumo: ResumoIA | undefined; aoResumir: (r: ResumoIA) => void
}

function Ativo({ a, d, resumo, aoResumir }: PropsAtivo) {
  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-2">
        {a.questoes.map((q, i) => (
          <div key={i} className="rounded-md border p-2.5" style={{ ...borda, background: "var(--cartao)" }}>
            <div className="text-xs font-semibold" style={suave}>{q.pergunta}</div>
            <p className="text-sm" style={q.disponivel ? undefined : suave}>{q.resposta}</p>
          </div>
        ))}
      </div>
      {a.etapas.slice(0, a.corte).map((e) => <Etapa key={e.numero} e={e} />)}
      {a.relatorios_ia && a.relatorios_versao && (
        <ResumoRelatoriosIA ticker={a.ticker} versao={a.relatorios_versao} b={d.relatorios_ia} resumo={resumo} aoResumir={aoResumir} />
      )}
      {a.etapas.slice(a.corte).map((e) => <Etapa key={e.numero} e={e} />)}
      <section aria-label={a.referencia.titulo} className="rounded-lg border border-dashed p-3" style={borda}>
        <h5 className="mb-2 text-sm font-semibold">{a.referencia.titulo}</h5>
        <Blocos blocos={a.referencia.blocos} />
      </section>
      {a.divergencia && <ConfrontoAtivo c={a.divergencia} />}
      {a.substituicao && <ConfrontoAtivo c={a.substituicao} />}
      <h5 className="text-sm font-semibold">Portfolio Fit</h5>
      {a.fit_regras && <FitRegras f={a.fit_regras} />}
      {d.aviso_cenario && <AvisoCenario c={d.aviso_cenario} />}
      <NotaLegado texto={d.nota_portfolio_fit} />
      {a.avisos.length > 0 && (
        <ul className="space-y-1 text-sm" aria-label="Dados que faltaram neste ativo" style={{ color: "var(--cor-alerta)" }}>
          {a.avisos.map((x, i) => <li key={i}>⚠️ {x}</li>)}
        </ul>
      )}
      <DetalhesTecnicos detalhes={a.detalhes} />
    </div>
  )
}

/** Como o toggle do Streamlit: fechada por padrão; aberta, escolhe-se o ativo. */
export function AnaliseDetalhada({ d }: { d: AnaliseDetalhadaIA }) {
  const [i, setI] = useState(0)
  // O resumo por IA de cada ativo fica guardado ao trocar de ativo, como na sessão do Streamlit.
  const [resumos, setResumos] = useState<Record<string, ResumoIA>>({})
  const a = d.ativos[Math.min(i, d.ativos.length - 1)]
  return (
    <details className="rounded-lg border" style={borda}>
      <summary className="cursor-pointer px-3 py-2 text-sm font-semibold">{d.titulo}</summary>
      <div className="space-y-3 px-3 pb-3">
        <label className="flex flex-col gap-1 text-sm">
          <span style={suave}>Ativo</span>
          <select className="rounded-md border px-2 py-1" style={{ ...borda, background: "var(--cartao)" }}
                  value={i} onChange={(ev) => setI(Number(ev.target.value))}>
            {d.ativos.map((x, j) => <option key={x.ticker} value={j}>{x.rotulo}</option>)}
          </select>
        </label>
        {a && (
          <Ativo key={a.ticker} a={a} d={d} resumo={resumos[a.ticker]}
                 aoResumir={(r) => setResumos((x) => ({ ...x, [a.ticker]: r }))} />
        )}
      </div>
    </details>
  )
}
