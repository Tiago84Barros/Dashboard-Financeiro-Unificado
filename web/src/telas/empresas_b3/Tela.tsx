import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GradeSetores } from "@/kit/GradeSetores"
import { useRespostaAtual } from "@/kit/useRespostaAtual"
import { DetalhesTecnicos } from "@/telas/investimentos/Risco"
import { buscarSetoresB3 } from "./api"
import { AbaAvaliacaoB3 } from "./Avaliacao"
import { AbaCriacaoB3 } from "./Criacao"
import { AbaEmpresaB3 } from "./Empresa"
import type { SetoresB3 } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

/** Aba que ainda não veio para a web: diz onde ela está hoje. */
function NoStreamlit({ nome }: { nome: string }) {
  return (
    <p className="mt-4 rounded-lg border px-3 py-3 text-sm" style={{ ...borda, ...suave }}>
      {nome} ainda não está na web. Por enquanto, use esta aba no app em Streamlit.
    </p>
  )
}

function Conteudo({ d: inicial }: { d: SetoresB3 }) {
  // Cabeçalho, avisos, detalhes e cards vêm da mesma resposta, também depois do "Mostrar mais".
  const [d, trocar] = useRespostaAtual(inicial)
  return (
    <div className="space-y-4">
      <header>
        <h2 className="text-xl font-semibold">{d.titulo}</h2>
        <p className="text-sm" style={suave}>{d.subtitulo}</p>
        <div className="mt-2 flex flex-wrap gap-2 text-xs">
          {d.metadados.filter((m) => m.valor).map((m) => (
            <span key={m.rotulo} className="rounded-full border px-3 py-1" style={borda}>
              {m.rotulo}: <strong>{m.valor}</strong>
            </span>
          ))}
        </div>
        <p className="mt-2 text-xs" style={suave}>{d.nota}</p>
      </header>
      <Avisos avisos={d.avisos} />
      <Abas rotulo="Empresas B3" abas={[
        { id: "setores", rotulo: "🏢 Empresas por Setor",
          conteudo: <div className="pt-4"><GradeSetores dados={d} aoCarregar={trocar} maisCards={buscarSetoresB3} /></div> },
        { id: "empresa", rotulo: "🔍 Análise de Empresa", conteudo: <AbaEmpresaB3 /> },
        { id: "criacao", rotulo: "🚀 Criação de Portfólio", conteudo: <AbaCriacaoB3 /> },
        { id: "avaliacao", rotulo: "🧠 Avaliação de Portfólio", conteudo: <AbaAvaliacaoB3 /> },
        { id: "carteira20", rotulo: "📒 Carteira 20", conteudo: <NoStreamlit nome="A Carteira 20" /> },
      ]} />
      <DetalhesTecnicos detalhes={d.detalhes} />
    </div>
  )
}

/**
 * Tela 🏢 Empresas B3 (etapas 6a, 6b, 6c e 6d): só leitura — a lista de ações da B3 por setor, com "Mostrar mais", a
 * análise de uma empresa, os controles da Criação de Portfólio e a carteira salva na Avaliação. A Carteira 20 segue no Streamlit.
 */
export function TelaEmpresasB3() {
  return (
    <CarregaDados buscar={() => buscarSetoresB3()} chave="setores">
      {(d) => <Conteudo d={d} />}
    </CarregaDados>
  )
}
