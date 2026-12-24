import { useRota } from "@/lib/rota"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { GradeSetores } from "@/kit/GradeSetores"
import { useDados } from "@/hooks/useDados"
import { useRespostaAtual } from "@/kit/useRespostaAtual"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { buscarSetoresB3 } from "./api"
import { AbaAvaliacaoB3 } from "./Avaliacao"
import { AbaCarteira20B3 } from "./Carteira20"
import { AbaCriacaoB3 } from "./Criacao"
import { AbaEmpresaB3 } from "./Empresa"
import type { SetoresB3 } from "./tipos"

/** Fixo aqui, igual ao da API: o cabeçalho não espera a lista de setores. */
const TITULO = "Empresas B3"
const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

/**
 * Tela 🏢 Empresas B3 (etapas 6a a 6e): só leitura — a lista de ações da B3 por setor, com "Mostrar mais", a
 * análise de uma empresa, os controles da Criação de Portfólio e a carteira salva na Avaliação e o registro da Carteira 20.
 *
 * As abas aparecem na hora: só a 🏢 espera a lista de setores.
 */
export function TelaEmpresasB3() {
  const { estado, recarregar } = useDados(() => buscarSetoresB3(), "setores")
  // Cabeçalho, avisos, detalhes e cards vêm da mesma resposta, também depois do "Mostrar mais".
  const [d, trocar] = useRespostaAtual<SetoresB3 | null>(estado.tipo === "ok" ? estado.dados : null)
  const criacao = useRota().params.get("aba") === "criacao"
  const metadados = (d?.metadados ?? []).filter(m => m.valor && m.rotulo !== "Mercado")
  const setores = (
    <div className="pt-4">
      {estado.tipo === "carregando" && <Carregando />}
      {estado.tipo === "erro" && <FalhaAoCarregar mensagem={estado.mensagem} recarregar={recarregar} />}
      {d && <GradeSetores dados={d} aoCarregar={trocar} maisCards={buscarSetoresB3} />}
    </div>
  )
  return (
    <div className="space-y-4">
      <header>
        <h2 className="text-2xl font-semibold">{TITULO}</h2>
        {!criacao && d && <p className="text-sm" style={suave}>{d.subtitulo}</p>}
        {!criacao && metadados.length > 0 && <div className="mt-2 flex flex-wrap gap-2 text-xs">
          {metadados.map((m) => (
            <span key={m.rotulo} className="rounded-full border px-3 py-1" style={borda}>
              {m.rotulo}: <strong>{m.valor}</strong>
            </span>
          ))}
        </div>}
      </header>
      <Avisos avisos={(d?.avisos ?? []).filter(aviso => !aviso.startsWith("Fundamentos com trimestre defasado:"))} />
      <Abas rotulo={TITULO} abas={[
        { id: "setores", rotulo: "🏢 Empresas por Setor", conteudo: setores },
        { id: "empresa", rotulo: "🔍 Análise de Empresa", conteudo: <AbaEmpresaB3 /> },
        { id: "criacao", rotulo: "🚀 Criação de Portfólio", conteudo: <AbaCriacaoB3 /> },
        { id: "avaliacao", rotulo: "🧠 Avaliação de Portfólio", conteudo: <AbaAvaliacaoB3 /> },
        { id: "carteira20", rotulo: "📒 Carteira 20", conteudo: <AbaCarteira20B3 /> },
      ]} />
      {!criacao && d && <DetalhesTecnicos detalhes={d.detalhes} />}
    </div>
  )
}
