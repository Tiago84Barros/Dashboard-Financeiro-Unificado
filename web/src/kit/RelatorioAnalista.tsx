import type { ReactNode } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { corDoTom } from "@/lib/tons"
import type { Tom } from "@/types"

/** Payload de `/relatorio` (api/relatorio_analista.py::payload): símbolo, tom e textos vêm prontos da API. */
export interface LeituraRelatorio {
  dimensao: string; leitura: string; simbolo: string; tom: Tom
  favoraveis: number; desfavoraveis: number; nota: string | null
}
export interface FaixaRelatorio {
  rotulo: string; atual: string; intervalo: string; preco_min: string; preco_max: string; premissa: string
}
export interface GatilhoRelatorio {
  indicador: string; atual: string; regra: string; simbolo: string; estado: string; tom: Tom
}
export interface RelatorioAnalista {
  ticker: string; nome: string | null
  limite: string; rotulo_limite: string; simbolo: string; tom: Tom; frase: string; motivo: string | null
  leituras: LeituraRelatorio[]
  tese: string[]; riscos: string[]; contexto: string[]
  faixas: FaixaRelatorio[]; leitura_faixas: string | null
  gatilhos: GatilhoRelatorio[]; tom_gatilhos: Tom
  noticias: string[]; aviso: string
  vazio_lista: string; vazio_gatilhos: string
}

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

/** Card com a faixa colorida à esquerda, como o `_card` do Streamlit; a cor nunca é o único canal. */
function Card({ tom, titulo, children, testId }: { tom?: Tom; titulo?: string; children: ReactNode; testId?: string }) {
  return (
    <div data-testid={testId} className="rounded-lg border p-4"
         style={{ ...borda, background: "var(--cartao)", borderLeft: `4px solid ${tom ? corDoTom(tom) : "var(--borda)"}` }}>
      {titulo && <h4 className="mb-2 text-sm font-semibold">{titulo}</h4>}
      {children}
    </div>
  )
}

function Selo({ simbolo, texto, tom }: { simbolo: string; texto: string; tom: Tom }) {
  return (
    <span className="inline-block rounded-full border px-3 py-1 text-xs font-semibold"
          style={{ borderColor: corDoTom(tom), color: corDoTom(tom) }}>
      <span aria-hidden="true">{simbolo}</span> {texto}
    </span>
  )
}

function Lista({ titulo, itens, tom, simbolo, vazio, testId }: {
  titulo: string; itens: string[]; tom: Tom; simbolo: string; vazio: string; testId: string
}) {
  return (
    <Card tom={tom} titulo={titulo} testId={testId}>
      {itens.length > 0
        ? (
          <ul className="space-y-1 text-sm">
            {itens.map((t, i) => (
              <li key={`${i}-${t}`}><span aria-hidden="true" style={{ color: corDoTom(tom) }}>{simbolo}</span> {t}</li>
            ))}
          </ul>
        )
        : <p className="text-sm" style={suave}>{vazio}</p>}
    </Card>
  )
}

/** Os cards do relatório, na ordem do Streamlit (design/relatorio_analista.py::cards). */
export function ConteudoRelatorio({ r }: { r: RelatorioAnalista }) {
  return (
    <div className="space-y-3">
      <Card tom={r.tom} testId="relatorio-cabecalho">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <p className="text-base font-extrabold">
            {r.ticker}{r.nome && <span className="font-semibold" style={suave}> — {r.nome}</span>}
          </p>
          <Selo simbolo={r.simbolo} texto={`Limite: ${r.rotulo_limite}`} tom={r.tom} />
        </div>
        <p className="mt-1 text-xs" style={suave}>{r.frase}</p>
        {r.motivo && <p className="mt-2 text-sm"><strong>Por quê:</strong> {r.motivo}</p>}
      </Card>

      <Card titulo="Leitura por dimensão">
        <div className="flex flex-wrap gap-2">
          {r.leituras.map((le) => (
            <div key={le.dimensao} data-testid="relatorio-leitura" className="min-w-[180px] flex-1 rounded-md px-3 py-2"
                 style={{ background: "color-mix(in srgb, var(--texto) 5%, var(--cartao))" }}>
              <p className="text-xs" style={suave}>{le.dimensao}</p>
              <p className="text-sm font-extrabold" style={{ color: corDoTom(le.tom) }}>
                <span aria-hidden="true">{le.simbolo}</span> {le.leitura}
              </p>
              <p className="text-xs" style={suave}>{le.favoraveis} a favor · {le.desfavoraveis} contra</p>
              {le.nota && <p className="mt-1 text-xs" style={suave}>{le.nota}</p>}
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-3 md:grid-cols-2">
        <Lista titulo="Tese — o que sustenta" itens={r.tese} tom="positivo" simbolo="▲" vazio={r.vazio_lista}
               testId="relatorio-tese" />
        <Lista titulo="Riscos — o que pode dar errado" itens={r.riscos} tom="negativo" simbolo="▼" vazio={r.vazio_lista}
               testId="relatorio-riscos" />
      </div>
      {r.contexto.length > 0 && (
        <Lista titulo="Contexto" itens={r.contexto} tom="neutro" simbolo="●" vazio={r.vazio_lista}
               testId="relatorio-contexto" />
      )}

      {r.faixas.length > 0 && (
        <Card tom="info" titulo="Onde o preço está contra o próprio histórico" testId="relatorio-faixas">
          {r.faixas.map((f) => (
            <div key={f.rotulo} className="border-t py-2 text-sm" style={borda}>
              <p><strong>{f.rotulo}</strong> hoje {f.atual} · interquartil {f.intervalo}</p>
              <p className="font-extrabold">Preço {f.preco_min} a {f.preco_max}</p>
              <p className="text-xs" style={suave}>{f.premissa}</p>
            </div>
          ))}
          {r.leitura_faixas && (
            <p className="mt-2 text-sm" style={{ color: corDoTom("alerta") }}>
              <span aria-hidden="true">⚠</span> {r.leitura_faixas}
            </p>
          )}
        </Card>
      )}

      <Card tom={r.tom_gatilhos} titulo="O que mudaria a leitura (gatilhos)" testId="relatorio-gatilhos">
        {r.gatilhos.length === 0
          ? <p className="text-sm" style={suave}>{r.vazio_gatilhos}</p>
          : r.gatilhos.map((g) => (
            <div key={g.indicador} className="border-t py-2" style={borda}>
              <div className="flex flex-wrap justify-between gap-2 text-sm">
                <p><strong>{g.indicador}</strong> · hoje {g.atual}</p>
                <Selo simbolo={g.simbolo} texto={g.estado} tom={g.tom} />
              </div>
              <p className="text-xs" style={suave}>Regra: {g.regra}</p>
            </div>
          ))}
      </Card>

      {r.noticias.length > 0 && (
        <Lista titulo="Notícias de impacto" itens={r.noticias} tom="info" simbolo="•" vazio={r.vazio_lista}
               testId="relatorio-noticias" />
      )}
      <p className="text-xs" style={suave}>{r.aviso}</p>
    </div>
  )
}

/** "🧭 Relatório do analista": o mesmo relatório por regras do Streamlit, sem LLM. */
export function SecaoRelatorioAnalista({ buscar, chave }: { buscar: () => Promise<RelatorioAnalista>; chave: string }) {
  return (
    <section aria-label="Relatório do analista" className="entrada mt-8">
      <h2 className="mb-3 text-lg font-semibold">🧭 Relatório do analista</h2>
      <CarregaDados discreto buscar={buscar} chave={chave}>{(r) => <ConteudoRelatorio r={r} />}</CarregaDados>
    </section>
  )
}
