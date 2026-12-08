import { useCallback, useEffect, useState } from "react"

type Tema = "claro" | "escuro"
const CHAVE = "piloto-web-tema"

function inicial(): Tema {
  const salvo = localStorage.getItem(CHAVE)
  if (salvo === "claro" || salvo === "escuro") return salvo
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "escuro" : "claro"
}

export function useTema() {
  const [tema, setTema] = useState<Tema>(inicial)
  useEffect(() => {
    document.documentElement.classList.toggle("dark", tema === "escuro")
    localStorage.setItem(CHAVE, tema)
  }, [tema])
  const alternar = useCallback(() => setTema((t) => (t === "claro" ? "escuro" : "claro")), [])
  return { tema, alternar }
}
