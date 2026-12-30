import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import type { RelatorioAnalista } from "@/kit/RelatorioAnalista"
import { buscarJson, postarJson } from "@/lib/api"
import type { AnaliseLlmB3, AvaliacaoB3 } from "@/telas/empresas_b3/tipos"
import type {
  AporteLiquidez, BuscaFii, CarteiraSpec, DisponiveisFii, MontagemEstudo, MontagemIntegrada,
  MontagemLiquidez, SpecIntegrada,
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

/** Monta a lista do estudo (10 fundos) com a vitrine de agora. Não grava. */
export function montarListaEstudo(acompanhamento: string) {
  return buscarJson<MontagemEstudo>(`/api/fiis/carteira/estudo/montar?${new URLSearchParams({ acompanhamento })}`)
}

/** Monta a carteira por liquidez com a vitrine de agora. Não grava: devolve em `gravacao` o id do botão de salvar. */
export function montarCarteiraLiquidez(valores: Record<string, number>, acompanhamento: string) {
  const p = new URLSearchParams()
  for (const [chave, v] of Object.entries(valores)) p.set(chave, String(v))
  p.set("acompanhamento", acompanhamento)
  return buscarJson<MontagemLiquidez>(`/api/fiis/carteira/liquidez/montar?${p}`)
}

/** Sugestão de aporte para a lista-alvo da última montagem: só compras. */
export function buscarAporteLiquidez(pesos: Record<string, number>, valor: number) {
  const tickers = Object.keys(pesos)
  const p = new URLSearchParams({
    tickers: tickers.join(","),
    pesos: tickers.map((t) => String(pesos[t])).join(","),
    valor: String(valor),
  })
  return buscarJson<AporteLiquidez>(`/api/fiis/carteira/liquidez/aporte?${p}`)
}

/** Modo "Seleção integrada": controles, padrões e textos do formulário (não monta nada). */
export const buscarSpecIntegrada = () => buscarJson<SpecIntegrada>("/api/fiis/carteira/integrada")

/** Monta a carteira da Seleção integrada com a vitrine de agora. Não grava: devolve em `gravacao` o id do botão de salvar. */
export function montarCarteiraIntegrada(valores: Criterios, acompanhamento: string) {
  return buscarJson<MontagemIntegrada>(`/api/fiis/carteira/integrada/montar?${consultaDe({ ...valores, acompanhamento })}`)
}

// Chat "Tire dúvidas sobre os FIIs e a seleção" da Seleção integrada: o servidor remonta a
// seleção com os mesmos critérios da montagem mostrada e confere, pela `conversa` que a
// montagem devolveu, que ainda é a seleção mostrada. Só a conversa é gravada.
type Criterios = Record<string, number | boolean | string>
const CHAT_CARTEIRA = "/api/chat/carteira-fii"
const consultaDe = (criterios: Criterios) => {
  const p = new URLSearchParams()
  for (const [chave, v] of Object.entries(criterios)) p.set(chave, String(v))
  return p
}
export const buscarChatCarteiraFii = (criterios: Criterios, conversa: string) =>
  buscarJson<ChatInfo>(`${CHAT_CARTEIRA}?${consultaDe({ ...criterios, conversa })}`)
export const enviarChatCarteiraFii = (pergunta: string, criterios: Criterios, conversa: string) =>
  postarJson<RespostaChat>(`${CHAT_CARTEIRA}/mensagem`, { pergunta, criterios, conversa })
export const limparChatCarteiraFii = (conversa: string) =>
  postarJson<{ ok: boolean }>(`${CHAT_CARTEIRA}/limpar`, { conversa })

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
