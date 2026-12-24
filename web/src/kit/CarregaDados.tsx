import type { ReactNode } from "react"
import { useDados } from "@/hooks/useDados"

interface Props<T> {
  buscar: () => Promise<T>
  /** Muda → busca de novo (ex.: ano ou ticker). Omitida: busca uma vez. */
  chave?: string
  vazio?: (dados: T) => boolean
  mensagemVazio?: string
  children: (dados: T) => ReactNode
}

export function Carregando() {
  return <p role="status" style={{ color: "var(--texto-suave)" }}>Carregando…</p>
}

export function FalhaAoCarregar({ mensagem, recarregar }: { mensagem: string; recarregar: () => void }) {
  return (
    <div role="alert" style={{ color: "var(--cor-negativo)" }}>
      <p>Não foi possível carregar: {mensagem}</p>
      <button type="button" onClick={recarregar} className="mt-2 rounded-md border px-3 py-1.5 text-sm"
              style={{ borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }}>
        Tentar de novo
      </button>
    </div>
  )
}

/** Estados padrão de tela: carregando, erro (com nova tentativa), vazio e pronto. */
export function CarregaDados<T>({ buscar, chave, vazio, mensagemVazio = "Sem dados para mostrar.", children }: Props<T>) {
  const { estado, recarregar } = useDados(buscar, chave)
  if (estado.tipo === "carregando") {
    return <Carregando />
  }
  if (estado.tipo === "erro") {
    return <FalhaAoCarregar mensagem={estado.mensagem} recarregar={recarregar} />
  }
  if (vazio?.(estado.dados)) return <p style={{ color: "var(--texto-suave)" }}>{mensagemVazio}</p>
  return <>{children(estado.dados)}</>
}
