import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import type { RelatorioAnalista } from "@/kit/RelatorioAnalista"
import { buscarJson, postarJson } from "@/lib/api"
import type {
  TrajetoriaMacro, ValidacaoHistorica,
  AnaliseEmpresa, AvaliacaoEua, BuscaEmpresa, CriacaoResultado, CriacaoSpec, DossieEua, EstadoPerfil, SetoresEua,
  ValorControle, AnaliseLlmEua,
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

/** Dossiê da empresa (rota própria: não atrasa a análise). */
export const buscarDossie = (symbol: string) =>
  buscarJson<DossieEua>(`/api/empresas-americanas/empresa/${encodeURIComponent(symbol)}/dossie`)

/** 🧭 Relatório do analista (regras, sem LLM): o mesmo do Streamlit. */
export const buscarRelatorioEua = (symbol: string) =>
  buscarJson<RelatorioAnalista>(`/api/empresas-americanas/empresa/${encodeURIComponent(symbol)}/relatorio`)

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

/** Botão 🚀 Rodar Criação de Portfólio: só leitura (o 💾 Salvar é outra rota, em Configurações). */
export const rodarCriacao = (valores: Record<string, ValorControle>, acompanhamento: string) =>
  buscarJson<CriacaoResultado>(`/api/empresas-americanas/criacao/rodar?${consultaDosValores({ ...valores, acompanhamento })}`)

/** Sensibilidade dos pesos ao histórico macro, para os mesmos controles da carteira rodada. */
export const buscarTrajetoria = (valores: Record<string, ValorControle>) =>
  buscarJson<TrajetoriaMacro>(`/api/empresas-americanas/criacao/trajetoria?${consultaDosValores({ ...valores, acompanhamento: crypto.randomUUID() })}`)

/** Validação histórica (backtest PIT) para Top N, ponderação e índice; sem valores, a API usa os padrões. */
export const buscarValidacao = (valores?: { top_n: number; ponderacao: string; benchmark: string }) =>
  buscarJson<ValidacaoHistorica>(`/api/empresas-americanas/criacao/validacao?${consultaDosValores({ ...valores, acompanhamento: crypto.randomUUID() })}`)

/** Avaliação da carteira salva; `consulta` leva só os controles macro mexidos (vazio = cenário observado). */
export const buscarAvaliacao = (consulta = "") =>
  buscarJson<AvaliacaoEua>(`/api/empresas-americanas/avaliacao${consulta ? `?${consulta}` : ""}`)

// Chat "Tire Dúvidas sobre o Portfólio": a carteira é a salva no servidor; a
// escrita é só o histórico da conversa, com o token de partida. O cenário macro
// é o da aba (os controles do endereço); vazio = cenário observado.
const CHAT_PORTFOLIO = "/api/chat/portfolio-eua"
export const buscarChatPortfolioEua = () => buscarJson<ChatInfo>(CHAT_PORTFOLIO)
export const enviarChatPortfolioEua = (pergunta: string, cenario: Record<string, number> = {}) =>
  postarJson<RespostaChat>(`${CHAT_PORTFOLIO}/mensagem`, { pergunta, cenario })
export const limparChatPortfolioEua = () => postarJson<{ ok: boolean }>(`${CHAT_PORTFOLIO}/limpar`)
/** 🚀 Executar Análise LLM: chama a LLM paga uma vez por empresa e mais uma no consolidado. */
// A chave deixa repetir o pedido na espera longa sem pagar a LLM de novo.
export const executarAnaliseLlmEua = (cenario: Record<string, number>) =>
  postarJson<AnaliseLlmEua>(`${CHAT_PORTFOLIO}/analise`, { cenario, acompanhamento: crypto.randomUUID() })

// Chat "💬 Converse sobre {ticker}" da análise da empresa: uma conversa por
// ativo, guardada no servidor; a escrita é só o histórico, com o token.
const chatAtivo = (symbol: string) => `/api/chat/ativo/us/${encodeURIComponent(symbol)}`
export const buscarChatAtivoEua = (symbol: string) => buscarJson<ChatInfo>(chatAtivo(symbol))
export const enviarChatAtivoEua = (symbol: string, pergunta: string) =>
  postarJson<RespostaChat>(`${chatAtivo(symbol)}/mensagem`, { pergunta })
export const limparChatAtivoEua = (symbol: string) => postarJson<{ ok: boolean }>(`${chatAtivo(symbol)}/limpar`)
