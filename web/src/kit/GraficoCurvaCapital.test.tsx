import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { GraficoCurvaCapital, type PontoCurva, type SerieCurva } from "./GraficoCurvaCapital"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const series: SerieCurva[] = [
  { nome: "Série A", cor: "#4C78A8", traco: "solid", largura: 3, visivel: true },
  { nome: "Série B", cor: "#E45756", traco: "dash", largura: 2, visivel: true },
  { nome: "Série C", cor: "#9CA3AF", traco: "dot", largura: 2, visivel: false },
]
const pontos: PontoCurva[] = [
  { data: "2020-01-31", valores: { "Série A": 1, "Série B": 1, "Série C": 1 } },
  { data: "2020-12-31", valores: { "Série A": 1.25, "Série B": 1.1, "Série C": null } },
]

describe("GraficoCurvaCapital", () => {
  it("legenda nasce do visivel e desenha só as séries ligadas, com o traço de cada uma", () => {
    const { container } = render(<GraficoCurvaCapital rotulo="Curva" series={series} pontos={pontos} />)
    expect(screen.getByRole("group", { name: "Curva — legenda" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Série A" })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByRole("button", { name: "Série C" })).toHaveAttribute("aria-pressed", "false")
    const linhas = container.querySelectorAll(".recharts-line-curve")
    expect(linhas.length).toBe(2)
    expect(linhas[0].getAttribute("stroke-width")).toBe("3")
    expect(linhas[1].getAttribute("stroke-dasharray")).toBe("7 4")
  })
  it("clicar na legenda liga e desliga a série", () => {
    const { container } = render(<GraficoCurvaCapital rotulo="Curva" series={series} pontos={pontos} />)
    const c = screen.getByRole("button", { name: "Série C" })
    fireEvent.click(c)
    expect(c).toHaveAttribute("aria-pressed", "true")
    expect(container.querySelectorAll(".recharts-line-curve").length).toBe(3)
    fireEvent.click(screen.getByRole("button", { name: "Série A" }))
    expect(container.querySelectorAll(".recharts-line-curve").length).toBe(2)
  })
  it("eixo Y traz o rótulo do capital", () => {
    render(<GraficoCurvaCapital rotulo="Curva" series={series} pontos={pontos} rotuloEixo="Capital (1 = valor inicial)" />)
    expect(screen.getByText("Capital (1 = valor inicial)")).toBeInTheDocument()
  })
  it("sem pontos, diz que não há dados", () => {
    render(<GraficoCurvaCapital rotulo="Curva" series={series} pontos={[]} />)
    expect(screen.getByText("Sem dados para mostrar.")).toBeInTheDocument()
  })
})
