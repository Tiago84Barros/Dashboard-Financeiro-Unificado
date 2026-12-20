import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { depsInvFixture, macroInvFixture, mockarApi } from "@/test/investimentos"
import { DependenciasMacro, Macro } from "./Macro"
import type { DependenciasInvest } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/[\u00a0\u202f]/g, " ")

afterEach(() => vi.unstubAllGlobals())

async function abrir(deps: DependenciasInvest = depsInvFixture, macro = macroInvFixture) {
  mockarApi({ macro, dependencias: deps })
  render(<><Macro /><DependenciasMacro /></>)
  await screen.findByTestId("kpi-macro-selic")
}

describe("Cenário macro", () => {
  it("seis KPIs formatados; fonte fora vira 'indisponível'", async () => {
    await abrir()
    const t = (id: string) => n(screen.getByTestId(`kpi-macro-${id}`).textContent)
    expect(t("selic")).toContain("10,50%")
    expect(t("ipca_12m")).toContain("4,25%")
    expect(t("cdi")).toContain("indisponível")
    expect(t("usdbrl")).toContain("R$ 5,4322")
    expect(t("ibovespa")).toContain("130,2k")
    expect(t("sp500")).toContain("6,0k")
    expect(screen.getByText("Dados atualizados a cada 15 minutos")).toBeInTheDocument()
    expect(screen.getByText(/Fontes: BCB\/SGS/)).toBeInTheDocument()
  })

  it("macro fora do ar não derruba as dependências", async () => {
    mockarApi({ dependencias: depsInvFixture }, { macro: 503 })
    render(<><Macro /><DependenciasMacro /></>)
    expect(await screen.findByText("📐 Dependências Macro do Portfólio")).toBeInTheDocument()
  })
})

describe("Dependências macro", () => {
  it("explicação, alerta, barras, leitura e como calcula", async () => {
    await abrir()
    expect(await screen.findByText("📐 Dependências Macro do Portfólio")).toBeInTheDocument()
    expect(screen.getByText("não somam 100%")).toBeInTheDocument()
    expect(screen.getByRole("note", { name: "Alerta de concentração" })).toHaveTextContent("Brasil / Risco Fiscal")
    expect(screen.getByRole("img", { name: "Dependências macro por fator" })).toBeInTheDocument()
    const leitura = screen.getByRole("list", { name: "Leitura por fator" })
    const itens = within(leitura).getAllByRole("listitem")
    expect(itens).toHaveLength(6)
    expect(itens[0]).toHaveTextContent("Brasil / Risco Fiscal")
    expect(itens[0]).toHaveTextContent("76/100 · Alta")
    expect(screen.getByText("70–100 alta")).toBeInTheDocument()
    expect(screen.getByText(/Como é calculado/)).toBeInTheDocument()
  })

  it("sem alocação mostra a frase e nada mais", async () => {
    await abrir({ ...depsInvFixture, fatores: [], leitura: [], soma: 0, explicacao: null, alerta: null,
                  como_calcula: null, vazio: "Sem dados de alocação para calcular dependências macro.", ativos: null })
    expect(await screen.findByText("Sem dados de alocação para calcular dependências macro.")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: "Dependências macro por fator" })).toBeNull()
    expect(screen.queryByText("🧭 Ativos expostos aos fatores macro")).toBeNull()
  })

  it("sem alerta quando a API não manda", async () => {
    await abrir({ ...depsInvFixture, alerta: null })
    await screen.findByText("📐 Dependências Macro do Portfólio")
    expect(screen.queryByRole("note", { name: "Alerta de concentração" })).toBeNull()
  })
})

describe("Ativos expostos", () => {
  it("abre no fator padrão, com explicação, barras e tabela", async () => {
    await abrir()
    expect(await screen.findByText("🧭 Ativos expostos aos fatores macro")).toBeInTheDocument()
    const sel = screen.getByLabelText("Fator macro") as HTMLSelectElement
    expect(sel.value).toBe("Brasil / Risco Fiscal")
    expect(within(sel).getAllByRole("option")).toHaveLength(6)
    expect(screen.getByText("peso do ativo na carteira × sensibilidade da classe").tagName).toBe("CODE")
    const tabela = screen.getByRole("table", { name: "Ativos expostos ao fator" })
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("60,00%")
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("90/100")
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("54,00 p.p.")
    expect(within(tabela).getByRole("button", { name: "Peso na carteira" })).toHaveAttribute("title", "Participação do ativo no valor de mercado.")
    expect(screen.getByText(/Sensibilidades são coeficientes fixos/)).toBeInTheDocument()
  })

  it("trocar o fator troca a tabela e a explicação", async () => {
    await abrir()
    const sel = await screen.findByLabelText("Fator macro")
    fireEvent.change(sel, { target: { value: "Bolsa Brasil" } })
    const tabela = screen.getByRole("table", { name: "Ativos expostos ao fator" })
    expect(n(within(tabela).getByTestId("linha-0").textContent)).toContain("51,00 p.p.")
    expect(screen.getByText("Bolsa Brasil", { selector: "em" })).toBeInTheDocument()
  })
})
