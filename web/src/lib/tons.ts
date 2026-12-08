import type { Tom } from "@/types"

export const corDoTom = (t: Tom): string => `var(--cor-${t})`

// Mesmas 10 cores de views/dashboard_geral.py::_CORES_CAT.
export const PALETA_CATEGORIAS = [
  "#4C9BE8", "#E84C9B", "#F5A623", "#2ECC71", "#A855F7",
  "#7C3AED", "#63cab7", "#E8C94C", "#4CE8D8", "#E8714C",
]
