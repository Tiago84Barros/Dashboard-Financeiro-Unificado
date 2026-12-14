import { Abas } from "@/kit/Abas"
import { AtualizacaoApp } from "./AtualizacaoApp"
import { BancoApp } from "./BancoApp"
import { ConfiancaApp } from "./ConfiancaApp"
import { DadosMercadoApp } from "./DadosMercadoApp"
import { DocumentacaoApp } from "./DocumentacaoApp"
import { GeralApp } from "./GeralApp"
import { SegurancaApp } from "./SegurancaApp"
import { MapaApp } from "./MapaApp"
import { RestricoesApp } from "./RestricoesApp"

const AVISO_LEITURA =
  "As abas Geral, Atualização de dados, Dados de mercado, Banco de dados e Segurança gravam; as outras são só " +
  "de leitura. Na Atualização de dados, a fatura do cartão, o extrato bancário e o extrato da empresa (CNPJ) já " +
  "importam pela web; investimentos continuam no app Streamlit por enquanto."

export function TelaConfiguracoes() {
  return (
    <>
      <header className="mb-4">
        <p className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>Administração do app</p>
        <h2 className="text-xl font-semibold">Central de Configurações</h2>
        <p className="text-sm" style={{ color: "var(--texto-suave)" }}>
          Importações, atualização de dados e integridade do ambiente em um único lugar.
        </p>
        <p className="mt-1 text-xs" style={{ color: "var(--texto-suave)" }}>{AVISO_LEITURA}</p>
      </header>
      <Abas rotulo="Configurações" abas={[
        { id: "geral", rotulo: "⚙️ Geral", conteudo: <GeralApp /> },
        { id: "confianca", rotulo: "🎯 Grau de Confiança", conteudo: <ConfiancaApp /> },
        { id: "restricoes", rotulo: "🧭 Restrições", conteudo: <RestricoesApp /> },
        { id: "atualizacao", rotulo: "🔁 Atualização de dados", conteudo: <AtualizacaoApp /> },
        { id: "dados", rotulo: "🔄 Dados de mercado", conteudo: <DadosMercadoApp /> },
        { id: "banco", rotulo: "🗄️ Banco de dados", conteudo: <BancoApp /> },
        { id: "seguranca", rotulo: "🔒 Segurança", conteudo: <SegurancaApp /> },
        { id: "mapa", rotulo: "🗺️ Mapa do App", conteudo: <MapaApp /> },
        { id: "documentacao", rotulo: "📚 Documentação", conteudo: <DocumentacaoApp /> },
      ]} />
    </>
  )
}
