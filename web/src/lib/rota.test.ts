import { act, renderHook, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"
import { lerHash, montarHash, useRota } from "./rota"

describe("lerHash / montarHash", () => {
  it("hash vazia não tem tela nem parâmetros", () => {
    const r = lerHash("")
    expect(r.tela).toBe("")
    expect([...r.params]).toEqual([])
  })
  it("lê tela e parâmetros", () => {
    const r = lerHash("#/controle?ano=2025&q=a%20b")
    expect(r.tela).toBe("controle")
    expect(r.params.get("ano")).toBe("2025")
    expect(r.params.get("q")).toBe("a b")
  })
  it("monta com e sem parâmetros", () => {
    expect(montarHash("fiis")).toBe("#/fiis")
    expect(montarHash("fiis", new URLSearchParams({ ano: "2025" }))).toBe("#/fiis?ano=2025")
  })
})

describe("useRota", () => {
  beforeEach(() => { window.location.hash = "" })

  it("acompanha a hash do navegador", async () => {
    const { result } = renderHook(() => useRota())
    act(() => { window.location.hash = "#/fiis?ano=2025" })
    await waitFor(() => expect(result.current.tela).toBe("fiis"))
    expect(result.current.params.get("ano")).toBe("2025")
  })

  it("ir troca a tela e descarta os parâmetros da anterior", async () => {
    window.location.hash = "#/fiis?ano=2025"
    const { result } = renderHook(() => useRota())
    act(() => result.current.ir("investimentos"))
    await waitFor(() => expect(result.current.tela).toBe("investimentos"))
    expect(result.current.params.has("ano")).toBe(false)
  })

  it("mudarParams mescla, mantém a tela e remove com null", async () => {
    window.location.hash = "#/fiis?a=1"
    const { result } = renderHook(() => useRota())
    act(() => result.current.mudarParams({ b: "2", a: null }))
    await waitFor(() => expect(result.current.params.get("b")).toBe("2"))
    expect(result.current.tela).toBe("fiis")
    expect(result.current.params.has("a")).toBe(false)
  })
})
