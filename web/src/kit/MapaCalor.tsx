import { corNaEscala, rgbDe as rgb, type EscalasMapa } from "@/lib/escala"

function luminancia(cor: string): number {
  const [r, g, b] = rgb(cor).map((v) => {
    const c = v / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

const corTexto = (fundo: string) => (luminancia(fundo) > 0.4 ? "#0f172a" : "#f8fafc")

interface Props {
  rotulo: string
  ativos: string[]
  valores: (number | null)[][]
  escalas: EscalasMapa
  formatar: (v: number) => string
  min?: number
  max?: number
}

/** Mapa de calor em tabela: cor por tema via variáveis CSS, texto legível sobre cada fundo. */
export function MapaCalor({ rotulo, ativos, valores, escalas, formatar, min = -1, max = 1 }: Props) {
  const girar = ativos.length > 6
  const estilo = (v: number): Record<string, string> => {
    const pos = (v - min) / (max - min)
    const claro = corNaEscala(escalas.claro, pos)
    const escuro = corNaEscala(escalas.escuro, pos)
    return {
      "--mc-claro": claro, "--mc-escuro": escuro,
      "--mc-tx-claro": corTexto(claro), "--mc-tx-escuro": corTexto(escuro),
    }
  }
  return (
    <div className="overflow-x-auto">
      <table aria-label={rotulo} className="border-separate border-spacing-0.5 text-xs">
        <thead>
          <tr>
            <td />
            {ativos.map((a) => (
              <th key={a} scope="col" className={`px-1 py-1 font-semibold ${girar ? "h-16 align-bottom" : ""}`}>
                {girar
                  ? <span className="inline-block origin-bottom-left -rotate-45 whitespace-nowrap">{a}</span>
                  : a}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ativos.map((linha, i) => (
            <tr key={linha}>
              <th scope="row" className="whitespace-nowrap px-2 py-1 text-right font-semibold">{linha}</th>
              {ativos.map((coluna, j) => {
                const v = valores[i]?.[j] ?? null
                if (v === null) {
                  return <td key={coluna} className="min-w-12 rounded-sm" style={{ background: "var(--cartao)" }} />
                }
                return (
                  <td key={coluna} title={`${linha} x ${coluna} · Correlação: ${formatar(v)}`}
                      className="min-w-12 rounded-sm px-2 py-1.5 text-center tabular-nums bg-[var(--mc-claro)] text-[var(--mc-tx-claro)] dark:bg-[var(--mc-escuro)] dark:text-[var(--mc-tx-escuro)]"
                      style={estilo(v)}>
                    {formatar(v)}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
