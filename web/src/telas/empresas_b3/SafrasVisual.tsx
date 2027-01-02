import { Fragment, useMemo, useState, type CSSProperties } from "react"
import { valido } from "@/lib/format"
import type { CelulaB3, TabelaB3 } from "./tipos"

// A tabela do desempenho safra a safra, colorida e clicável. Os números são os
// da API (api/empresas_b3_safras); aqui só se desenha: nada é recalculado.

type Linha = Record<string, CelulaB3>
type Coluna = TabelaB3["colunas"][number]
interface Serie { nome: string; cor: string; valor: number }

const SAFRA = "Safra"
/** Marca das colunas de diferença em core/b3_safras_tela (sinal de menos, não hífen). */
const MARCA_DIFERENCA = " − "
/** Coluna da tabela cujo nome não é o da série no gráfico. */
const SERIE_DA_COLUNA: Record<string, string> = { "Rota líquida (%)": "Rota de valor" }
/** Diferença que já recebe a cor mais forte: uma safra fora da curva não apaga as outras. */
const DIFERENCA_CHEIA = 30
const SEM_DADO = "—"

const suave = { color: "var(--texto-suave)" }
const caixa = { background: "var(--cartao)", borderColor: "var(--borda)" }

const numero = (v: CelulaB3 | undefined) => (typeof v === "number" && valido(v) ? v : null)
const ehDiferenca = (c: Coluna) => c.chave.includes(MARCA_DIFERENCA)
const serieDe = (c: Coluna) => SERIE_DA_COLUNA[c.chave] ?? c.chave.replace(/ \(%\)$/, "")

function escrever(v: CelulaB3 | undefined, casas: number | null, comSinal = false): string {
  if (v === null || v === undefined || (typeof v === "number" && !valido(v))) return SEM_DADO
  if (typeof v !== "number" || casas === null) return String(v)
  return new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: casas, maximumFractionDigits: casas, signDisplay: comSinal ? "exceptZero" : "auto",
  }).format(v)
}

function ordenar(linhas: Linha[], chave: string, crescente: boolean): Linha[] {
  const sinal = crescente ? 1 : -1
  return [...linhas].sort((x, y) => {
    const a = numero(x[chave])
    const b = numero(y[chave])
    if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1
    return sinal * (a - b)
  })
}

function fundoDaDiferenca(v: number | null): CSSProperties | undefined {
  if (v === null || v === 0) return undefined
  const forca = 10 + 32 * Math.min(1, Math.abs(v) / DIFERENCA_CHEIA)
  return { background: `color-mix(in srgb, var(--cor-${v > 0 ? "positivo" : "negativo"}) ${forca.toFixed(0)}%, var(--cartao))` }
}

/** Barra a partir do zero, na mesma régua para todas: a perda vai para a esquerda. */
function Barra({ valor, min, max, cor, alta = false }: { valor: number | null; min: number; max: number; cor: string; alta?: boolean }) {
  const faixa = max - min || 1
  const zero = (-min / faixa) * 100
  const largura = (Math.abs(valor ?? 0) / faixa) * 100
  return (
    <span aria-hidden className={`relative block w-full ${alta ? "h-3" : "h-1.5"}`}>
      <span className="absolute -inset-y-0.5 w-px" style={{ left: `${zero}%`, background: "var(--texto-suave)", opacity: 0.5 }} />
      {valor !== null && (
        <span className={`absolute inset-y-0 ${valor < 0 ? "rounded-l-sm" : "rounded-r-sm"}`}
              style={{ left: `${valor < 0 ? zero - largura : zero}%`, width: `${largura}%`, background: cor }} />
      )}
    </span>
  )
}

const limites = (valores: number[]) => ({ min: Math.min(0, ...valores), max: Math.max(0, ...valores) })

/** O que abre ao clicar numa safra: quem rendeu mais naquele ano, em ordem. */
function Ranking({ safra, series }: { safra: string; series: Serie[] }) {
  const ordem = [...series].sort((a, b) => b.valor - a.valor)
  const regua = limites(ordem.map((s) => s.valor))
  return (
    <div className="sticky left-0 w-[min(100cqw,42rem)] px-3 py-3">
      <p className="text-xs font-semibold">Quem rendeu mais na safra de {safra}</p>
      <ol className="mt-2 space-y-2 text-sm" aria-label={`Quem rendeu mais na safra de ${safra}`}>
        {ordem.map((s, i) => (
          <li key={s.nome} className="grid grid-cols-[1.75rem_7rem_minmax(0,1fr)_4.5rem] items-center gap-2">
            <span className="tabular-nums" style={suave}>{i + 1}º</span>
            <span className={i === 0 ? "font-semibold" : undefined}>{s.nome}</span>
            <Barra valor={s.valor} {...regua} cor={s.cor} alta />
            <span className="text-right font-semibold tabular-nums">{escrever(s.valor, 1)}%</span>
          </li>
        ))}
      </ol>
    </div>
  )
}

export function SafrasVisual({ rotulo, tabela, cores, aberta, aoAbrir, aoApontar }: {
  rotulo: string
  tabela: TabelaB3
  /** Cor de cada série, a mesma do gráfico abaixo. */
  cores: Record<string, string>
  aberta: string | null
  aoAbrir: (safra: string | null) => void
  /** A safra sob o mouse ou com o foco; null quando sai. */
  aoApontar: (safra: string | null) => void
}) {
  const [chave, setChave] = useState(SAFRA)
  const [crescente, setCrescente] = useState(true)
  const { colunas, linhas } = tabela
  const comSerie = useMemo(() => colunas.filter((c) => cores[serieDe(c)]), [colunas, cores])
  const regua = useMemo(
    () => limites(linhas.flatMap((l) => comSerie.map((c) => numero(l[c.chave]) ?? 0))), [linhas, comSerie])

  const ordenarPor = (c: string) => {
    if (c === chave) return setCrescente((v) => !v)
    setChave(c)
    setCrescente(c === SAFRA)
  }

  const celula = (c: Coluna, l: Linha) => {
    const v = l[c.chave]
    if (ehDiferenca(c)) {
      const n = numero(v)
      return (
        <span className="flex items-center justify-end gap-1.5 rounded-md px-2 py-1 font-semibold" style={fundoDaDiferenca(n)}>
          {n !== null && n !== 0 && (
            <span aria-hidden className="text-[0.65rem]" style={{ color: `var(--cor-${n > 0 ? "positivo" : "negativo"})` }}>
              {n > 0 ? "▲" : "▼"}
            </span>
          )}
          <span>{escrever(v, c.casas, true)}</span>
        </span>
      )
    }
    const cor = cores[serieDe(c)]
    if (!cor) return escrever(v, c.casas)
    return (
      <span className="block">
        <span className={c.chave in SERIE_DA_COLUNA ? "font-semibold" : undefined}>{escrever(v, c.casas)}</span>
        <span className="mt-1 block"><Barra valor={numero(v)} {...regua} cor={cor} /></span>
      </span>
    )
  }

  return (
    <div className="overflow-hidden rounded-xl border" style={caixa}>
      <div className="@container overflow-x-auto">
        <table aria-label={rotulo} className="w-full text-sm tabular-nums" onMouseLeave={() => aoApontar(null)}>
          <thead>
            <tr>
              {colunas.map((c) => {
                const ativa = chave === c.chave
                const cor = cores[serieDe(c)]
                return (
                  <th key={c.chave} scope="col" aria-sort={ativa ? (crescente ? "ascending" : "descending") : "none"}
                      className={`px-2 py-2 align-bottom text-xs ${c.chave === SAFRA ? "sticky left-0 z-10 text-left" : "min-w-24 text-right"}`}
                      style={{ background: "var(--cartao)" }}>
                    <button type="button" onClick={() => ordenarPor(c.chave)} title={c.ajuda ?? undefined}
                            className="inline-flex items-center gap-1.5 font-semibold hover:underline" style={{ textAlign: "inherit" }}>
                      {cor && <span aria-hidden className="size-2.5 shrink-0 rounded-sm" style={{ background: cor }} />}
                      <span>{c.rotulo}</span>
                      <span aria-hidden style={ativa ? { color: "var(--cor-info)" } : { ...suave, opacity: 0.5 }}>
                        {ativa ? (crescente ? "↑" : "↓") : "↕"}
                      </span>
                    </button>
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {ordenar(linhas, chave, crescente).map((l) => {
              const safra = String(l[SAFRA])
              const estaAberta = aberta === safra
              const series = comSerie.flatMap((c): Serie[] => {
                const valor = numero(l[c.chave])
                return valor === null ? [] : [{ nome: serieDe(c), cor: cores[serieDe(c)], valor }]
              })
              const alternar = () => aoAbrir(estaAberta ? null : safra)
              const fundo = estaAberta ? "[--fundo-linha:color-mix(in_srgb,var(--cor-info)_12%,var(--cartao))]"
                : "[--fundo-linha:var(--cartao)] hover:[--fundo-linha:color-mix(in_srgb,var(--cor-info)_7%,var(--cartao))]"
              return (
                <Fragment key={safra}>
                  <tr data-testid={`safra-${safra}`} onClick={alternar} onMouseEnter={() => aoApontar(safra)}
                      className={`cursor-pointer border-t ${fundo}`}
                      style={{ borderColor: "var(--borda)", background: "var(--fundo-linha)" }}>
                    {colunas.map((c) => c.chave === SAFRA ? (
                      <th key={c.chave} scope="row" className="sticky left-0 z-10 px-2 py-2 text-left" style={{ background: "var(--fundo-linha)" }}>
                        <button type="button" aria-expanded={estaAberta} aria-label={`Safra ${safra}`}
                                onClick={(e) => { e.stopPropagation(); alternar() }}
                                onFocus={() => aoApontar(safra)} onBlur={() => aoApontar(null)}
                                className="inline-flex items-center gap-1.5 font-semibold">
                          <span aria-hidden className={`text-[0.65rem] transition-transform motion-reduce:transition-none ${estaAberta ? "rotate-90" : ""}`}
                                style={{ color: "var(--cor-info)" }}>▶</span>
                          {safra}
                        </button>
                      </th>
                    ) : (
                      <td key={c.chave} className="px-2 py-2 text-right">{celula(c, l)}</td>
                    ))}
                  </tr>
                  {estaAberta && series.length > 0 && (
                    <tr style={{ background: "color-mix(in srgb, var(--cor-info) 5%, var(--cartao))" }}>
                      <td colSpan={colunas.length} className="p-0"><Ranking safra={safra} series={series} /></td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="border-t px-3 py-2 text-xs" style={{ ...suave, borderColor: "var(--borda)" }}>
        Verde: a rota ganhou. Vermelho: perdeu. Clique no ano para comparar ou no título da coluna para ordenar.
      </p>
    </div>
  )
}
