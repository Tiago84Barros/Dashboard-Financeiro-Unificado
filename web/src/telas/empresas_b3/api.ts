import { buscarJson } from "@/lib/api"
import type {
  AnaliseEmpresaB3, AvaliacaoB3, BuscaEmpresaB3, Carteira20B3, CriacaoSpecB3, EstadoCriacaoB3, SetoresB3, ValorControleB3,
} from "./tipos"

/** Empresas B3 por setor; `limite` só vai na URL quando não é o padrão, como na API. */
export const buscarSetoresB3 = (limite?: number) =>
  buscarJson<SetoresB3>(`/api/empresas-b3/setores${limite !== undefined ? `?limite=${limite}` : ""}`)

/** Botão Analisar: um candidato abre direto, vários viram escolha. */
export const buscarCandidatosB3 = (busca: string) =>
  buscarJson<BuscaEmpresaB3>(`/api/empresas-b3/empresa?busca=${encodeURIComponent(busca)}`)

/** Análise de uma empresa da B3, os mesmos números da aba 🔍 do Streamlit. */
export const buscarEmpresaB3 = (ticker: string) =>
  buscarJson<AnaliseEmpresaB3>(`/api/empresas-b3/empresa/${encodeURIComponent(ticker)}`)

/** Aba 🚀 Criação de Portfólio: controles, perfis medidos e textos (só leitura). */
export const buscarCriacaoB3 = () => buscarJson<CriacaoSpecB3>("/api/empresas-b3/criacao")

/** Selo do perfil e quadro de aprovação para os controles atuais (a regra fica na API). */
export function buscarEstadoCriacaoB3(valores: Record<string, ValorControleB3>) {
  const p = new URLSearchParams()
  for (const [chave, v] of Object.entries(valores)) p.set(chave, String(v))
  return buscarJson<EstadoCriacaoB3>(`/api/empresas-b3/criacao/perfil?${p.toString()}`)
}

/** Aba 🧠 Avaliação de Portfólio: carteira salva, portão gravado e cenário macro (só leitura). */
export const buscarAvaliacaoB3 = () => buscarJson<AvaliacaoB3>("/api/empresas-b3/avaliacao")

/** Aba 📒 Carteira 20: registro, desempenho e medição publicados (só leitura). */
export const buscarCarteira20B3 = () => buscarJson<Carteira20B3>("/api/empresas-b3/carteira20")
