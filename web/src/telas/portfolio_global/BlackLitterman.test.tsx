import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { GraficoFronteira } from "@/kit/GraficoFronteira"
import { BlackLitterman } from "./BlackLitterman"
import type { BlackLittermanPg } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

// Dados sintéticos: nenhum ticker, peso ou valor real.
const textos = (meta: string, bl: string, real: string) => ({ meta, bl, real })

const bl: BlackLittermanPg = {
  titulo: "Alocação Black-Litterman",
  intro: "O motor parte do **equilíbrio** da meta.",
  info: null,
  aviso_teorico: "Resultado teórico.",
  parametros: [
    { id: "delta", titulo: "Aversão ao risco (δ)", valor: "2,50", ajuda: "ajuda δ" },
    { id: "tau", titulo: "Incerteza do equilíbrio (τ)", valor: "0,05", ajuda: "ajuda τ" },
  ],
  confianca: [
    { id: "b3", motor: "b3", titulo: "Confiança · Empresas B3", valor: "12.0%", positivo: true, cor: "#00C896", ajuda: "ajuda b3", fonte: "f" },
  ],
  tabela: [
    { ativo: "AAAA3", classe: "Empresas B3", meta: 0.1, bl: 0.15, real: 0.2, diferenca: 5, z: 1.2, alpha: 0.01, pi: 0.04, mu: 0.05,
      textos: { ...textos("10,0%", "15,0%", "20,0%"), diferenca: "+5,0", z: "1,20", alpha: "1,0%", pi: "4,0%", mu: "5,0%" } },
    { ativo: "CCCC11", classe: "FIIs", meta: 0.2, bl: 0.19, real: null, diferenca: -1, z: null, alpha: null, pi: 0.03, mu: 0.03,
      textos: { ...textos("20,0%", "19,0%", "—"), diferenca: "-1,0", z: "—", alpha: "—", pi: "3,0%", mu: "3,0%" } },
  ],
  por_classe: [{ classe: "Empresas B3", meta: 0.1, bl: 0.15, real: 0.2, textos: textos("10,0%", "15,0%", "20,0%") }],
  nota_por_classe: "Real só com os ativos do modelo.",
  fronteira: {
    rotulo: "Fronteira (teórica)", cor: "#4A9EFF", eixo_x: "Volatilidade anual (%)", eixo_y: "Retorno esperado BL, excesso a.a. (%)",
    pontos: [{ x: 10, y: 2 }, { x: 15, y: 4 }],
    marcadores: [{ nome: "Meta", x: 12, y: 3, cor: "#F5A623" }, { nome: "Black-Litterman", x: 13, y: 3.5, cor: "#00C896" }],
    nota: "A fronteira é teórica.",
  },
  como_score: { titulo: "Como o score vira retorno esperado", texto: "O `z` do score vira **α**." },
  benchmark: {
    titulo: "Benchmark composto", info: null, pesos: "Pesos: 50% índice A · 50% CDI",
    cartoes: [
      { id: "benchmark", titulo: "Benchmark", valor: "8.0% a.a.", ajuda: "a", delta: null, positivo: null },
      { id: "meta", titulo: "Meta", valor: "9.0% a.a.", ajuda: "b", delta: "+1.0 pp vs benchmark", positivo: true },
      { id: "bl", titulo: "Black-Litterman", valor: "7.0% a.a.", ajuda: "c", delta: "-1.0 pp vs benchmark", positivo: false },
    ],
    series: [{ nome: "Benchmark", cor: "#999999", visivel: true, final_texto: "10,0%" }],
    pontos: [{ data: "2026-01-31", valores: { Benchmark: 1 }, textos: { Benchmark: "1,0%" } },
             { data: "2026-02-28", valores: { Benchmark: 2 }, textos: { Benchmark: "2,0%" } }],
    eixo_y: "Acumulado (%)",
    nota: "Passado não garante futuro.",
  },
}

describe("BlackLitterman", () => {
  it("mostra cabeçalho, parâmetros e confiança com o texto e a ajuda da API", () => {
    render(<BlackLitterman bl={bl} />)
    expect(screen.getByRole("heading", { name: "Alocação Black-Litterman" })).toBeInTheDocument()
    expect(screen.getByText("equilíbrio").tagName).toBe("STRONG")
    expect(screen.getByText("Resultado teórico.")).toBeInTheDocument()
    const delta = screen.getByTestId("kpi-bl-parametros-delta")
    expect(delta).toHaveTextContent("2,50")
    expect(delta.parentElement).toHaveAttribute("title", "ajuda δ")
    expect(screen.getByTestId("kpi-bl-confianca-b3")).toHaveTextContent("12.0%")
  })

  it("tabela por ativo mostra os textos da API e ordena pelo número", () => {
    render(<BlackLitterman bl={bl} />)
    const tabela = screen.getByRole("table", { name: "Pesos por ativo" })
    const linhas = within(tabela).getAllByRole("row")
    expect(linhas[1]).toHaveTextContent("AAAA3")
    expect(linhas[1]).toHaveTextContent("+5,0")
    expect(linhas[2]).toHaveTextContent("CCCC11")
    expect(linhas[2]).toHaveTextContent("—")
    expect(within(tabela).getByRole("columnheader", { name: /BL − meta \(pp\)/ })).toBeInTheDocument()
    const classe = screen.getByRole("table", { name: "Pesos por classe" })
    expect(classe).toHaveTextContent("Real (ativos do modelo)")
    expect(screen.getByText("Real só com os ativos do modelo.")).toBeInTheDocument()
  })

  it("fronteira com legenda dos marcadores, nota e o 'como o score' recolhido", () => {
    render(<BlackLitterman bl={bl} />)
    expect(screen.getByRole("img", { name: "Fronteira (teórica)" })).toBeInTheDocument()
    const marcas = screen.getAllByTestId("marcador-fronteira")
    expect(marcas.map((m) => m.textContent)).toEqual(["◆ Meta (12,0%; 3,0%)", "◆ Black-Litterman (13,0%; 3,5%)"])
    expect(screen.getByText("A fronteira é teórica.")).toBeInTheDocument()
    const resumo = screen.getByText("Como o score vira retorno esperado")
    expect(resumo.closest("details")).not.toHaveAttribute("open")
    expect(screen.getByText("z").tagName).toBe("CODE")
  })

  it("benchmark: pesos, cartões com o tom do delta, gráfico e nota", () => {
    render(<BlackLitterman bl={bl} />)
    expect(screen.getByText("Pesos: 50% índice A · 50% CDI")).toBeInTheDocument()
    const meta = screen.getByTestId("kpi-bl-benchmark-meta")
    expect(meta).toHaveTextContent("+1.0 pp vs benchmark")
    expect(meta.innerHTML).toContain("var(--cor-positivo)")
    expect(screen.getByTestId("kpi-bl-benchmark-bl").innerHTML).toContain("var(--cor-negativo)")
    expect(screen.getByRole("img", { name: "Benchmark composto: Acumulado (%)" })).toBeInTheDocument()
    expect(screen.getByText("Passado não garante futuro.")).toBeInTheDocument()
  })

  it("benchmark indisponível: mostra a mensagem da API no lugar dos cartões", () => {
    render(<BlackLitterman bl={{ ...bl, benchmark: { ...bl.benchmark!, info: "Esta análise não está disponível no momento.", cartoes: [] } }} />)
    expect(screen.getByRole("status")).toHaveTextContent("Esta análise não está disponível no momento.")
    expect(screen.queryByTestId("bl-benchmark")).not.toBeInTheDocument()
  })

  it("BL indisponível: só a mensagem, sem tabela nem fronteira", () => {
    render(<BlackLitterman bl={{ ...bl, info: "Sem histórico suficiente." }} />)
    expect(screen.getByRole("status")).toHaveTextContent("Sem histórico suficiente.")
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
  })
})

describe("GraficoFronteira", () => {
  it("sem pontos nem marcadores: mostra a mensagem de vazio", () => {
    render(<GraficoFronteira rotulo="f" pontos={[]} marcadores={[]} cor="#000" rotuloX="X" rotuloY="Y" />)
    expect(screen.getByText("Sem dados para mostrar.")).toBeInTheDocument()
  })

  it("tooltip do marcador mostra o nome e os dois eixos", async () => {
    vi.stubGlobal("matchMedia", vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }))
    const { container } = render(
      <GraficoFronteira rotulo="f" pontos={[{ x: 10, y: 2 }, { x: 15, y: 4 }]} marcadores={[{ nome: "Meta", x: 12, y: 3, cor: "#F5A623" }]}
                        cor="#000" rotuloX="Risco" rotuloY="Retorno" />,
    )
    const simbolos = container.querySelectorAll(".recharts-scatter-symbol")
    expect(simbolos).toHaveLength(3)
    const simbolo = simbolos[2]
    const caixa = { left: 0, top: 0, width: 640, height: 300, right: 640, bottom: 300, x: 0, y: 0, toJSON: () => ({}) }
    container.querySelectorAll<HTMLElement>(".recharts-wrapper").forEach((w) => { w.getBoundingClientRect = () => caixa })
    fireEvent.mouseMove(simbolo, { clientX: 150, clientY: 100 })
    fireEvent.mouseOver(simbolo)
    const tip = await screen.findByRole("tooltip")
    expect(tip).toHaveTextContent("Meta")
    expect(tip).toHaveTextContent("Risco: 12,0%")
    expect(tip).toHaveTextContent("Retorno: 3,0%")
  })
})
