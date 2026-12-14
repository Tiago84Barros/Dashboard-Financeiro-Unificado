import { vi } from "vitest"

export interface Post { caminho: string; corpo: Record<string, unknown> }

/**
 * fetch falso para as telas que gravam: token, GETs pelo último trecho do caminho e POSTs gravados,
 * com resposta por caminho completo (padrão: `{ ok: true, mensagem: "gravado (teste)" }`).
 * `espera`: a resposta só sai quando a promessa resolver (gravação em andamento).
 */
export function mockarGravacao(gets: Record<string, unknown>,
                               respostas: Record<string, { status: number; corpo: unknown; espera?: Promise<unknown> }> = {}) {
  const posts: Post[] = []
  const lidos: string[] = []
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const caminho = new URL(u, "http://localhost").pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho, corpo: JSON.parse(String(init.body)) })
      const r = respostas[caminho] ?? { status: 200, corpo: { ok: true, mensagem: "gravado (teste)" } }
      if (r.espera) await r.espera
      return new Response(JSON.stringify(r.corpo), { status: r.status })
    }
    lidos.push(caminho)
    const nome = caminho.split("/").pop() ?? ""
    if (nome in gets) return new Response(JSON.stringify(gets[nome]))
    return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
  }))
  return { posts, lidos }
}
