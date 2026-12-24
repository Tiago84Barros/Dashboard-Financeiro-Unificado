import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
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
    await expect(buscarDashboard()).rejects.toThrow(`Não foi possível falar com a API do app4 (${window.location.host}). Ela está rodando?`)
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
    await expect(postarJson("/api/chat/x")).rejects.toThrow(/API do app4/)
    expect(await postarJson("/api/chat/x")).toEqual({ a: 1 })
  })
})

describe("sessão", () => {
  const resposta = (status: number, corpo: unknown) => ({ ok: status < 400, status, json: async () => corpo })
  const carregar = async () => { vi.resetModules(); return import("./api") }

  it("entrar manda e-mail e senha em JSON, sem token, para a mesma origem", async () => {
    const fetchMock = vi.fn().mockResolvedValue(resposta(200, { logado: true, nome: "TITULAR TESTE" }))
    vi.stubGlobal("fetch", fetchMock)
    const { entrar } = await carregar()
    expect(await entrar("titular@exemplo.test", "senha-sintetica")).toEqual({ logado: true, nome: "TITULAR TESTE" })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(`${window.location.origin}/api/sessao/entrar`)
    expect(init.headers).toEqual({ "Content-Type": "application/json" })
    expect(JSON.parse(init.body)).toEqual({ email: "titular@exemplo.test", senha: "senha-sintetica" })
  })

  it("senha errada (401 do entrar) vira a mensagem e não avisa sessão expirada", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(resposta(401, { detail: "Credenciais inválidas ou acesso temporariamente bloqueado." })))
    const aviso = vi.fn()
    window.addEventListener("app4:sessao-expirou", aviso)
    const { entrar } = await carregar()
    await expect(entrar("x@exemplo.test", "y")).rejects.toThrow("Credenciais inválidas ou acesso temporariamente bloqueado.")
    window.removeEventListener("app4:sessao-expirou", aviso)
    expect(aviso).not.toHaveBeenCalled()
  })

  it("401 de outra rota avisa que a sessão expirou", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(resposta(401, { detail: "Entre de novo para continuar." })))
    const aviso = vi.fn()
    window.addEventListener("app4:sessao-expirou", aviso)
    const { buscarDashboard } = await carregar()
    await expect(buscarDashboard()).rejects.toThrow("Entre de novo para continuar.")
    window.removeEventListener("app4:sessao-expirou", aviso)
    expect(aviso).toHaveBeenCalledTimes(1)
  })

  it("sair usa o token e esquece o token guardado", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(resposta(200, { cabecalho: "X-App4-Token", token: "t1" }))
      .mockResolvedValueOnce(resposta(200, { logado: false, nome: null }))
      .mockResolvedValueOnce(resposta(200, { cabecalho: "X-App4-Token", token: "t2" }))
      .mockResolvedValueOnce(resposta(200, { ok: true }))
    vi.stubGlobal("fetch", fetchMock)
    const { sair, postarJson } = await carregar()
    expect(await sair()).toEqual({ logado: false, nome: null })
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/api\/sessao\/sair$/)
    expect(fetchMock.mock.calls[1][1].headers["X-App4-Token"]).toBe("t1")
    await postarJson("/api/chat/x")
    expect(fetchMock.mock.calls[2][0]).toMatch(/\/api\/chat\/token$/)
    expect(fetchMock.mock.calls[3][1].headers["X-App4-Token"]).toBe("t2")
  })
})

describe("serviço reiniciando (502 do túnel)", () => {
  // Enquanto a API reinicia, quem responde é o túnel: 502 com página HTML.
  const doTunel = () => new Response("<html>Bad gateway</html>", { status: 502 })
  const carregar = async () => { vi.resetModules(); return import("./api") }
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers() })

  it("a leitura espera e tenta de novo até o serviço voltar", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(doTunel()).mockResolvedValueOnce(doTunel())
      .mockResolvedValueOnce(new Response('{"x":1}'))
    vi.stubGlobal("fetch", fetchMock)
    const pedido = buscarJson("/api/x")
    await vi.advanceTimersByTimeAsync(0)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(10_000)
    expect(await pedido).toEqual({ x: 1 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it("aguenta um reinício de 40 segundos e desiste antes de 1 minuto, com mensagem clara", async () => {
    const fetchMock = vi.fn(async () => doTunel())
    vi.stubGlobal("fetch", fetchMock)
    const fim = vi.fn()
    void buscarJson("/api/x").catch((e: Error) => fim(e.message))
    await vi.advanceTimersByTimeAsync(40_000)
    expect(fim).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(20_000)
    expect(fim).toHaveBeenCalledWith("O serviço está fora do ar ou reiniciando. Tente de novo em instantes.")
    const total = fetchMock.mock.calls.length
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fetchMock).toHaveBeenCalledTimes(total)
  })

  it("erro da própria API (503) aparece na hora, sem nova tentativa", async () => {
    const fetchMock = vi.fn(async () => new Response('{"detail":"Fonte fora."}', { status: 503 }))
    vi.stubGlobal("fetch", fetchMock)
    await expect(buscarJson("/api/x")).rejects.toThrow("Fonte fora.")
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it("a escrita nunca é repetida sozinha: pode já ter sido gravada", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response('{"cabecalho":"X-App4-Token","token":"t1"}'))
      .mockImplementation(async () => doTunel())
    vi.stubGlobal("fetch", fetchMock)
    const { postarJson } = await carregar()
    const fim = vi.fn()
    void postarJson("/api/x").catch((e: Error) => fim(e.message))
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fim).toHaveBeenCalledWith("O serviço reiniciou no meio do pedido. Confira se ele foi feito antes de repetir.")
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it("entrar durante o reinício mostra a mensagem clara, sem repetir", async () => {
    const fetchMock = vi.fn(async () => doTunel())
    vi.stubGlobal("fetch", fetchMock)
    const { entrar } = await carregar()
    await expect(entrar("titular@exemplo.test", "senha-sintetica")).rejects.toThrow("O serviço está fora do ar ou reiniciando.")
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})

describe("conta demorada (202: a API segue calculando)", () => {
  // O túnel corta um pedido perto de 125 s. A API devolve 202 antes disso e a tela pergunta de novo.
  const andando = () => new Response('{"em_andamento":true}', { status: 202 })
  const token = () => new Response('{"cabecalho":"X-App4-Token","token":"t1"}')
  const carregar = async () => { vi.resetModules(); return import("./api") }
  beforeEach(() => { vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers() })

  it("a leitura repete o mesmo pedido até a conta terminar, mesmo com o serviço caindo no meio", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(andando())
      .mockResolvedValueOnce(new Response("<html/>", { status: 502 }))
      .mockResolvedValueOnce(andando())
      .mockResolvedValueOnce(new Response('{"x":1}'))
    vi.stubGlobal("fetch", fetchMock)
    const pedido = buscarJson("/api/x?acompanhamento=a")
    await vi.advanceTimersByTimeAsync(10_000)
    expect(await pedido).toEqual({ x: 1 })
    expect(fetchMock).toHaveBeenCalledTimes(4)
    expect(new Set(fetchMock.mock.calls.map(([url]) => url)).size).toBe(1)
  })

  it("a escrita repete com o mesmo corpo enquanto a API diz que segue calculando", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(token())
      .mockResolvedValueOnce(andando()).mockResolvedValueOnce(new Response('{"x":1}'))
    vi.stubGlobal("fetch", fetchMock)
    const { postarJson } = await carregar()
    const pedido = postarJson("/api/x", { acompanhamento: "a" })
    await vi.advanceTimersByTimeAsync(10_000)
    expect(await pedido).toEqual({ x: 1 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchMock.mock.calls[2][1].body).toBe(fetchMock.mock.calls[1][1].body)
  })

  it.each([403, 502])("depois do 202, um %i não reenvia a escrita: a IA paga rodaria de novo", async (status) => {
    const fetchMock = vi.fn().mockResolvedValueOnce(token())
      .mockResolvedValueOnce(andando())
      .mockImplementation(async () => new Response("{}", { status }))
    vi.stubGlobal("fetch", fetchMock)
    const { postarJson } = await carregar()
    const fim = vi.fn()
    void postarJson("/api/x").catch((e: Error) => fim(e.message))
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fim).toHaveBeenCalledWith("O serviço reiniciou no meio do pedido. Confira se ele foi feito antes de repetir.")
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it("não pergunta para sempre: desiste com mensagem clara", async () => {
    const fetchMock = vi.fn(async () => andando())
    vi.stubGlobal("fetch", fetchMock)
    const fim = vi.fn()
    void buscarJson("/api/x").catch((e: Error) => fim(e.message))
    await vi.advanceTimersByTimeAsync(120_000)
    expect(fim).toHaveBeenCalledWith("A conta não terminou no tempo esperado. Tente de novo em instantes.")
    const total = fetchMock.mock.calls.length
    await vi.advanceTimersByTimeAsync(60_000)
    expect(fetchMock).toHaveBeenCalledTimes(total)
  })

  it("524 vira mensagem legível; na escrita, pede para conferir antes de repetir", async () => {
    const corte = async () => new Response("<html/>", { status: 524 })
    vi.stubGlobal("fetch", vi.fn(corte))
    await expect(buscarJson("/api/x")).rejects.toThrow("A resposta demorou mais do que o limite da conexão. Tente de novo em instantes.")
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(token()).mockImplementation(corte))
    const { postarJson } = await carregar()
    await expect(postarJson("/api/x")).rejects.toThrow("A resposta demorou mais do que o limite da conexão. Confira se o pedido foi feito antes de repetir.")
  })
})
