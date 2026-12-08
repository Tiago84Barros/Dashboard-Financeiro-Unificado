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
  it("descarta o resultado de uma busca antiga ao desmontar", async () => {
    const erro = vi.spyOn(console, "error").mockImplementation(() => {})
    const aviso = vi.spyOn(console, "warn").mockImplementation(() => {})
    let resolver!: (v: string) => void
    const buscar = vi.fn(() => new Promise<string>((r) => { resolver = r }))
    const { result, unmount } = renderHook(() => useDados(buscar))
    expect(result.current.estado.tipo).toBe("carregando")
    unmount()
    await act(async () => { resolver("tarde demais") })
    expect(erro).not.toHaveBeenCalled()
    expect(aviso).not.toHaveBeenCalled()
    expect(result.current.estado).toEqual({ tipo: "carregando" })
    erro.mockRestore()
    aviso.mockRestore()
  })
  it("descarta a busca antiga quando a função de busca muda", async () => {
    let resolverAntiga!: (v: string) => void
    const antiga = () => new Promise<string>((r) => { resolverAntiga = r })
    const nova = () => Promise.resolve("nova")
    const { result, rerender } = renderHook(({ b }) => useDados(b), { initialProps: { b: antiga } })
    rerender({ b: nova })
    await waitFor(() => expect(result.current.estado).toEqual({ tipo: "ok", dados: "nova" }))
    await act(async () => { resolverAntiga("antiga") })
    expect(result.current.estado).toEqual({ tipo: "ok", dados: "nova" })
  })
})
