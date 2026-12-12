import { useCallback, useState } from "react"

/**
 * Resposta que a tela mostra: começa na que veio de fora (`CarregaDados`) e passa a ser a do "Mostrar mais"
 * quando ela chega, para que cabeçalho, avisos, detalhes e cards venham sempre da mesma resposta. Se a resposta de
 * fora muda (uma busca nova), volta a ela.
 */
export function useRespostaAtual<T>(externa: T): [T, (nova: T) => void] {
  const [estado, setEstado] = useState({ externa, atual: externa })
  const trocar = useCallback((atual: T) => setEstado((e) => ({ ...e, atual })), [])
  if (estado.externa !== externa) {
    setEstado({ externa, atual: externa })
    return [externa, trocar]
  }
  return [estado.atual, trocar]
}
