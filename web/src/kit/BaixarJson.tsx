/** Botão que baixa um JSON montado pela API. Só serializa: nenhuma conta mora aqui. */
export interface ArquivoJson {
  rotulo: string
  arquivo: string
  conteudo: unknown
}

export function BaixarJson({ dados }: { dados: ArquivoJson }) {
  const baixar = () => {
    // Mesmo formato do st.download_button do Streamlit: indentado, acentos preservados.
    const blob = new Blob([JSON.stringify(dados.conteudo, null, 2)], { type: "application/json" })
    const url = URL.createObjectURL(blob)
    const a = document.createElement("a")
    a.href = url
    a.download = dados.arquivo
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
  }
  return (
    <button type="button" onClick={baixar} className="rounded-md border px-3 py-1.5 text-sm"
            style={{ borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }}>
      ⬇️ {dados.rotulo}
    </button>
  )
}
