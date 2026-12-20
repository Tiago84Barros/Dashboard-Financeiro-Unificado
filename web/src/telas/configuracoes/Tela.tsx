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

export function TelaConfiguracoes() {
  return (
    <>
      <header className="mb-4">
        <p className="text-xs uppercase tracking-wide" style={{ color: "var(--texto-suave)" }}>Administração do app</p>
        <h2 className="text-2xl font-semibold">Central de Configurações</h2>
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
