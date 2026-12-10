import { valido } from "@/lib/format"
import type { Cartao } from "./tipos"

/** Categorias na rosca: até 7 vão inteiras; com mais, as 6 maiores e "Outros" (só a soma, como na tela do Streamlit). */
export function fatiasRosca(categorias: Cartao["categorias"]): { nome: string; valor: number }[] {
  const itens = categorias
    .filter((c) => valido(c.total))
    .map((c) => ({ nome: c.categoria, valor: c.total as number }))
  if (itens.length <= 7) return itens
  const resto = itens.slice(6).reduce((soma, c) => soma + c.valor, 0)
  return [...itens.slice(0, 6), { nome: "Outros", valor: resto }]
}
