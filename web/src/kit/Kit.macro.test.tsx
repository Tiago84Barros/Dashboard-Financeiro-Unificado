import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { cambio, casasFixas, milhares } from "@/lib/format"
import { GraficoBarrasFaixa } from "./GraficoBarrasFaixa"
import { Tabela } from "./Tabela"
import { TextoSimples } from "./TextoSimples"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/[\u00a0\u202f]/g, " ")

function semAnimacao() {
  vi.stubGlobal("matchMedia", (q: string) => ({
    matches: q.includes("reduce"), media: q, onchange: null,
    addEventListener: () => {}, removeEventListener: () => {}, addListener: () => {}, removeListener: () => {},
    dispatchEvent: () => false,
  }))
}

afterEach(() => vi.unstubAllGlobals())

describe("format: câmbio, milhares e casas fixas", () => {
  it("câmbio com quatro casas em pt-BR, igual ao Python", () => {
    // Python: '{:.4f}'.format(5.12345) -> 5.1235 (o binário de 5.12345 fica acima do empate)
    expect(n(cambio(5.12345))).toBe("R$ 5,1235")
    expect(n(cambio(5.4322))).toBe("R$ 5,4322")
    expect(cambio(null)).toBe("N/D")
  })
  it("milhares divide por mil, uma casa, igual ao Python", () => {
    // Python: 130.25 -> 130.2 (empate exato, meio-par); 130.35 -> 130.3 (binário abaixo); 1234.567 -> 1234.6
    expect(n(milhares(130250))).toBe("130,2k")
    expect(n(milhares(130350))).toBe("130,3k")
    expect(n(milhares(1234567))).toBe("1.234,6k")
    expect(milhares(undefined)).toBe("N/D")
  })
  it("casas fixas", () => {
    expect(casasFixas(3, 2)).toBe("3,00")
    expect(casasFixas(62.5, 0)).toBe("62")
    expect(casasFixas(null, 2)).toBe("N/D")
  })
})

describe("TextoSimples com código", () => {
  it("crase vira <code>, sem HTML injetado", () => {
    const { container } = render(<TextoSimples texto={"A conta é `peso × sensibilidade` e **negrito** <b>x</b>"} />)
    expect(container.querySelector("code")?.textContent).toBe("peso × sensibilidade")
    expect(container.querySelector("strong")?.textContent).toBe("negrito")
    expect(container.querySelector("b")).toBeNull()
  })
})

describe("GraficoBarrasFaixa", () => {
  const dados = [
    { nome: "Bolsa Brasil", valor: 72, tom: "negativo" as const, texto: "72/100 · Alta" },
    { nome: "Câmbio / Dólar", valor: 20, tom: "info" as const, texto: "20/100 · Baixa" },
  ]
  it("uma barra por item, com o texto pronto ao lado", () => {
    semAnimacao()
    const { container } = render(<GraficoBarrasFaixa rotulo="Dependências" dados={dados} dominio={[0, 128]} marcas={[0, 25, 50, 75, 100]} />)
    expect(screen.getByRole("img", { name: "Dependências" })).toBeInTheDocument()
    expect(container.querySelectorAll(".recharts-bar-rectangle").length).toBe(2)
    expect(container.textContent).toContain("72/100 · Alta")
    expect(container.textContent).toContain("20/100 · Baixa")
  })
  it("cor da barra vem do tom", () => {
    semAnimacao()
    const { container } = render(<GraficoBarrasFaixa rotulo="D" dados={dados} />)
    const cores = [...container.querySelectorAll(".recharts-bar-rectangle path")].map((p) => p.getAttribute("fill"))
    expect(cores).toEqual(["var(--cor-negativo)", "var(--cor-info)"])
  })
  it("rótulo longo é cortado no eixo", () => {
    semAnimacao()
    const longo = { nome: "Um nome de ativo bem comprido que não cabe", valor: 3, tom: "info" as const, texto: "3,00 p.p." }
    const { container } = render(<GraficoBarrasFaixa rotulo="A" dados={[longo]} maxCaracteres={10} />)
    expect(container.textContent).toContain("Um nome d…")
  })
  it("cor da barra, quando vem, vale mais que o tom", () => {
    semAnimacao()
    const comCor = [{ ...dados[0], cor: "#123456" }, dados[1]]
    const { container } = render(<GraficoBarrasFaixa rotulo="D" dados={comCor} />)
    const cores = [...container.querySelectorAll(".recharts-bar-rectangle path")].map((p) => p.getAttribute("fill"))
    expect(cores).toEqual(["#123456", "var(--cor-info)"])
  })
  it("formatarEixo é chamado com os valores das marcas do eixo numérico", () => {
    semAnimacao()
    const formatar = vi.fn((v: number) => `${v} pts`)
    render(<GraficoBarrasFaixa rotulo="D" dados={dados} dominio={[0, 100]} marcas={[0, 50, 100]} formatarEixo={formatar} />)
    const valores = formatar.mock.calls.map((c) => c[0])
    expect(valores).toEqual(expect.arrayContaining([0, 50, 100]))
  })
  it("detalhes viram uma linha cada na dica", async () => {
    semAnimacao()
    const { container } = render(<GraficoBarrasFaixa rotulo="D" dados={[{ ...dados[0], detalhes: ["Linha um", "Linha dois"] }, dados[1]]} dica="Frase extra" />)
    const caixa = { left: 0, top: 0, width: 640, height: 300, right: 640, bottom: 300, x: 0, y: 0, toJSON: () => ({}) }
    container.querySelector<HTMLElement>(".recharts-wrapper")!.getBoundingClientRect = () => caixa
    fireEvent.mouseMove(container.querySelector(".recharts-wrapper")!, { clientX: 300, clientY: 60 })
    const linha = await screen.findByText("Linha um")
    expect(linha.tagName).toBe("P")
    expect(screen.getByText("Linha dois").tagName).toBe("P")
    expect(screen.getByText("Frase extra")).toBeInTheDocument()
  })
  it("vazio", () => {
    render(<GraficoBarrasFaixa rotulo="V" dados={[]} />)
    expect(screen.getByText("Sem dados para mostrar.")).toBeInTheDocument()
  })
})

describe("Tabela com ajuda e cabeçalho fixo", () => {
  type L = { id: string; v: number }
  const colunas = [
    { chave: "id", rotulo: "Ativo", valor: (l: L) => l.id },
    { chave: "v", rotulo: "Peso", valor: (l: L) => l.v, ajuda: "Participação do ativo." },
  ]
  it("ajuda vira title no cabeçalho", () => {
    render(<Tabela rotulo="T" colunas={colunas} linhas={[{ id: "a", v: 1 }]} idLinha={(l) => l.id} />)
    expect(screen.getByRole("button", { name: "Peso" })).toHaveAttribute("title", "Participação do ativo.")
    expect(screen.getByRole("button", { name: "Ativo" })).not.toHaveAttribute("title")
  })
  it("alturaMax liga a rolagem e fixa o cabeçalho", () => {
    const { container } = render(<Tabela rotulo="T" colunas={colunas} linhas={[{ id: "a", v: 1 }]} idLinha={(l) => l.id} alturaMax={300} />)
    const caixa = container.firstElementChild as HTMLElement
    expect(caixa.style.maxHeight).toBe("300px")
    expect(container.querySelector("thead")?.className).toContain("sticky")
  })
})
