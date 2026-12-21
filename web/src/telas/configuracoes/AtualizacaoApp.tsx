/**
 * 🔁 Atualização de dados: o que o usuário sobe de arquivo, nas subabas. A
 * fatura do cartão, o extrato bancário, o extrato da empresa e os arquivos de
 * investimentos (B3, Tesouro Direto e Nomad) gravam pela web. A subaba
 * 📄 Planilha é a importação genérica de CSV/Excel, que no Streamlit ficava em
 * Configurações → Banco.
 */
import { Abas } from "@/kit/Abas"
import { ExtratoBancario } from "./ExtratoBancario"
import { ExtratoCnpj } from "./ExtratoCnpj"
import { FaturaCartao } from "./FaturaCartao"
import { Investimentos } from "./Investimentos"
import { Planilha } from "./Planilha"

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
        {
          id: "planilha", rotulo: "📄 Planilha", conteudo: <Planilha />,
        },
      ]} />
    </>
  )
}
