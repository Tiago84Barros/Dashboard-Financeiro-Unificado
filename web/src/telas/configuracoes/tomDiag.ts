import type { Tom } from "@/types"
import type { TomDiag } from "./tipos"

/** Tom de `core/diagnostico_ambiente.py` → tom do kit de cartões. */
export const tomDoDiag = (t: TomDiag): Tom => (t === "ok" ? "positivo" : t === "warn" ? "alerta" : "info")
