import type { CardAtivo } from "./tipos"

/** O cartão tem linhas além do resumo da API, então abre e fecha. */
export function cardTemMais(c: CardAtivo): boolean {
  const resumo = c.metricas.filter((m) => m.resumo).length
  return resumo > 0 && resumo < c.metricas.length
}
