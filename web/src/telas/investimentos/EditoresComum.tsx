import { useState } from "react"
import { classeBotao, estiloBotao } from "@/telas/configuracoes/estilos"
import type { RecadoEditor } from "./useAcaoEditor"

/** Resultado da última gravação: verde no sucesso, vermelho no erro. */
export function RecadoDoEditor({ recado }: { recado: RecadoEditor }) {
  if (!recado) return null
  const cor = recado.tom === "ok" ? "var(--cor-positivo)" : "var(--cor-negativo)"
  return (
    <p role={recado.tom === "ok" ? "status" : "alert"} className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: cor }}>
      {recado.texto}
    </p>
  )
}

/**
 * Apagar uma declaração não tem volta: o botão só libera depois da confirmação.
 * (No Streamlit o botão apagava direto.)
 */
export function ApagarDeclaracao({ ticker, ocupado, aoApagar }: { ticker: string; ocupado: boolean; aoApagar: () => void }) {
  const [confirmado, setConfirmado] = useState(false)
  return (
    <div className="flex flex-wrap items-center gap-3">
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={confirmado} disabled={ocupado} onChange={(ev) => setConfirmado(ev.target.checked)} />
        Confirmo: apagar a declaração de {ticker}
      </label>
      <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado || !confirmado}
              onClick={() => { setConfirmado(false); aoApagar() }}>
        Apagar declaração
      </button>
    </div>
  )
}
