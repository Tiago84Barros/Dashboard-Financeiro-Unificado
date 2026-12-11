import { afterEach, describe, expect, it, vi } from "vitest"
import { buscarProventosAtivo } from "./api"

afterEach(() => vi.unstubAllGlobals())


async function chamar(ativos: string[] | null): Promise<URL> {
  const fetchFalso = vi.fn(async () => new Response("{}", { status: 200 }))
  vi.stubGlobal("fetch", fetchFalso)
  await buscarProventosAtivo({ situacao: "Todos", periodo: "Todo o histórico", agrup: "Anual", ativos })
  return new URL((fetchFalso.mock.calls as unknown as [string][])[0][0])
}

describe("buscarProventosAtivo", () => {
  it("manda os ativos unidos por vírgula", async () => {
    const u = await chamar(["AAAA3", "BBBB4"])
    expect(u.pathname).toBe("/api/investimentos/historico/proventos-ativo")
    expect(u.searchParams.get("situacao")).toBe("Todos")
    expect(u.searchParams.get("periodo")).toBe("Todo o histórico")
    expect(u.searchParams.get("agrup")).toBe("Anual")
    expect(u.searchParams.get("ativos")).toBe("AAAA3,BBBB4")
  })
  it("omite ativos quando nunca mexeu (null)", async () => {
    expect((await chamar(null)).searchParams.has("ativos")).toBe(false)
  })
  it("seleção limpa manda ativos vazio, que é diferente de ausente", async () => {
    const u = await chamar([])
    expect(u.searchParams.has("ativos")).toBe(true)
    expect(u.searchParams.get("ativos")).toBe("")
  })
})
