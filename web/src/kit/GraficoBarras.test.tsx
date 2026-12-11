import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { GraficoBarras } from "./GraficoBarras"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))

const dados = [{ mes: "Jan", total: 10 }, { mes: "Fev", total: 30 }]
const series = [{ chave: "total", nome: "Total" }]

describe("GraficoBarras com referência", () => {
  it("desenha a linha tracejada com o rótulo", () => {
    const { container } = render(<GraficoBarras rotulo="Barras" dados={dados} categoria="mes" series={series}
                                                referencia={{ valor: 20, rotulo: "Média R$ 20/mês" }} />)
    expect(screen.getByText("Média R$ 20/mês")).toBeInTheDocument()
    expect(container.querySelector(".recharts-reference-line")).not.toBeNull()
  })
  it("sem referência não há linha", () => {
    const { container } = render(<GraficoBarras rotulo="Barras" dados={dados} categoria="mes" series={series} />)
    expect(container.querySelector(".recharts-reference-line")).toBeNull()
  })
})
