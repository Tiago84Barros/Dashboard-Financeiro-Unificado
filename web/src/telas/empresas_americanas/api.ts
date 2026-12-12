import { buscarJson } from "@/lib/api"
import type {
  TrajetoriaMacro, ValidacaoHistorica,
  AnaliseEmpresa, AvaliacaoEua, BuscaEmpresa, CriacaoResultado, CriacaoSpec, EstadoPerfil, SetoresEua, ValorControle,
} from "./tipos"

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

/** Os controles viram query string: booleano como true/false, número como texto. */
export function consultaDosValores(valores: Record<string, ValorControle>): string {
  const p = new URLSearchParams()
  for (const [chave, v] of Object.entries(valores)) p.set(chave, String(v))
  return p.toString()
}

/** Aba Criação de Portfólio: controles, perfis medidos e textos. */
export const buscarCriacao = () => buscarJson<CriacaoSpec>("/api/empresas-americanas/criacao")

/** Selo do perfil para o estado atual dos controles (a regra fica na API). */
export const buscarPerfil = (valores: Record<string, ValorControle>) =>
  buscarJson<EstadoPerfil>(`/api/empresas-americanas/criacao/perfil?${consultaDosValores(valores)}`)

/** Botão 🚀 Rodar Criação de Portfólio: só leitura, nada é salvo. */
export const rodarCriacao = (valores: Record<string, ValorControle>) =>
  buscarJson<CriacaoResultado>(`/api/empresas-americanas/criacao/rodar?${consultaDosValores(valores)}`)

/** Sensibilidade dos pesos ao histórico macro, para os mesmos controles da carteira rodada. */
export const buscarTrajetoria = (valores: Record<string, ValorControle>) =>
  buscarJson<TrajetoriaMacro>(`/api/empresas-americanas/criacao/trajetoria?${consultaDosValores(valores)}`)

/** Validação histórica (backtest PIT) para Top N, ponderação e índice; sem valores, a API usa os padrões. */
export const buscarValidacao = (valores?: { top_n: number; ponderacao: string; benchmark: string }) =>
  buscarJson<ValidacaoHistorica>(`/api/empresas-americanas/criacao/validacao${valores ? `?${consultaDosValores(valores)}` : ""}`)

/** Avaliação da carteira salva; `consulta` leva só os controles macro mexidos (vazio = cenário observado). */
export const buscarAvaliacao = (consulta = "") =>
  buscarJson<AvaliacaoEua>(`/api/empresas-americanas/avaliacao${consulta ? `?${consulta}` : ""}`)
