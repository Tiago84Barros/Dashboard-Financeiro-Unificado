import { useState } from "react"

/**
 * Quais cartões de uma lista estão abertos. Cada cartão abre e fecha sozinho;
 * `definirTodos` abre ou recolhe a lista inteira. Tudo começa recolhido.
 */
export function useExpansao(ids: string[]) {
  const [abertos, setAbertos] = useState<ReadonlySet<string>>(() => new Set())
  const alternar = (id: string) => setAbertos((antes) => {
    const depois = new Set(antes)
    if (depois.has(id)) depois.delete(id)
    else depois.add(id)
    return depois
  })
  return {
    aberto: (id: string) => abertos.has(id),
    alternar,
    todosAbertos: ids.length > 0 && ids.every((id) => abertos.has(id)),
    definirTodos: (abrir: boolean) => setAbertos(abrir ? new Set(ids) : new Set()),
  }
}
