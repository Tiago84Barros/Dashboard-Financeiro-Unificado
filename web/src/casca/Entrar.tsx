import { useState, type FormEvent } from "react"
import { useTema } from "@/hooks/useTema"
import { entrar, type Sessao } from "@/lib/api"
import { classeCampo, estiloCampo } from "@/telas/configuracoes/estilos"
import logo from "./logo.svg"

interface Props { aoEntrar: (sessao: Sessao) => void }

/** A mesma entrada do Streamlit: e-mail (ou "administrador") e senha. Só o dono entra. */
export function Entrar({ aoEntrar }: Props) {
  useTema() // a entrada segue o tema salvo, como a casca
  const [email, setEmail] = useState("")
  const [senha, setSenha] = useState("")
  const [erro, setErro] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setErro(null)
    setAviso(null)
    if (!senha) {
      setAviso("Informe a senha.")
      return
    }
    setOcupado(true)
    try {
      const sessao = await entrar(email.trim(), senha)
      setSenha("")
      aoEntrar(sessao)
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : String(falha))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <main className="flex min-h-screen items-start justify-center px-4 pt-16">
      <form onSubmit={enviar} aria-label="Entrar" className="flex w-full max-w-sm flex-col gap-4">
        <div className="text-center">
          <img src={logo} alt="" width={84} height={84} className="mx-auto mb-2" data-testid="logo-entrar" />
          <h1 className="text-2xl font-semibold">Dashboard Financeiro</h1>
          <p className="text-sm" style={{ color: "var(--texto-suave)" }}>Entre na sua conta</p>
        </div>
        <label className="flex flex-col gap-1 text-sm">
          E-mail ou administrador
          <input className={classeCampo} style={estiloCampo} value={email} autoComplete="username"
                 maxLength={255} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Senha de acesso
          <input type="password" className={classeCampo} style={estiloCampo} value={senha}
                 autoComplete="current-password" maxLength={256} placeholder="Digite sua senha"
                 onChange={(e) => setSenha(e.target.value)} />
        </label>
        <button type="submit" disabled={ocupado}
                className="rounded-md px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
                style={{ background: "var(--cor-info)" }}>
          {ocupado ? "Entrando…" : "Entrar"}
        </button>
        {aviso && <p role="status" className="text-sm" style={{ color: "var(--cor-alerta)" }}>{aviso}</p>}
        {erro && <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>{erro}</p>}
      </form>
    </main>
  )
}
