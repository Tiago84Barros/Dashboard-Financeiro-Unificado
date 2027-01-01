import { GraficoDispersao, type Referencia } from "@/kit/GraficoDispersao"
import { casasFixas, valido } from "@/lib/format"
import type { ExplicacaoFii, FundoExplicado, RazaoFundo } from "./tipos"

// Por que cada fundo entrou na carteira, em cinco desenhos: o caminho da peneira, o mapa
// dividendo × preço, a mistura de tipos, um cartão por fundo e quem quase entrou. Os números e os
// textos vêm prontos de core/fii_lista_explicacao.py, os mesmos do Streamlit: aqui só se desenha.
// Uma cor de destaque para os escolhidos e cinza para o resto; o nome nunca depende só da cor.

const suave = { color: "var(--texto-suave)" }
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" }
const DESTAQUE = "var(--cor-info)"
const APAGADO = "color-mix(in srgb, var(--texto-suave) 45%, var(--cartao))"
const ENTROU = "Na carteira"
const FORA = "Ficou fora"

const pct = (v: number | null) => (valido(v) ? `${casasFixas(100 * v, 1)}%` : "N/D")
// No gráfico os dois eixos já vão de 0 a 100: assim as marcas caem em números redondos.
const pontoPct = (v: number | null) => (valido(v) ? `${casasFixas(v, 1)}%` : "N/D")
const reais = (v: number | null) => (valido(v) ? `R$ ${casasFixas(v, 0)} por R$ 100` : "N/D")
const limitar = (v: number) => `${Math.max(0, Math.min(1, v)) * 100}%`

function Caminho({ passos }: { passos: ExplicacaoFii["caminho"] }) {
  const total = Math.max(...passos.map((p) => p.restam), 1)
  return (
    <section aria-label="O caminho até a carteira" className="rounded-lg border p-4" style={caixa}>
      <h4 className="font-semibold">O caminho até a carteira</h4>
      <p className="text-sm" style={suave}>Quantos fundos restam depois de cada pergunta.</p>
      <ol className="mt-3 space-y-3">
        {passos.map((p, i) => {
          const ultimo = i === passos.length - 1
          return (
            <li key={p.titulo}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm">
                <span className="font-semibold">{i + 1}. {p.titulo}</span>
                <span><strong>{p.restam}</strong> {p.restam === 1 ? "fundo" : "fundos"}
                  {p.sairam > 0 && <span style={suave}> ({p.sairam} {p.sairam === 1 ? "saiu" : "saíram"})</span>}</span>
              </div>
              <div aria-hidden="true" className="mt-1 h-3 rounded" style={{ background: "var(--borda)" }}>
                <div className="h-3 rounded" style={{ width: limitar(p.restam / total), minWidth: p.restam ? 4 : 0,
                                                      background: ultimo ? DESTAQUE : APAGADO }} />
              </div>
              <p className="mt-1 text-xs" style={suave}>{p.texto}</p>
            </li>
          )
        })}
      </ol>
    </section>
  )
}

function Mapa({ e }: { e: ExplicacaoFii }) {
  // Os escolhidos por último: ficam por cima dos outros pontos.
  const pontos = [...e.mapa].sort((a, b) => Number(a.escolhido) - Number(b.escolhido))
    .map((p) => ({ x: 100 * p.pvp, y: 100 * p.dy_12m, nome: p.ticker, grupo: p.escolhido ? ENTROU : FORA }))
  const referencias: Referencia[] = []
  if (e.dividendo_limite !== null) referencias.push({ eixo: "y", valor: 100 * e.dividendo_limite, rotulo: `limite ${pct(e.dividendo_limite)}` })
  if (e.dividendo_comum !== null) referencias.push({ eixo: "y", valor: 100 * e.dividendo_comum, rotulo: `comum ${pct(e.dividendo_comum)}` })
  referencias.push({ eixo: "x", valor: 100, rotulo: "preço igual ao que tem" })
  return (
    <section aria-label="Dividendo e preço" className="rounded-lg border p-4" style={caixa}>
      <h4 className="font-semibold">Dividendo e preço lado a lado</h4>
      <p className="mb-2 text-sm" style={suave}>{e.como_ler_o_mapa}</p>
      <p className="text-xs" style={suave}>Dividendo em 12 meses</p>
      <GraficoDispersao rotulo="Dividendo e preço dos fundos que passaram na peneira" pontos={pontos}
                        rotuloX="Preço" rotuloY="Dividendo" rotuloGrupo="Situação" altura={380}
                        formatar={pontoPct} formatarEixo={(v) => `${casasFixas(v, 0)}%`}
                        formatarX={reais} formatarEixoX={(v) => `R$ ${casasFixas(v, 0)}`}
                        referencias={referencias} cores={{ [ENTROU]: DESTAQUE, [FORA]: APAGADO }}
                        grupoComNome={ENTROU} />
      <p className="text-right text-xs" style={suave}>Preço para cada R$ 100 que o fundo tem</p>
    </section>
  )
}

function Tipos({ tipos }: { tipos: ExplicacaoFii["tipos"] }) {
  return (
    <section aria-label="A mistura de tipos" className="rounded-lg border p-4" style={caixa}>
      <h4 className="font-semibold">A mistura de tipos</h4>
      <p className="text-sm" style={suave}>Cada quadrado é um fundo. Há um máximo por tipo, para não depender de um só.</p>
      <ul className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2">
        {tipos.map((t) => (
          <li key={t.tipo} className="text-sm">
            <p><strong>{t.rotulo}</strong>: {t.fundos} {t.fundos === 1 ? "fundo" : "fundos"}</p>
            <div className="mt-1 flex flex-wrap gap-0.5">
              {t.tickers.map((x) => (
                <span key={x} className="rounded px-2 py-1 text-xs font-semibold"
                      style={{ background: DESTAQUE, color: "var(--cartao)" }}>{x}</span>
              ))}
            </div>
            {t.texto && <p className="mt-1 text-xs" style={suave}>Eles {t.texto}.</p>}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Uma trilha com a bolinha do fundo e o traço da comparação, ou 12 quadrados de pagamento. */
function Desenho({ r }: { r: RazaoFundo }) {
  if (r.posicao === null) return null
  if (r.chave === "regularidade") {
    const pagos = Math.round(r.posicao * 12)
    return (
      <div aria-hidden="true" className="mt-1 flex gap-0.5">
        {Array.from({ length: 12 }, (_, i) => (
          <span key={i} className="h-2.5 flex-1 rounded-sm" style={{ background: i < pagos ? DESTAQUE : "var(--borda)" }} />
        ))}
      </div>
    )
  }
  return (
    <div aria-hidden="true" className="relative mt-1 h-4">
      <div className="absolute inset-x-0 top-1.5 h-1 rounded" style={{ background: "var(--borda)" }} />
      {r.marca !== null && (
        <div className="absolute top-0 h-4 w-0.5" title={r.marca_rotulo ?? undefined}
             style={{ left: limitar(r.marca), background: "var(--texto-suave)" }} />
      )}
      <div className="absolute top-0.5 h-3 w-3 -translate-x-1/2 rounded-full"
           style={{ left: limitar(r.posicao), background: DESTAQUE, boxShadow: "0 0 0 2px var(--cartao)" }} />
    </div>
  )
}

function CartaoFundo({ f }: { f: FundoExplicado }) {
  return (
    <li className="rounded-lg border p-3 text-sm" style={caixa} data-testid={`porque-${f.ticker}`}>
      <p className="flex items-baseline justify-between gap-2">
        <strong className="text-base">{f.posicao}. {f.ticker}</strong>
        <span className="text-xs" style={suave}>{f.tipo_rotulo}</span>
      </p>
      {f.nome && <p className="truncate text-xs" style={suave} title={f.nome}>{f.nome}</p>}
      <p className="mt-2">{f.resumo}</p>
      <dl className="mt-3 space-y-3">
        {f.razoes.map((r) => (
          <div key={r.chave}>
            <dt className="text-xs" style={suave}>{r.rotulo}</dt>
            <dd>
              <strong>{r.valor}</strong>
              <Desenho r={r} />
              <p className="text-xs" style={suave}>{r.texto}</p>
            </dd>
          </div>
        ))}
      </dl>
    </li>
  )
}

function Quase({ e }: { e: ExplicacaoFii }) {
  return (
    <section aria-label="Quem quase entrou" className="rounded-lg border p-4" style={caixa}>
      <h4 className="font-semibold">Quem quase entrou</h4>
      <p className="text-sm" style={suave}>Alguns exemplos, com o motivo de cada um. {e.peneira_rigorosa}</p>
      <ul className="mt-3 grid grid-cols-1 gap-x-6 gap-y-2 text-sm md:grid-cols-2">
        {e.quase.map((q) => (
          <li key={q.ticker}>
            <strong>{q.ticker}</strong> <span style={suave}>({q.tipo_rotulo}, paga {pct(q.dy_12m)})</span>: {q.texto}
          </li>
        ))}
      </ul>
    </section>
  )
}

export function ExplicacaoCarteira({ e }: { e: ExplicacaoFii }) {
  return (
    <div className="space-y-4">
      <Caminho passos={e.caminho} />
      {e.fundos.length > 0 && (
        <>
          <section aria-label="Por que cada fundo entrou" className="space-y-3">
            <h4 className="font-semibold">Por que cada fundo entrou</h4>
            <p className="text-sm" style={suave}>
              A bolinha é o fundo. O traço é a comparação: o dividendo comum entre os que passaram, ou o preço igual ao que o fundo tem.
            </p>
            <ul className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">{e.fundos.map((f) => <CartaoFundo key={f.ticker} f={f} />)}</ul>
          </section>
          <Mapa e={e} />
          <Tipos tipos={e.tipos} />
          {e.quase.length > 0 && <Quase e={e} />}
        </>
      )}
    </div>
  )
}
