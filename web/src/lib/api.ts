import type { Dashboard } from "@/types"

const BASE = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000"

function hostDaApi(): string {
  try {
    return new URL(BASE).host
  } catch {
    return BASE
  }
}

async function chamar(caminho: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(`${BASE}${caminho}`, init)
  } catch {
    // fetch só rejeita por falha de rede ("Failed to fetch"): API desligada, CORS ou DNS.
    throw new Error(`Não foi possível falar com a API local (${hostDaApi()}). Ela está rodando?`)
  }
}

async function lerJson<T>(resposta: Response): Promise<T> {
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

// GET simples, sem headers: o CORS da API só libera cabeçalho próprio na escrita.
export async function buscarJson<T>(caminho: string): Promise<T> {
  return lerJson<T>(await chamar(caminho))
}

type Token = { cabecalho: string; token: string }
let tokenPedido: Promise<Token> | null = null

/** O token de escrita nasce a cada partida da API e só sai para a origem local. */
function tokenDeEscrita(renovar = false): Promise<Token> {
  if (renovar || !tokenPedido) {
    tokenPedido = buscarJson<Token>("/api/chat/token")
    tokenPedido.catch(() => { tokenPedido = null })
  }
  return tokenPedido
}

/** POST das escritas da API (chats e, desde 13/12/2026, Configurações), com o token no cabeçalho.
 * Um 403 pode ser token velho (a API reiniciou): renova uma vez e tenta de novo. */
export async function postarJson<T>(caminho: string, corpo?: unknown): Promise<T> {
  const enviar = async (renovar: boolean) => {
    const { cabecalho, token } = await tokenDeEscrita(renovar)
    return chamar(caminho, {
      method: "POST",
      headers: { "Content-Type": "application/json", [cabecalho]: token },
      body: JSON.stringify(corpo ?? {}),
    })
  }
  let resposta = await enviar(false)
  if (resposta.status === 403) resposta = await enviar(true)
  return lerJson<T>(resposta)
}

export const buscarDashboard = (): Promise<Dashboard> => buscarJson<Dashboard>("/api/dashboard")
