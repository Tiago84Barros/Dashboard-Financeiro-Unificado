import type { TelaDef } from "@/telas/registro"

interface Props { telas: TelaDef[]; atual: string; tema: "claro" | "escuro"; alternar: () => void }

export function Menu({ telas, atual, tema, alternar }: Props) {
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
    </nav>
  )
}
