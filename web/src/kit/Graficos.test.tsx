import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { GraficoBarras } from "./GraficoBarras"
import { GraficoDispersao } from "./GraficoDispersao"
import { GraficoLinha } from "./GraficoLinha"
import { GraficoPizza } from "./GraficoPizza"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

// Pede menos movimento: sem animação o SVG final aparece já no primeiro render.
const semAnimacao = () =>
  vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))

const dados = [
  { mes: "Jan", receitas: 100, despesas: 40 },
  { mes: "Fev", receitas: 120, despesas: 60 },
  { mes: "Mar", receitas: 90, despesas: 70 },
]
const series = [{ chave: "receitas", nome: "Receitas" }, { chave: "despesas", nome: "Despesas" }]

describe("gráficos genéricos do kit", () => {
  it("barras: uma barra por categoria e por série, com rótulo acessível", () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="Receitas e despesas" dados={dados} categoria="mes" series={series} />)
    expect(screen.getByRole("img", { name: "Receitas e despesas" })).toBeInTheDocument()
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(6)
  })
  it("linha: uma linha por série", () => {
    semAnimacao()
    const { container } = render(<GraficoLinha rotulo="Evolução" dados={dados} categoria="mes" series={series} />)
    expect(container.querySelectorAll(".recharts-line").length).toBe(2)
  })
  it("linha: ponto isolado só aparece com pontos ligado", () => {
    semAnimacao()
    const isolado = [{ mes: "a", v: null }, { mes: "b", v: 100 }, { mes: "c", v: null }]
    const sem = render(<GraficoLinha rotulo="x" dados={isolado} categoria="mes" series={[{ chave: "v", nome: "V" }]} />)
    expect(sem.container.querySelectorAll(".recharts-dot").length).toBe(0)
    sem.unmount()
    const com = render(<GraficoLinha rotulo="x" dados={isolado} categoria="mes" series={[{ chave: "v", nome: "V", pontos: true }]} />)
    expect(com.container.querySelectorAll(".recharts-dot").length).toBe(1)
  })
  it("pizza: uma fatia por item", () => {
    semAnimacao()
    const { container } = render(
      <GraficoPizza rotulo="Classes" dados={[{ nome: "A", valor: 60 }, { nome: "B", valor: 40, cor: "#123456" }]} />,
    )
    expect(container.querySelectorAll(".recharts-pie-sector").length).toBe(2)
  })
  it("dispersão: um ponto por par", () => {
    semAnimacao()
    const { container } = render(
      <GraficoDispersao rotulo="Risco x retorno" rotuloX="Risco" rotuloY="Retorno"
                        pontos={[{ x: 1, y: 2 }, { x: 2, y: 3 }, { x: 3, y: 1 }]} />,
    )
    expect(container.querySelectorAll(".recharts-scatter-symbol").length).toBe(3)
  })
  it("sem dados, todos dizem que não há dados", () => {
    render(<GraficoBarras rotulo="a" dados={[]} categoria="mes" series={series} />)
    render(<GraficoLinha rotulo="b" dados={[]} categoria="mes" series={series} />)
    render(<GraficoPizza rotulo="c" dados={[]} />)
    render(<GraficoDispersao rotulo="d" pontos={[]} rotuloX="x" rotuloY="y" />)
    expect(screen.getAllByText("Sem dados para mostrar.")).toHaveLength(4)
  })
})
