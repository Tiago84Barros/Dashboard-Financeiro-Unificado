import { useState } from "react"
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { TextoSimples } from "@/kit/TextoSimples"
import { dataCompleta, percentual } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"
import { buscarCarteira20B3 } from "./api"
import type {
  CardAtivoC20, CardDesempenhoC20, CardTopoC20, Carteira20B3, CelulaC20, GraficoC20, MetricaC20, TabelaC20,
  TituloSecaoC20,
} from "./tipos"

// Aba 📒 Carteira 20 da B3 (etapa 6e). Só leitura: o registro imutável, o desempenho e a
// medição publicados saem prontos da API. A tela só escolhe o que mostrar (curva e
// reais/nominal da medição), sem nenhuma conta.

const suave = { color: "var(--texto-suave)" }
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" }

const TOM_DA_METRICA: Record<MetricaC20["tom"], Tom> = { pos: "positivo", neg: "negativo", nd: "neutro", "": "texto" }
const tomDoDelta = (positivo: boolean | null): Tom => (positivo === true ? "positivo" : positivo === false ? "negativo" : "neutro")
const TRACO: Record<string, string | undefined> = { dot: "2 4", dash: "6 4" }

export function AbaCarteira20B3() {
  return (
    <CarregaDados buscar={buscarCarteira20B3} chave="carteira20-b3">
      {(d) => <Carteira20 d={d} />}
    </CarregaDados>
  )
}

function Titulo({ t, nivel = 3 }: { t: TituloSecaoC20; nivel?: 2 | 3 }) {
  const [titulo, icone, sub] = t
  const H = nivel === 2 ? "h2" : "h3"
  return (
    <div>
      <H className={nivel === 2 ? "text-xl font-semibold" : "text-lg font-semibold"}>{icone} {titulo}</H>
      <p className="text-sm" style={suave}>{sub}</p>
    </div>
  )
}

function Carteira20({ d }: { d: Carteira20B3 }) {
  return (
    <div className="space-y-6 pt-4">
      <header className="space-y-2">
        <Titulo t={d.titulo} nivel={2} />
        {d.cadeia && <Cadeia c={d.cadeia} />}
      </header>
      {d.mensagem && (
        <div role="status" className="rounded-lg border p-3 text-sm" style={caixa}>📒 {d.mensagem}</div>
      )}
      <Avisos avisos={d.avisos} />
      {d.cards && (
        <div className="grid gap-3 sm:grid-cols-3">
          {d.cards.map((c, i) => <CardTopo key={c.rotulo} id={`topo-${i}`} c={c} />)}
        </div>
      )}
      {d.estado === "ok" && (
        <>
          <section aria-label={d.titulos.carteira[0]} className="space-y-3">
            <Titulo t={d.titulos.carteira} />
            {d.carteira ? <Carteira c={d.carteira} /> : <Vazio texto={d.sem_revisao ?? ""} icone="📒" />}
          </section>
          {d.desempenho && <Desempenho titulo={d.titulos.desempenho} b={d.desempenho} />}
          {d.medicao && <Medicao titulo={d.titulos.medicao} m={d.medicao} />}
          {d.expectativa && <Expectativa titulo={d.titulos.expectativa} e={d.expectativa} />}
          {d.historico && (
            <section aria-label={d.titulos.historico[0]} className="space-y-3">
              <Titulo t={d.titulos.historico} />
              <TabelaSimples rotulo={d.titulos.historico[0]} t={d.historico} />
              <p className="text-xs" style={suave}>{d.historico.legenda}</p>
            </section>
          )}
        </>
      )}
    </div>
  )
}

function Cadeia({ c }: { c: NonNullable<Carteira20B3["cadeia"]> }) {
  const tom: Tom = c.integra ? "positivo" : "negativo"
  return (
    <div>
      <span data-testid="cadeia" data-tom={tom} className="inline-block rounded-full border px-3 py-1 text-xs font-semibold"
            style={{ borderColor: corDoTom(tom), color: corDoTom(tom) }}>
        {c.integra ? "🔗" : "⛔"} {c.texto}
      </span>
      {c.erros.length > 0 && (
        <ul aria-label="Erros da cadeia" className="mt-1 space-y-0.5 text-xs" style={{ color: corDoTom("negativo") }}>
          {c.erros.map((e, i) => <li key={i}>⚠️ {e}</li>)}
        </ul>
      )}
    </div>
  )
}

function Vazio({ texto, icone }: { texto: string; icone: string }) {
  return <p role="status" className="rounded-lg border p-3 text-sm" style={{ ...caixa, ...suave }}>{icone} {texto}</p>
}

function Alerta({ texto }: { texto: string }) {
  return (
    <p className="inline-block rounded-md border px-3 py-1 text-xs"
       style={{ borderColor: corDoTom("alerta"), color: corDoTom("alerta") }}>
      ⚠️ {texto}
    </p>
  )
}

function CardTopo({ id, c }: { id: string; c: CardTopoC20 }) {
  return (
    <div data-testid={id} title={c.ajuda ?? undefined} className="rounded-lg border p-4" style={caixa}>
      <div className="text-xs uppercase tracking-wide" style={suave}>{c.rotulo}</div>
      <div className="mt-1 text-xl font-bold">{c.valor}</div>
      {c.delta && <div className="mt-1 text-xs" style={suave}>{c.delta}</div>}
    </div>
  )
}

function Carteira({ c }: { c: NonNullable<Carteira20B3["carteira"]> }) {
  return (
    <>
      <ul aria-label="Ações da carteira vigente" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {c.cards.map((a) => <CardAtivo key={a.ticker} a={a} />)}
      </ul>
      <p className="text-xs" style={suave}>{c.legenda}</p>
      {c.correcoes && <p className="text-xs" style={suave}>{c.correcoes}</p>}
    </>
  )
}

function CardAtivo({ a }: { a: CardAtivoC20 }) {
  return (
    <li data-testid={`ativo-${a.ticker}`} className="rounded-lg border p-3" style={caixa}>
      <div className="flex items-start gap-2">
        <span className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg text-sm font-bold"
              style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
          {a.ticker.slice(0, 1)}
          {a.logo && (
            <img src={a.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
                 onError={(e) => { e.currentTarget.style.display = "none" }} />
          )}
        </span>
        <div className="min-w-0">
          <div className="text-sm font-extrabold">{a.ticker}</div>
          <div className="truncate text-xs" style={suave} title={a.nome}>{a.nome}</div>
        </div>
        <span className="ml-auto whitespace-nowrap rounded-full border px-2 text-xs font-bold"
              style={{ borderColor: "var(--borda)", color: corDoTom("info") }}>#{a.rank}</span>
      </div>
      <div className="mt-1 text-xs" style={suave}>{a.setor}</div>
      <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 border-t pt-2" style={{ borderColor: "var(--borda)" }}>
        {a.metricas.map((m) => (
          <div key={m.rotulo}>
            <dt className="text-[0.6rem] uppercase tracking-wide" style={suave}>{m.rotulo}</dt>
            <dd data-tom={TOM_DA_METRICA[m.tom] ?? "texto"} className="text-sm font-bold tabular-nums"
                style={{ color: corDoTom(TOM_DA_METRICA[m.tom] ?? "texto") }}>{m.valor}</dd>
          </div>
        ))}
      </dl>
    </li>
  )
}

function Desempenho({ titulo, b }: { titulo: TituloSecaoC20; b: NonNullable<Carteira20B3["desempenho"]> }) {
  return (
    <section aria-label={titulo[0]} className="space-y-3">
      <Titulo t={titulo} />
      <Alerta texto={b.periodo_curto} />
      {b.alerta && <div><Alerta texto={b.alerta} /></div>}
      {b.cards.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {b.cards.map((c) => <CardDesempenho key={c.chave} c={c} />)}
        </div>
      )}
      {b.grafico && <GraficoDesempenho g={b.grafico} />}
      {b.legenda && <p className="text-xs" style={suave}>{b.legenda}</p>}
      {b.avisos.map((a, i) => <p key={i} className="text-xs" style={suave}>{a}</p>)}
      {b.vazio && b.cards.length === 0 && <Vazio texto={b.vazio} icone="⏳" />}
    </section>
  )
}

function CardDesempenho({ c }: { c: CardDesempenhoC20 }) {
  return (
    <div data-testid={`desempenho-${c.chave}`} title={c.ajuda ?? undefined} className="rounded-lg border p-4" style={caixa}>
      <div className="text-xs uppercase tracking-wide" style={suave}>{c.rotulo}</div>
      <div className="mt-1 whitespace-nowrap text-2xl font-bold">{c.valor}</div>
      {c.delta && (
        <div data-tom={tomDoDelta(c.positivo)} className="mt-1 text-xs" style={{ color: corDoTom(tomDoDelta(c.positivo)) }}>
          {c.delta}
        </div>
      )}
    </div>
  )
}

/** O gráfico só desenha as séries que a API mandou, com a cor, a largura e o traço dela. */
function GraficoDesempenho({ g }: { g: GraficoC20 }) {
  const dados = g.datas.map((data, i) => ({ data, ...Object.fromEntries(g.series.map((s) => [s.chave, s.valores[i]])) }))
  const rotulos = Object.fromEntries(g.series.map((s) => [s.chave, s.rotulo]))
  return (
    <div role="img" aria-label="Retorno líquido acumulado sobre R$ 1.000" style={{ height: 360 }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={dados} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--borda)" vertical={false} />
          <XAxis dataKey="data" stroke="var(--texto-suave)" tickFormatter={(iso: string) => dataCompleta(iso)} minTickGap={24} />
          <YAxis stroke="var(--texto-suave)" tickFormatter={(v: number) => percentual(v * 100, true)} />
          <ReferenceLine y={0} stroke="#64748B" strokeDasharray="2 3" />
          <Tooltip labelFormatter={(iso) => dataCompleta(String(iso))}
                   formatter={(v, chave) => [percentual(Number(v) * 100, true), rotulos[String(chave)] ?? String(chave)]}
                   contentStyle={{ background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)" }} />
          {g.series.map((s) => (
            <Line key={s.chave} dataKey={s.chave} name={s.rotulo} stroke={s.cor} strokeWidth={s.largura}
                  strokeDasharray={TRACO[s.traco]} dot={g.marcadores ? { r: 2.5 } : false} connectNulls={false}
                  isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <ul aria-label="Legenda do gráfico" className="mt-2 flex flex-wrap gap-3 text-xs">
        {g.series.map((s) => (
          <li key={s.chave} className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className="inline-block h-0.5 w-4" style={{ background: s.cor }} />{s.rotulo}
          </li>
        ))}
      </ul>
    </div>
  )
}

function Medicao({ titulo, m }: { titulo: string; m: NonNullable<Carteira20B3["medicao"]> }) {
  const [curva, trocarCurva] = useState(0)
  const [real, trocarReal] = useState(false)
  const atual = m.curvas?.[curva] ?? null
  return (
    <section aria-label={titulo} className="space-y-3 rounded-lg border p-4" style={caixa}>
      <h3 className="font-semibold">{titulo}</h3>
      {m.vazio && <Vazio texto={m.vazio} icone="⏳" />}
      {m.alerta && <div><Alerta texto={m.alerta} /></div>}
      {m.curvas && atual && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-3">
            <div role="radiogroup" aria-label="Curva" title={m.ajuda_curva} className="inline-flex overflow-hidden rounded-md border"
                 style={{ borderColor: "var(--borda)" }}>
              {m.curvas.map((c, i) => (
                <button key={c.chave} type="button" role="radio" aria-checked={i === curva} onClick={() => trocarCurva(i)}
                        className="px-3 py-1 text-sm"
                        style={{ background: i === curva ? "var(--cor-info)" : "transparent", color: i === curva ? "#fff" : "var(--texto)" }}>
                  {c.rotulo}
                </button>
              ))}
            </div>
            <label className="inline-flex items-center gap-2 text-sm">
              <input type="checkbox" checked={real} onChange={(e) => trocarReal(e.target.checked)} />
              {m.rotulo_real}
            </label>
          </div>
          <TabelaSimples rotulo={`Medição — ${atual.rotulo}`} t={real ? atual.real : atual.nominal} />
          <p className="text-xs" style={suave}>{atual.legenda}</p>
          {real && m.ipca_pendente && <p className="text-xs" style={suave}>{m.ipca_pendente}</p>}
          {atual.chave === "aportes" && m.posicoes && (
            <details className="rounded-md border p-2" style={{ borderColor: "var(--borda)" }}>
              <summary className="cursor-pointer text-sm">{m.posicoes.titulo}</summary>
              <div className="mt-2"><TabelaSimples rotulo={m.posicoes.titulo} t={m.posicoes} /></div>
            </details>
          )}
          {m.avisos.map((a, i) => <p key={i} className="text-xs" style={suave}>{a}</p>)}
        </div>
      )}
      {m.regras.map((r, i) => <p key={i} className="text-xs" style={suave}>{r}</p>)}
    </section>
  )
}

function Expectativa({ titulo, e }: { titulo: TituloSecaoC20; e: NonNullable<Carteira20B3["expectativa"]> }) {
  return (
    <section aria-label={titulo[0]} className="space-y-3">
      <Titulo t={titulo} />
      <div className="text-sm"><TextoSimples texto={e.resumo.replace(/^Expectativa: /, "**Expectativa:** ")} /></div>
      {e.tabela.linhas.length > 0 && (
        <>
          <TabelaSimples rotulo={titulo[0]} t={e.tabela} ajudas={{ "Rank-IC": e.ajuda_rank_ic }} />
          <p className="text-xs" style={suave}>{e.nota_rank_ic}</p>
        </>
      )}
      {e.contra_o_indice && <p className="text-xs" style={suave}>{e.contra_o_indice}</p>}
      {e.criterio.map((c, i) => <p key={i} className="text-xs" style={suave}>{c}</p>)}
    </section>
  )
}

const celula = (v: CelulaC20): string => (v === null ? "—" : String(v))

/** Tabela que só exibe: as células chegam formatadas da API. */
function TabelaSimples({ rotulo, t, ajudas = {} }: { rotulo: string; t: TabelaC20; ajudas?: Record<string, string> }) {
  return (
    <div className="max-h-[28rem] overflow-auto rounded-lg border" style={{ borderColor: "var(--borda)" }}>
      <table aria-label={rotulo} className="w-full text-sm">
        <thead className="sticky top-0" style={{ background: "var(--cartao)" }}>
          <tr>
            {t.colunas.map((c) => (
              <th key={c} scope="col" title={ajudas[c]} className="whitespace-nowrap px-3 py-2 text-left text-xs font-semibold" style={suave}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {t.linhas.map((linha, i) => (
            <tr key={i} className="border-t" style={{ borderColor: "var(--borda)" }}>
              {linha.map((v, j) => <td key={j} className="whitespace-nowrap px-3 py-1.5 tabular-nums">{celula(v)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
