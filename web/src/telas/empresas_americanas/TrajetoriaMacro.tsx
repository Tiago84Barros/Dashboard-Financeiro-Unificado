import { useRef, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { Tabela } from "@/kit/Tabela"
import type { Coluna } from "@/kit/Tabela"
import { casasFixas, percentualDeFracao } from "@/lib/format"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { buscarTrajetoria } from "./api"
import type { LinhaTrajetoria, TrajetoriaMacro as Trajetoria, ValorControle } from "./tipos"

// Sensibilidade dos pesos ao histórico macro (etapa 5c2c): o expander do Streamlit
// (`render_historical_macro_path`). Como lá, o cálculo só roda no botão e reaproveita
// a carteira rodada; a API devolve as linhas por ano prontas. Nada é gravado.
// A Líder da B3 usa o mesmo expander com outra rota: passa `buscar`.

const suave = { color: "var(--texto-suave)" }
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" } as const
const campo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const

type Estado =
  | { tipo: "ocioso" }
  | { tipo: "calculando" }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "pronto"; t: Trajetoria }

const comSinal = (texto: string, v: number) => (v > 0 ? `+${texto}` : texto)

/** Formatos do `column_config` do Streamlit: percent, percent, %+.2%, %+.1f, percent. */
function formatar(chave: keyof LinhaTrajetoria, v: number | string | null): string {
  if (typeof v !== "number") return v === null ? "N/D" : String(v)
  if (chave === "delta_peso") return comSinal(percentualDeFracao(v, 2), v)
  if (chave === "impacto_macro") return comSinal(casasFixas(v, 1), v)
  return percentualDeFracao(v, 2)
}

export function TrajetoriaMacro({ textos, valores, buscar }: {
  textos: { titulo: string; legenda: string; botao: string }
  valores?: Record<string, ValorControle>
  /** Outra origem da trajetória (Líder da B3); sem ela, a rota dos EUA com `valores`. */
  buscar?: () => Promise<Trajetoria>
}) {
  const [estado, setEstado] = useState<Estado>({ tipo: "ocioso" })
  const [ano, setAno] = useState<number | null>(null)
  const pedido = useRef(0)

  const calcular = () => {
    const n = ++pedido.current
    setEstado({ tipo: "calculando" })
    ;(buscar ? buscar() : buscarTrajetoria(valores ?? {})).then(
      (t) => {
        if (n !== pedido.current) return
        setEstado({ tipo: "pronto", t })
        setAno(t.anos[0] ?? null)
      },
      (e: unknown) => {
        if (n === pedido.current) setEstado({ tipo: "erro", mensagem: e instanceof Error ? e.message : String(e) })
      },
    )
  }

  const t = estado.tipo === "pronto" ? estado.t : null
  const linhas = t && ano !== null ? t.por_ano[String(ano)] ?? [] : []
  const colunas: Coluna<LinhaTrajetoria>[] = (t?.colunas ?? []).map(({ chave, rotulo }) => ({
    chave, rotulo, valor: (l) => l[chave],
    formatar: (v) => formatar(chave, v),
    alinhar: chave === "ativo" ? "esq" : "dir",
  }))

  return (
    <details className="mt-4 rounded-lg border p-3" style={caixa} data-testid="trajetoria-macro">
      <summary className="cursor-pointer text-sm font-semibold">{textos.titulo}</summary>
      <p className="mt-2 text-xs" style={suave}>{textos.legenda}</p>
      <button type="button" onClick={calcular} disabled={estado.tipo === "calculando"}
              className="mt-3 rounded-md border px-3 py-1.5 text-sm" style={campo}>
        {textos.botao}
      </button>
      {estado.tipo === "calculando" && <p className="mt-2 text-sm" style={suave}>Calculando…</p>}
      {estado.tipo === "erro" && (
        <p role="alert" className="mt-2 text-sm" style={{ color: "var(--cor-negativo)" }}>{estado.mensagem}</p>
      )}
      {t && (
        <div className="mt-3">
          {t.erro && <p role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>⚠️ {t.erro}</p>}
          <Avisos avisos={t.avisos} />
          {t.anos.length > 0 && ano !== null && (
            <>
              <label className="mt-2 flex flex-col gap-1 text-sm sm:w-64">
                <span style={suave}>{t.rotulo_ano}</span>
                <select value={ano} onChange={(e) => setAno(Number(e.target.value))}
                        className="rounded-md border px-2 py-1" style={campo}>
                  {t.anos.map((a) => <option key={a} value={a}>{a}</option>)}
                </select>
              </label>
              <div className="mt-3">
                <Tabela rotulo={`${textos.titulo} — ${ano}`} colunas={colunas} linhas={linhas}
                        idLinha={(l) => l.ativo} alturaMax={420} />
              </div>
            </>
          )}
          <DetalhesTecnicos detalhes={t.detalhes} />
        </div>
      )}
    </details>
  )
}
