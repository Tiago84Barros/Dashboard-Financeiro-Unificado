import type { Dashboard } from "@/types"

const BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000"

// GET simples, sem headers: o CORS da API só libera GET sem cabeçalhos próprios.
export async function buscarDashboard(): Promise<Dashboard> {
  const resposta = await fetch(`${BASE}/api/dashboard`)
  if (!resposta.ok) {
    let detalhe = `A API respondeu ${resposta.status}.`
    try {
      detalhe = (await resposta.json()).detail ?? detalhe
    } catch { /* corpo sem JSON: fica a mensagem padrão */ }
    throw new Error(detalhe)
  }
  return (await resposta.json()) as Dashboard
}
