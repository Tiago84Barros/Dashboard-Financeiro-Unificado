import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import { buscarJson, postarJson } from "@/lib/api"
import type { AlvoMotor, PlanoAportePg, PortfolioGlobal } from "./tipos"

/** `alvo_motor` só vai na URL quando não é o padrão (tilt), como na API. */
export const buscarPortfolioGlobal = (alvo: AlvoMotor = "tilt") =>
  buscarJson<PortfolioGlobal>(alvo === "tilt" ? "/api/portfolio-global" : `/api/portfolio-global?alvo_motor=${alvo}`)

/** Plano de aporte para `aporte` reais; a API valida o valor (0 a um trilhão). */
export const buscarAporte = (aporte: number) =>
  buscarJson<PlanoAportePg>(`/api/portfolio-global/aporte?aporte=${encodeURIComponent(String(aporte))}`)

// Chat "Tire dúvidas sobre o patrimônio": o servidor remonta as posições e confere, pela `conversa`
// que a tela devolveu, que ainda é o patrimônio mostrado. Só a conversa é gravada.
const CHAT = "/api/chat/portfolio-global"
export const buscarChatPortfolioGlobal = (conversa: string) =>
  buscarJson<ChatInfo>(`${CHAT}?conversa=${encodeURIComponent(conversa)}`)
/** `alvo_motor` é o alvo do motor escolhido na tela: o chat lê as mesmas recomendações mostradas. */
export const enviarChatPortfolioGlobal = (pergunta: string, conversa: string, alvo_motor: AlvoMotor) =>
  postarJson<RespostaChat>(`${CHAT}/mensagem`, { pergunta, conversa, alvo_motor })
export const limparChatPortfolioGlobal = (conversa: string) =>
  postarJson<{ ok: boolean }>(`${CHAT}/limpar`, { conversa })
