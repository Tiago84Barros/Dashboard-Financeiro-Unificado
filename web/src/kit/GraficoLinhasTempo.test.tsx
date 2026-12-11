import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { GraficoLinhasTempo, type MarcoTempo, type PontoTempo, type SerieTempo } from "./GraficoLinhasTempo"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const series: SerieTempo[] = [
  { nome: "Série A", cor: "#4C9BE8", visivel: true, final_texto: "+10,00%" },
  { nome: "Série B", cor: "#E84C9B", visivel: false, final_texto: "-5,00%" },
]
const pontos: PontoTempo[] = [
  { data: "2024-01-01", valores: { "Série A": 0, "Série B": 0 }, textos: { "Série A": "0,00%", "Série B": "0,00%" } },
  { data: "2024-06-01", valores: { "Série A": 5, "Série B": null }, textos: { "Série A": "+5,00%" } },
  { data: "2024-12-01", valores: { "Série A": 10, "Série B": -5 }, textos: { "Série A": "+10,00%", "Série B": "-5,00%" } },
]
const marcos: MarcoTempo[] = [
  { data: "2024-03-01", rotulo: "Marco 1", descricao: "Primeiro marco", tom: "alerta" },
  { data: "2024-11-01", rotulo: "Marco 2", descricao: "Segundo marco", tom: "info" },
]

describe("GraficoLinhasTempo", () => {
  it("legenda traz o texto final e o estado inicial vem de visivel", () => {
    render(<GraficoLinhasTempo rotulo="Teste" series={series} pontos={pontos} />)
    expect(screen.getByRole("group", { name: "Teste — legenda" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /Série A \+10,00%/ })).toHaveAttribute("aria-pressed", "true")
    expect(screen.getByRole("button", { name: /Série B -5,00%/ })).toHaveAttribute("aria-pressed", "false")
    expect(screen.getByRole("img", { name: "Teste" })).toBeInTheDocument()
  })
  it("clicar alterna a série e a linha", () => {
    const { container } = render(<GraficoLinhasTempo rotulo="Teste" series={series} pontos={pontos} />)
    expect(container.querySelectorAll(".recharts-line").length).toBe(1)
    const b = screen.getByRole("button", { name: /Série B/ })
    fireEvent.click(b)
    expect(b).toHaveAttribute("aria-pressed", "true")
    expect(container.querySelectorAll(".recharts-line").length).toBe(2)
    fireEvent.click(b)
    expect(b).toHaveAttribute("aria-pressed", "false")
    expect(container.querySelectorAll(".recharts-line").length).toBe(1)
  })
  it("com todas as séries ocultas o gráfico segue no lugar, sem linhas", () => {
    const { container } = render(<GraficoLinhasTempo rotulo="Teste" series={series} pontos={pontos} />)
    fireEvent.click(screen.getByRole("button", { name: /Série A/ }))
    expect(screen.getByRole("img", { name: "Teste" })).toBeInTheDocument()
    expect(container.querySelectorAll(".recharts-line").length).toBe(0)
  })
  it("marcos aparecem no SVG com a descrição em title", () => {
    render(<GraficoLinhasTempo rotulo="Teste" series={series} pontos={pontos} marcos={marcos} />)
    expect(screen.getByText("Marco 1")).toBeInTheDocument()
    expect(screen.getByText("Marco 2")).toBeInTheDocument()
    expect(screen.getByText("Segundo marco")).toBeInTheDocument()
  })
  it("sem pontos mostra aviso", () => {
    render(<GraficoLinhasTempo rotulo="Teste" series={series} pontos={[]} />)
    expect(screen.getByText("Sem dados para mostrar.")).toBeInTheDocument()
  })
})
