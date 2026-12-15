import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { dashInvFixture, corrInvFixture, depsInvFixture, macroInvFixture, mockarApi } from "@/test/investimentos"
import { Dashboard } from "./Dashboard"
import type { DashboardInvest } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/[\u00a0\u202f]/g, " ")
const com = (resto: Partial<DashboardInvest>): DashboardInvest => ({ ...dashInvFixture, ...resto })

async function abrir(dados: DashboardInvest) {
  mockarApi({ dashboard: dados, macro: macroInvFixture, dependencias: depsInvFixture, correlacao: corrInvFixture })
  render(<Dashboard />)
  await screen.findByTestId("kpi-patrimonio")
}

afterEach(() => vi.unstubAllGlobals())

describe("Dashboard de Investimentos", () => {
  it("mostra os sete KPIs formatados, com o detalhe da API", async () => {
    await abrir(dashInvFixture)
    const texto = (id: string) => n(screen.getByTestId(`kpi-${id}`).textContent)
    expect(texto("patrimonio")).toContain("R$ 1.000,00")
    expect(texto("brasil")).toContain("R$ 800,00")
    expect(texto("exterior")).toContain("R$ 200,00")
    expect(texto("resultado")).toContain("+R$ 200,00")
    expect(texto("resultado")).toContain("Mercado/custo: +25.00% · sem proventos")
    expect(texto("renda")).toContain("R$ 50,00")
    expect(texto("dy")).toContain("5,00%")
    expect(texto("ativos")).toContain("2")
    expect(screen.getAllByTestId(/^kpi-(?!macro-|correlacao-)/)).toHaveLength(7)
  })

  it("valor nulo vira traço", async () => {
    await abrir(com({ kpis: dashInvFixture.kpis.map((k) => (k.id === "dy" ? { ...k, valor: null } : k)) }))
    expect(screen.getByTestId("kpi-dy").textContent).toContain("—")
  })

  it("estado da carteira com aviso", async () => {
    await abrir(com({ estado: { ...dashInvFixture.estado, aviso: "Retorno em BRL indisponível." } }))
    expect(screen.getByText("Retorno em BRL indisponível.")).toBeInTheDocument()
    expect(screen.getAllByText("Diversificação").length).toBeGreaterThan(0)
  })

  it("evolução por snapshots mostra a nota e os proventos do último ponto", async () => {
    await abrir(dashInvFixture)
    expect(screen.getByText("Evolução baseada nos snapshots de posição importados (XP).")).toBeInTheDocument()
    expect(n(screen.getByText(/Proventos acumulados/).textContent)).toContain("R$ 50,00")
  })

  it("evolução por fluxo", async () => {
    await abrir(com({ evolucao: { tipo: "fluxo", nota: "Evolução estimada com base no fluxo de caixa mensal acumulado.", serie: [{ rotulo: "Nov", valor: 900 }, { rotulo: "Dez", valor: 1000 }] } }))
    expect(screen.getByText("Evolução estimada com base no fluxo de caixa mensal acumulado.")).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Evolução patrimonial" })).toBeInTheDocument()
  })

  it("evolução vazia mostra só a nota", async () => {
    await abrir(com({ evolucao: { tipo: "vazio", nota: "Sem dados de fluxo de caixa.", serie: [] } }))
    expect(screen.getByText("Sem dados de fluxo de caixa.")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: "Evolução patrimonial" })).toBeNull()
  })

  it("radar, legenda e ações com as tags", async () => {
    await abrir(dashInvFixture)
    expect(screen.getByRole("img", { name: "Radar de risco" })).toBeInTheDocument()
    expect(screen.getByText("Quanto mais para fora, maior o risco naquele eixo.")).toBeInTheDocument()
    expect(screen.getByText("📋 Revisar concentração")).toBeInTheDocument()
    expect(screen.getByText("⚡ Renda baixa")).toBeInTheDocument()
  })

  it("distribuição com gráficos, e vazia com mensagem", async () => {
    await abrir(dashInvFixture)
    expect(screen.getByRole("img", { name: "Por tipo de investimento" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Valores de mercado por tipo" })).toBeInTheDocument()
  })

  it("distribuição vazia", async () => {
    await abrir(com({ distribuicao: [] }))
    expect(screen.getByText("Sem dados de alocação por classe.")).toBeInTheDocument()
  })

  it("avisos do fim; a nota antiga da correlação não aparece mais", async () => {
    await abrir(com({ avisos: ["Fonte X atrasada."] }))
    expect(screen.queryByText("Correlação entre ativos ainda está no Streamlit.")).toBeNull()
    expect(screen.getByText(/Fonte X atrasada\./)).toBeInTheDocument()
  })

  it("mantém o cenário macro após a Distribuição sem carregar dependências ou correlação", async () => {
    await abrir(dashInvFixture)
    await screen.findByTestId("kpi-macro-selic")
    const distrib = screen.getByText("🟠 Distribuição do Portfólio")
    const macro = screen.getByText("🌐 Cenário Macroeconômico")
    expect(distrib.compareDocumentPosition(macro) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.queryByText(/Dependências Macro do Portfólio/)).toBeNull()
    expect(screen.queryByText(/Ativos expostos aos fatores macro/)).toBeNull()
    expect(screen.queryByRole("table", { name: "Mapa de correlação entre ativos" })).toBeNull()
    expect(screen.queryByText(/Relações entre os pares/)).toBeNull()
    const urls = vi.mocked(fetch).mock.calls.map(([url]) => String(url))
    expect(urls).not.toContainEqual(expect.stringMatching(/\/(dependencias|correlacao)(\?|$)/))
  })

  it("abre e recolhe as análises de forma independente", async () => {
    await abrir(dashInvFixture)
    const macro = screen.getByText("Dependências macro e ativos expostos")
    const corr = screen.getByText("Correlação entre ativos e relações entre os pares")
    fireEvent.click(macro)
    expect(await screen.findByText(/Ativos expostos aos fatores macro/)).toBeVisible()
    expect(corr.closest("details")).not.toHaveAttribute("open")
    fireEvent.click(corr)
    expect(await screen.findByText("Relações entre os pares")).toBeVisible()
    fireEvent.click(macro)
    expect(screen.getByText(/Ativos expostos aos fatores macro/)).not.toBeVisible()
    expect(screen.getByText("Relações entre os pares")).toBeVisible()
    fireEvent.click(corr)
    expect(screen.getByText("Relações entre os pares")).not.toBeVisible()
  })
})
