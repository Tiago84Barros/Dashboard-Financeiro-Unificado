import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { GraficoBarras } from "./GraficoBarras"
import { GraficoDispersao, TooltipDispersao } from "./GraficoDispersao"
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
  it("linha: larguraEixo abre espaço para o rótulo longo do eixo de valores", () => {
    semAnimacao()
    const inicio = (largura?: number) => {
      const { container, unmount } = render(
        <GraficoLinha rotulo="x" dados={[{ mes: "a", v: 120000 }, { mes: "b", v: 0 }]} categoria="mes"
                      series={[{ chave: "v", nome: "V" }]} larguraEixo={largura} />)
      const x = Number(container.querySelector(".recharts-yAxis line")?.getAttribute("x2"))
      unmount()
      return x
    }
    expect(inicio(84) - inicio()).toBe(24)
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
  it("linha: série com area vira .recharts-area e as outras seguem linha", () => {
    semAnimacao()
    const { container } = render(
      <GraficoLinha rotulo="Risco" dados={dados} categoria="mes"
                    series={[{ chave: "receitas", nome: "Receitas", area: true }, { chave: "despesas", nome: "Despesas" }]} />,
    )
    expect(container.querySelectorAll(".recharts-area").length).toBe(1)
    expect(container.querySelectorAll(".recharts-line").length).toBe(1)
  })
  it("barras: sinal sem empilhado não quebra", () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="s" dados={dados} categoria="mes" series={series} sinal />)
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(6)
  })
  it("barras: sinal com empilhado desenha uma barra por série e categoria", () => {
    semAnimacao()
    const neg = [{ mes: "Jan", a: 10, b: -5 }, { mes: "Fev", a: -2, b: 4 }]
    const { container } = render(
      <GraficoBarras rotulo="s" dados={neg} categoria="mes" empilhado sinal
                     series={[{ chave: "a", nome: "A" }, { chave: "b", nome: "B" }]} />,
    )
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(4)
  })
  it("barras: extrasTooltip mostra a linha extra na dica", async () => {
    semAnimacao()
    const comExtra = [{ mes: "Jan", a: 10, total: 7 }, { mes: "Fev", a: 4, total: 3 }]
    const { container } = render(
      <GraficoBarras rotulo="s" dados={comExtra} categoria="mes" series={[{ chave: "a", nome: "A" }]}
                     extrasTooltip={[{ chave: "total", nome: "Total" }]} formatar={(v) => `n${v}`} />,
    )
    const alvo = container.querySelector(".recharts-wrapper") as HTMLElement
    // jsdom devolve caixa vazia: sem isto o Recharts não converte o mouse em ponto do gráfico.
    alvo.getBoundingClientRect = () => ({ left: 0, top: 0, width: 640, height: 300, right: 640, bottom: 300, x: 0, y: 0, toJSON: () => ({}) })
    fireEvent.mouseMove(alvo, { clientX: 150, clientY: 100 })
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Total: n7")
  })
  it("pizza: uma fatia por item", () => {
    semAnimacao()
    const { container } = render(
      <GraficoPizza rotulo="Classes" dados={[{ nome: "A", valor: 60 }, { nome: "B", valor: 40, cor: "#123456" }]} />,
    )
    expect(container.querySelectorAll(".recharts-pie-sector").length).toBe(2)
  })
  it("pizza: percentual dentro da fatia e legenda ao lado com o mesmo número", () => {
    semAnimacao()
    const { container } = render(
      <GraficoPizza rotulo="Classes" dados={[{ nome: "A", valor: 60 }, { nome: "B", valor: 37 }, { nome: "C", valor: 3 }]} />,
    )
    const rotulos = [...container.querySelectorAll(".rotulo-pizza")].map((t) => t.textContent)
    expect(rotulos).toHaveLength(2)
    expect(rotulos[0]).toMatch(/^60[,.]0%$/)
    expect(rotulos[1]).toMatch(/^37[,.]0%$/)
    const legenda = screen.getByRole("list", { name: "Legenda: Classes" })
    expect(legenda.querySelector(".recharts-legend-wrapper")).toBeNull()
    expect(container.querySelector(".recharts-legend-wrapper")).toBeNull()
    expect(screen.getByTestId("fatia-A").textContent).toContain(rotulos[0])
    // Fatia de 3%: sem número dentro (não cabe), mas continua na legenda.
    expect(screen.getByTestId("fatia-C").textContent).toMatch(/3[,.]0%/)
  })
  it("dispersão: um ponto por par", () => {
    semAnimacao()
    const { container } = render(
      <GraficoDispersao rotulo="Risco x retorno" rotuloX="Risco" rotuloY="Retorno"
                        pontos={[{ x: 1, y: 2 }, { x: 2, y: 3 }, { x: 3, y: 1 }]} />,
    )
    expect(container.querySelectorAll(".recharts-scatter-symbol").length).toBe(3)
  })
  it("dispersão com grupo: uma série e uma legenda por grupo", () => {
    semAnimacao()
    const { container } = render(
      <GraficoDispersao rotulo="Score x cobertura" rotuloX="Cobertura" rotuloY="Score" rotuloGrupo="Setor"
                        pontos={[{ x: 1, y: 2, nome: "USAA", grupo: "Tecnologia", tamanho: 0.5 },
                                 { x: 2, y: 3, nome: "USBB", grupo: "Saúde", tamanho: 0.3 },
                                 { x: 3, y: 1, nome: "USCC", grupo: "Tecnologia", tamanho: 0.2 }]} />,
    )
    expect(container.querySelectorAll(".recharts-scatter-symbol").length).toBe(3)
    expect(container.querySelectorAll(".recharts-scatter").length).toBe(2)
    const legenda = [...container.querySelectorAll(".recharts-legend-item-text")].map((e) => e.textContent)
    expect(legenda).toEqual(["Tecnologia", "Saúde"])
  })
  it("dica da dispersão diz qual ativo é o ponto, com grupo e tamanho", () => {
    render(
      <TooltipDispersao active rotuloX="Cobertura" rotuloY="Score" rotuloGrupo="Setor" rotuloTamanho="Peso"
                        formatar={(v) => String(v)} formatarTamanho={(v) => `${(v ?? 0) * 100}%`}
                        payload={[{ payload: { x: 90, y: 75, nome: "USAA", grupo: "Tecnologia", tamanho: 0.25 } }]} />,
    )
    const dica = screen.getByRole("tooltip")
    expect(dica).toHaveTextContent("USAA")
    expect(dica).toHaveTextContent("Cobertura: 90")
    expect(dica).toHaveTextContent("Score: 75")
    expect(dica).toHaveTextContent("Setor: Tecnologia")
    expect(dica).toHaveTextContent("Peso: 25%")
  })
  it("sem dados, todos dizem que não há dados", () => {
    render(<GraficoBarras rotulo="a" dados={[]} categoria="mes" series={series} />)
    render(<GraficoLinha rotulo="b" dados={[]} categoria="mes" series={series} />)
    render(<GraficoPizza rotulo="c" dados={[]} />)
    render(<GraficoDispersao rotulo="d" pontos={[]} rotuloX="x" rotuloY="y" />)
    expect(screen.getAllByText("Sem dados para mostrar.")).toHaveLength(4)
  })
})
