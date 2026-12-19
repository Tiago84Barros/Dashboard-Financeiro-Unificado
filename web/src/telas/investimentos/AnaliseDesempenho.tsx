import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { useFiltroUrl } from "@/kit/Filtros"
import { GraficoLinhasTempo } from "@/kit/GraficoLinhasTempo"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { corDoTom } from "@/lib/tons"
import { buscarAnaliseDesempenho } from "./api"
import type { CartaoCategoria, DesempenhoInvest, LinhaMetodologia, PeriodoCategoria, SubabaClasse } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const

const PERIODOS_FIXOS: PeriodoCategoria[] = [
  { chave: "6M", rotulo: "6M" }, { chave: "12M", rotulo: "12M" }, { chave: "24M", rotulo: "24M" },
  { chave: "5Y", rotulo: "5A" }, { chave: "YTD", rotulo: "No ano" },
]
const CHAVES = PERIODOS_FIXOS.map((p) => p.chave)

function Cartao({ c }: { c: CartaoCategoria }) {
  const { pontos, zero_y } = c.sparkline
  return (
    <div data-testid={`dcat-${c.pos}`} className="rounded-md border border-l-4 p-3"
         style={{ background: "var(--cartao)", borderColor: "var(--borda)", borderLeftColor: c.cor }}>
      <div className="text-sm font-semibold">{c.pos}º {c.nome}</div>
      <div className="text-xl font-bold" style={{ color: corDoTom(c.tom) }}>{c.retorno_texto}</div>
      <div className="text-xs" style={suave}>{c.meta}</div>
      {pontos.length > 1 && (
        <svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden className="mt-2 h-8 w-full">
          {zero_y !== null && <line x1="0" x2="100" y1={zero_y} y2={zero_y} stroke="var(--texto-suave)" strokeWidth="0.5" strokeDasharray="2 2" />}
          <polyline fill="none" stroke={c.cor} strokeWidth="1.5" vectorEffect="non-scaling-stroke"
                    points={pontos.map(([x, y]) => `${x},${y}`).join(" ")} />
        </svg>
      )}
    </div>
  )
}

function Metodologia({ m }: { m: DesempenhoInvest["metodologia"] }) {
  const colunas: Coluna<LinhaMetodologia>[] = m.colunas.map((rotulo, i) => {
    const chave = (["categoria", "retorno", "inicio", "cobertos", "moeda", "fonte"] as const)[i]
    return { chave, rotulo, valor: (l: LinhaMetodologia) => l[chave], alinhar: i === 1 ? "dir" : "esq" }
  })
  return (
    <details className="mt-4 text-sm">
      <summary className="cursor-pointer font-semibold">{m.titulo}</summary>
      <div className="mt-2">
        <Tabela rotulo={m.titulo} colunas={colunas} linhas={m.linhas} idLinha={(l) => l.categoria} />
        <p className="mt-1 text-xs" style={suave}>{m.caption}</p>
      </div>
    </details>
  )
}

function Conteudo({ d }: { d: DesempenhoInvest }) {
  const [categoria, setCategoria] = useState<string | null>(null)
  const cartoes = categoria ? d.cartoes.filter((c) => c.nome === categoria) : d.cartoes
  const series = categoria ? d.series.filter((s) => s.nome === categoria) : d.series
  return (
    <>
      {d.subtitulo && <p className="mb-3 text-sm" style={suave}>{d.subtitulo}</p>}
      <Avisos avisos={d.avisos} />
      {!d.tem_series ? (
        <p className="mt-2 text-sm" style={{ color: "var(--cor-info)" }}>{d.vazio}</p>
      ) : (
        <>
          {d.series.length > 1 && (
            <div role="group" aria-label="Categoria do desempenho" className="mb-3 flex flex-wrap items-center gap-1">
              <span className="mr-1 text-xs" style={suave}>Categoria</span>
              <button type="button" aria-pressed={categoria === null} onClick={() => setCategoria(null)}
                      className="rounded-md border px-2.5 py-1 text-sm"
                      style={{ ...estiloCampo, ...(categoria === null ? { borderColor: "var(--cor-info)", fontWeight: 600 } : {}) }}>
                Todas
              </button>
              {d.series.map((s) => (
                <button key={s.nome} type="button" aria-pressed={categoria === s.nome} onClick={() => setCategoria(s.nome)}
                        className="rounded-md border px-2.5 py-1 text-sm"
                        style={{ ...estiloCampo, ...(categoria === s.nome ? { borderColor: "var(--cor-info)", fontWeight: 600 } : {}) }}>
                  {s.nome}
                </button>
              ))}
            </div>
          )}
          <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {cartoes.map((c) => <Cartao key={c.pos} c={c} />)}
          </div>
          <div className="mt-4">
            <GraficoLinhasTempo key={`${d.periodo}-${categoria ?? "todas"}`} series={series} pontos={d.pontos}
                                rotulo="Retorno acumulado por categoria" />
          </div>
          <p className="mt-2 text-xs" style={suave}>{d.rodape}</p>
          <Metodologia m={d.metodologia} />
        </>
      )}
    </>
  )
}

/**
 * Análise › Visão Geral: Desempenho por Categoria (`views/investimentos.py`, retorno de preço das posições atuais).
 *
 * Com `subaba`, a mesma seção nas subabas de classe: a API devolve o payload
 * recortado às categorias da classe (anotação do usuário, 15/12/2026).
 */
export function AnaliseDesempenho({ subaba }: { subaba?: SubabaClasse } = {}) {
  const [periodo, gravar] = useFiltroUrl("periodo_cat", "12M", CHAVES)
  const [periodos, setPeriodos] = useState<PeriodoCategoria[]>(PERIODOS_FIXOS)
  const buscar = () => buscarAnaliseDesempenho(periodo, subaba).then((d) => { if (d.periodos.length) setPeriodos(d.periodos); return d })
  return (
    <Secao titulo={subaba ? "📈 Oscilação no período" : "📈 Desempenho por Categoria"}>
      <div role="group" aria-label="Período" className="mb-3 flex flex-wrap items-center gap-1">
        <span className="mr-1 text-xs" style={suave}>Período</span>
        {periodos.map((p) => (
          <button key={p.chave} type="button" aria-pressed={p.chave === periodo} onClick={() => gravar(p.chave)}
                  className="rounded-md border px-2.5 py-1 text-sm"
                  style={{ ...estiloCampo, ...(p.chave === periodo ? { borderColor: "var(--cor-info)", fontWeight: 600 } : {}) }}>
            {p.rotulo}
          </button>
        ))}
      </div>
      <CarregaDados buscar={buscar} chave={periodo}>{(d) => <Conteudo d={d} />}</CarregaDados>
    </Secao>
  )
}
