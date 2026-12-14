import { useState } from "react"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { Releitura } from "@/telas/configuracoes/Releitura"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { type AcaoEditor, useAcaoEditor } from "@/telas/investimentos/useAcaoEditor"
import { buscarEditorAlocacao, chaveDoFormularioAlocacao, salvarAlocacao, type EditorAlocacaoPayload } from "./editorAlocacaoApi"

const texto = (n: number) => (n ? String(n) : "0")

/** Campo vazio conta como zero, como o número do Streamlit; texto inválido ou fora do limite trava o botão. */
function lido(valor: string, max: number | null): number | null {
  if (valor.trim() === "") return 0
  const n = numeroDoCampo(valor)
  if (n === null || n < 0 || (max !== null && n > max)) return null
  return n
}

function Formulario({ dados, acao }: { dados: EditorAlocacaoPayload; acao: AcaoEditor }) {
  const [pesos, setPesos] = useState<Record<string, string>>(
    () => Object.fromEntries(dados.classes.map((c) => [c.id, texto(c.valor)])))
  const [rf, setRf] = useState(texto(dados.renda_fixa))
  const [total, setTotal] = useState(texto(dados.total))
  const numeros = Object.fromEntries(dados.classes.map((c) => [c.id, lido(pesos[c.id] ?? "", dados.limites.peso)]))
  const rfNum = lido(rf, dados.limites.renda_fixa)
  const totalNum = lido(total, null)
  const valido = Object.values(numeros).every((n) => n !== null) && rfNum !== null && totalNum !== null
  return (
    <>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        {dados.classes.map((c) => (
          <label key={c.id} className="flex flex-col gap-1 text-sm">
            {c.rotulo} (%)
            <input type="number" min={0} max={dados.limites.peso} step={1} inputMode="decimal" value={pesos[c.id] ?? ""}
                   disabled={acao.ocupado} onChange={(ev) => setPesos((p) => ({ ...p, [c.id]: ev.target.value }))}
                   className={`${classeCampo} w-32`} style={estiloCampo} />
          </label>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm">
          {dados.textos.renda_fixa}
          <input type="number" min={0} max={dados.limites.renda_fixa} step={1} inputMode="decimal" value={rf}
                 disabled={acao.ocupado} onChange={(ev) => setRf(ev.target.value)} className={`${classeCampo} w-32`} style={estiloCampo} />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          {dados.textos.total}
          <input type="number" min={0} step={1000} inputMode="decimal" value={total}
                 disabled={acao.ocupado} onChange={(ev) => setTotal(ev.target.value)} className={`${classeCampo} w-44`} style={estiloCampo} />
        </label>
      </div>
      <p className="mt-2 text-xs" style={estiloSuave}>{dados.textos.ajuda_renda_fixa}</p>
      <p className="mt-1 text-xs" style={estiloSuave}>{dados.textos.ajuda_total}</p>
      <div className="mt-3">
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={acao.ocupado || !valido}
                onClick={() => {
                  if (!valido) return
                  void acao.rodar(() => salvarAlocacao(numeros as Record<string, number>, rfNum, totalNum))
                }}>
          {dados.textos.botao}
        </button>
      </div>
    </>
  )
}

/** Editor da alocação-alvo por classe. Aberto quando ainda não há alocação salva, como no Streamlit. */
export function EditorAlocacao({ aoGravar }: { aoGravar: () => void }) {
  const [versao, setVersao] = useState(0)
  const acao = useAcaoEditor(() => { setVersao((v) => v + 1); aoGravar() })
  return (
    <Releitura buscar={buscarEditorAlocacao} versao={versao}>
      {(dados) => (
        <div className="space-y-2">
          {/* O recado fica fora do bloco: salvar a primeira alocação fecha o bloco, como no Streamlit. */}
          <RecadoDoEditor recado={acao.recado} />
          <details className="rounded-md border p-3 text-sm" style={{ borderColor: "var(--borda)" }} open={!dados.salva}
                   data-testid="editor-alocacao">
            <summary className="cursor-pointer font-semibold">{dados.titulo}</summary>
            <Formulario key={chaveDoFormularioAlocacao(dados)} dados={dados} acao={acao} />
          </details>
        </div>
      )}
    </Releitura>
  )
}
