import { useCallback, useEffect, useState } from "react"

type Tema = "claro" | "escuro"
const CHAVE = "piloto-web-tema"

// Armazenamento bloqueado (modo privado, cookies barrados, cota cheia) lança em
// getItem/setItem; matchMedia pode não existir. Nenhum dos dois pode derrubar a tela.
function lerSalvo(): string | null {
  try {
    return localStorage.getItem(CHAVE)
  } catch {
    return null
  }
}

function sistemaEscuro(): boolean {
  try {
    return typeof window.matchMedia === "function"
      && window.matchMedia("(prefers-color-scheme: dark)").matches
  } catch {
    return false
  }
}

function inicial(): Tema {
  const salvo = lerSalvo()
  if (salvo === "claro" || salvo === "escuro") return salvo
  return sistemaEscuro() ? "escuro" : "claro"
}

export function useTema() {
  const [tema, setTema] = useState<Tema>(inicial)
  useEffect(() => {
    document.documentElement.classList.toggle("dark", tema === "escuro")
    try {
      localStorage.setItem(CHAVE, tema)
    } catch { /* sem persistência: o tema vale só nesta sessão */ }
  }, [tema])
  const alternar = useCallback(() => setTema((t) => (t === "claro" ? "escuro" : "claro")), [])
  return { tema, alternar }
}
