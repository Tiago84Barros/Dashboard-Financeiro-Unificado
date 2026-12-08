import { cloneElement, isValidElement, type ReactElement } from "react"
import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import type { RaioX as RaioXDados } from "@/types"
import { RaioX } from "./RaioX"
import { TooltipMoeda } from "@/kit/TooltipMoeda"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const recharts = await original<typeof import("recharts")>()
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      isValidElement(children) ? cloneElement(children as ReactElement<{ width?: number; height?: number }>, { width: 640, height: 300 }) : null,
  }
})

afterEach(() => vi.unstubAllGlobals())

function pedirMenosMovimento() {
  const mm = vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })
  vi.stubGlobal("matchMedia", mm)
  return mm
}

const n = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ")
const com = (p: Partial<RaioXDados>): RaioXDados => ({ ...d.raio_x, ...p })

describe("RaioX", () => {
  it("mostra as quatro métricas vindas da API, sem recalcular", () => {
    render(<RaioX dados={d.raio_x} />)
    expect(screen.getByTestId("metrica-rentabilidade").textContent).toContain("+8,5%")
    expect(screen.getByTestId("metrica-exterior").textContent).toContain("20,0%")
    expect(n(screen.getByTestId("metrica-exterior").textContent)).toContain("R$ 200,00")
    expect(screen.getByTestId("metrica-n-efetivo").textContent).toContain("2,3")
    expect(screen.getByTestId("metrica-top5").textContent).toContain("100,0%")
    expect(screen.getByTestId("metrica-top5").textContent).toContain("AAA3")
  })

  it("sem posições não desenha o raio-x", () => {
    const { container } = render(<RaioX dados={{ ...d.raio_x, top_posicoes: [] }} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("sem evolução avisa que ainda não está disponível", () => {
    render(<RaioX dados={{ ...d.raio_x, evolucao: [] }} />)
    expect(screen.getByText("A evolução dos investimentos ainda não está disponível.")).toBeInTheDocument()
  })

  it("cores das métricas: N efetivo < 10 alerta, Top 5 > 50 negativo", () => {
    render(<RaioX dados={d.raio_x} />)
    const cor = (id: string) => (screen.getByTestId(id).children[1] as HTMLElement).style.color
    expect(cor("metrica-n-efetivo")).toBe("var(--cor-alerta)")
    expect(cor("metrica-top5")).toBe("var(--cor-negativo)")
    expect(cor("metrica-rentabilidade")).toBe("var(--cor-positivo)")
  })

  it("N efetivo >= 10 e Top 5 <= 50 ficam positivos", () => {
    const m = { ...d.raio_x.metricas, n_efetivo: 10, top5_pct: 50 }
    render(<RaioX dados={com({ metricas: m })} />)
    const cor = (id: string) => (screen.getByTestId(id).children[1] as HTMLElement).style.color
    expect(cor("metrica-n-efetivo")).toBe("var(--cor-positivo)")
    expect(cor("metrica-top5")).toBe("var(--cor-positivo)")
  })

  it("rentabilidade negativa aparece com sinal e em vermelho", () => {
    render(<RaioX dados={com({ metricas: { ...d.raio_x.metricas, rentabilidade: -3.2 } })} />)
    const t = screen.getByTestId("metrica-rentabilidade")
    expect(t.textContent).toContain("-3,2%")
    expect((t.children[1] as HTMLElement).style.color).toBe("var(--cor-negativo)")
  })

  it("métrica ausente vira N/D, nunca zero", () => {
    const m = { ...d.raio_x.metricas, rentabilidade: NaN, n_efetivo: NaN, top5_pct: NaN, maior_posicao: null }
    render(<RaioX dados={com({ metricas: m })} />)
    expect(screen.getByTestId("metrica-rentabilidade").textContent).toContain("N/D")
    expect(screen.getByTestId("metrica-n-efetivo").textContent).toContain("N/D")
    expect(screen.getByTestId("metrica-top5").textContent).toContain("N/D")
    expect(screen.getByTestId("metrica-top5").textContent).toContain("Maior posição indisponível")
  })

  it("métrica ausente não leva tom de bom resultado: N/D sai neutro", () => {
    const m = { ...d.raio_x.metricas, rentabilidade: NaN, n_efetivo: NaN, top5_pct: NaN }
    render(<RaioX dados={com({ metricas: m })} />)
    for (const id of ["metrica-rentabilidade", "metrica-n-efetivo", "metrica-top5"]) {
      const valor = screen.getByTestId(id).children[1] as HTMLElement
      expect(valor.textContent).toBe("N/D")
      expect(valor.style.color).toBe("var(--texto-suave)")
    }
  })

  it("lista as classes e o Brasil x Exterior com valores formatados", () => {
    render(<RaioX dados={d.raio_x} />)
    expect(n(screen.getByTestId("classe-Ações").textContent)).toContain("R$ 600,00")
    expect(screen.getByTestId("classe-Ações").textContent).toContain("60,0%")
    expect(n(screen.getByTestId("brext-Exterior").textContent)).toContain("R$ 200,00")
    expect(n(screen.getByTestId("brext-Brasil").textContent)).toContain("R$ 800,00")
  })

  it("traz tabelas de apoio com as maiores posições e a evolução", () => {
    render(<RaioX dados={d.raio_x} />)
    expect(screen.getByTestId("tabela-posicoes").textContent).toContain("BBB11")
    expect(n(screen.getByTestId("tabela-evolucao").textContent)).toContain("R$ 950,00")
  })

  it("classe negativa ou zerada sai da rosca mas continua na lista, com a nota", () => {
    pedirMenosMovimento()
    const classes = [
      { nome: "Ações", valor: 600, pct: 100, cor: null },
      { nome: "Dívida", valor: -50, pct: -8, cor: null },
      { nome: "Caixa", valor: 0, pct: 0, cor: null },
    ]
    const { container } = render(<RaioX dados={com({ classes })} />)
    expect(container.querySelectorAll(".recharts-pie-sector path")).toHaveLength(1)
    const divida = screen.getByTestId("classe-Dívida")
    expect(n(divida.textContent)).toContain("-R$ 50,00")
    expect(divida.textContent).toContain("-8,0%")
    expect(n(screen.getByTestId("classe-Caixa").textContent)).toContain("R$ 0,00")
    expect(screen.getByTestId("nota-rosca").textContent).toBe("2 classes com saldo negativo ou zero não aparecem na rosca.")
  })

  it("com uma só classe fora da rosca, a nota fica no singular", () => {
    const classes = [{ nome: "Ações", valor: 600, pct: 100, cor: null }, { nome: "Dívida", valor: -50, pct: -8, cor: null }]
    render(<RaioX dados={com({ classes })} />)
    expect(screen.getByTestId("nota-rosca").textContent).toBe("1 classe com saldo negativo ou zero não aparece na rosca.")
  })

  it("com todas as classes positivas não há nota", () => {
    render(<RaioX dados={d.raio_x} />)
    expect(screen.queryByTestId("nota-rosca")).not.toBeInTheDocument()
  })

  it("só classes não positivas: sem rosca, mas a lista e a nota aparecem", () => {
    pedirMenosMovimento()
    const classes = [{ nome: "Dívida", valor: -50, pct: -100, cor: null }]
    const { container } = render(<RaioX dados={com({ classes })} />)
    expect(container.querySelector(".recharts-pie")).toBeNull()
    expect(screen.getByTestId("classe-Dívida")).toBeInTheDocument()
    expect(screen.getByTestId("nota-rosca")).toBeInTheDocument()
  })

  it("sem classes diz que não há o que mostrar", () => {
    render(<RaioX dados={com({ classes: [] })} />)
    expect(screen.getByText("Sem classes de ativos para mostrar.")).toBeInTheDocument()
  })

  it("rosca e posições usam variáveis de cor do tema, sem hexadecimal", () => {
    pedirMenosMovimento()
    const { container } = render(<RaioX dados={d.raio_x} />)
    const fatias = container.querySelectorAll(".recharts-pie-sector path")
    expect(fatias).toHaveLength(3)
    expect(fatias[0].getAttribute("fill")).toBe("var(--cat-1)")
    expect(fatias[2].getAttribute("fill")).toBe("var(--cat-3)")
    expect(container.innerHTML).not.toMatch(/#[0-9a-fA-F]{6}/)
    expect(container.innerHTML).toContain("var(--cor-positivo)")
    expect(container.innerHTML).toContain("var(--cor-info)")
  })

  it("a posição herda a cor da sua classe", () => {
    pedirMenosMovimento()
    const { container } = render(<RaioX dados={d.raio_x} />)
    const barras = Array.from(container.querySelectorAll(".recharts-bar-rectangle path")).map((p) => p.getAttribute("fill"))
    // 2 barras de Brasil x Exterior + 3 posições (VOO, BBB11, AAA3: ordem invertida)
    expect(barras).toContain("var(--cat-3)")
    expect(barras).toContain("var(--cat-2)")
    expect(barras).toContain("var(--cat-1)")
  })

  it("linha do custo histórico só aparece quando algum investido é maior que zero", () => {
    pedirMenosMovimento()
    const { container, rerender } = render(<RaioX dados={d.raio_x} />)
    expect(container.querySelector(".recharts-line")).not.toBeNull()
    expect(screen.getByTestId("tabela-evolucao").textContent).toContain("Custo histórico")
    const semCusto = d.raio_x.evolucao.map((p) => ({ ...p, investido: null }))
    rerender(<RaioX dados={com({ evolucao: semCusto })} />)
    expect(container.querySelector(".recharts-line")).toBeNull()
    expect(screen.getByTestId("tabela-evolucao").textContent).not.toContain("Custo histórico")
  })

  it("investido ausente em algum ponto aparece como N/D na tabela, não como zero", () => {
    const evolucao = [{ rotulo: "Jan/26", mercado: 900, investido: 800 }, { rotulo: "Fev/26", mercado: 950, investido: null }]
    render(<RaioX dados={com({ evolucao })} />)
    expect(n(screen.getByTestId("tabela-evolucao").textContent)).toContain("N/D")
    expect(n(screen.getByTestId("tabela-evolucao").textContent)).not.toContain("R$ 0,00")
  })

  it("um único ponto de evolução desenha o gráfico, e rótulo nulo vira N/D", () => {
    pedirMenosMovimento()
    const { container } = render(<RaioX dados={com({ evolucao: [{ rotulo: null, mercado: 900, investido: 800 }] })} />)
    expect(container.querySelector(".recharts-area")).not.toBeNull()
    expect(screen.getByTestId("tabela-evolucao").textContent).toContain("N/D")
  })

  it("uma única posição e nome longo não quebram o gráfico", () => {
    const longo = "FUNDO IMOBILIARIO COM NOME ENORME DE TESTE 11"
    const posicoes = [{ rotulo: longo, ticker: "XXXX11", classe: "FIIs", valor: 100, pct: 100, cor: null }]
    render(<RaioX dados={com({ top_posicoes: posicoes })} />)
    expect(screen.getByTestId("tabela-posicoes").textContent).toContain(longo)
  })

  it("com menos movimento pedido, o raio-x desenha sem animação", () => {
    const mm = pedirMenosMovimento()
    const { container } = render(<RaioX dados={d.raio_x} />)
    expect(mm).toHaveBeenCalledWith("(prefers-reduced-motion: reduce)")
    expect(screen.getByText("Raio X do portfólio investido")).toBeInTheDocument()
    // Sem animação, a rosca já sai completa (no 1º quadro de uma animação ela sairia vazia).
    expect(container.querySelectorAll(".recharts-pie-sector path")).toHaveLength(3)
    expect(container.querySelectorAll(".recharts-bar-rectangle path").length).toBeGreaterThan(0)
  })
})

describe("TooltipMoeda: valor nulo", () => {
  it("value null aparece como N/D, nunca R$ 0,00", () => {
    render(<TooltipMoeda active payload={[{ name: "Custo histórico", value: null }]} />)
    expect(screen.getByText("Custo histórico: N/D")).toBeInTheDocument()
  })
  it("value texto vazio também é N/D; zero de verdade continua zero", () => {
    render(<TooltipMoeda active payload={[{ name: "A", value: "" }, { name: "B", value: 0 }]} />)
    expect(screen.getByText("A: N/D")).toBeInTheDocument()
    expect(n(screen.getByText(/B:/).textContent)).toBe("B: R$ 0,00")
  })
})
