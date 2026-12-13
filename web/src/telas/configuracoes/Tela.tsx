import { Abas } from "@/kit/Abas"
import { BancoApp } from "./BancoApp"
import { ConfiancaApp } from "./ConfiancaApp"
import { DadosMercadoApp } from "./DadosMercadoApp"
import { DocumentacaoApp } from "./DocumentacaoApp"
import { MapaApp } from "./MapaApp"
import { RestricoesApp } from "./RestricoesApp"

const AVISO_LEITURA =
  "Somente leitura. As outras abas (Geral, importação de dados e Segurança) e os botões que " +
  "atualizam dados ou criam tabelas continuam no app Streamlit por enquanto."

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
        { id: "confianca", rotulo: "🎯 Grau de Confiança", conteudo: <ConfiancaApp /> },
        { id: "restricoes", rotulo: "🧭 Restrições", conteudo: <RestricoesApp /> },
        { id: "dados", rotulo: "🔄 Dados de mercado", conteudo: <DadosMercadoApp /> },
        { id: "banco", rotulo: "🗄️ Banco de dados", conteudo: <BancoApp /> },
        { id: "mapa", rotulo: "🗺️ Mapa do App", conteudo: <MapaApp /> },
        { id: "documentacao", rotulo: "📚 Documentação", conteudo: <DocumentacaoApp /> },
      ]} />
    </>
  )
}
