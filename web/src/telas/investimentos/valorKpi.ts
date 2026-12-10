import { moeda } from "@/lib/format"
import type { KpiInvest } from "./tipos"

/** Só apresentação: o número e o detalhe chegam prontos da API. */
export function valorKpi(k: KpiInvest): string {
  const v = k.valor
  if (v === null) return "—"
  if (k.formato === "moeda") return moeda(v)
  if (k.formato === "moeda_sinal") return (v >= 0 ? "+" : "") + moeda(v)
  if (k.formato === "percentual") return v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + "%"
  return String(v)
}
