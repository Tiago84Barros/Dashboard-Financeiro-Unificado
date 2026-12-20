import { useState } from "react"
import { TextoSimples } from "@/kit/TextoSimples"
import { salvarCarteiraPadraoFII } from "@/telas/configuracoes/carteiraPadraoApi"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { useAcaoEditor } from "@/telas/investimentos/useAcaoEditor"
import type { GravacaoFii } from "./tipos"

// 💾 Salvar carteira-modelo da Seleção de FIIs (`_render_save_portfolio` do Streamlit), nos
// dois modos. A API manda os textos, os motivos de publicação e o id da carteira que ela
// guardou ao montar; o botão devolve só esse id e a caixa de ciência. Nenhuma regra mora aqui:
// com motivos, a API também recusa a gravação sem a ciência.

const suave = { color: "var(--texto-suave)" }
const caixa = { borderColor: "var(--borda)", background: "var(--cartao)" }

/** Chamado com `key={g.execucao}`: outra montagem zera a ciência e o resumo. */
export function SalvarCarteiraFii({ g, aoSalvar }: { g: GravacaoFii; aoSalvar: () => void }) {
  const t = g.textos
  const comMotivos = g.motivos.length > 0
  const [ciente, setCiente] = useState(false)
  const [resumo, setResumo] = useState(g.resumo)
  const salvar = useAcaoEditor(aoSalvar)
  const falta = comMotivos && !ciente

  const gravar = () => salvar.rodar(async () => {
    const resposta = await salvarCarteiraPadraoFII(g.execucao, ciente)
    setResumo(resposta.carteira_salva)
    return resposta
  })

  return (
    <section className="grid gap-4 border-t pt-4 md:grid-cols-[3fr_1fr]" data-testid="salvar-carteira-fii"
             style={{ borderColor: "var(--borda)" }}>
      <div className="space-y-3">
        <div className="rounded-lg border p-3 text-sm" style={{ ...caixa, borderLeft: "4px solid #F6C90E" }}>
          <p className="font-semibold">{t.titulo}</p>
          <TextoSimples texto={t.texto} />
        </div>
        {comMotivos && (
          <div role="note" className="rounded-lg border p-3 text-sm"
               style={{ ...caixa, borderLeft: "4px solid var(--cor-alerta)" }}>
            <p className="font-semibold">{t.titulo_motivos}</p>
            <ul className="mt-2 list-disc pl-5">{g.motivos.map((m, i) => <li key={i}>{m}</li>)}</ul>
            <div className="mt-2"><TextoSimples texto={t.rodape_motivos} /></div>
          </div>
        )}
        {resumo && <div className="text-sm"><TextoSimples texto={resumo} /></div>}
      </div>
      <div className="space-y-2">
        {comMotivos && (
          <label className="flex items-start gap-2 text-sm">
            <input type="checkbox" checked={ciente} onChange={(e) => setCiente(e.target.checked)} />
            <span>{t.ciente}</span>
          </label>
        )}
        <button type="button" disabled={salvar.ocupado || falta} title={falta ? t.ajuda_ciente : undefined}
                onClick={() => { void gravar() }}
                className="w-full rounded-md px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
          {salvar.ocupado ? "Salvando…" : t.botao}
        </button>
        {falta && <p className="text-xs" style={suave}>{t.ajuda_ciente}</p>}
        <RecadoDoEditor recado={salvar.recado} />
      </div>
    </section>
  )
}
