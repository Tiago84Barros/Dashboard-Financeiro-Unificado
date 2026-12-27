import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import { buscarJson, postarJson } from "@/lib/api"
import { dataCompleta, moeda } from "@/lib/format"
import type { ImoveisDividas, Opcao, Pagamento, RespostaImovel } from "./tipos"

export const buscarImoveis = () => buscarJson<ImoveisDividas>("/api/imoveis-dividas")

export const gravarImovel = (rota: "gasto" | "parcela" | "saldo" | "valor", corpo: Record<string, unknown>) =>
  postarJson<RespostaImovel>(`/api/configuracoes/imoveis-dividas/${rota}`, corpo)

const CHAT = "/api/chat/imoveis-dividas"
export const buscarChatImoveis = () => buscarJson<ChatInfo>(CHAT)
export const enviarChatImoveis = (pergunta: string) => postarJson<RespostaChat>(`${CHAT}/mensagem`, { pergunta })
export const limparChatImoveis = () => postarJson<{ ok: boolean }>(`${CHAT}/limpar`)

const REAIS = /^(\d{1,3}(\.\d{3})+|\d+)(,\d{1,2})?$|^\d+\.\d{1,2}$/

/** "60.000,50", "60000" ou "60000.5" em número. Outro formato é `null`: "60.000" nunca vira 60. */
export function reaisDoCampo(texto: string): number | null {
  const t = texto.trim()
  if (!REAIS.test(t)) return null
  return Number(/^\d+\.\d{1,2}$/.test(t) ? t : t.replaceAll(".", "").replace(",", "."))
}

export const opcoesDePagamento = (pagamentos: Pagamento[]): Opcao[] => pagamentos.map((p) => ({
  valor: p.id, rotulo: `${dataCompleta(p.data)} · ${moeda(p.valor)} · ${p.descricao ?? "sem descrição"}`,
}))
