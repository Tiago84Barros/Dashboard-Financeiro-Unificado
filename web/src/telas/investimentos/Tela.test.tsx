import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { baseInvFixture, dashInvFixture, depsInvFixture, histInvFixture, impostoRendaFixture, inteligenciaFixture, macroInvFixture, mockarApi, provAtivoFixture, visaoGeralFixture } from "@/test/investimentos"
import { TelaInvestimentos } from "./Tela"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

beforeEach(() => { window.location.hash = "#/investimentos" })
afterEach(() => vi.unstubAllGlobals())

describe("Tela Investimentos", () => {
  it("mostra título e as sete abas sem os textos do cabeçalho", async () => {
    mockarApi({ base: baseInvFixture, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture })
    render(<TelaInvestimentos />)
    await screen.findByRole("tablist")
    expect(screen.getByText("📈 Investimentos")).toBeInTheDocument()
    expect(screen.getByRole("banner")).not.toHaveTextContent(/Referência:/)
    expect(screen.queryByText(/Carteira consolidada, proventos/)).toBeNull()
    expect(screen.queryByText(/Para importar arquivos de investimentos/)).toBeNull()
    expect(screen.getAllByRole("tab").map((t) => t.getAttribute("aria-label"))).toEqual(baseInvFixture.abas.map((a) => a.rotulo))
  })

  it("fonte, referência e selos ficam no rodapé recolhido", async () => {
    mockarApi({ base: baseInvFixture, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture })
    render(<TelaInvestimentos />)
    const fonte = await screen.findByTestId("fonte-dados")
    expect(fonte).toHaveTextContent("Fonte dos dados: Dados reais")
    expect(fonte).toHaveTextContent("Referência: ")
    expect(fonte).toHaveTextContent(baseInvFixture.selos[0].rotulo)
  })

  it("aviso de proventos aparece uma vez só", async () => {
    mockarApi({ base: { ...baseInvFixture, avisos: ["Proventos indisponíveis no momento."] }, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture })
    render(<TelaInvestimentos />)
    await screen.findByRole("tablist")
    await screen.findByText(/Patrimônio Total/)
    expect(screen.getAllByText(/Proventos indisponíveis no momento\./)).toHaveLength(1)
  })

  it("aba indisponível diz que ainda está no Streamlit", async () => {
    const base = { ...baseInvFixture, abas: baseInvFixture.abas.map((a) => (a.id === "inteligencia" ? { ...a, disponivel: false } : a)) }
    mockarApi({ base, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture })
    render(<TelaInvestimentos />)
    fireEvent.click(await screen.findByRole("tab", { name: "🧠 Inteligência" }))
    expect(await screen.findByText("Esta aba não está disponível nesta versão.")).toBeInTheDocument()
  })

  it("aba Inteligência abre a tela nova, não o recado do Streamlit", async () => {
    mockarApi({ base: baseInvFixture, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture,
                inteligencia: inteligenciaFixture })
    render(<TelaInvestimentos />)
    fireEvent.click(await screen.findByRole("tab", { name: "🧠 Inteligência" }))
    expect(await screen.findByRole("heading", { name: "🧠 Inteligência dos Ativos" })).toBeInTheDocument()
    expect(screen.queryByText("Esta aba não está disponível nesta versão.")).not.toBeInTheDocument()
  })

  it("aba Análise abre as subabas e a Visão Geral, não o recado do Streamlit", async () => {
    mockarApi({ base: baseInvFixture, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture,
                "visao-geral": visaoGeralFixture })
    render(<TelaInvestimentos />)
    fireEvent.click(await screen.findByRole("tab", { name: "🔍 Análise" }))
    expect(await screen.findByRole("tablist", { name: "Análise do Portfólio" })).toBeInTheDocument()
    expect(await screen.findByTestId("kpi-analise-investido")).toBeInTheDocument()
    expect(screen.queryByText("Esta aba não está disponível nesta versão.")).toBeNull()
  })

  it("aba Imóveis e dívidas abre dentro de Investimentos", async () => {
    mockarApi({ base: baseInvFixture, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture,
                "imoveis-dividas": { aviso: "Não some ao patrimônio.", avisos: [], gravacao_desligada: null, imoveis: [], opcoes: {} } })
    render(<TelaInvestimentos />)
    fireEvent.click(await screen.findByRole("tab", { name: "🏠 Imóveis e dívidas" }))
    expect(await screen.findByText("Nenhum imóvel cadastrado.")).toBeInTheDocument()
    expect(screen.queryByText("Esta aba não está disponível nesta versão.")).toBeNull()
  })

  it("carteira fora do ar não esconde a aba de imóveis", async () => {
    mockarApi({ "imoveis-dividas": { aviso: "Não some ao patrimônio.", avisos: [], gravacao_desligada: null, imoveis: [], opcoes: {} } }, { base: 503 })
    render(<TelaInvestimentos />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Carteira indisponível.")
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "🏠 Imóveis e dívidas" }))
    expect(await screen.findByText("Nenhum imóvel cadastrado.")).toBeInTheDocument()
  })

  it("aba Imposto de Renda abre a tela nova, não o recado do Streamlit", async () => {
    mockarApi({ base: baseInvFixture, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture, ir: impostoRendaFixture })
    render(<TelaInvestimentos />)
    fireEvent.click(await screen.findByRole("tab", { name: "🧾 Imposto de Renda" }))
    expect(await screen.findByText("🧾 Imposto de Renda — renda variável")).toBeInTheDocument()
    expect(screen.queryByText("Esta aba não está disponível nesta versão.")).toBeNull()
  })

  it("aba Histórico abre a tela nova, não o recado do Streamlit", async () => {
    mockarApi({ base: baseInvFixture, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture,
                historico: histInvFixture, "proventos-ativo": provAtivoFixture })
    render(<TelaInvestimentos />)
    fireEvent.click(await screen.findByRole("tab", { name: "📈 Histórico" }))
    expect(await screen.findByText("📈 Evolução Patrimonial")).toBeInTheDocument()
    expect(screen.queryByText("Esta aba não está disponível nesta versão.")).toBeNull()
  })

  it("referência nula mantém a navegação disponível", async () => {
    mockarApi({ base: { ...baseInvFixture, meta: { ...baseInvFixture.meta, referencia: null } }, dashboard: dashInvFixture, macro: macroInvFixture, dependencias: depsInvFixture })
    render(<TelaInvestimentos />)
    expect(await screen.findByRole("tablist")).toBeInTheDocument()
  })

  it("base com 503 mostra o erro", async () => {
    mockarApi({}, { base: 503 })
    render(<TelaInvestimentos />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Carteira indisponível.")
  })
})
