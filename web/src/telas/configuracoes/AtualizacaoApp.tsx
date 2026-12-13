/**
 * 🔁 Atualização de dados: o que o usuário sobe de arquivo, nas três subabas do
 * Streamlit. Nesta etapa a fatura do cartão já grava pela web; os outros fluxos
 * seguem no app Streamlit até chegarem aqui.
 */
import { Abas } from "@/kit/Abas"
import { estiloSuave } from "./estilos"
import { FaturaCartao } from "./FaturaCartao"
import { Bloco } from "./ui"

function AindaNoStreamlit({ indice, titulo, descricao }: { indice: string; titulo: string; descricao: string }) {
  return (
    <Bloco indice={indice} titulo={titulo} descricao={descricao}>
      <p className="text-sm" style={estiloSuave}>Esta importação continua no app Streamlit por enquanto.</p>
    </Bloco>
  )
}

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
              <AindaNoStreamlit indice="02 · PDF · Controle · Movimentos" titulo="Extrato bancário"
                                descricao="Confira direção, valor e categoria de cada movimento antes da importação." />
            </div>
          ),
        },
        {
          id: "investimentos", rotulo: "📈 Investimentos", conteudo: (
            <AindaNoStreamlit indice="01 · Excel/CSV · Investimentos" titulo="Importar investimentos"
                              descricao="Posições e movimentações da B3, XP e Nomad." />
          ),
        },
        {
          id: "cnpj", rotulo: "🏢 CNPJ", conteudo: (
            <AindaNoStreamlit indice="01 · OFX · Controle CNPJ" titulo="Extrato da empresa"
                              descricao="Confira a prévia, a categoria de cada movimento e o saldo antes de gravar." />
          ),
        },
      ]} />
    </>
  )
}
