import { useEffect, useState } from "react"
import { useTema } from "@/hooks/useTema"
import { useRota } from "@/lib/rota"
import { TELAS, TELA_PADRAO } from "@/telas/registro"
import { EmBreve } from "./EmBreve"
import { Menu } from "./Menu"
import { useSecoesOcultas } from "./useSecoesOcultas"

interface Props { nome?: string | null; sair?: () => void }

export function Casca({ nome, sair }: Props = {}) {
  const { tema, alternar } = useTema()
  const { tela } = useRota()
  const ocultas = useSecoesOcultas()
  // Celular: o menu vira gaveta, aberta pelo botão da barra do topo; fecha ao escolher tela, no Esc ou no fundo.
  const [menuAberto, setMenuAberto] = useState(false)
  const fechar = () => setMenuAberto(false)
  useEffect(() => {
    if (!menuAberto) return
    const aoTeclar = (e: KeyboardEvent) => { if (e.key === "Escape") setMenuAberto(false) }
    window.addEventListener("keydown", aoTeclar)
    return () => window.removeEventListener("keydown", aoTeclar)
  }, [menuAberto])
  // Seção tirada do menu some do menu e da rota, como no Streamlit; volta inteira quando religada.
  const telas = TELAS.filter((t) => !ocultas.has(t.id))
  const atual = telas.find((t) => t.id === tela) ?? telas.find((t) => t.id === TELA_PADRAO) ?? telas[0]
  const Conteudo = atual.Componente
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <header className="sticky top-0 z-20 flex items-center gap-3 border-b px-3 py-2 md:hidden"
              style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
        <button type="button" onClick={() => setMenuAberto((a) => !a)} data-testid="abrir-menu"
                aria-expanded={menuAberto} aria-controls="menu-principal"
                className="rounded-md border px-3 py-1.5 text-sm" style={{ borderColor: "var(--borda)" }}>
          {menuAberto ? "✕ Fechar" : "☰ Menu"}
        </button>
        <span className="truncate text-sm font-semibold">{atual.rotulo}</span>
      </header>
      {menuAberto && (
        <div data-testid="fundo-menu" aria-hidden="true" onClick={fechar}
             className="fixed inset-0 z-30 md:hidden" style={{ background: "rgb(0 0 0 / 0.4)" }} />
      )}
      <Menu telas={telas} atual={atual.id} tema={tema} alternar={alternar} nome={nome} sair={sair}
            aberto={menuAberto} aoEscolher={fechar} />
      <main className="min-w-0 flex-1 p-4 md:p-6">
        <div className="mx-auto max-w-6xl">{Conteudo ? <Conteudo /> : <EmBreve rotulo={atual.rotulo} />}</div>
      </main>
    </div>
  )
}
