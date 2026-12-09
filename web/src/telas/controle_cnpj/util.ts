import { dataCompleta, moeda } from "@/lib/format"
import type { Valor } from "@/kit/Tabela"
import type { Periodo } from "./tipos"

/** Mês na URL: "AAAA-MM". */
export const valorPeriodo = (p: Periodo): string => `${p.ano}-${String(p.mes).padStart(2, "0")}`

export const opcoesPeriodos = (periodos: Periodo[]): { valor: string; rotulo: string }[] =>
  periodos.map((p) => ({ valor: valorPeriodo(p), rotulo: p.rotulo }))

/** "AAAA-MM" → { ano, mes }; texto fora do formato → null. */
export function lerPeriodo(valor: string): { ano: number; mes: number } | null {
  const m = /^(\d{4})-(\d{2})$/.exec(valor)
  return m ? { ano: Number(m[1]), mes: Number(m[2]) } : null
}

// Formatadores de célula da `Tabela` (valor nulo vira N/D, nunca R$ 0,00).
export const celulaMoeda = (v: Valor): string => moeda(typeof v === "number" ? v : null)
export const celulaData = (v: Valor): string => dataCompleta(typeof v === "string" ? v : null)
