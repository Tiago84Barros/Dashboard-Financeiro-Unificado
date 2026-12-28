import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import { buscarJson, postarJson } from "@/lib/api"
import type { ImoveisDividas } from "./tipos"

export const buscarImoveis = () => buscarJson<ImoveisDividas>("/api/imoveis-dividas")

const CHAT = "/api/chat/imoveis-dividas"
export const buscarChatImoveis = () => buscarJson<ChatInfo>(CHAT)
export const enviarChatImoveis = (pergunta: string) => postarJson<RespostaChat>(`${CHAT}/mensagem`, { pergunta })
export const limparChatImoveis = () => postarJson<{ ok: boolean }>(`${CHAT}/limpar`)
