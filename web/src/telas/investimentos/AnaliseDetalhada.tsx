import { type ReactNode, useState } from "react"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { Recolhivel } from "@/kit/Recolhivel"
import { COR_TOM_IA as COR } from "./coresIA"
import { Item } from "./Confronto"
import { Bloco } from "./Inteligencia"
import { Paineis } from "./InteligenciaVisual"
import { LeituraFitIA, ListaFit } from "./LeituraFitIA"
import { ResumoRelatoriosIA } from "./ResumoRelatoriosIA"
import type {
  AnaliseDetalhadaIA, AtivoDetalhadoIA, BlocoDetalheIA, CelulaIA, ConfrontoAtivoIA, EtapaIA, FitRegrasIA,
  LeituraFitIA as LeituraFit, ResumoRelatoriosIA as ResumoIA,
} from "./tipos"

// 🔎 Análise detalhada por ativo (etapa 4g3). Só desenha o que a API manda
// (core.inteligencia_ativos_detalhe): nenhuma regra de decisão mora aqui. O resumo dos
// relatórios por IA (4g5) e a leitura de Portfolio Fit por LLM (4g6) rodam pelo botão,
// um ativo por vez; o resultado fica na tela, por ativo, e nada é gravado no servidor.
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

/** "Portfolio Fit pelas regras da sua política": o mesmo cartão do Streamlit, sem LLM. */
function FitRegras({ f }: { f: FitRegrasIA }) {
  return (
    <section aria-label={f.titulo} className="rounded-lg border p-3" style={{ ...borda, background: "var(--cartao)" }}>
      <h5 className="text-sm font-bold">{f.titulo}</h5>
      <div className="mt-1 text-base font-bold" style={{ color: COR[f.tom] }}>{f.rotulo}</div>
      {f.bloqueios.length > 0 && <ListaFit titulo="Limites da política violados" itens={f.bloqueios} cor={COR.ruim} vazio={f.vazio} />}
      <Recolhivel mostrar={`Prós e contras (${f.a_favor.length + f.contra.length})`} esconder="Esconder">
        <ListaFit titulo="A favor" itens={f.a_favor} cor={COR.bom} vazio={f.vazio} />
        <ListaFit titulo="Contra" itens={f.contra} cor={COR.atencao} vazio={f.vazio} />
        <p className="mt-2 text-xs" style={suave}>{f.sub}</p>
      </Recolhivel>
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

/** A resposta primeiro: o que a API marcou como destaque nas etapas e o nível do Portfolio Fit. */
function Respostas({ a }: { a: AtivoDetalhadoIA }) {
  const cartoes = [
    ...a.etapas.flatMap((e) => e.blocos.flatMap((b) => (b.tipo === "destaque" ? [{ rotulo: e.titulo, valor: b.texto, tom: b.tom }] : []))),
    ...(a.fit_regras ? [{ rotulo: "Encaixe na sua carteira", valor: a.fit_regras.rotulo, tom: a.fit_regras.tom }] : []),
  ]
  if (!cartoes.length) return null
  return (
    <ul className="grid gap-2 sm:grid-cols-2" aria-label="Resposta curta">
      {cartoes.map((k, i) => (
        <li key={i} className="rounded-md border p-2.5" style={{ ...borda, borderTop: `3px solid ${COR[k.tom]}`, background: "var(--cartao)" }}>
          <div className="text-xs" style={suave}>{k.rotulo}</div>
          <div className="text-base font-semibold" style={{ color: COR[k.tom] }}>{k.valor}</div>
        </li>
      ))}
    </ul>
  )
}

interface PropsAtivo {
  a: AtivoDetalhadoIA; d: AnaliseDetalhadaIA; resumo: ResumoIA | undefined; aoResumir: (r: ResumoIA) => void
  leitura: LeituraFit | undefined; aoLer: (l: LeituraFit) => void
}

function Ativo({ a, d, resumo, aoResumir, leitura, aoLer }: PropsAtivo) {
  return (
    <div className="space-y-3">
      <Respostas a={a} />
      {a.questoes.length > 0 && (
        <div className="space-y-2">
          <h5 className="text-sm font-semibold">Perguntas sobre o ativo</h5>
          <Paineis itens={a.questoes.map((q, i) => ({
            id: String(i), rotulo: q.pergunta,
            conteudo: () => <p className="text-sm" style={q.disponivel ? undefined : suave}>{q.resposta}</p>,
          }))} />
        </div>
      )}
      <div className="space-y-2">
        <h5 className="text-sm font-semibold">Análise passo a passo</h5>
        <Paineis itens={[
          ...a.etapas.map((e) => ({ id: String(e.numero), rotulo: `${e.numero}. ${e.titulo}`, conteudo: () => <Etapa e={e} /> })),
          { id: "referencia", rotulo: a.referencia.titulo, conteudo: () => (
            <section aria-label={a.referencia.titulo} className="rounded-lg border border-dashed p-3" style={borda}>
              <h5 className="mb-2 text-sm font-semibold">{a.referencia.titulo}</h5>
              <Blocos blocos={a.referencia.blocos} />
            </section>
          ) },
        ]} />
      </div>
      {/* Fora dos botões: trocar de etapa não pode derrubar um resumo que está sendo gerado. */}
      {a.relatorios_ia && a.relatorios_versao && (
        <ResumoRelatoriosIA ticker={a.ticker} versao={a.relatorios_versao} b={d.relatorios_ia} resumo={resumo} aoResumir={aoResumir} />
      )}
      {a.divergencia && <ConfrontoAtivo c={a.divergencia} />}
      {a.substituicao && <ConfrontoAtivo c={a.substituicao} />}
      <h5 className="text-sm font-semibold">Portfolio Fit</h5>
      {a.fit_regras && <FitRegras f={a.fit_regras} />}
      <LeituraFitIA ticker={a.ticker} versao={a.fit_versao} b={d.fit_ia} aviso={d.aviso_cenario}
                    leitura={leitura} aoLer={aoLer} />
      {a.avisos.length > 0 && (
        <Recolhivel mostrar={`⚠️ Dados que faltaram (${a.avisos.length})`} esconder="Esconder">
          <ul className="space-y-1 text-sm" aria-label="Dados que faltaram neste ativo" style={{ color: "var(--cor-alerta)" }}>
            {a.avisos.map((x, i) => <li key={i}>⚠️ {x}</li>)}
          </ul>
        </Recolhivel>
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
  const [leituras, setLeituras] = useState<Record<string, LeituraFit>>({})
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
                 aoResumir={(r) => setResumos((x) => ({ ...x, [a.ticker]: r }))}
                 leitura={leituras[a.ticker]} aoLer={(l) => setLeituras((x) => ({ ...x, [a.ticker]: l }))} />
        )}
      </div>
    </details>
  )
}
