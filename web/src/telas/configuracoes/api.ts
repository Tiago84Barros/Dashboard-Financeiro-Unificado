import { buscarJson } from "@/lib/api"
import type { Confianca, FiltroRestricoes, Mapa, Restricoes } from "./tipos"

export const buscarMapa = () => buscarJson<Mapa>("/api/configuracoes/mapa")
export const buscarConfianca = () => buscarJson<Confianca>("/api/configuracoes/confianca")

/** Sem filtro, a API aplica o padrão do Streamlit (fila em aberto de Restrição e Erro). */
export function buscarRestricoes(filtro?: FiltroRestricoes, recarregar = false) {
  const q = new URLSearchParams(filtro ? { ...filtro } : {})
  if (recarregar) q.set("recarregar", "true")
  const s = q.toString()
  return buscarJson<Restricoes>(`/api/configuracoes/restricoes${s ? `?${s}` : ""}`)
}
