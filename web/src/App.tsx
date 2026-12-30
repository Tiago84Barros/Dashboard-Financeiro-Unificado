import { Casca } from "@/casca/Casca"
import { Entrar } from "@/casca/Entrar"
import { useSessao } from "@/casca/useSessao"
import { AnimacaoCarregamento } from "@/kit/carregamento/AnimacaoCarregamento"

export default function App() {
  const { estado, ler, entrou, sair } = useSessao()
  if (estado.fase === "carregando" || estado.fase === "saindo") {
    return (
      <div className="flex min-h-screen flex-col justify-center p-6">
        <AnimacaoCarregamento texto={estado.fase === "saindo" ? "Saindo…" : "Carregando…"} />
      </div>
    )
  }
  if (estado.fase === "saidaFalhou") {
    return (
      <div role="alert" className="flex flex-col items-start gap-3 p-6 text-sm">
        <p>Não foi possível sair. A sessão continua aberta neste navegador.</p>
        <p style={{ color: "var(--texto-suave)" }}>{estado.erro}</p>
        <button type="button" onClick={() => { void sair() }} className="rounded-md border px-3 py-1.5"
                style={{ borderColor: "var(--borda)" }}>
          Tentar sair de novo
        </button>
      </div>
    )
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
