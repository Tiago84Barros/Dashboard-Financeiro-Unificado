/** Peças visuais comuns das abas de Configurações que gravam. */
import { type ReactNode, useState } from "react"
import type { Tom } from "@/types"
import type { Saida } from "./acoes"
import { classeBotao, estiloBotao, estiloPrimario, estiloSuave } from "./estilos"

export type Recado = { tom: Tom; texto: string } | null

export function Bloco({ indice, titulo, descricao, recado, children }: {
  indice: string; titulo: string; descricao?: string; recado?: Recado; children: ReactNode
}) {
  return (
    <section className="space-y-3 rounded-xl border p-4" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <header>
        <p className="text-xs font-semibold" style={estiloSuave}>{indice}</p>
        <h3 className="text-lg font-semibold">{titulo}</h3>
        {descricao && <p className="text-sm" style={estiloSuave}>{descricao}</p>}
      </header>
      <MostraRecado recado={recado ?? null} />
      {children}
    </section>
  )
}

export function MostraRecado({ recado }: { recado: Recado }) {
  if (!recado) return null
  return (
    <p role={recado.tom === "negativo" ? "alert" : "status"} className="rounded-md border px-3 py-2 text-sm"
       style={{ borderColor: `var(--cor-${recado.tom})`, color: "var(--texto)" }}>
      {recado.texto}
    </p>
  )
}

/** Recado de uma ação do pipeline, com os erros e o "Detalhes por job" do Streamlit. */
export function MostraSaida({ saida }: { saida: Saida | null }) {
  if (!saida) return null
  return (
    <div className="space-y-2" data-testid="saida-acao">
      <MostraRecado recado={{ tom: saida.tom, texto: saida.mensagem }} />
      {saida.erros && saida.erros.length > 0 && (
        <ul className="list-disc pl-5 text-sm" style={{ color: "var(--cor-negativo)" }}>
          {saida.erros.map((e, i) => <li key={i}>{e}</li>)}
        </ul>
      )}
      {saida.detalhes && saida.detalhes.length > 0 && (
        <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
          <summary className="cursor-pointer text-sm font-medium">Detalhes por job</summary>
          <ul className="mt-2 space-y-1 text-sm">
            {saida.detalhes.map((d, i) => (
              <li key={`${d.nome}|${i}`}>
                {d.icone} <strong>{d.nome}</strong> — {d.inseridos} inseridos · {d.falhas} falhas · {d.tempo}
                {d.erro && <span className="block text-xs" style={estiloSuave}>Erro: {d.erro}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

/** Botão que pede um segundo clique antes de agir (cria tabelas no banco). */
export function ComConfirmacao({ rotulo, pergunta, sim, desabilitado, aoConfirmar }: {
  rotulo: string; pergunta: string; sim: string; desabilitado: boolean; aoConfirmar: () => void
}) {
  const [aberto, setAberto] = useState(false)
  if (!aberto) {
    return (
      <button type="button" className={classeBotao} style={estiloPrimario} disabled={desabilitado}
              onClick={() => setAberto(true)}>
        {rotulo}
      </button>
    )
  }
  return (
    <div role="group" aria-label={pergunta} className="space-y-2 rounded-md border px-3 py-2"
         style={{ borderColor: "var(--cor-alerta)" }}>
      <p className="text-sm">{pergunta}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={desabilitado}
                onClick={() => { setAberto(false); aoConfirmar() }}>
          {sim}
        </button>
        <button type="button" className={classeBotao} style={estiloBotao} onClick={() => setAberto(false)}>Cancelar</button>
      </div>
    </div>
  )
}
