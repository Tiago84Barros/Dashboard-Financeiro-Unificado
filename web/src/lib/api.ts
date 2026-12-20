import type { Dashboard } from "@/types"

/** Avisado a cada 401 de rota que pede sessão: a casca volta para a tela de entrada. */
export const SESSAO_EXPIROU = "app4:sessao-expirou"
const ENTRAR = "/api/sessao/entrar"

// A tela e a API moram na mesma origem: no computador o Vite repassa /api para a
// porta 8000; publicada, a própria API serve a tela. O cookie da sessão vai junto
// sozinho (credentials "same-origin" é o padrão do fetch).
async function chamar(caminho: string, init?: RequestInit): Promise<Response> {
  let resposta: Response
  try {
    resposta = await fetch(`${window.location.origin}${caminho}`, init)
  } catch {
    // fetch só rejeita por falha de rede ("Failed to fetch"): API desligada ou DNS.
    throw new Error(`Não foi possível falar com a API do app4 (${window.location.host}). Ela está rodando?`)
  }
  if (resposta.status === 401 && caminho !== ENTRAR) window.dispatchEvent(new Event(SESSAO_EXPIROU))
  return resposta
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

// GET simples, sem headers.
export async function buscarJson<T>(caminho: string): Promise<T> {
  return lerJson<T>(await chamar(caminho))
}

type Token = { cabecalho: string; token: string }
let tokenPedido: Promise<Token> | null = null

/** O token de escrita nasce a cada partida da API e só sai para quem entrou, na mesma origem. */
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

export type Sessao = { logado: boolean; nome: string | null }

export const buscarSessao = (): Promise<Sessao> => buscarJson<Sessao>("/api/sessao")

/** Login como no Streamlit: e-mail (ou "administrador") e senha. Sem token: ainda não há sessão. */
export async function entrar(email: string, senha: string): Promise<Sessao> {
  return lerJson<Sessao>(await chamar(ENTRAR, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, senha }),
  }))
}

export async function sair(): Promise<Sessao> {
  try {
    return await postarJson<Sessao>("/api/sessao/sair")
  } finally {
    tokenPedido = null
  }
}

export const buscarDashboard = (): Promise<Dashboard> => buscarJson<Dashboard>("/api/dashboard")
