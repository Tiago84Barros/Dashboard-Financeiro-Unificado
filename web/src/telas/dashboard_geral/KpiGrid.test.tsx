import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import { KpiGrid } from "./KpiGrid"

const n = (s: string | null) => (s ?? "").replace(/\u00a0/g, " ")

describe("KpiGrid", () => {
  it("mostra os cinco indicadores formatados em pt-BR", () => {
    render(<KpiGrid kpis={d.kpis} meta={d.meta} />)
    expect(screen.getByText("Patrimônio investido")).toBeInTheDocument()
    expect(n(screen.getByTestId("kpi-patrimonio").textContent)).toContain("R$ 1.000,00")
    expect(n(screen.getByTestId("kpi-saldo").textContent)).toContain("R$ 4.000,00")
    expect(screen.getByTestId("kpi-taxa").textContent).toContain("55,0%")
    expect(screen.getByTestId("kpi-rentabilidade").textContent).toContain("+8,5%")
    expect(n(screen.getByTestId("kpi-proventos").textContent)).toContain("R$ 12,50")
  })

  it("o texto de resultado segue o tom da API, não o sinal do valor", () => {
    const neg = { ...d.kpis, rentabilidade: { valor: -3, tom: "negativo" as const } }
    const { unmount } = render(<KpiGrid kpis={neg} meta={d.meta} />)
    expect(screen.getByTestId("kpi-rentabilidade").textContent).toContain("resultado negativo")
    unmount()
    const pos = { ...d.kpis, rentabilidade: { valor: 3, tom: "positivo" as const } }
    render(<KpiGrid kpis={pos} meta={d.meta} />)
    expect(screen.getByTestId("kpi-rentabilidade").textContent).toContain("resultado positivo")
  })

  it("rentabilidade ausente mostra N/D e não afirma resultado", () => {
    const kpis = { ...d.kpis, rentabilidade: { valor: null, tom: "info" as const } }
    render(<KpiGrid kpis={kpis} meta={d.meta} />)
    const t = n(screen.getByTestId("kpi-rentabilidade").textContent)
    expect(t).toContain("N/D")
    expect(t).not.toContain("resultado")
  })

  it("taxa de poupança sem aportes lidos mostra N/D, nunca zero", () => {
    const kpis = {
      ...d.kpis,
      taxa_poupanca: { ...d.kpis.taxa_poupanca, valor: null, aportes: null, tom: "info" as const },
    }
    render(<KpiGrid kpis={kpis} meta={d.meta} />)
    const t = n(screen.getByTestId("kpi-taxa").textContent)
    expect(t).toContain("N/D")
    expect(t).toContain("aportes do mês não foram lidos")
  })

  it("patrimônio sem valor confiável mostra N/D, nunca zero", () => {
    const kpis = { ...d.kpis, patrimonio_investido: { valor: null, num_ativos: 0 } }
    render(<KpiGrid kpis={kpis} meta={d.meta} />)
    expect(screen.getByTestId("kpi-patrimonio").textContent).toContain("N/D")
  })

  it("proventos indisponíveis mostram N/D", () => {
    const kpis = { ...d.kpis, proventos: { mes: null, ano: null } }
    render(<KpiGrid kpis={kpis} meta={d.meta} />)
    expect(screen.getByTestId("kpi-proventos").textContent).toContain("N/D")
  })

  it("sem caixa no menu, os KPIs de caixa saem", () => {
    render(<KpiGrid kpis={d.kpis} meta={{ ...d.meta, tem_caixa: false }} />)
    expect(screen.queryByTestId("kpi-saldo")).toBeNull()
    expect(screen.queryByTestId("kpi-taxa")).toBeNull()
  })

  it("sem carteira no menu, rentabilidade, proventos e patrimônio saem (a API manda 0,0)", () => {
    const kpis = { ...d.kpis, rentabilidade: { valor: 0, tom: "info" as const }, proventos: { mes: 0, ano: 0 } }
    render(<KpiGrid kpis={kpis} meta={{ ...d.meta, tem_carteira: false }} />)
    expect(screen.queryByTestId("kpi-patrimonio")).toBeNull()
    expect(screen.queryByTestId("kpi-rentabilidade")).toBeNull()
    expect(screen.queryByTestId("kpi-proventos")).toBeNull()
    expect(screen.getByTestId("kpi-saldo")).toBeInTheDocument()
  })

  it("sem caixa nem carteira não desenha a grade", () => {
    const { container } = render(
      <KpiGrid kpis={d.kpis} meta={{ ...d.meta, tem_caixa: false, tem_carteira: false }} />,
    )
    expect(container).toBeEmptyDOMElement()
  })
})
