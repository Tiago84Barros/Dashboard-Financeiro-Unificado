import { useEffect, useRef, useState } from "react"
import type { FormEvent } from "react"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GradeSetores } from "@/kit/GradeSetores"
import { useRespostaAtual } from "@/kit/useRespostaAtual"
import { useRota } from "@/lib/rota"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { buscarSetores } from "./api"
import { AbaAvaliacao } from "./Avaliacao"
import { AbaCriacao } from "./Criacao"
import { AbaEmpresa } from "./Empresa"
import type { SetoresEua } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

/** Abre a análise da empresa: a aba 🔍 lê o ticker do endereço, como o `us_selected_ticker` do Streamlit. */
function useAbrirAnalise() {
  const { mudarParams } = useRota()
  return (ticker: string) => mudarParams({ aba: "empresa", ticker })
}

function Busca({ valor, aoBuscar }: { valor: string; aoBuscar: (b: string) => void }) {
  const [texto, setTexto] = useState(valor)
  const enviar = (e: FormEvent) => {
    e.preventDefault()
    aoBuscar(texto.trim())
  }
  return (
    <form role="search" onSubmit={enviar} className="flex gap-2">
      <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} maxLength={120}
             aria-label="Buscar empresa" placeholder="Ticker, nome ou setor"
             className="min-w-0 flex-1 rounded-md border px-3 py-2 text-sm" style={{ ...borda, background: "var(--cartao)" }} />
      <button type="submit" className="rounded-md border px-3 py-2 text-sm" style={{ ...borda, background: "var(--cartao)" }}>
        Buscar
      </button>
    </form>
  )
}

function Conteudo({ d: resposta, aoBuscar }: { d: SetoresEua; aoBuscar: (b: string) => void }) {
  const abrir = useAbrirAnalise()
  const { params } = useRota()
  const criacao = params.get("aba") === "criacao"
  // Cabeçalho, avisos, detalhes e cards vêm da mesma resposta, também depois do "Mostrar mais".
  const [d, trocar] = useRespostaAtual(resposta)
  // Ticker exato na busca abre a análise, uma vez por resposta (como o Streamlit troca de aba no rerun).
  const aberto = useRef<SetoresEua | null>(null)
  useEffect(() => {
    if (resposta.abrir && aberto.current !== resposta) {
      aberto.current = resposta
      abrir(resposta.abrir)
    }
  }, [resposta, abrir])
  const setores = (
    <div className="space-y-4 pt-4">
      <Busca valor={d.busca} aoBuscar={aoBuscar} />
      {d.nota_abrir && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{d.nota_abrir}</p>}
      {d.nota_busca && <p className="text-sm" style={suave}>{d.nota_busca}</p>}
      <GradeSetores key={resposta.busca} dados={d} aoCarregar={trocar}
                    maisCards={(limite) => buscarSetores(resposta.busca, limite)} />
    </div>
  )
  return (
    <div className="space-y-4">
      <header>
        <h2 className="text-2xl font-semibold">{d.titulo}</h2>
        {!criacao && (
          <>
            <p className="text-sm" style={suave}>{d.subtitulo}</p>
            <div className="mt-2 flex flex-wrap gap-2 text-xs">
              {d.metadados.filter((m) => m.valor).map((m) => (
                <span key={m.rotulo} className="rounded-full border px-3 py-1" style={borda}>
                  {m.rotulo}: <strong>{m.valor}</strong>
                </span>
              ))}
            </div>
            <p className="mt-2 text-xs" style={suave}>{d.nota}</p>
          </>
        )}
      </header>
      <Avisos avisos={d.avisos} />
      <Abas rotulo="Empresas Americanas" abas={[
        { id: "setores", rotulo: "🏢 Empresas por Setor", conteudo: setores },
        { id: "empresa", rotulo: "🔍 Análise de Empresa", conteudo: <AbaEmpresa /> },
        { id: "criacao", rotulo: "🚀 Criação de Portfólio", conteudo: <AbaCriacao /> },
        { id: "avaliacao", rotulo: "🧠 Avaliação de Portfólio", conteudo: <AbaAvaliacao /> },
      ]} />
      {!criacao && <DetalhesTecnicos detalhes={d.detalhes} />}
    </div>
  )
}

/**
 * Tela 🌎 Empresas Americanas (etapas 5a a 5d): a lista de empresas por setor, com busca, a análise de
 * uma empresa, a criação de portfólio (a única gravação: 💾 salvar como carteira padrão) e a avaliação
 * da carteira salva. Buscar pede a
 * lista de novo à API, como o rerun do Streamlit; a análise por LLM e o chat da avaliação seguem lá.
 */
export function TelaEmpresasAmericanas() {
  const [busca, setBusca] = useState("")
  return (
    <CarregaDados buscar={() => buscarSetores(busca)} chave={busca}>
      {(d) => <Conteudo d={d} aoBuscar={setBusca} />}
    </CarregaDados>
  )
}
