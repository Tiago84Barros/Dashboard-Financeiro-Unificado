import { vi } from "vitest"

export interface Post { caminho: string; corpo: Record<string, unknown> }

/**
 * `fetch` falso para telas que leem e gravam: GET devolve `leituras[último
 * segmento]`; POST registra o corpo e devolve `responder(caminho)`. O token de
 * escrita (`/api/chat/token`) é sintético.
 */
export function mockarGravacao(
  leituras: Record<string, unknown>,
  responder: (caminho: string) => { status?: number; corpo: unknown },
) {
  const posts: Post[] = []
  const gets: string[] = []
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const url = new URL(u, "http://localhost")
    if (url.pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho: url.pathname, corpo: JSON.parse(String(init.body)) })
      const r = responder(url.pathname)
      return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
    }
    gets.push(url.pathname)
    const nome = url.pathname.split("/").pop() ?? ""
    if (!(nome in leituras)) return new Response(JSON.stringify({ detail: "sem mock" }), { status: 404 })
    return new Response(JSON.stringify(leituras[nome]))
  }))
  return { posts, gets }
}
