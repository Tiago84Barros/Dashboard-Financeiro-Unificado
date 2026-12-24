import { useId, useState } from "react"
import { Recolhivel } from "@/kit/Recolhivel"
import { COR_TOM_IA } from "./coresIA"
import type { AtivoIA, ComparaIA, DestaqueIA, DimensaoVisualIA, LinhaPanoramaIA, MedidaIA, SaudeIA, TomIA, VisualAtivoIA } from "./tipos"

// Os desenhos da Inteligência dos Ativos. Só transformam em largura e posição os números que a API manda
// (core.inteligencia_ativos_visual): decisão, leitura e mediana chegam prontas.

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const
const limitar = (v: number) => Math.max(0, Math.min(100, v))

/** O símbolo acompanha a cor: quem não distingue verde de vermelho lê a forma. */
const SIMBOLO: Record<TomIA, string> = { bom: "▲", ruim: "▼", atencao: "●", normal: "●", mudo: "●" }

/** Barra do peso com um traço na meta. A escala (`max`) é a do grupo: as barras se comparam entre si. */
export function BarraMeta({ peso, meta, max, rotulo, reserva = null }: {
  peso: number; meta: number | null; max: number; rotulo: string; reserva?: number | null
}) {
  const pos = (v: number) => (max > 0 ? limitar((v / max) * 100) : 0)
  return (
    <div role="img" aria-label={rotulo} title={rotulo} className="relative h-2.5 rounded" style={{ background: "var(--borda)" }}>
      <div data-testid="barra-peso" className="flex h-2.5 gap-0.5 overflow-hidden rounded-r" style={{ width: `${pos(peso)}%` }}>
        {reserva !== null && peso > 0 && (
          <div className="h-full shrink-0" style={{ width: `${limitar((reserva / peso) * 100)}%`, background: "color-mix(in srgb, var(--cor-info) 50%, var(--cartao))" }} />
        )}
        <div className="h-full flex-1" style={{ background: "var(--cor-info)" }} />
      </div>
      {meta !== null && (
        <div data-testid="marca-meta" className="absolute -top-1 h-[18px] w-[3px] -ml-px rounded-sm"
             style={{ left: `${pos(meta)}%`, background: "var(--texto)", boxShadow: "0 0 0 2px var(--cartao)" }} />
      )}
    </div>
  )
}

/** O topo da aba: cada classe contra a meta e quantos ativos pedem cada ação. */
export function Panorama({ linhas, ativos }: { linhas: LinhaPanoramaIA[]; ativos: AtivoIA[] }) {
  const max = Math.max(...linhas.flatMap((l) => [l.peso, l.alvo ?? 0]), 0) * 1.05
  const acoes = new Map<string, string[]>()
  for (const a of ativos) acoes.set(a.decisao_rotulo, [...(acoes.get(a.decisao_rotulo) ?? []), a.ticker])
  const temReserva = linhas.some((l) => l.reserva !== null)
  return (
    <section aria-label="Sua carteira contra a meta" className="grid gap-5 rounded-lg border p-4 lg:grid-cols-[3fr_2fr]"
             style={{ ...borda, background: "var(--cartao)" }}>
      <div className="space-y-3">
        <h4 className="text-sm font-semibold">Sua carteira contra a meta</h4>
        <ul className="space-y-3">
          {linhas.map((l) => (
            <li key={l.chave} className="grid grid-cols-[7rem_1fr_7.5rem] items-center gap-3 text-sm">
              <span>{l.rotulo}</span>
              <BarraMeta peso={l.peso} meta={l.alvo} max={max} reserva={l.reserva}
                         rotulo={`${l.rotulo}: hoje ${l.peso_texto}${l.reserva_texto ? ` (reserva ${l.reserva_texto})` : ""}, ${l.alvo_texto ? `meta ${l.alvo_texto}` : "sem meta"}`} />
              <span className="text-right tabular-nums">
                <b>{l.peso_texto}</b> <span className="text-xs" style={suave}>{l.alvo_texto ? `/ ${l.alvo_texto}` : "sem meta"}</span>
              </span>
            </li>
          ))}
        </ul>
        <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs" style={suave}>
          <span><i aria-hidden="true" className="mr-1.5 inline-block h-2 w-4 rounded-sm" style={{ background: "var(--cor-info)" }} />hoje</span>
          {temReserva && <span><i aria-hidden="true" className="mr-1.5 inline-block h-2 w-4 rounded-sm" style={{ background: "color-mix(in srgb, var(--cor-info) 50%, var(--cartao))" }} />reserva</span>}
          <span><i aria-hidden="true" className="mr-1.5 inline-block h-3 w-[3px] rounded-sm align-middle" style={{ background: "var(--texto)" }} />meta</span>
        </p>
      </div>
      {acoes.size > 0 && (
        <div className="space-y-3">
          <h4 className="text-sm font-semibold">O que fazer</h4>
          <ul className="space-y-2">
            {[...acoes].sort((a, b) => b[1].length - a[1].length).map(([acao, tickers]) => (
              <li key={acao} className="flex items-baseline gap-3 text-sm">
                <span className="w-7 shrink-0 text-right text-xl font-semibold">{tickers.length}</span>
                <span><b className="font-medium">{acao}</b> <span className="text-xs" style={suave}>{tickers.join(", ")}</span></span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

/** ▲ ● ▼ de uma dimensão. Sem dado é um traço, nunca "neutro". */
export function Sinal({ d }: { d: DimensaoVisualIA }) {
  const texto = `${d.rotulo}: ${d.leitura}`
  return (
    <span role="img" aria-label={texto} title={texto} className="inline-block text-center text-xs"
          style={{ color: d.sem_dado ? "var(--texto-suave)" : COR_TOM_IA[d.tom] }}>{d.sem_dado ? "–" : SIMBOLO[d.tom]}</span>
  )
}

export function Certeza({ nivel, texto }: { nivel: number | null; texto: string }) {
  return (
    <div className="flex items-center gap-2 text-xs">
      <span style={suave}>Certeza</span>
      <span className="flex gap-0.5" aria-hidden="true">
        {[1, 2, 3].map((n) => (
          <i key={n} className="inline-block h-1.5 w-5 rounded-sm"
             style={{ background: nivel !== null && n <= nivel ? "var(--cor-info)" : "var(--borda)" }} />
        ))}
      </span>
      <b>{texto}</b>
    </div>
  )
}

function Linha({ nome, m, escala, destaque }: { nome: string; m: MedidaIA; escala: { menor: number; maior: number }; destaque: boolean }) {
  const faixa = escala.maior - escala.menor || 1
  const zero = (-escala.menor / faixa) * 100
  const largura = limitar((Math.abs(m.valor) / faixa) * 100)
  const cor = !destaque ? "color-mix(in srgb, var(--texto-suave) 55%, var(--cartao))" : m.valor < 0 ? "var(--cor-negativo)" : "var(--cor-info)"
  return (
    <div className="grid grid-cols-[4.75rem_1fr_3.75rem] items-center gap-2 text-xs">
      <span style={destaque ? undefined : suave}>{nome}</span>
      <div className="relative h-2" aria-hidden="true">
        <div className={`absolute h-2 ${m.valor < 0 ? "rounded-l" : "rounded-r"}`}
             style={{ left: `${m.valor < 0 ? zero - largura : zero}%`, width: `${largura}%`, minWidth: 2, background: cor }} />
        {escala.menor < 0 && <div className="absolute -top-0.5 h-3 w-px" style={{ left: `${zero}%`, background: "var(--texto-suave)" }} />}
      </div>
      <span className={`text-right tabular-nums ${destaque ? "font-semibold" : ""}`}>{m.texto}</span>
    </div>
  )
}

/** O ativo ao lado das referências dele. Cada medida tem a própria escala: P/L e dividendos não se misturam. */
export function Comparacao({ c, nomes, max: escala }: { c: ComparaIA; nomes: [string, string, string]; max?: number }) {
  const linhas = ([[nomes[0], c.ativo], [nomes[1], c.historico], [nomes[2], c.pares]] as const).filter((x) => x[1] !== null)
  // O zero entra sempre na faixa: valor negativo cresce para a esquerda dele, nunca parece maior que o positivo.
  const valores = linhas.map(([, m]) => m!.valor)
  const faixa = { menor: Math.min(0, ...valores), maior: escala ?? Math.max(0, ...valores) }
  return (
    <div className="space-y-1">
      <div className="text-xs font-medium">{c.rotulo}</div>
      {linhas.map(([nome, m], i) => <Linha key={nome} nome={nome} m={m!} escala={faixa} destaque={i === 0} />)}
    </div>
  )
}

const TETO = 100

/** Fundamentos em percentual, na mesma régua e com o zero no lugar: o que é negativo vai para a esquerda. */
function Saude({ itens }: { itens: SaudeIA[] }) {
  const corta = (v: number) => Math.max(-TETO, Math.min(TETO, v))
  const maior = Math.max(...itens.map((i) => corta(i.valor)), 0)
  const menor = Math.min(...itens.map((i) => corta(i.valor)), 0)
  const faixa = maior - menor || 1
  const zero = (-menor / faixa) * 100
  return (
    <div className="space-y-2">
      {itens.map((i) => {
        const v = corta(i.valor)
        const largura = (Math.abs(v) / faixa) * 100
        return (
          <div key={i.chave} className="space-y-0.5 text-xs">
            <div className="flex items-baseline justify-between gap-2">
              <span>{i.rotulo}{i.referencia && <span style={suave}> · {i.referencia}</span>}</span>
              <b className="tabular-nums">{i.texto}</b>
            </div>
            <div className="relative h-2" aria-hidden="true">
              <div data-testid={`saude-${i.chave}`} className={`absolute h-2 ${v < 0 ? "rounded-l" : "rounded-r"}`}
                   style={{ left: `${v < 0 ? zero - largura : zero}%`, width: `${largura}%`, minWidth: 2,
                            background: v < 0 ? "var(--cor-negativo)" : "var(--cor-info)" }} />
              <div className="absolute -top-0.5 h-3 w-px" style={{ left: `${zero}%`, background: "var(--texto-suave)" }} />
            </div>
          </div>
        )
      })}
      {itens.some((i) => Math.abs(i.valor) > TETO) && <p className="text-xs" style={suave}>Barras cortadas em 100%.</p>}
    </div>
  )
}

function Noticias({ n }: { n: NonNullable<VisualAtivoIA["noticias"]> }) {
  const partes = [
    { nome: n.positivas === 1 ? "positiva" : "positivas", q: n.positivas, cor: "var(--cor-positivo)", s: "▲" },
    { nome: n.neutras === 1 ? "neutra" : "neutras", q: n.neutras, cor: "var(--texto-suave)", s: "●" },
    { nome: n.negativas === 1 ? "negativa" : "negativas", q: n.negativas, cor: "var(--cor-negativo)", s: "▼" },
  ]
  const total = n.positivas + n.neutras + n.negativas
  return (
    <div className="space-y-1.5 text-xs">
      <div className="flex justify-between"><span className="font-medium">Tom das notícias</span><span style={suave}>{total} {total === 1 ? "notícia" : "notícias"}</span></div>
      <div className="flex h-2 gap-0.5" aria-hidden="true">
        {partes.filter((p) => p.q > 0).map((p) => <div key={p.nome} className="h-2 rounded-sm" style={{ flex: p.q, background: p.cor }} />)}
      </div>
      <div className="flex flex-wrap gap-x-3">
        {partes.map((p) => <span key={p.nome}><span aria-hidden="true" style={{ color: p.cor }}>{p.s}</span> {p.q} {p.nome}</span>)}
      </div>
    </div>
  )
}

/** Uma dimensão: a leitura, quantos sinais de cada lado e os números que a sustentam. */
function Dimensao({ d, v }: { d: DimensaoVisualIA; v: VisualAtivoIA }) {
  const corpo = d.chave === "qualidade" ? (v.saude.length > 0 && <Saude itens={v.saude} />)
    : d.chave === "valuation" ? v.preco.map((c) => <Comparacao key={c.chave} c={c} nomes={["Hoje", "Normal dele", "Parecidos"]} />)
    : <>{v.noticias && <Noticias n={v.noticias} />}{v.mercado.map((c) => <Comparacao key={c.chave} c={c} nomes={["Este ativo", "", "Parecidos"]} />)}</>
  return (
    <section aria-label={d.rotulo} className="space-y-3 rounded-lg border p-3" style={borda}>
      <header className="flex items-baseline justify-between gap-2">
        <h5 className="text-sm font-semibold">{d.rotulo}</h5>
        <span className="text-sm font-semibold" style={{ color: d.sem_dado ? "var(--texto-suave)" : COR_TOM_IA[d.tom] }}>
          {!d.sem_dado && <span aria-hidden="true">{SIMBOLO[d.tom]} </span>}{d.leitura}
        </span>
      </header>
      {d.favor + d.contra > 0 && (
        <div className="flex items-center gap-2 text-xs" style={suave}>
          <span className="flex gap-0.5" aria-hidden="true">
            {Array.from({ length: d.favor }, (_, i) => <i key={`f${i}`} className="inline-block h-1.5 w-3 rounded-sm" style={{ background: "var(--cor-positivo)" }} />)}
            {Array.from({ length: d.contra }, (_, i) => <i key={`c${i}`} className="inline-block h-1.5 w-3 rounded-sm" style={{ background: "var(--cor-negativo)" }} />)}
          </span>
          {d.favor} a favor · {d.contra} contra
        </div>
      )}
      {corpo}
    </section>
  )
}

export function Dimensoes({ v }: { v: VisualAtivoIA }) {
  return <div className="grid items-start gap-3 lg:grid-cols-3">{v.dimensoes.map((d) => <Dimensao key={d.chave} d={d} v={v} />)}</div>
}

const SETA: Record<string, string> = { subindo: "▲", caindo: "▼", "estável": "●", "sem direção clara": "?" }

export interface ItemEstatistica {
  rotulo: string; valor: string | null; destaque?: DestaqueIA | null
  /** "▲ subindo" (cenário) ou só "subindo" (economia do ativo). */
  direcao: string | null; explica: string | null; alerta?: string | null
}

/** Um número grande por variável da economia; as frases ficam num botão só. A seta não leva verde nem vermelho:
 *  dólar ou juro subindo não é bom nem ruim em si. */
export function Estatisticas({ itens, rodape }: { itens: ItemEstatistica[]; rodape?: string }) {
  return (
    <div>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
        {itens.map((x) => (
          <div key={x.rotulo} className="rounded-md border p-2.5" style={{ borderColor: x.alerta ? "var(--cor-alerta)" : "var(--borda)" }}>
            <div className="text-xs" style={suave}>{x.rotulo}</div>
            {x.valor === null ? <div className="mt-1 text-xs italic" style={suave}>sem dado</div>
              : x.destaque ? <div className="text-lg font-semibold">{x.destaque.valor}</div>
              : <div className="text-sm">{x.valor}</div>}
            <div className="text-xs" style={suave}>
              {x.direcao && <span style={{ color: "var(--texto)" }}>{SETA[x.direcao] ? `${SETA[x.direcao]} ` : ""}{x.direcao}</span>}
              {x.direcao && x.destaque?.compara && " · "}{x.destaque?.compara}
            </div>
            {x.alerta && <div className="mt-1 text-xs" style={{ color: "var(--cor-alerta)" }}>⚠️ {x.alerta}</div>}
          </div>
        ))}
      </div>
      <Recolhivel mostrar="Ler as explicações" esconder="Esconder as explicações">
        <dl className="space-y-2 text-sm">
          {itens.filter((x) => x.valor || x.explica).map((x) => (
            <div key={x.rotulo}>
              <dt className="font-semibold">{x.rotulo}</dt>
              {x.valor && <dd>{x.valor}</dd>}
              {x.explica && <dd className="text-xs" style={suave}>{x.explica}</dd>}
            </div>
          ))}
        </dl>
        {rodape && <p className="mt-2 text-xs" style={suave}>{rodape}</p>}
      </Recolhivel>
    </div>
  )
}

export interface PainelAtivo { id: string; rotulo: string; alerta?: boolean; conteudo: () => React.ReactNode }

/** "Saber mais": um botão por assunto, um aberto por vez. O texto só entra na tela quando a pessoa pede. */
export function Paineis({ itens }: { itens: PainelAtivo[] }) {
  const [aberto, setAberto] = useState<string | null>(null)
  const base = useId()
  const atual = itens.find((i) => i.id === aberto)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {itens.map((i) => {
          const ativo = i.id === aberto
          const cor = i.alerta ? "var(--cor-alerta)" : ativo ? "var(--cor-info)" : "var(--borda)"
          return (
            <button key={i.id} type="button" aria-expanded={ativo} aria-controls={ativo ? base : undefined}
                    className="rounded-full border px-3 py-1 text-xs"
                    style={{ borderColor: cor, color: i.alerta ? "var(--cor-alerta)" : ativo ? "var(--cor-info)" : "var(--texto)", fontWeight: ativo ? 600 : 400 }}
                    onClick={() => setAberto(ativo ? null : i.id)}>{i.alerta && "⚠️ "}{i.rotulo}</button>
          )
        })}
      </div>
      {atual && <div id={base}>{atual.conteudo()}</div>}
    </div>
  )
}
