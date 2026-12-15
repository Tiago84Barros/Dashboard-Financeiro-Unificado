import { render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { cartaoSintetica as c } from "@/test/controle_financeiro"
import { CartaoCabecalho, CartaoCategorias, CartaoComprometido } from "./CartaoFatura"
import type { ComparativoCartao } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const comp = (resto: Partial<ComparativoCartao>): ComparativoCartao => ({ ...c.comparativo!, ...resto })

describe("CartaoCabecalho", () => {
  it("mostra o total, os dois selos de comparação e de onde vem a fatura", () => {
    render(<CartaoCabecalho kpis={c.kpis!} comparativo={c.comparativo} />)
    expect(screen.getByText("Compras reais da fatura de Dez/2026")).toBeTruthy()
    const selos = screen.getByLabelText("Comparação com meses anteriores")
    expect(n(selos.textContent)).toContain("▲ 14,3% sobre Nov/2026")
    expect(n(selos.textContent)).toContain("▲ 10,4% acima da média de 12 meses")
    expect(screen.getByText(/em 11 fatura\(s\) importada\(s\) dos 12 meses anteriores/)).toBeTruthy()
    const grupo = screen.getByRole("group", { name: "De onde vem a fatura" })
    expect(within(grupo).getByText("Compras do mês")).toBeTruthy()
    expect(within(grupo).getByText("Parcelas de compras antigas")).toBeTruthy()
    expect(within(grupo).getByText("Tarifas e encargos")).toBeTruthy()
    expect(within(grupo).getByText("Estornos")).toBeTruthy()
  })

  it("gastar menos que a base vira seta para baixo, em verde", () => {
    render(<CartaoCabecalho kpis={c.kpis!} comparativo={comp({ variacao_anterior_pct: -8, dif_media_pct: -12.5 })} />)
    const selos = screen.getByLabelText("Comparação com meses anteriores")
    expect(n(selos.textContent)).toContain("▼ 8,0% abaixo de Nov/2026")
    expect(n(selos.textContent)).toContain("▼ 12,5% abaixo da média de 12 meses")
    expect(selos.querySelectorAll('[data-sinal="baixa"]')).toHaveLength(2)
  })

  it("sem fatura anterior nem média: diz por que não compara, em vez de inventar 0%", () => {
    render(<CartaoCabecalho kpis={c.kpis!} comparativo={comp({
      anterior: null, variacao_anterior_pct: null, media: null, meses_media: 0, dif_media_pct: null })} />)
    expect(screen.getByText("Sem fatura de Nov/2026 para comparar")).toBeTruthy()
    expect(screen.getByText("Sem faturas nos 12 meses anteriores para a média")).toBeTruthy()
    expect(screen.queryByText(/%/)).toBeNull()
  })

  it("fatura do mês anterior sem compras no filtro: não compara, mas não diz que falta a fatura", () => {
    render(<CartaoCabecalho kpis={c.kpis!} comparativo={comp({ anterior: 0, variacao_anterior_pct: null })} />)
    expect(screen.getByText("Sem compras em Nov/2026 para comparar")).toBeTruthy()
  })

  it("faturas na janela mas sem compras no filtro: média zero não vira 'sem faturas'", () => {
    render(<CartaoCabecalho kpis={c.kpis!} comparativo={comp({ media: 0, meses_media: 3, dif_media_pct: null })} />)
    expect(screen.getByText("Sem compras nos 12 meses anteriores para comparar com a média")).toBeTruthy()
    expect(screen.queryByText("Sem faturas nos 12 meses anteriores para a média")).toBeNull()
  })

  it("sem mês escolhido (comparativo nulo): total do filtro, sem selos, e os cartões da fatura", () => {
    render(<CartaoCabecalho kpis={c.kpis!} comparativo={null} />)
    expect(screen.getByText("Compras reais no filtro")).toBeTruthy()
    expect(screen.queryByLabelText("Comparação com meses anteriores")).toBeNull()
    expect(screen.queryByText("Compras do mês")).toBeNull()
    expect(screen.getByText("Compras parceladas")).toBeTruthy()
  })
})

describe("CartaoCategorias", () => {
  it("as 5 maiores à vista; o resto numa gaveta 'Outras (N)'", () => {
    render(<CartaoCategorias categorias={c.categorias} />)
    expect(within(screen.getByRole("list", { name: "Categorias da fatura" })).getAllByRole("listitem")).toHaveLength(5)
    const resto = c.categorias.length - 5
    expect(screen.getByText(`Outras (${resto})`)).toBeTruthy()
    expect(within(screen.getByRole("list", { name: "Outras categorias" })).getAllByRole("listitem")).toHaveLength(resto)
  })

  it("diferença para a média com sinal; sem média, um traço e nenhuma marca", () => {
    render(<CartaoCategorias categorias={c.categorias.slice(0, 3)} />)
    const linhas = within(screen.getByRole("list", { name: "Categorias da fatura" })).getAllByRole("listitem")
    expect(n(linhas[0].textContent)).toContain("+25,0%")
    expect(n(linhas[1].textContent)).toContain("-10,0%")
    expect(linhas[2].textContent).toContain("—")
    expect(linhas[0].querySelector("[data-marca-media]")).toBeTruthy()
    expect(screen.getByText(/Traço amarelo: média dos últimos 12 meses/)).toBeTruthy()
  })

  it("sem nenhuma média (sem mês escolhido): a legenda explica como comparar", () => {
    render(<CartaoCategorias categorias={c.categorias.slice(0, 2).map((x) => ({ ...x, media_12m: null, dif_pct: null }))} />)
    expect(document.querySelector("[data-marca-media]")).toBeNull()
    expect(screen.getByText(/Escolha um mês para comparar/)).toBeTruthy()
  })

  it("sem categorias: texto, sem lista vazia", () => {
    render(<CartaoCategorias categorias={[]} />)
    expect(screen.getByText("Sem compras reais no filtro atual.")).toBeTruthy()
    expect(screen.queryByRole("list")).toBeNull()
  })
})

describe("CartaoComprometido", () => {
  it("projeção e o total pendente", () => {
    render(<CartaoComprometido projecao={c.parcelas.projecao} compromisso={c.compromisso} />)
    expect(screen.getByRole("img", { name: "Projeção de faturas futuras" })).toBeTruthy()
    expect(n(screen.getByText(/Total pendente/).textContent)).toContain("R$ 1.081,50 em 2 compra(s)")
  })

  it("sem parcelas a vencer: texto, sem gráfico nem total", () => {
    render(<CartaoComprometido projecao={[]} compromisso={{ pendente: 0, compras: 0 }} />)
    expect(screen.getByText("Não há parcelas futuras a projetar no filtro atual.")).toBeTruthy()
    expect(screen.queryByRole("img")).toBeNull()
    expect(screen.queryByText(/Total pendente/)).toBeNull()
  })
})
