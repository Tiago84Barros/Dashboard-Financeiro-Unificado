import { Casca } from "@/casca/Casca"
import { Entrar } from "@/casca/Entrar"
import { useSessao } from "@/casca/useSessao"

export default function App() {
  const { estado, ler, entrou, sair } = useSessao()
  if (estado.fase === "carregando") {
    return <p role="status" className="p-6 text-sm" style={{ color: "var(--texto-suave)" }}>Carregando…</p>
  }
  if (estado.fase === "falhou") {
    return (
      <div role="alert" className="flex flex-col items-start gap-3 p-6 text-sm">
        <p>{estado.erro}</p>
        <button type="button" onClick={ler} className="rounded-md border px-3 py-1.5"
                style={{ borderColor: "var(--borda)" }}>
          Tentar de novo
        </button>
      </div>
    )
  }
  if (!estado.sessao.logado) return <Entrar aoEntrar={entrou} />
  return <Casca nome={estado.sessao.nome} sair={() => { void sair() }} />
}
