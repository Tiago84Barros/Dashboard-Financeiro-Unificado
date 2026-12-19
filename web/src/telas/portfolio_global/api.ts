import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import { buscarJson, postarJson } from "@/lib/api"
import type { AlvoMotor, PlanoAportePg, PortfolioGlobal } from "./tipos"

/** `alvo_motor` só vai na URL quando não é o padrão (tilt), como na API. */
export function buscarPortfolioGlobal(alvo: AlvoMotor, acompanhamento: string) {
  const params = new URLSearchParams({ acompanhamento })
  if (alvo !== "tilt") params.set("alvo_motor", alvo)
  return buscarJson<PortfolioGlobal>(`/api/portfolio-global?${params}`)
}

/** Plano de aporte para `aporte` reais; a API valida o valor (0 a um trilhão). */
export const buscarAporte = (aporte: number) =>
  buscarJson<PlanoAportePg>(`/api/portfolio-global/aporte?aporte=${encodeURIComponent(String(aporte))}`)

// Chat "Tire dúvidas sobre o patrimônio": o servidor remonta as posições e confere, pela `conversa`
// (os ativos, que guardam o histórico) e pela `versao` (pesos, valores e alocação) que a tela
// devolveu, que ainda é o patrimônio mostrado. Só a conversa é gravada.
const CHAT = "/api/chat/portfolio-global"
export const buscarChatPortfolioGlobal = (conversa: string, versao: string) =>
  buscarJson<ChatInfo>(`${CHAT}?conversa=${encodeURIComponent(conversa)}&versao=${encodeURIComponent(versao)}`)
/** `alvo_motor` é o alvo do motor escolhido na tela: o chat lê as mesmas recomendações mostradas. */
export const enviarChatPortfolioGlobal = (pergunta: string, conversa: string, versao: string, alvo_motor: AlvoMotor) =>
  postarJson<RespostaChat>(`${CHAT}/mensagem`, { pergunta, conversa, versao, alvo_motor })
export const limparChatPortfolioGlobal = (conversa: string) =>
  postarJson<{ ok: boolean }>(`${CHAT}/limpar`, { conversa })
