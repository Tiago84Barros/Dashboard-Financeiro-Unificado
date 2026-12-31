import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import type { RelatorioAnalista } from "@/kit/RelatorioAnalista"
import { buscarJson, postarJson } from "@/lib/api"
import type { AnaliseLlmB3, AvaliacaoB3 } from "@/telas/empresas_b3/tipos"
import type {
  AporteLiquidez, BuscaFii, CarteiraSpec, DisponiveisFii, MontagemEstudo,
} from "./tipos"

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

/** Chat do FII aberto na Busca de ativo; o contexto é montado no servidor. */
const chatAtivo = (ticker: string) => `/api/chat/ativo/fii/${encodeURIComponent(ticker)}`
/** 🧭 Relatório do analista (regras, sem LLM): o mesmo do Streamlit. */
export const buscarRelatorioFii = (ticker: string) =>
  buscarJson<RelatorioAnalista>(`/api/fiis/relatorio/${encodeURIComponent(ticker)}`)

export const buscarChatAtivoFii = (ticker: string) => buscarJson<ChatInfo>(chatAtivo(ticker))
export const enviarChatAtivoFii = (ticker: string, pergunta: string) =>
  postarJson<RespostaChat>(`${chatAtivo(ticker)}/mensagem`, { pergunta })
export const limparChatAtivoFii = (ticker: string) => postarJson<{ ok: boolean }>(`${chatAtivo(ticker)}/limpar`)

/** Aba 💼 Carteira-modelo: textos, padrões e limites dos controles (não lê dado). */
export const buscarCarteiraSpec = () => buscarJson<CarteiraSpec>("/api/fiis/carteira/liquidez")

/** Monta a carteira de até 10 fundos com a vitrine de agora. Não grava: devolve em `gravacao` o id do botão de salvar. */
export function montarListaEstudo(acompanhamento: string) {
  return buscarJson<MontagemEstudo>(`/api/fiis/carteira/estudo/montar?${new URLSearchParams({ acompanhamento })}`)
}

/** Sugestão de aporte para a carteira da última montagem: só compras. */
export function buscarAporteLiquidez(pesos: Record<string, number>, valor: number) {
  const tickers = Object.keys(pesos)
  const p = new URLSearchParams({
    tickers: tickers.join(","),
    pesos: tickers.map((t) => String(pesos[t])).join(","),
    valor: String(valor),
  })
  return buscarJson<AporteLiquidez>(`/api/fiis/carteira/liquidez/aporte?${p}`)
}

/** Aba 🧠 Avaliação de Portfólio: a carteira salva de FIIs. Só lê. */
export const buscarAvaliacaoFii = () => buscarJson<AvaliacaoB3>("/api/fiis/avaliacao")

// Chat e análise da carteira salva: o contexto é montado no servidor.
const CHAT_PORTFOLIO = "/api/chat/portfolio-fii"
export const buscarChatPortfolioFii = () => buscarJson<ChatInfo>(CHAT_PORTFOLIO)
export const enviarChatPortfolioFii = (pergunta: string) =>
  postarJson<RespostaChat>(`${CHAT_PORTFOLIO}/mensagem`, { pergunta })
export const limparChatPortfolioFii = () => postarJson<{ ok: boolean }>(`${CHAT_PORTFOLIO}/limpar`)
/** 🚀 Executar Análise LLM: chama a LLM paga uma vez por fundo e mais uma na carteira. */
// A chave deixa repetir o pedido na espera longa sem pagar a LLM de novo.
export const executarAnaliseLlmFii = () =>
  postarJson<AnaliseLlmB3>(`${CHAT_PORTFOLIO}/analise`, { acompanhamento: crypto.randomUUID() })
