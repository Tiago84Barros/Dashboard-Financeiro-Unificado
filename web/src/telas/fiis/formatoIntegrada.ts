import { casasFixas, valido } from "@/lib/format"

// Formato de cada coluna da tabela da Seleção integrada, como `_render_portfolio_table` do
// Streamlit: a API manda o nome do formato por coluna e o número cru; aqui só se escreve.

/** Célula da tabela no formato do `st.column_config` correspondente; vazio vira "—". */
export function formatarCelula(formato: string | null, v: unknown): string {
  if (v === null || v === undefined || v === "") return "—"
  if (typeof v !== "number") return String(v)
  if (!valido(v)) return "—"
  switch (formato) {
    case "percent":
    case "barra_pct":
      return `${casasFixas(100 * v, 2)}%`
    case "score":
      return casasFixas(v, 1)
    case "sinal1":
      return `${v >= 0 ? "+" : ""}${casasFixas(v, 1)}`
    case "dec2":
      return casasFixas(v, 2)
    case "reais0":
      return `R$ ${casasFixas(v, 0)}`
    case "inteiro":
      return casasFixas(v, 0)
    default:
      return String(v)
  }
}

/** Impacto do cenário como o `{:+.1%}` do Streamlit. */
export const impactoCenario = (v: number) => `${v >= 0 ? "+" : ""}${casasFixas(100 * v, 1)}%`
