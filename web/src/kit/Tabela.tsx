import { useMemo, useState } from "react"
import { decimal } from "@/lib/format"

export type Valor = number | string | null

export interface Coluna<L> {
  chave: string
  rotulo: string
  valor: (linha: L) => Valor
  formatar?: (v: Valor, linha: L | null) => string
  alinhar?: "esq" | "dir"
  /** Explicação curta da coluna (aparece ao passar o mouse no cabeçalho). */
  ajuda?: string
}
export interface Ordem { chave: string; sentido: "asc" | "desc" }

interface Props<L> {
  rotulo: string
  colunas: Coluna<L>[]
  linhas: L[]
  idLinha: (linha: L) => string
  ordemInicial?: Ordem
  /** Total calculado na API: a tabela só o exibe. */
  total?: Record<string, Valor>
  /** Altura máxima em px: a tabela rola por dentro e o cabeçalho fica fixo. */
  alturaMax?: number
}

const vazio = (v: Valor) => v === null || (typeof v === "number" && Number.isNaN(v))

function formatarPadrao(v: Valor): string {
  if (vazio(v)) return "N/D"
  return typeof v === "number" ? decimal(v) : String(v)
}

function comparar(a: Valor, b: Valor): number {
  if (typeof a === "number" && typeof b === "number") return a - b
  return String(a).localeCompare(String(b), "pt-BR")
}

export function Tabela<L>({ rotulo, colunas, linhas, idLinha, ordemInicial, total, alturaMax }: Props<L>) {
  const [ordem, setOrdem] = useState<Ordem | undefined>(ordemInicial)

  const ordenadas = useMemo(() => {
    const col = ordem && colunas.find((c) => c.chave === ordem.chave)
    if (!ordem || !col) return linhas
    const sinal = ordem.sentido === "asc" ? 1 : -1
    return [...linhas].sort((x, y) => {
      const a = col.valor(x)
      const b = col.valor(y)
      if (vazio(a) || vazio(b)) return vazio(a) === vazio(b) ? 0 : vazio(a) ? 1 : -1
      return sinal * comparar(a, b)
    })
  }, [linhas, colunas, ordem])

  const alternar = (chave: string) =>
    setOrdem((o) => (o?.chave === chave ? { chave, sentido: o.sentido === "asc" ? "desc" : "asc" } : { chave, sentido: "asc" }))

  // Alinhamento por coluna, decidido uma vez: `alinhar` explícito manda; senão,
  // número no primeiro valor não vazio da coluna alinha à direita.
  const alinhamentos = useMemo(() => {
    const mapa: Record<string, string> = {}
    for (const c of colunas) {
      const primeiro = linhas.map((l) => c.valor(l)).find((v) => !vazio(v))
      const dir = (c.alinhar ?? (typeof primeiro === "number" ? "dir" : "esq")) === "dir"
      mapa[c.chave] = dir ? "text-right" : "text-left"
    }
    return mapa
  }, [colunas, linhas])

  if (linhas.length === 0) {
    return <p style={{ color: "var(--texto-suave)" }}>Sem linhas para mostrar.</p>
  }

  const alinhamento = (c: Coluna<L>) => alinhamentos[c.chave]
  const celula = (c: Coluna<L>, v: Valor, l: L | null) => (c.formatar ?? formatarPadrao)(v, l)

  return (
    <div className={alturaMax ? "overflow-auto" : "overflow-x-auto"} style={alturaMax ? { maxHeight: alturaMax } : undefined}>
      <table aria-label={rotulo} className="w-full text-sm">
        <thead className={alturaMax ? "sticky top-0 z-10" : undefined} style={alturaMax ? { background: "var(--cartao)" } : undefined}>
          <tr>
            {colunas.map((c) => (
              <th key={c.chave} scope="col" className={`px-2 py-1 ${alinhamento(c)}`}
                  aria-sort={ordem?.chave === c.chave ? (ordem.sentido === "asc" ? "ascending" : "descending") : "none"}>
                <button type="button" onClick={() => alternar(c.chave)} title={c.ajuda} className="font-semibold" style={{ textAlign: "inherit" }}>{c.rotulo}</button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ordenadas.map((l) => (
            <tr key={idLinha(l)} data-testid={`linha-${idLinha(l)}`} className="border-t" style={{ borderColor: "var(--borda)" }}>
              {colunas.map((c) => (
                <td key={c.chave} className={`px-2 py-1 ${alinhamento(c)}`}>{celula(c, c.valor(l), l)}</td>
              ))}
            </tr>
          ))}
        </tbody>
        {total && (
          <tfoot>
            <tr data-testid="linha-total" className="border-t font-semibold" style={{ borderColor: "var(--borda)" }}>
              {colunas.map((c) => (
                <td key={c.chave} className={`px-2 py-1 ${alinhamento(c)}`}>
                  {Object.hasOwn(total, c.chave) ? celula(c, total[c.chave], null) : ""}
                </td>
              ))}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  )
}
