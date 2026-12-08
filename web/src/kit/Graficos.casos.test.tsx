import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { decimal, moeda } from "@/lib/format"
import { corCategoria } from "@/lib/tons"
import { GraficoBarras } from "./GraficoBarras"
import { GraficoDispersao } from "./GraficoDispersao"
import { GraficoLinha } from "./GraficoLinha"
import { GraficoPizza } from "./GraficoPizza"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

const matchMedia = (reduz: boolean) =>
  vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: reduz, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
const semAnimacao = () => matchMedia(true)
const comAnimacao = () => matchMedia(false)

// jsdom devolve caixa vazia: sem isto o Recharts não converte o mouse em ponto do gráfico.
function passarMouse(alvo: Element, raiz: HTMLElement) {
  const caixa = { left: 0, top: 0, width: 640, height: 300, right: 640, bottom: 300, x: 0, y: 0, toJSON: () => ({}) }
  raiz.querySelectorAll<HTMLElement>(".recharts-wrapper").forEach((w) => { w.getBoundingClientRect = () => caixa })
  fireEvent.mouseMove(alvo, { clientX: 150, clientY: 100 })
}

// O texto do DOM chega com espaço comum; moeda() usa espaço sem quebra (NBSP).
const esp = (t: string) => t.replace(/\s/g, " ")

const series = [{ chave: "receitas", nome: "Receitas" }, { chave: "despesas", nome: "Despesas" }]
const dados = [
  { mes: "Jan", receitas: 100, despesas: 40 },
  { mes: "Fev", receitas: 120, despesas: 60 },
  { mes: "Mar", receitas: 90, despesas: 70 },
]
// Fev sem receitas: a série tem um buraco no meio.
const dadosComNulo = [
  { mes: "Jan", receitas: 100, despesas: 40 },
  { mes: "Fev", receitas: null, despesas: 60 },
  { mes: "Mar", receitas: 90, despesas: 70 },
]

describe("valor nulo no meio da série", () => {
  it("barras: não quebra e não desenha barra para o nulo", () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="b" dados={dadosComNulo} categoria="mes" series={series} />)
    expect(screen.getByRole("img", { name: "b" })).toBeInTheDocument()
    // 3 categorias x 2 séries = 6, menos o nulo. (O Recharts também não desenha barra de altura zero,
    // então a contagem não separa nulo de zero: quem separa é o tooltip, no próximo teste.)
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(5)
    expect(container.innerHTML).not.toContain("NaN")
  })
  it("linha: não quebra, mantém as duas séries e deixa o buraco sem ligar os pontos", () => {
    semAnimacao()
    const { container } = render(<GraficoLinha rotulo="l" dados={dadosComNulo} categoria="mes" series={series} />)
    expect(container.querySelectorAll(".recharts-line").length).toBe(2)
    expect(container.innerHTML).not.toContain("NaN")
    const [receitas, despesas] = Array.from(container.querySelectorAll<SVGPathElement>(".recharts-line-curve"))
    // Receitas: dois trechos separados pelo buraco (dois "M"). Despesas: um trecho só.
    expect((receitas.getAttribute("d") ?? "").match(/M/g)).toHaveLength(2)
    expect((despesas.getAttribute("d") ?? "").match(/M/g)).toHaveLength(1)
  })
})

describe("nulo no tooltip", () => {
  it("barras: a série sem valor some do tooltip em vez de aparecer como zero", async () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="b" dados={dadosComNulo} categoria="mes" series={series} />)
    const caixa = { left: 0, top: 0, width: 640, height: 300, right: 640, bottom: 300, x: 0, y: 0, toJSON: () => ({}) }
    container.querySelector<HTMLElement>(".recharts-wrapper")!.getBoundingClientRect = () => caixa
    fireEvent.mouseMove(container.querySelector(".recharts-wrapper")!, { clientX: 320, clientY: 100 })
    const tip = await screen.findByRole("tooltip")
    expect(tip).toHaveTextContent("Fev")
    // O Recharts tira o nulo do tooltip; um nulo coagido a zero apareceria como "Receitas: R$ 0,00".
    expect(tip).not.toHaveTextContent("Receitas")
    expect(tip).toHaveTextContent("Despesas: " + esp(moeda(60)))
  })
})

describe("cores", () => {
  it("pizza: usa a cor da fatia quando existe e a paleta pelo índice nas demais", () => {
    semAnimacao()
    const { container } = render(
      <GraficoPizza rotulo="p" dados={[
        { nome: "A", valor: 50 },
        { nome: "B", valor: 30, cor: "#123456" },
        { nome: "C", valor: 20, cor: null },
      ]} />,
    )
    const fills = Array.from(container.querySelectorAll(".recharts-sector")).map((s) => s.getAttribute("fill"))
    expect(fills).toEqual([corCategoria(0), "#123456", corCategoria(2)])
  })
  it("barras: Serie.cor vence a paleta, e as outras séries usam a paleta pelo índice", () => {
    semAnimacao()
    const { container } = render(
      <GraficoBarras rotulo="b" dados={dados} categoria="mes"
                     series={[{ chave: "receitas", nome: "Receitas", cor: "#abcdef" }, { chave: "despesas", nome: "Despesas" }]} />,
    )
    const fills = (nome: string) =>
      Array.from(container.querySelectorAll(`.recharts-bar-rectangle path[name="${nome}"]`)).map((p) => p.getAttribute("fill"))
    expect(fills("Receitas")).toEqual(["#abcdef", "#abcdef", "#abcdef"])
    expect(fills("Despesas")).toEqual([corCategoria(1), corCategoria(1), corCategoria(1)])
  })
  it("barras: com empilhado as séries ficam uma sobre a outra na mesma coluna", () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="b" dados={dados} categoria="mes" series={series} empilhado />)
    const colunas = new Set(Array.from(container.querySelectorAll(".recharts-rectangle")).map((r) => r.getAttribute("x")))
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(6)
    expect(colunas.size).toBe(3)
  })
  it("barras: sem empilhado as séries ficam lado a lado", () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="b" dados={dados} categoria="mes" series={series} />)
    const colunas = new Set(Array.from(container.querySelectorAll(".recharts-rectangle")).map((r) => r.getAttribute("x")))
    expect(colunas.size).toBe(6)
  })
})

describe("formatação do tooltip", () => {
  it("barras: o formatar customizado chega ao tooltip", async () => {
    semAnimacao()
    const { container } = render(
      <GraficoBarras rotulo="b" dados={dados} categoria="mes" series={series} formatar={(v) => `FMT ${v}`} />,
    )
    passarMouse(container.querySelector(".recharts-wrapper")!, container)
    const tip = await screen.findByRole("tooltip")
    expect(tip).toHaveTextContent("Receitas: FMT 100")
    expect(tip).toHaveTextContent("Despesas: FMT 40")
  })
  it("barras: sem formatar, o tooltip usa moeda", async () => {
    semAnimacao()
    const { container } = render(<GraficoBarras rotulo="b" dados={dados} categoria="mes" series={series} />)
    passarMouse(container.querySelector(".recharts-wrapper")!, container)
    const tip = await screen.findByRole("tooltip")
    expect(moeda(100)).toContain("R$")
    expect(tip).toHaveTextContent(esp(`Receitas: ${moeda(100)}`))
  })
  it("linha: o formatar customizado chega ao tooltip", async () => {
    semAnimacao()
    const { container } = render(
      <GraficoLinha rotulo="l" dados={dados} categoria="mes" series={series} formatar={(v) => `FMT ${v}`} />,
    )
    passarMouse(container.querySelector(".recharts-wrapper")!, container)
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Receitas: FMT 100")
  })
  it("linha: sem formatar, o tooltip usa moeda", async () => {
    semAnimacao()
    const { container } = render(<GraficoLinha rotulo="l" dados={dados} categoria="mes" series={series} />)
    passarMouse(container.querySelector(".recharts-wrapper")!, container)
    expect(await screen.findByRole("tooltip")).toHaveTextContent(esp(`Receitas: ${moeda(100)}`))
  })
  it("pizza: o formatar customizado chega ao tooltip", async () => {
    semAnimacao()
    const { container } = render(
      <GraficoPizza rotulo="p" dados={[{ nome: "A", valor: 60 }, { nome: "B", valor: 40 }]} formatar={(v) => `FMT ${v}`} />,
    )
    passarMouse(container.querySelector(".recharts-sector")!, container)
    fireEvent.mouseOver(container.querySelector(".recharts-sector")!)
    expect(await screen.findByRole("tooltip")).toHaveTextContent("A: FMT 60")
  })
  it("dispersão: o formatar customizado chega ao tooltip", async () => {
    semAnimacao()
    const { container } = render(
      <GraficoDispersao rotulo="d" rotuloX="Risco" rotuloY="Retorno" pontos={[{ x: 1, y: 2 }, { x: 2, y: 3 }]}
                        formatar={(v) => `FMT ${v}`} />,
    )
    passarMouse(container.querySelector(".recharts-scatter-symbol")!, container)
    fireEvent.mouseOver(container.querySelector(".recharts-scatter-symbol")!)
    const tip = await screen.findByRole("tooltip")
    expect(tip).toHaveTextContent("Risco: FMT")
    expect(tip).toHaveTextContent("Retorno: FMT")
  })
  it("dispersão: sem formatar, o tooltip usa decimal", async () => {
    semAnimacao()
    const { container } = render(
      <GraficoDispersao rotulo="d" rotuloX="Risco" rotuloY="Retorno" pontos={[{ x: 1, y: 2 }]} />,
    )
    passarMouse(container.querySelector(".recharts-scatter-symbol")!, container)
    fireEvent.mouseOver(container.querySelector(".recharts-scatter-symbol")!)
    const tip = await screen.findByRole("tooltip")
    expect(tip).toHaveTextContent(esp(`Risco: ${decimal(1)}`))
    expect(tip).toHaveTextContent(esp(`Retorno: ${decimal(2)}`))
  })
})

// Com a animação ligada o Recharts começa os desenhos vazios (sem forma final) e preenche depois;
// com menos movimento a forma final já está no primeiro render. É isso que distingue os dois casos.
describe("menos movimento desliga a animação de entrada", () => {
  it("barras", () => {
    comAnimacao()
    const animado = render(<GraficoBarras rotulo="b" dados={dados} categoria="mes" series={series} />)
    expect(animado.container.querySelectorAll("path.recharts-rectangle")).toHaveLength(0)
    animado.unmount()
    semAnimacao()
    const parado = render(<GraficoBarras rotulo="b" dados={dados} categoria="mes" series={series} />)
    expect(parado.container.querySelectorAll("path.recharts-rectangle")).toHaveLength(6)
  })
  it("linha", () => {
    comAnimacao()
    const animado = render(<GraficoLinha rotulo="l" dados={dados} categoria="mes" series={series} />)
    expect(animado.container.querySelector(".recharts-line-curve")).toHaveAttribute("stroke-dasharray")
    animado.unmount()
    semAnimacao()
    const parado = render(<GraficoLinha rotulo="l" dados={dados} categoria="mes" series={series} />)
    expect(parado.container.querySelector(".recharts-line-curve")).not.toHaveAttribute("stroke-dasharray")
  })
  it("pizza", () => {
    comAnimacao()
    const animado = render(<GraficoPizza rotulo="p" dados={[{ nome: "A", valor: 60 }, { nome: "B", valor: 40 }]} />)
    expect(animado.container.querySelectorAll("path.recharts-sector")).toHaveLength(0)
    animado.unmount()
    semAnimacao()
    const parado = render(<GraficoPizza rotulo="p" dados={[{ nome: "A", valor: 60 }, { nome: "B", valor: 40 }]} />)
    expect(parado.container.querySelectorAll("path.recharts-sector")).toHaveLength(2)
  })
  it("dispersão", () => {
    comAnimacao()
    const pontos = [{ x: 1, y: 2 }, { x: 2, y: 3 }]
    const animado = render(<GraficoDispersao rotulo="d" rotuloX="x" rotuloY="y" pontos={pontos} />)
    expect(animado.container.querySelector("path.recharts-symbols")).toHaveAttribute("d", "M0,0")
    animado.unmount()
    semAnimacao()
    const parado = render(<GraficoDispersao rotulo="d" rotuloX="x" rotuloY="y" pontos={pontos} />)
    expect(parado.container.querySelector("path.recharts-symbols")).not.toHaveAttribute("d", "M0,0")
  })
})
