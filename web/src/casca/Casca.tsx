import { useEffect, useRef, useState } from "react"
import { useTema } from "@/hooks/useTema"
import { useRota } from "@/lib/rota"
import { TELAS, TELA_PADRAO } from "@/telas/registro"
import { EmBreve } from "./EmBreve"
import { Menu } from "./Menu"
import logo from "./logo.svg"
import { useSecoesOcultas } from "./useSecoesOcultas"

interface Props { nome?: string | null; sair?: () => void }

export function Casca({ nome, sair }: Props = {}) {
  const { tema, alternar } = useTema()
  const { tela } = useRota()
  const ocultas = useSecoesOcultas()
  // Celular: o menu vira gaveta, aberta pelo botão da barra do topo; fecha ao escolher tela, no Esc ou no fundo.
  const [menuAberto, setMenuAberto] = useState(false)
  const fechar = () => setMenuAberto(false)
  const botaoMenu = useRef<HTMLButtonElement>(null)
  const estavaAberto = useRef(false)
  useEffect(() => {
    if (!menuAberto) {
      // Fechou: o foco volta ao botão que abriu, e não se perde na página que estava coberta.
      if (estavaAberto.current) botaoMenu.current?.focus()
      estavaAberto.current = false
      return
    }
    estavaAberto.current = true
    // Abriu: o foco entra na gaveta (tela atual, ou a primeira) e a página de trás fica inert (fora do Tab).
    const nav = document.getElementById("menu-principal")
    const alvo = nav?.querySelector<HTMLElement>('a[aria-current="page"]') ?? nav?.querySelector<HTMLElement>("a, button")
    alvo?.focus()
    const aoTeclar = (e: KeyboardEvent) => { if (e.key === "Escape") setMenuAberto(false) }
    window.addEventListener("keydown", aoTeclar)
    // A gaveta é só do celular: se a janela alargar com ela aberta, fecha, e a página não fica inert.
    const largo = window.matchMedia?.("(min-width: 768px)")
    const aoAlargar = (e: MediaQueryListEvent) => { if (e.matches) setMenuAberto(false) }
    largo?.addEventListener("change", aoAlargar)
    return () => {
      window.removeEventListener("keydown", aoTeclar)
      largo?.removeEventListener("change", aoAlargar)
    }
  }, [menuAberto])
  // Seção tirada do menu some do menu e da rota, como no Streamlit; volta inteira quando religada.
  const telas = TELAS.filter((t) => !ocultas.has(t.id))
  const atual = telas.find((t) => t.id === tela) ?? telas.find((t) => t.id === TELA_PADRAO) ?? telas[0]
  const Conteudo = atual.Componente
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <header inert={menuAberto} className="sticky top-0 z-20 flex items-center gap-3 border-b px-3 py-2 md:hidden"
              style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
        <button ref={botaoMenu} type="button" onClick={() => setMenuAberto((a) => !a)} data-testid="abrir-menu"
                aria-expanded={menuAberto} aria-controls="menu-principal"
                className="rounded-md border px-3 py-1.5 text-sm" style={{ borderColor: "var(--borda)" }}>
          {menuAberto ? "✕ Fechar" : "☰ Menu"}
        </button>
        <span className="truncate text-sm font-semibold">{atual.rotulo}</span>
        <img src={logo} alt="" width={28} height={28} className="ml-auto shrink-0" />
      </header>
      {menuAberto && (
        <div data-testid="fundo-menu" aria-hidden="true" onClick={fechar}
             className="fixed inset-0 z-30 md:hidden" style={{ background: "rgb(0 0 0 / 0.4)" }} />
      )}
      <Menu telas={telas} atual={atual.id} tema={tema} alternar={alternar} nome={nome} sair={sair}
            aberto={menuAberto} aoEscolher={fechar} />
      <main inert={menuAberto} className="min-w-0 flex-1 p-4 md:p-6">
        <div className="w-full" data-testid="conteudo">{Conteudo ? <Conteudo /> : <EmBreve rotulo={atual.rotulo} />}</div>
      </main>
    </div>
  )
}
