import { buscarJson } from "@/lib/api"
import type { SetoresEua } from "./tipos"

/** Empresas por setor; `busca` e `limite` só vão na URL quando não são o padrão, como na API. */
export const buscarSetores = (busca = "", limite?: number) => {
  const p = new URLSearchParams()
  if (busca) p.set("busca", busca)
  if (limite !== undefined) p.set("limite", String(limite))
  const q = p.toString()
  return buscarJson<SetoresEua>(`/api/empresas-americanas/setores${q ? `?${q}` : ""}`)
}
