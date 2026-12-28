import { GraficoPizza } from "@/kit/GraficoPizza"
import type { GrupoIA, TituloGrupoIA } from "./tipos"

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const
// Ordem que mantém as fatias vizinhas distintas também para quem não distingue bem as cores.
// Além destas a cor repetiria: as menores entram juntas em "Outros", em cinza.
export const CORES = [1, 3, 2, 4, 5, 10, 7].map((n) => `var(--cat-${n})`)
const COR_OUTROS = "var(--texto-suave)"
const COLUNAS = "md:grid-cols-[1fr_7rem_5rem_5rem]"

type TituloComParte = TituloGrupoIA & { parte: number }
const temParte = (t: TituloGrupoIA): t is TituloComParte => t.parte !== null
const semSufixo = (t: TituloGrupoIA) => t.parte_texto?.replace(/ do grupo$/, "") ?? ""

/** Os títulos de um grupo em pizza, com a legenda que traz a cor, o valor e os dois pesos.
 *  Com um título só, ou quando falta o valor de algum, não há o que dividir: fica a lista. */
export function PizzaTitulos({ g }: { g: GrupoIA }) {
  const ordenados = g.titulos.filter(temParte).sort((a, b) => b.parte - a.parte)
  const comPizza = ordenados.length > 1 && ordenados.length === g.titulos.length && ordenados[0].parte > 0
  const juntos = comPizza ? ordenados.slice(CORES.length) : []
  const cor = new Map(ordenados.map((t, i) => [t.ticker, CORES[i] ?? COR_OUTROS]))
  const fatias = ordenados.slice(0, CORES.length).map((t) => ({ nome: t.ticker, valor: t.parte, cor: cor.get(t.ticker) }))
  if (juntos.length > 0) {
    fatias.push({ nome: `Outros (${juntos.length})`, valor: juntos.reduce((s, t) => s + t.parte, 0), cor: COR_OUTROS })
  }

  const lista = (
    <ul aria-label={`Títulos: ${g.rotulo}`}>
      {(comPizza ? ordenados : g.titulos).map((t) => (
        <li key={t.ticker} data-testid={`titulo-${t.ticker}`}
            className={`grid grid-cols-[1fr_auto] items-center gap-x-4 border-t px-3 py-2 text-sm first:border-t-0 ${COLUNAS}`} style={borda}>
          <span className="flex min-w-0 items-center gap-2" title={t.nome ?? undefined}>
            {comPizza && <span aria-hidden="true" className="size-3 shrink-0 rounded-sm" style={{ background: cor.get(t.ticker) }} />}
            <span className="min-w-0 truncate"><b>{t.ticker}</b>{t.nome && <span className="text-xs" style={suave}> {t.nome}</span>}</span>
          </span>
          <span className="text-right tabular-nums">{t.valor}</span>
          <span className={`tabular-nums md:text-right ${comPizza ? "pl-5 font-semibold md:pl-0" : ""}`}>
            {semSufixo(t)}{t.parte_texto && <span className="text-xs font-normal md:sr-only" style={suave}> do grupo</span>}
          </span>
          <span className="text-right tabular-nums" style={suave}>{t.peso}<span className="text-xs md:sr-only"> da carteira</span></span>
        </li>
      ))}
    </ul>
  )

  return (
    <div className="rounded-lg border" style={{ ...borda, background: "var(--cartao)" }}>
      {comPizza && (
        <p className="border-b px-3 py-2 text-xs" style={{ ...borda, ...suave }}>
          Cada cor é um título. Quanto maior a fatia, maior a parte dele neste grupo.
          {juntos.length > 0 && ` Os ${juntos.length} menores aparecem juntos, em cinza.`}
        </p>
      )}
      <div className={comPizza ? "items-center lg:grid lg:grid-cols-[18rem_1fr]" : ""}>
        {comPizza && (
          <div className="relative mx-auto w-full max-w-72 p-3">
            <GraficoPizza rotulo={`Pizza: ${g.rotulo} por título`} dados={fatias} altura={250} legenda={false}
                          formatar={(v) => (v === null ? "N/D" : `${v.toLocaleString("pt-BR", { maximumFractionDigits: 1 })}% do grupo`)} />
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
              <span className="text-sm font-semibold tabular-nums">{g.valor}</span>
              <span className="text-xs" style={suave}>{g.titulos.length} títulos</span>
            </div>
          </div>
        )}
        <div className="min-w-0">
          <div aria-hidden="true" className={`hidden border-b px-3 py-2 text-xs md:grid md:gap-x-4 ${COLUNAS}`} style={{ ...borda, ...suave }}>
            <span>Título</span><span className="text-right">Valor</span><span className="text-right">Do grupo</span><span className="text-right">Da carteira</span>
          </div>
          {lista}
        </div>
      </div>
    </div>
  )
}
