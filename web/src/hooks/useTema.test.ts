import { act, renderHook } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { useTema } from "./useTema"

function simularSistema(escuro: boolean) {
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: escuro && q.includes("dark"), media: q }))
}

beforeEach(() => {
  localStorage.clear()
  document.documentElement.classList.remove("dark")
})
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe("useTema", () => {
  it("segue o sistema quando não há preferência salva", () => {
    simularSistema(true)
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("escuro")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
  })
  it("alterna, aplica a classe dark e persiste", () => {
    simularSistema(false)
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("claro")
    act(() => result.current.alternar())
    expect(result.current.tema).toBe("escuro")
    expect(document.documentElement.classList.contains("dark")).toBe(true)
    expect(localStorage.getItem("piloto-web-tema")).toBe("escuro")
    act(() => result.current.alternar())
    expect(document.documentElement.classList.contains("dark")).toBe(false)
    expect(localStorage.getItem("piloto-web-tema")).toBe("claro")
  })
  it("a preferência salva vence o sistema", () => {
    simularSistema(true)
    localStorage.setItem("piloto-web-tema", "claro")
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("claro")
  })
  it("armazenamento bloqueado (getItem e setItem lançam) não derruba o hook", () => {
    simularSistema(true)
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("bloqueado") })
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("cota cheia") })
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("escuro")
    act(() => result.current.alternar())
    expect(result.current.tema).toBe("claro")
    expect(document.documentElement.classList.contains("dark")).toBe(false)
  })
  it("sem matchMedia cai em claro e ainda alterna", () => {
    vi.stubGlobal("matchMedia", undefined)
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("claro")
    act(() => result.current.alternar())
    expect(result.current.tema).toBe("escuro")
  })
  it("matchMedia que lança também cai em claro", () => {
    vi.stubGlobal("matchMedia", () => { throw new Error("indisponível") })
    const { result } = renderHook(() => useTema())
    expect(result.current.tema).toBe("claro")
  })
})
