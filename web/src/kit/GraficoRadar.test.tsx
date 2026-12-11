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
  it("escala até 100 desenha 50/100 no mesmo raio de 5/10", () => {
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
    const poligono = (el: HTMLElement) => el.querySelector(".recharts-radar-polygon path")?.getAttribute("d")
    const dez = render(<GraficoRadar rotulo="Radar 10" eixos={["A", "B", "C"].map((r) => ({ rotulo: r, nota: 5 }))} />)
    const d10 = poligono(dez.container)
    dez.unmount()
    const cem = render(<GraficoRadar rotulo="Radar 100" eixos={["A", "B", "C"].map((r) => ({ rotulo: r, nota: 50 }))} maximo={100} />)
    expect(d10).toBeTruthy()
    expect(poligono(cem.container)).toBe(d10)
  })
  it("sem eixos mostra aviso", () => {
    render(<GraficoRadar rotulo="Radar" eixos={[]} />)
    expect(screen.getByText("Sem dados para mostrar.")).toBeInTheDocument()
  })
})
