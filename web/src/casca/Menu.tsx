import type { TelaDef } from "@/telas/registro"
import logo from "./logo.svg"

interface Props {
  telas: TelaDef[]; atual: string; tema: "claro" | "escuro"; alternar: () => void
  /** Quem entrou e como sair; sem eles (testes, telas isoladas) o rodapé mostra só o tema. */
  nome?: string | null; sair?: () => void
  /** Tela estreita (celular): o menu é uma gaveta lateral, aberta pelo botão da barra do topo da Casca.
   *  Em tela larga (md, 768 px ou mais) a coluna fica sempre à vista e estes dois não mudam nada. */
  aberto?: boolean; aoEscolher?: () => void
}

export function Menu({ telas, atual, tema, alternar, nome, sair, aberto = false, aoEscolher }: Props) {
  // Fechada no celular, a gaveta fica fora da tela e "invisible": sai da ordem do Tab e do leitor de tela.
  const gaveta = aberto ? "visible translate-x-0" : "invisible -translate-x-full md:visible md:translate-x-0"
  return (
    <nav id="menu-principal" aria-label="Menu principal" data-aberto={aberto ? "sim" : "nao"}
         className={`fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col gap-1 overflow-y-auto border-r p-3
                     transition-transform motion-reduce:transition-none md:static md:z-auto md:w-60 ${gaveta}`}
         style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      {/* A marca do app, a mesma do menu lateral do Streamlit (design/assets/tsb_logo.svg). */}
      <div data-testid="marca" className="mb-2 flex items-center gap-3 border-b px-1 pb-3" style={{ borderColor: "var(--borda)" }}>
        <img src={logo} alt="" width={36} height={36} className="shrink-0" />
        <div className="min-w-0 leading-tight">
          <p className="truncate text-sm font-semibold">Dashboard Financeiro</p>
          <p className="truncate text-xs" style={{ color: "var(--texto-suave)" }}>Unificado</p>
        </div>
      </div>
      {telas.map((t) => (
        <a key={t.id} href={`#/${t.id}`} aria-current={t.id === atual ? "page" : undefined} onClick={aoEscolher}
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
