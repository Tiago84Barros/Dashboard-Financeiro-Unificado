import { useTema } from "@/hooks/useTema"
import { useRota } from "@/lib/rota"
import { TELAS, TELA_PADRAO } from "@/telas/registro"
import { EmBreve } from "./EmBreve"
import { Menu } from "./Menu"

export function Casca() {
  const { tema, alternar } = useTema()
  const { tela } = useRota()
  const atual = TELAS.find((t) => t.id === tela) ?? TELAS.find((t) => t.id === TELA_PADRAO) ?? TELAS[0]
  const Conteudo = atual.Componente
  return (
    <div className="flex min-h-screen">
      <Menu telas={TELAS} atual={atual.id} tema={tema} alternar={alternar} />
      <main className="min-w-0 flex-1 p-6">
        <div className="mx-auto max-w-6xl">{Conteudo ? <Conteudo /> : <EmBreve rotulo={atual.rotulo} />}</div>
      </main>
    </div>
  )
}
