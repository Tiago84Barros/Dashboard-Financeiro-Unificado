import { moeda, valido } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import type { Lancamento, TomLancamento } from "./tipos"

/** `neutro` (transferência) só existe no lançamento: pintado aqui, sem mexer no tipo global de tom. */
export const corLancamento = (tom: TomLancamento): string => (tom === "neutro" ? "var(--texto-suave)" : corDoTom(tom))

/** Entrada (+) e saída (−) levam sinal; aporte e transferência, não. Valor cru vem com sinal: usa-se o absoluto. */
export function valorLancamento(l: Lancamento): string {
  if (!valido(l.valor)) return moeda(null)
  const texto = moeda(Math.abs(l.valor))
  if (l.tom === "positivo") return `+${texto}`
  if (l.tom === "negativo") return `-${texto}`
  return texto
}
