import { useEffect, useState } from "react"

const CONSULTA = "(prefers-reduced-motion: reduce)"

// True quando o usuário pediu menos movimento: os gráficos desligam a animação de entrada.
export function useMenosMovimento(): boolean {
  const ler = () => typeof window !== "undefined" && typeof window.matchMedia === "function"
    && window.matchMedia(CONSULTA).matches
  const [menos, setMenos] = useState(ler)
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return
    const m = window.matchMedia(CONSULTA)
    const aoMudar = () => setMenos(m.matches)
    m.addEventListener("change", aoMudar)
    return () => m.removeEventListener("change", aoMudar)
  }, [])
  return menos
}
