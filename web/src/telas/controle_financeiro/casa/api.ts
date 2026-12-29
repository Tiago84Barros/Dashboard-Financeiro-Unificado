import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import { buscarJson, postarJson } from "@/lib/api"
import type { CasaFinanciada } from "./tipos"

export const buscarCasa = () => buscarJson<CasaFinanciada>("/api/casa-financiada")

const CHAT = "/api/chat/casa-financiada"
export const buscarChatCasa = () => buscarJson<ChatInfo>(CHAT)
export const enviarChatCasa = (pergunta: string) => postarJson<RespostaChat>(`${CHAT}/mensagem`, { pergunta })
export const limparChatCasa = () => postarJson<{ ok: boolean }>(`${CHAT}/limpar`)
