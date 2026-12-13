import { buscarJson } from "@/lib/api"
import type { BuscaFii, DisponiveisFii } from "./tipos"

export interface FiltrosFii {
  categoria?: string
  tipo?: string
  dy_min?: number
  pvp_max?: number
  limite?: number
}

/** Aba 📋 FIIs Disponíveis; só o que difere do padrão da API vai na URL. */
export function buscarDisponiveisFii(f: FiltrosFii = {}) {
  const p = new URLSearchParams()
  if (f.categoria) p.set("categoria", f.categoria)
  if (f.tipo) p.set("tipo", f.tipo)
  if (f.dy_min !== undefined && f.dy_min !== 0) p.set("dy_min", String(f.dy_min))
  if (f.pvp_max !== undefined && f.pvp_max !== 1.3) p.set("pvp_max", String(f.pvp_max))
  if (f.limite !== undefined) p.set("limite", String(f.limite))
  const q = p.toString()
  return buscarJson<DisponiveisFii>(`/api/fiis/disponiveis${q ? `?${q}` : ""}`)
}

/** Aba 🔎 Busca de ativo; sem ticker, a API abre o FII de maior Score. */
export function buscarBuscaFii(ticker = "") {
  const q = ticker ? `?${new URLSearchParams({ ticker })}` : ""
  return buscarJson<BuscaFii>(`/api/fiis/busca${q}`)
}
