import { moeda } from "@/lib/format"

export interface LinhaValor {
  chave: string
  rotulo: string
  valor?: number | null
  /** Total ou subtotal: negrito. */
  destaque?: boolean
  /** Categoria sob um total: recuo. */
  recuo?: boolean
  /** Título de bloco, sem valor. */
  titulo?: boolean
}

/** Tabela de duas colunas (rótulo, valor) da DRE e do Balanço. Valor ausente vira N/D; negativo ganha cor. */
export function TabelaValores({ rotulo, cabecalho, linhas, prefixo }: {
  rotulo: string; cabecalho: [string, string]; linhas: LinhaValor[]; prefixo: string
}) {
  return (
    <div className="overflow-x-auto">
      <table aria-label={rotulo} className="w-full text-sm">
        <thead>
          <tr>
            <th scope="col" className="px-2 py-1 text-left font-semibold">{cabecalho[0]}</th>
            <th scope="col" className="px-2 py-1 text-right font-semibold">{cabecalho[1]}</th>
          </tr>
        </thead>
        <tbody>
          {linhas.map((l) => (
            <tr key={l.chave} data-testid={`${prefixo}-${l.chave}`}
                className={`border-t ${l.destaque ? "font-semibold" : ""}`} style={{ borderColor: "var(--borda)" }}>
              {l.titulo ? (
                <td colSpan={2} className="px-2 pt-3 text-xs font-bold uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>{l.rotulo}</td>
              ) : (
                <>
                  <td className="px-2 py-1" style={l.recuo ? { paddingLeft: "1.5rem", color: "var(--texto-suave)" } : undefined}>{l.rotulo}</td>
                  <td className="px-2 py-1 text-right whitespace-nowrap"
                      style={typeof l.valor === "number" && l.valor < 0 ? { color: "var(--cor-negativo)" } : undefined}>
                    {moeda(l.valor)}
                  </td>
                </>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
