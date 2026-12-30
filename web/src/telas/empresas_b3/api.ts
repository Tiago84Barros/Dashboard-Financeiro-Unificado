import type { RelatorioAnalista } from "@/kit/RelatorioAnalista"
import { buscarJson, postarJson } from "@/lib/api"
import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import type { TrajetoriaMacro } from "@/telas/empresas_americanas/tipos"
import type {
  AnaliseEmpresaB3, AnaliseLlmB3, AvaliacaoB3, BuscaEmpresaB3, Carteira20B3, CriacaoSpecB3, EstadoCriacaoB3, ResultadoCriacaoB3,
  ScoreB3, SetoresB3, ValorControleB3,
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

const consulta = (valores: Record<string, ValorControleB3>) => {
  const p = new URLSearchParams()
  for (const [chave, v] of Object.entries(valores)) p.set(chave, String(v))
  return p.toString()
}

/** Selo do perfil e quadro de aprovação para os controles atuais (a regra fica na API). */
export const buscarEstadoCriacaoB3 = (valores: Record<string, ValorControleB3>) =>
  buscarJson<EstadoCriacaoB3>(`/api/empresas-b3/criacao/perfil?${consulta(valores)}`)

/** Botão Gerar portfólio B3: roda a seleção no servidor com os controles atuais (só leitura). */
export const rodarCriacaoB3 = (valores: Record<string, ValorControleB3>, acompanhamento: string) =>
  buscarJson<ResultadoCriacaoB3>(`/api/empresas-b3/criacao/rodar?${consulta({ ...valores, acompanhamento })}`)

/** Gerar com a caixa do filtro por IA ligada: usa IA paga, por isso é POST com o token
 *  de escrita e nunca sai do cache. Os controles vão no corpo, os mesmos da consulta. */
export const rodarCriacaoB3ComPortao = (valores: Record<string, ValorControleB3>, acompanhamento: string) =>
  postarJson<ResultadoCriacaoB3>("/api/chat/empresas-b3/criacao/rodar-com-portao", {
    controles: Object.fromEntries(Object.entries(valores).map(([chave, v]) => [chave, String(v)])),
    acompanhamento,
  })

/** Trajetória macro da Líder desde 2010, a partir da carteira guardada sob `execucao`. */
export const buscarTrajetoriaLiderB3 = (execucao: string) =>
  buscarJson<TrajetoriaMacro>(`/api/empresas-b3/criacao/trajetoria?execucao=${encodeURIComponent(execucao)}&acompanhamento=${crypto.randomUUID()}`)

/** Aba 🧠 Avaliação de Portfólio: carteira salva, portão gravado e cenário macro (só leitura). */
export const buscarAvaliacaoB3 = () => buscarJson<AvaliacaoB3>("/api/empresas-b3/avaliacao")

/** Aba 📒 Carteira 20: registro, desempenho e medição publicados (só leitura). */
export const buscarCarteira20B3 = () => buscarJson<Carteira20B3>("/api/empresas-b3/carteira20")

// Chat "Tire Dúvidas sobre o Portfólio": a carteira é a salva no servidor; a
// escrita é só o histórico da conversa, com o token de partida.
const CHAT_PORTFOLIO = "/api/chat/portfolio-b3"
export const buscarChatPortfolioB3 = () => buscarJson<ChatInfo>(CHAT_PORTFOLIO)
export const enviarChatPortfolioB3 = (pergunta: string) =>
  postarJson<RespostaChat>(`${CHAT_PORTFOLIO}/mensagem`, { pergunta })
export const limparChatPortfolioB3 = () => postarJson<{ ok: boolean }>(`${CHAT_PORTFOLIO}/limpar`)
/** 🚀 Executar Análise LLM: chama a LLM paga uma vez por empresa e mais uma no consolidado. */
// A chave deixa repetir o pedido na espera longa sem pagar a LLM de novo.
export const executarAnaliseLlmB3 = () =>
  postarJson<AnaliseLlmB3>(`${CHAT_PORTFOLIO}/analise`, { acompanhamento: crypto.randomUUID() })

/** Seção 🏆 Score e critérios de avaliação: rota própria, a análise abre sem esperar a pontuação. */
export const buscarScoreB3 = (ticker: string) =>
  buscarJson<ScoreB3>(`/api/empresas-b3/empresa/${encodeURIComponent(ticker)}/score`)

// Chat do ativo da aba 🔍 Análise de Empresa: uma conversa por ticker, montada no servidor.
const chatAtivo = (ticker: string) => `/api/chat/ativo/b3/${encodeURIComponent(ticker)}`
/** 🧭 Relatório do analista (regras, sem LLM): o mesmo do Streamlit. */
export const buscarRelatorioB3 = (ticker: string) =>
  buscarJson<RelatorioAnalista>(`/api/empresas-b3/empresa/${encodeURIComponent(ticker)}/relatorio`)

export const buscarChatAtivoB3 = (ticker: string) => buscarJson<ChatInfo>(chatAtivo(ticker))
export const enviarChatAtivoB3 = (ticker: string, pergunta: string) =>
  postarJson<RespostaChat>(`${chatAtivo(ticker)}/mensagem`, { pergunta })
export const limparChatAtivoB3 = (ticker: string) => postarJson<{ ok: boolean }>(`${chatAtivo(ticker)}/limpar`)
