import { act, renderHook, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { useDados } from "./useDados"

describe("useDados", () => {
  it("começa carregando e vira ok com os dados", async () => {
    const buscar = vi.fn().mockResolvedValue({ x: 1 })
    const { result } = renderHook(() => useDados(buscar))
    expect(result.current.estado.tipo).toBe("carregando")
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: { x: 1 } }))
  })
  it("falha vira erro com a mensagem", async () => {
    const buscar = vi.fn().mockRejectedValue(new Error("Fonte fora do ar."))
    const { result } = renderHook(() => useDados(buscar))
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "erro", mensagem: "Fonte fora do ar." }))
  })
  it("recarregar busca de novo", async () => {
    const buscar = vi.fn().mockRejectedValueOnce(new Error("x")).mockResolvedValueOnce("ok")
    const { result } = renderHook(() => useDados(buscar))
    await waitFor(() => expect(result.current.estado.tipo).toBe("erro"))
    act(() => result.current.recarregar())
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: "ok" }))
    expect(buscar).toHaveBeenCalledTimes(2)
  })
  it("lambda inline que muda a cada render não refaz a busca", async () => {
    const chamadas = vi.fn()
    const { result, rerender } = renderHook(() => useDados(() => { chamadas(); return Promise.resolve("x") }))
    await waitFor(() => expect(result.current.estado.tipo).toBe("ok"))
    rerender()
    rerender()
    await act(async () => { await Promise.resolve() })
    expect(chamadas).toHaveBeenCalledTimes(1)
  })
  it("mudar a chave busca de novo, volta a carregando e usa a busca mais recente", async () => {
    const { result, rerender } = renderHook(({ ano }) => useDados(() => Promise.resolve(`ano ${ano}`), String(ano)),
                                            { initialProps: { ano: 2025 } })
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: "ano 2025" }))
    rerender({ ano: 2026 })
    expect(result.current.estado.tipo).toBe("carregando")
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: "ano 2026" }))
  })
  it("descarta a resposta atrasada de uma chave antiga", async () => {
    let resolverAntiga!: (v: string) => void
    const { result, rerender } = renderHook(
      ({ k }) => useDados(() => (k === "a" ? new Promise<string>((r) => { resolverAntiga = r }) : Promise.resolve("b")), k),
      { initialProps: { k: "a" } },
    )
    rerender({ k: "b" })
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: "b" }))
    await act(async () => { resolverAntiga("a") })
    expect(result.current.estado).toEqual({ tipo: "ok", dados: "b" })
  })
})
