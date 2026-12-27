import { useState } from "react"
import { colunaNumerica, medidasDaTabela, trechosDaResposta, type Medida, type TabelaLida } from "./tabelaDaResposta"
import { Inline, TextoSimples } from "./TextoSimples"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

/** Barras com os números da tabela logo acima; uma medida por vez, nunca duas escalas juntas. */
function BarrasDaTabela({ medidas }: { medidas: Medida[] }) {
  const [escolhida, setEscolhida] = useState(0)
  const m = medidas[escolhida] ?? medidas[0]
  const maior = Math.max(...m.barras.map((b) => b.valor))
  return (
    <figure className="rounded-lg border p-3" style={borda}>
      <figcaption className="mb-2 flex flex-wrap items-center gap-2 text-xs font-semibold">
        {medidas.length === 1 ? m.nome : medidas.map((op, i) => (
          <button key={op.indice} type="button" aria-pressed={op === m} onClick={() => setEscolhida(i)}
                  className="rounded-full border px-2.5 py-1"
                  style={op === m ? { borderColor: "var(--cor-info)", color: "var(--texto)" } : { ...borda, ...suave }}>
            {op.nome}
          </button>
        ))}
      </figcaption>
      <div role="img" aria-label={`Gráfico de barras: ${m.nome}. ${m.barras.map((b) => `${b.rotulo} ${b.texto}`).join("; ")}`}
           className="grid items-center gap-x-3 gap-y-1.5 text-xs"
           style={{ gridTemplateColumns: "minmax(0, max-content) minmax(4rem, 1fr) max-content" }}>
        {m.barras.map((b, i) => (
          <div key={i} className="contents" title={`${b.rotulo}: ${b.texto}`}>
            <span className="max-w-32 truncate sm:max-w-56">{b.rotulo}</span>
            <span className="block h-3">
              <span data-barra="" className="block h-full rounded-r"
                    style={{ width: `${(100 * b.valor) / maior}%`, background: "var(--cor-info)" }} />
            </span>
            <span className="text-right tabular-nums">{b.texto}</span>
          </div>
        ))}
      </div>
    </figure>
  )
}

function TabelaDaResposta({ tabela }: { tabela: TabelaLida }) {
  const direita = tabela.cabecalho.map((_, j) => colunaNumerica(tabela, j))
  const medidas = medidasDaTabela(tabela)
  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border" style={borda}>
        <table className="w-full text-sm">
          <thead style={{ background: "var(--cartao)" }}>
            <tr>
              {tabela.cabecalho.map((c, j) => (
                <th key={j} scope="col" className={`px-3 py-2 font-semibold ${direita[j] ? "text-right" : "text-left"}`}>
                  <Inline texto={c} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tabela.linhas.map((l, i) => (
              <tr key={i} className="border-t" style={borda}>
                {l.map((c, j) => (
                  <td key={j} className={`px-3 py-1.5 align-top ${direita[j] ? "whitespace-nowrap text-right tabular-nums" : ""}`}>
                    {c ? <Inline texto={c} /> : "—"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {medidas.length > 0 && <BarrasDaTabela medidas={medidas} />}
    </div>
  )
}

/** Resposta da IA na conversa: títulos, listas, tabelas de verdade e barras. Nunca injeta HTML. */
export function TextoResposta({ texto }: { texto: string }) {
  return (
    <div className="space-y-3 text-sm">
      {trechosDaResposta(texto).map((t, i) => {
        if (t.tipo === "tabela") return <TabelaDaResposta key={i} tabela={t.tabela} />
        if (t.tipo === "titulo") return <h4 key={i} className="pt-1 text-sm font-semibold"><Inline texto={t.texto} /></h4>
        return <TextoSimples key={i} texto={t.texto} />
      })}
    </div>
  )
}
