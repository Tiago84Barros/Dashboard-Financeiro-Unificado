import { buscarJson } from "@/lib/api"
import type { AnaliseEmpresaB3, BuscaEmpresaB3, SetoresB3 } from "./tipos"

/** Empresas B3 por setor; `limite` só vai na URL quando não é o padrão, como na API. */
export const buscarSetoresB3 = (limite?: number) =>
  buscarJson<SetoresB3>(`/api/empresas-b3/setores${limite !== undefined ? `?limite=${limite}` : ""}`)

/** Botão Analisar: um candidato abre direto, vários viram escolha. */
export const buscarCandidatosB3 = (busca: string) =>
  buscarJson<BuscaEmpresaB3>(`/api/empresas-b3/empresa?busca=${encodeURIComponent(busca)}`)

/** Análise de uma empresa da B3, os mesmos números da aba 🔍 do Streamlit. */
export const buscarEmpresaB3 = (ticker: string) =>
  buscarJson<AnaliseEmpresaB3>(`/api/empresas-b3/empresa/${encodeURIComponent(ticker)}`)
