import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { buscarChat, enviarChat, gerarDossie, limparChat, type ClasseChat } from "./api"

/** Chat da carteira: a inteira (Visão Geral) ou só a classe da sub-aba, sempre por último (como no Streamlit). */
export function ChatCarteira({ classe }: { classe: ClasseChat }) {
  return (
    <CarregaDados key={classe} chave={classe} buscar={() => buscarChat(classe)}>
      {(info) => (
        <Chat info={info} compacto={classe === "geral"}
          enviar={(pergunta, valoresReais) => enviarChat(classe, pergunta, valoresReais)}
          limpar={() => limparChat(classe)}
          gerarDossie={classe === "geral" ? undefined
            : (valoresReais) => gerarDossie(classe, valoresReais)} />
      )}
    </CarregaDados>
  )
}

/** Chat da carteira inteira, por último na Visão Geral. */
export function ChatCarteiraGeral() {
  return <ChatCarteira classe="geral" />
}
