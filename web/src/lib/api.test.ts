import { afterEach, describe, expect, it, vi } from "vitest"
import { buscarDashboard, buscarJson } from "./api"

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
  it("API desligada vira mensagem legível em português", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")))
    await expect(buscarDashboard()).rejects.toThrow(/Não foi possível falar com a API local \(127\.0\.0\.1:8000\)\. Ela está rodando\?/)
  })
  it("detail que não é texto (422 do FastAPI) cai na mensagem padrão", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false, status: 422, json: async () => ({ detail: [{ loc: ["query"], msg: "x" }] }),
    }))
    await expect(buscarDashboard()).rejects.toThrow("A API respondeu 422.")
  })
})

describe("buscarJson", () => {
  it("busca o caminho pedido e devolve o JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ x: 1 }) })
    vi.stubGlobal("fetch", fetchMock)
    expect(await buscarJson<{ x: number }>("/api/qualquer")).toEqual({ x: 1 })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toMatch(/\/api\/qualquer$/)
    expect(init).toBeUndefined()
  })
})
