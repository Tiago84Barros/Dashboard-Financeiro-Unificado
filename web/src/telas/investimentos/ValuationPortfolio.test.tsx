import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi, valuationPortfolioFixture, valuationPortfolioSemAtivosFixture } from "@/test/investimentos"
import { ValuationPortfolio } from "./ValuationPortfolio"

afterEach(() => vi.unstubAllGlobals())

describe("Visão Geral › Valuation médio do portfólio", () => {
  it("mostra os cards na ordem da API, a legenda, os avisos e os detalhes, sem interpretar HTML", async () => {
    mockarApi({ "valuation-portfolio": valuationPortfolioFixture })
    render(<ValuationPortfolio />)
    expect(await screen.findByRole("heading", { name: "Valuation médio do portfólio" })).toBeInTheDocument()
    const ids = screen.getAllByTestId(/^kpi-valuation-/).map((e) => e.dataset.testid)
    expect(ids).toEqual(["kpi-valuation-dy", "kpi-valuation-pl", "kpi-valuation-pvp", "kpi-valuation-psr", "kpi-valuation-p_ebit"])
    const dy = screen.getByTestId("kpi-valuation-dy")
    expect(dy).toHaveTextContent("DY")
    expect(dy).toHaveTextContent("8.00%")
    expect(dy).toHaveTextContent("média ponderada pelo valor")
    const pvp = screen.getByTestId("kpi-valuation-pvp")
    expect(pvp).toHaveTextContent("<b>1.00x</b>")
    expect(pvp.querySelector("b")).toBeNull()
    expect(within(screen.getByTestId("kpi-valuation-p_ebit")).getByText("não se aplica aos ativos da carteira")).toBeInTheDocument()
    expect(screen.getByText(/Médias aritméticas ponderadas/)).toBeInTheDocument()
    expect(screen.getByText(/Fonte de valuation indisponível: FIIs\./)).toBeInTheDocument()
    expect(screen.getByText(/Consulta: 11\/12\/2026/)).toBeInTheDocument()
  })

  it("sem ações nem FIIs mostra só o aviso informativo", async () => {
    mockarApi({ "valuation-portfolio": valuationPortfolioSemAtivosFixture })
    render(<ValuationPortfolio />)
    expect(await screen.findByText(/Sem ações ou FIIs brasileiros/)).toBeInTheDocument()
    expect(screen.queryAllByTestId(/^kpi-valuation-/)).toHaveLength(0)
    expect(screen.queryByText(/Médias aritméticas/)).toBeNull()
  })

  it("erro da rota não derruba: mostra a falha com nova tentativa", async () => {
    mockarApi({}, { "valuation-portfolio": 503 })
    render(<ValuationPortfolio />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
