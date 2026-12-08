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
})
