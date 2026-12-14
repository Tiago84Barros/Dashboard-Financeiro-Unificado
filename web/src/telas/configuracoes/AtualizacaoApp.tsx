/**
 * 🔁 Atualização de dados: o que o usuário sobe de arquivo, nas três subabas do
 * Streamlit. A fatura do cartão, o extrato bancário, o extrato da empresa e
 * os arquivos de investimentos (B3, Tesouro Direto e Nomad) gravam pela web.
 */
import { Abas } from "@/kit/Abas"
import { estiloSuave } from "./estilos"
import { ExtratoBancario } from "./ExtratoBancario"
import { ExtratoCnpj } from "./ExtratoCnpj"
import { FaturaCartao } from "./FaturaCartao"
import { Investimentos } from "./Investimentos"

export function AtualizacaoApp() {
  return (
    <>
      <p className="mb-3 text-sm" style={estiloSuave}>
        Suba o arquivo, confira a prévia e só então grave. Nada é gravado antes do botão de importar.
      </p>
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
