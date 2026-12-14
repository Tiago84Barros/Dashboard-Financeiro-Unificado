import { render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mockarApi, previstosFixture } from "@/test/cnpj"
import type { Previstos as Dados } from "./tipos"
import { Previstos } from "./Previstos"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("A pagar e receber", () => {
  it("mostra os KPIs, as linhas e a coluna 'Saldo após' quando há projeção", async () => {
    mockarApi({ previstos: previstosFixture })
    render(<Previstos aoGravar={() => {}} />)
    const vencidos = await screen.findByTestId("kpi-vencidos")
    expect(vencidos.textContent).toContain("1")
    expect(n(vencidos.textContent)).toContain("R$ 900,00")
    expect(n(screen.getByTestId("kpi-a-pagar").textContent)).toContain("R$ 1.500,00")
    expect(n(screen.getByTestId("kpi-a-receber").textContent)).toContain("R$ 4.000,00")
    expect(n(screen.getByTestId("kpi-saldo-90d").textContent)).toContain("R$ 12.600,00")
    expect(screen.getByRole("columnheader", { name: "Saldo após" })).toBeInTheDocument()
    expect(n(screen.getByTestId("linha-10").textContent)).toContain("R$ 9.100,00")
    expect(screen.getByTestId("linha-10").textContent).toContain("vencido")
    expect(screen.getByTestId("linha-10").textContent).toContain("01/12/2026")
  })

  it("sem projeção, a coluna 'Saldo após' some e o saldo é N/D", async () => {
    const sem: Dados = {
      ...previstosFixture, tem_projecao: false,
      kpis: { ...previstosFixture.kpis, saldo_hoje: null, saldo_90d: null },
      kpis_tom: { vencidos: "negativo", saldo_90d: null },
      linhas: previstosFixture.linhas.map((l) => ({ ...l, saldo_apos: null })),
    }
    mockarApi({ previstos: sem })
    render(<Previstos aoGravar={() => {}} />)
    const kpi = await screen.findByTestId("kpi-saldo-90d")
    expect(kpi.textContent).toContain("N/D")
    expect(kpi.textContent).not.toContain("0,00")
    expect(screen.queryByRole("columnheader", { name: "Saldo após" })).not.toBeInTheDocument()
  })

  it("sem previstos, mostra a mensagem da API e nenhuma tabela", async () => {
    mockarApi({ previstos: { ...previstosFixture, vazio: true, linhas: [], mensagem_vazio: "Nenhuma conta a pagar ou a receber em aberto." } })
    render(<Previstos aoGravar={() => {}} />)
    expect(await screen.findByText("Nenhuma conta a pagar ou a receber em aberto.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    expect(screen.queryByTestId("kpi-vencidos")).not.toBeInTheDocument()
  })

  it("o tom do saldo em 90 dias vem da API", async () => {
    mockarApi({ previstos: { ...previstosFixture, kpis_tom: { vencidos: null, saldo_90d: "negativo" } } })
    render(<Previstos aoGravar={() => {}} />)
    await screen.findByTestId("kpi-saldo-90d")
    expect(screen.getByText(/R\$\s12\.600,00/).getAttribute("style")).toContain("var(--cor-negativo)")
  })
})
