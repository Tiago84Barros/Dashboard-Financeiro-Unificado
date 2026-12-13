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

describe("postarJson", () => {
  const TOKEN = { cabecalho: "X-App4-Token", token: "t1" }
  const ok = (corpo: unknown) => ({ ok: true, status: 200, json: async () => corpo })
  // O token fica guardado no módulo: cada caso parte de um módulo novo.
  const carregar = async () => { vi.resetModules(); return import("./api") }

  it("busca o token uma vez e o manda no cabeçalho do POST", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(ok(TOKEN))
      .mockResolvedValueOnce(ok({ a: 1 }))
      .mockResolvedValueOnce(ok({ b: 2 }))
    vi.stubGlobal("fetch", fetchMock)
    const { postarJson } = await carregar()
    expect(await postarJson("/api/chat/x", { pergunta: "oi" })).toEqual({ a: 1 })
    expect(await postarJson("/api/chat/y")).toEqual({ b: 2 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/api\/chat\/token$/)
    expect(fetchMock.mock.calls[0][1]).toBeUndefined()
    const [url, init] = fetchMock.mock.calls[1]
    expect(url).toMatch(/\/api\/chat\/x$/)
    expect(init.method).toBe("POST")
    expect(init.headers).toEqual({ "Content-Type": "application/json", "X-App4-Token": "t1" })
    expect(JSON.parse(init.body)).toEqual({ pergunta: "oi" })
    expect(JSON.parse(fetchMock.mock.calls[2][1].body)).toEqual({})
  })

  it("403 renova o token uma vez (a API reiniciou) e tenta de novo", async () => {
    const recusado = { ok: false, status: 403, json: async () => ({ detail: "Pedido recusado." }) }
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(ok(TOKEN))
      .mockResolvedValueOnce(recusado)
      .mockResolvedValueOnce(ok({ ...TOKEN, token: "t2" }))
      .mockResolvedValueOnce(ok({ ok: true }))
    vi.stubGlobal("fetch", fetchMock)
    const { postarJson } = await carregar()
    expect(await postarJson("/api/chat/x")).toEqual({ ok: true })
    expect(fetchMock.mock.calls[3][1].headers["X-App4-Token"]).toBe("t2")
  })

  it("403 de novo vira o detail, sem laço", async () => {
    const recusado = { ok: false, status: 403, json: async () => ({ detail: "Pedido recusado." }) }
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(ok(TOKEN)).mockResolvedValueOnce(recusado)
      .mockResolvedValueOnce(ok(TOKEN)).mockResolvedValueOnce(recusado)
    vi.stubGlobal("fetch", fetchMock)
    const { postarJson } = await carregar()
    await expect(postarJson("/api/chat/x")).rejects.toThrow("Pedido recusado.")
    expect(fetchMock).toHaveBeenCalledTimes(4)
  })

  it("falha ao buscar o token não fica guardada", async () => {
    const fetchMock = vi.fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(ok(TOKEN)).mockResolvedValueOnce(ok({ a: 1 }))
    vi.stubGlobal("fetch", fetchMock)
    const { postarJson } = await carregar()
    await expect(postarJson("/api/chat/x")).rejects.toThrow(/API local/)
    expect(await postarJson("/api/chat/x")).toEqual({ a: 1 })
  })
})
