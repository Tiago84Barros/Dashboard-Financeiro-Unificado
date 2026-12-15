import { useId, useState, type ReactNode } from "react"

/**
 * Bloco que começa escondido e abre num botão ("Mostrar valores" / "Esconder valores").
 * Serve para a tabela de números que repete o gráfico logo acima: a tela fica leve e o número continua a um clique.
 */
export function Recolhivel({ children, mostrar = "Mostrar valores", esconder = "Esconder valores", abertoInicial = false }: {
  children: ReactNode
  mostrar?: string
  esconder?: string
  abertoInicial?: boolean
}) {
  const [aberto, setAberto] = useState(abertoInicial)
  const id = useId()
  return (
    <div className="mt-3">
      <button type="button" className="text-sm underline" aria-expanded={aberto} aria-controls={id}
              style={{ color: "var(--texto-suave)" }} onClick={() => setAberto((a) => !a)}>
        {aberto ? esconder : mostrar}
      </button>
      {aberto && <div id={id} className="mt-3">{children}</div>}
    </div>
  )
}
