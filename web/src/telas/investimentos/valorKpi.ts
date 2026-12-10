import { cambio, milhares, moeda } from "@/lib/format"
import type { KpiInvest } from "./tipos"

/** Só apresentação: o número e o detalhe chegam prontos da API. `nulo` é o texto de valor ausente. */
export function valorKpi(k: KpiInvest, nulo = "—"): string {
  const v = k.valor
  if (v === null) return nulo
  if (k.formato === "moeda") return moeda(v)
  if (k.formato === "moeda_sinal") return (v >= 0 ? "+" : "") + moeda(v)
  if (k.formato === "percentual") return v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%"
  if (k.formato === "cambio") return cambio(v)
  if (k.formato === "milhares") return milhares(v)
  return String(v)
}
