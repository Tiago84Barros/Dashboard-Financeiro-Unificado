import type { TelaDef } from "@/telas/registro"

interface Props {
  telas: TelaDef[]; atual: string; tema: "claro" | "escuro"; alternar: () => void
  /** Quem entrou e como sair; sem eles (testes, telas isoladas) o rodapé mostra só o tema. */
  nome?: string | null; sair?: () => void
}

export function Menu({ telas, atual, tema, alternar, nome, sair }: Props) {
  return (
    <nav aria-label="Menu principal" className="flex w-60 shrink-0 flex-col gap-1 border-r p-3"
         style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      {telas.map((t) => (
        <a key={t.id} href={`#/${t.id}`} aria-current={t.id === atual ? "page" : undefined}
           className="rounded-md px-3 py-2 text-sm"
           style={t.id === atual ? { background: "var(--borda)", fontWeight: 600 } : { color: "var(--texto-suave)" }}>
          {t.rotulo}
        </a>
      ))}
      <button type="button" onClick={alternar} data-testid="alternar-tema"
              className="mt-auto rounded-md border px-3 py-1.5 text-sm" style={{ borderColor: "var(--borda)" }}>
        {tema === "claro" ? "🌙 Escuro" : "☀️ Claro"}
      </button>
      {sair && (
        <>
          {nome && <p className="truncate px-1 text-xs" style={{ color: "var(--texto-suave)" }}>{nome}</p>}
          <button type="button" onClick={sair} data-testid="sair"
                  className="rounded-md border px-3 py-1.5 text-sm" style={{ borderColor: "var(--borda)" }}>
            🚪 Sair
          </button>
        </>
      )}
    </nav>
  )
}
