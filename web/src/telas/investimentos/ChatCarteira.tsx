import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { buscarChatGeral, enviarChatGeral, limparChatGeral } from "./api"

/** Chat da carteira inteira, por último na Visão Geral (como no Streamlit). */
export function ChatCarteiraGeral() {
  return (
    <CarregaDados buscar={buscarChatGeral}>
      {(info) => <Chat info={info} enviar={enviarChatGeral} limpar={limparChatGeral} />}
    </CarregaDados>
  )
}
