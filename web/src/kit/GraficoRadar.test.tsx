import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { GraficoRadar } from "./GraficoRadar"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

describe("GraficoRadar", () => {
  it("renderiza com rótulo acessível", () => {
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
    const eixos = [{ rotulo: "A", nota: 2 }, { rotulo: "B", nota: 5 }, { rotulo: "C", nota: 8 }]
    const { container } = render(<GraficoRadar rotulo="Radar de risco" eixos={eixos} />)
    expect(screen.getByRole("img", { name: "Radar de risco" })).toBeInTheDocument()
    expect(container.querySelector(".recharts-radar")).not.toBeNull()
  })
  it("sem eixos mostra aviso", () => {
    render(<GraficoRadar rotulo="Radar" eixos={[]} />)
    expect(screen.getByText("Sem dados para mostrar.")).toBeInTheDocument()
  })
})
