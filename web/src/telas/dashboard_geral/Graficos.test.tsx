import { cloneElement, isValidElement, type ReactElement } from "react"
import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import { GraficoAnoAno } from "./GraficoAnoAno"
import { GraficoCategorias } from "./GraficoCategorias"
import { GraficoHistorico } from "./GraficoHistorico"
import { TooltipMoeda } from "@/kit/TooltipMoeda"

// jsdom não mede layout: o ResponsiveContainer ficaria com largura 0 e nada seria desenhado.
// Aqui ele vira um contêiner de tamanho fixo, para o SVG real do Recharts aparecer.
vi.mock("recharts", async (original) => {
  const recharts = await original<typeof import("recharts")>()
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      isValidElement(children) ? cloneElement(children as ReactElement<{ width?: number; height?: number }>, { width: 640, height: 300 }) : null,
  }
})

function pedirMenosMovimento() {
  const mm = vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })
  vi.stubGlobal("matchMedia", mm)
  return mm
}

const n = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ")

describe("gráficos do caixa", () => {
  it("histórico vazio diz que não há histórico", () => {
    render(<GraficoHistorico dados={[]} />)
    expect(screen.getByText("Sem histórico disponível.")).toBeInTheDocument()
  })

  it("categorias vazias dizem o ano sem despesas", () => {
    render(<GraficoCategorias ano={2026} itens={[]} />)
    expect(screen.getByText("Sem despesas registradas em 2026.")).toBeInTheDocument()
  })

  it("categorias listam nome, valor e percentual", () => {
    render(<GraficoCategorias ano={2026} itens={d.categorias_ano.itens} />)
    const linha = screen.getByTestId("categoria-Moradia")
    expect(n(linha.textContent)).toContain("R$ 300,00")
    expect(linha.textContent).toContain("75,0%")
  })

  it("categorias além das 5 primeiras viram '+ N outras'", () => {
    const itens = Array.from({ length: 7 }, (_, i) => ({ nome: `C${i}`, gasto: 10, pct: 100 / 7 }))
    render(<GraficoCategorias ano={2026} itens={itens} />)
    expect(screen.getByText(/\+ 2 outras categorias/)).toBeInTheDocument()
    expect(n(screen.getByText(/\+ 2 outras categorias/).textContent)).toContain("R$ 20,00")
  })

  it("até 5 categorias não mostram o aviso de outras", () => {
    render(<GraficoCategorias ano={2026} itens={d.categorias_ano.itens} />)
    expect(screen.queryByText(/outras categorias/)).not.toBeInTheDocument()
  })

  it("a bolinha de cada categoria usa a variável de cor do tema", () => {
    render(<GraficoCategorias ano={2026} itens={d.categorias_ano.itens} />)
    const bolinha = screen.getByTestId("categoria-Mercado").querySelector("span[aria-hidden]") as HTMLElement
    expect(bolinha.style.background).toBe("var(--cat-2)")
  })

  it("ano a ano traz a tabela com os valores formatados", () => {
    render(<GraficoAnoAno dados={d.ano_a_ano} />)
    expect(screen.getAllByRole("columnheader").map(el => el.textContent))
      .toEqual(["Ano", "Receitas", "Despesas", "Investimentos"])
    expect(Array.from(screen.getByTestId("ano-2026").children, el => n(el.textContent)))
      .toEqual(["2026", "R$ 100.000,00", "R$ 60.000,00", "R$ 12.000,00"])
  })

  it("ano a ano vazio diz que não há histórico anual", () => {
    render(<GraficoAnoAno dados={[]} />)
    expect(screen.getByText("Sem histórico anual disponível.")).toBeInTheDocument()
  })
})

describe("desenho dos gráficos (com tamanho fixo)", () => {
  it("histórico mostra a legenda e os meses no eixo", () => {
    const { container } = render(<GraficoHistorico dados={d.historico_6m} />)
    for (const nome of ["Receitas", "Despesas", "Investimentos"]) {
      expect(screen.getByText(nome)).toBeInTheDocument()
    }
    expect(screen.getByText("Jul/26")).toBeInTheDocument()
    expect(screen.getByText("Dez/26")).toBeInTheDocument()
    expect(container.querySelector("svg")).not.toBeNull()
  })

  it("histórico usa as cores do tema, sem hexadecimal fixo", () => {
    const { container } = render(<GraficoHistorico dados={d.historico_6m} />)
    const html = container.innerHTML
    expect(html).toContain("var(--cor-positivo)")
    expect(html).toContain("var(--cor-negativo)")
    expect(html).toContain("var(--cor-invest)")
    expect(html).not.toMatch(/#[0-9a-fA-F]{6}/)
  })

  it("ano a ano mostra a legenda e os anos no eixo", () => {
    render(<GraficoAnoAno dados={d.ano_a_ano} />)
    expect(screen.getAllByRole("listitem", { hidden: true }).map(el => el.textContent))
      .toEqual(["Receitas", "Despesas", "Investimentos"])
    expect(screen.getAllByText("2025").length).toBeGreaterThan(0)
  })

  it("rosca desenha uma fatia por categoria, na cor do tema", () => {
    // Sem animação, as fatias já saem desenhadas (no 1º quadro da animação o Recharts desenha vazio).
    pedirMenosMovimento()
    const { container } = render(<GraficoCategorias ano={2026} itens={d.categorias_ano.itens} />)
    const fatias = container.querySelectorAll(".recharts-pie-sector path")
    expect(fatias).toHaveLength(2)
    expect(fatias[0].getAttribute("fill")).toBe("var(--cat-1)")
    expect(fatias[1].getAttribute("fill")).toBe("var(--cat-2)")
  })

  afterEach(() => vi.unstubAllGlobals())

  it("com menos movimento pedido, os gráficos funcionam sem animação", () => {
    const mm = pedirMenosMovimento()
    render(<GraficoHistorico dados={d.historico_6m} />)
    expect(mm).toHaveBeenCalledWith("(prefers-reduced-motion: reduce)")
    expect(screen.getByText("Jul/26")).toBeInTheDocument()
  })
})

describe("TooltipMoeda", () => {
  it("não mostra nada quando inativo ou sem dados", () => {
    const { container, rerender } = render(<TooltipMoeda active={false} payload={[{ name: "Receitas", value: 1 }]} />)
    expect(container).toBeEmptyDOMElement()
    rerender(<TooltipMoeda active payload={[]} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("formata cada série em reais e mostra o rótulo", () => {
    render(<TooltipMoeda active label="Dez/26"
      payload={[{ name: "Receitas", value: 12000, color: "var(--cor-positivo)" }, { name: "Despesas", value: 4800.5 }]} />)
    expect(screen.getByText("Dez/26")).toBeInTheDocument()
    expect(n(screen.getByText(/Receitas:/).textContent)).toBe("Receitas: R$ 12.000,00")
    expect(n(screen.getByText(/Despesas:/).textContent)).toBe("Despesas: R$ 4.800,50")
  })

  it("extras saem da linha de dados, sem virar série; ausente é N/D", () => {
    const { rerender } = render(<TooltipMoeda active label="jan/26" extras={[{ chave: "proventos", nome: "Proventos acumulados" }]}
      payload={[{ name: "Valor de Mercado", value: 1000, payload: { rotulo: "jan/26", mercado: 1000, proventos: 50 } }]} />)
    expect(n(screen.getByText(/Proventos acumulados:/).textContent)).toBe("Proventos acumulados: R$ 50,00")
    rerender(<TooltipMoeda active label="jan/26" extras={[{ chave: "proventos", nome: "Proventos acumulados" }]}
      payload={[{ name: "Valor de Mercado", value: 1000, payload: { rotulo: "jan/26", mercado: 1000, proventos: null } }]} />)
    expect(screen.getByText("Proventos acumulados: N/D")).toBeInTheDocument()
  })

  it("valor ausente aparece como N/D, nunca zero", () => {
    render(<TooltipMoeda active payload={[{ name: "Investimentos" }]} />)
    expect(screen.getByText("Investimentos: N/D")).toBeInTheDocument()
  })

  it("usa a cor da fatia quando a série não traz cor", () => {
    render(<TooltipMoeda active payload={[{ name: "Moradia", value: 300, payload: { fill: "var(--cat-1)" } }]} />)
    expect(screen.getByText(/Moradia:/).style.color).toBe("var(--cat-1)")
  })
})
