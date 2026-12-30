import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { PainelAnaliseLlm } from "@/telas/empresas_b3/AnaliseLlm"
import { CorpoAvaliacao } from "@/telas/empresas_b3/Avaliacao"
import {
  buscarAvaliacaoFii, buscarChatPortfolioFii, enviarChatPortfolioFii, executarAnaliseLlmFii, limparChatPortfolioFii,
} from "./api"

// Aba 🧠 Avaliação de Portfólio dos FIIs: o mesmo corpo da B3, com a carteira salva de
// fundos. A análise por LLM é paga e só roda no botão.

const TEXTO_CONVITE = "Clique **🚀 Executar Análise LLM** para o relatório de cada fundo e da carteira. O chat abaixo " +
  "já responde com os dados da carteira salva."

export function AbaAvaliacaoFii() {
  return (
    <CarregaDados buscar={buscarAvaliacaoFii} chave="avaliacao-fii">
      {(d) => (
        <CorpoAvaliacao d={d} rotuloItens="Fundos da carteira">
          <PainelAnaliseLlm
            executar={executarAnaliseLlmFii}
            textoFontes={null}
            textoConvite={TEXTO_CONVITE}
            textoEspera="Analisando cada fundo e depois a carteira inteira. Pode levar alguns minutos."
            relatorios={{ rotulo: "Relatórios por fundo", titulo: "🏬 Relatórios por Fundo" }}
            tituloAlocacao="🎯 Alocação do Modelo (Quanti + Quali)"
          />
          <CarregaDados discreto buscar={buscarChatPortfolioFii} chave="chat-portfolio-fii">
            {(info) => (
              <Chat info={info} enviar={(pergunta) => enviarChatPortfolioFii(pergunta)} limpar={limparChatPortfolioFii} />
            )}
          </CarregaDados>
        </CorpoAvaliacao>
      )}
    </CarregaDados>
  )
}
