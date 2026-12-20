/**
 * 🔁 Atualização de dados: o que o usuário sobe de arquivo, nas três subabas do
 * Streamlit. A fatura do cartão, o extrato bancário, o extrato da empresa e
 * os arquivos de investimentos (B3, Tesouro Direto e Nomad) gravam pela web.
 */
import { Abas } from "@/kit/Abas"
import { ExtratoBancario } from "./ExtratoBancario"
import { ExtratoCnpj } from "./ExtratoCnpj"
import { FaturaCartao } from "./FaturaCartao"
import { Investimentos } from "./Investimentos"

export function AtualizacaoApp() {
  return (
    <>
      <Abas rotulo="Atualização de dados" nome="subaba" abas={[
        {
          id: "controle", rotulo: "💳 Controle Financeiro", conteudo: (
            <div className="space-y-4">
              <FaturaCartao />
              <ExtratoBancario />
            </div>
          ),
        },
        {
          id: "investimentos", rotulo: "📈 Investimentos", conteudo: <Investimentos />,
        },
        {
          id: "cnpj", rotulo: "🏢 CNPJ", conteudo: <ExtratoCnpj />,
        },
      ]} />
    </>
  )
}
