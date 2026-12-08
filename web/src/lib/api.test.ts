import { afterEach, describe, expect, it, vi } from "vitest"
import { buscarDashboard } from "./api"

afterEach(() => vi.unstubAllGlobals())

describe("buscarDashboard", () => {
  it("faz GET simples, sem headers", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ avisos: [] }) })
    vi.stubGlobal("fetch", fetchMock)
    await buscarDashboard()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toMatch(/\/api\/dashboard$/)
    expect(init).toBeUndefined()
  })
  it("lança o detail do 503", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false, status: 503, json: async () => ({ detail: "Visão geral indisponível." }),
    }))
    await expect(buscarDashboard()).rejects.toThrow("Visão geral indisponível.")
  })
  it("usa mensagem padrão se o corpo não é JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false, status: 500, json: async () => { throw new Error("x") },
    }))
    await expect(buscarDashboard()).rejects.toThrow("A API respondeu 500.")
  })
})
