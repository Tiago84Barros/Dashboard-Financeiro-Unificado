import type { Dashboard } from "@/types"

const BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000"

function hostDaApi(): string {
  try {
    return new URL(BASE).host
  } catch {
    return BASE
  }
}

// GET simples, sem headers: o CORS da API só libera GET sem cabeçalhos próprios.
export async function buscarJson<T>(caminho: string): Promise<T> {
  let resposta: Response
  try {
    resposta = await fetch(`${BASE}${caminho}`)
  } catch {
    // fetch só rejeita por falha de rede ("Failed to fetch"): API desligada, CORS ou DNS.
    throw new Error(`Não foi possível falar com a API local (${hostDaApi()}). Ela está rodando?`)
  }
  if (!resposta.ok) {
    let mensagem = `A API respondeu ${resposta.status}.`
    try {
      const { detail } = await resposta.json()
      // O detail do 422 do FastAPI é uma lista; só texto vira mensagem.
      if (typeof detail === "string" && detail) mensagem = detail
    } catch { /* corpo sem JSON: fica a mensagem padrão */ }
    throw new Error(mensagem)
  }
  return (await resposta.json()) as T
}

export const buscarDashboard = (): Promise<Dashboard> => buscarJson<Dashboard>("/api/dashboard")
