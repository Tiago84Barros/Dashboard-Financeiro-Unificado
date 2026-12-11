import { buscarJson } from "@/lib/api"
import type { AnaliseEmpresa, BuscaEmpresa, SetoresEua } from "./tipos"

/** Empresas por setor; `busca` e `limite` só vão na URL quando não são o padrão, como na API. */
export const buscarSetores = (busca = "", limite?: number) => {
  const p = new URLSearchParams()
  if (busca) p.set("busca", busca)
  if (limite !== undefined) p.set("limite", String(limite))
  const q = p.toString()
  return buscarJson<SetoresEua>(`/api/empresas-americanas/setores${q ? `?${q}` : ""}`)
}

/** Botão Analisar: um candidato abre direto, vários viram escolha. */
export const buscarCandidatos = (busca: string) =>
  buscarJson<BuscaEmpresa>(`/api/empresas-americanas/empresa?busca=${encodeURIComponent(busca)}`)

/** Análise de uma empresa: os mesmos números da aba 🔍 Empresa do Streamlit. */
export const buscarEmpresa = (symbol: string) =>
  buscarJson<AnaliseEmpresa>(`/api/empresas-americanas/empresa/${encodeURIComponent(symbol)}`)
