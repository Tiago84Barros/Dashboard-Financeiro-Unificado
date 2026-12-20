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
  // Seção tirada do menu some do menu e da rota, como no Streamlit; volta inteira quando religada.
  const telas = TELAS.filter((t) => !ocultas.has(t.id))
  const atual = telas.find((t) => t.id === tela) ?? telas.find((t) => t.id === TELA_PADRAO) ?? telas[0]
  const Conteudo = atual.Componente
  return (
    <div className="flex min-h-screen">
      <Menu telas={telas} atual={atual.id} tema={tema} alternar={alternar} nome={nome} sair={sair} />
      <main className="min-w-0 flex-1 p-6">
        <div className="mx-auto max-w-6xl">{Conteudo ? <Conteudo /> : <EmBreve rotulo={atual.rotulo} />}</div>
      </main>
    </div>
  )
}
