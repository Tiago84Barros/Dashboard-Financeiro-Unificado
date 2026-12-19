interface Props {
  gerar: () => void
  vazio?: boolean
  bloqueado: boolean
  opcoes: boolean
  setOpcoes: (aberto: boolean) => void
}

export function AcoesPortfolio({ gerar, vazio, bloqueado, opcoes, setOpcoes }: Props) {
  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      {!vazio && (
        <button type="button" onClick={() => { setOpcoes(false); gerar() }} disabled={bloqueado}
                className="rounded-md px-4 py-2 text-sm font-semibold disabled:opacity-60"
                style={{ background: "var(--cor-info)", color: "var(--cartao)" }}>
          Gerar portfólio
        </button>
      )}
      <button type="button" aria-expanded={opcoes} onClick={() => setOpcoes(!opcoes)}
              className="rounded-md border px-4 py-2 text-sm" style={{ borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }}>
        Opções
      </button>
    </div>
  )
}
