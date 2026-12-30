import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { analisesSintetica, baseFixture, cartaoSintetica, corposTabelas, dashboardFixture, ipcaOkSintetica, mockarApi, opcoesLancamentoSintetica } from "@/test/controle_financeiro"
import { mockarGravacao } from "@/test/lancamento"
import { TelaControleFinanceiro } from "./Tela"

const corpos = { base: baseFixture, dashboard: dashboardFixture, analises: analisesSintetica, cartao: cartaoSintetica, "ipca-pessoal-v2": ipcaOkSintetica, ...corposTabelas }

beforeEach(() => { window.location.hash = "#/controle_financeiro" })
afterEach(() => vi.unstubAllGlobals())

describe("Tela Controle Financeiro", () => {
  it("mostra as 6 abas, na ordem e com os rótulos da API", async () => {
    mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByRole("tablist")
    expect(screen.getAllByRole("tab").map((t) => t.getAttribute("aria-label"))).toEqual(baseFixture.secoes.map((s) => s.rotulo))
    expect(screen.getAllByRole("tab")).toHaveLength(6)
  })

  it("abre no Dashboard, com o mês padrão da API", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    expect(api.ultima("dashboard")?.searchParams.get("ano")).toBe("2026")
    expect(api.ultima("dashboard")?.searchParams.get("mes")).toBe("12")
  })

  it("a aba Casa financiada abre a tela dela", async () => {
    mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    fireEvent.click(screen.getByRole("tab", { name: "🏠 Casa financiada" }))
    expect(await screen.findByRole("region", { name: "Casa financiada" })).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Casa financiada" })).not.toBeInTheDocument()
    expect(window.location.hash).toContain("aba=casa_financiada")
  })

  it("salvar um lançamento relê a Casa financiada sem sair da aba", async () => {
    window.location.hash = "#/controle_financeiro?aba=casa_financiada"
    const { lidos } = mockarGravacao({ base: baseFixture, opcoes: opcoesLancamentoSintetica,
      "casa-financiada": { avisos: [], casas: [] } })
    const leituras = () => lidos.filter((c) => c === "/api/casa-financiada").length
    render(<TelaControleFinanceiro />)
    fireEvent.click(await screen.findByRole("button", { name: "➕ Novo lançamento" }))
    fireEvent.change(await screen.findByLabelText("Valor (R$)"), { target: { value: "45.9" } })
    await waitFor(() => expect(leituras()).toBe(1))
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    await waitFor(() => expect(leituras()).toBe(2))
    expect(window.location.hash).toContain("aba=casa_financiada")
  })

  it("a aba Inflação pessoal mostra a tela, busca só ao abrir e não diz 'ainda está no Streamlit'", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    expect(api.ultima("ipca-pessoal-v2")).toBeUndefined()
    fireEvent.click(screen.getByRole("tab", { name: "🧺 Inflação pessoal" }))
    expect(await screen.findByRole("heading", { name: "Inflação pessoal" })).toBeInTheDocument()
    expect(await screen.findByTestId("kpi-ipca-pessoal")).toBeInTheDocument()
    expect(screen.queryByText("Esta seção não está disponível nesta versão.")).not.toBeInTheDocument()
    expect(window.location.hash).toContain("aba=ipca_pessoal")
    expect(screen.queryByTestId("kpi-renda")).not.toBeInTheDocument()
    expect(api.chamadas.filter((u) => u.pathname.endsWith("/dashboard"))).toHaveLength(1)
  })

  it("abrir por ?aba=ipca_pessoal_v2 mostra o título da aba", async () => {
    window.location.hash = "#/controle_financeiro?aba=ipca_pessoal_v2"
    mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    expect(await screen.findByRole("heading", { name: "Inflação pessoal" })).toBeInTheDocument()
  })

  it("a aba Análises mostra a tela de análises, busca o mês e não diz 'ainda está no Streamlit'", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    fireEvent.click(screen.getByRole("tab", { name: "📈 Análises" }))
    expect(await screen.findByTestId("kpi-poupanca")).toBeInTheDocument()
    expect(screen.queryByText("Esta seção não está disponível nesta versão.")).not.toBeInTheDocument()
    expect(window.location.hash).toContain("aba=analises")
    expect(api.ultima("analises")?.searchParams.get("ano")).toBe("2026")
    expect(api.ultima("analises")?.searchParams.get("mes")).toBe("12")
    expect(screen.queryByText("O chat financeiro segue no Streamlit.")).not.toBeInTheDocument()
  })

  it("a aba Tabelas mostra a consulta, a conciliação do mês do topo e os extratos, sem 'ainda está no Streamlit'", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    fireEvent.click(screen.getByRole("tab", { name: "🧾 Tabelas" }))
    expect(await screen.findByTestId("kpi-total-filtrado")).toBeInTheDocument()
    expect(screen.queryByText("Esta seção não está disponível nesta versão.")).not.toBeInTheDocument()
    expect(window.location.hash).toContain("aba=tabelas")
    expect(await screen.findByRole("table", { name: "Extratos bancários importados" })).toBeInTheDocument()
    expect(api.ultima("conciliacao")?.searchParams.get("ano")).toBe("2026")
    expect(api.ultima("conciliacao")?.searchParams.get("mes")).toBe("12")
    expect(screen.getByText('Lançamentos: crie no botão "Novo lançamento" do topo e edite pelo "Editar" de cada linha. Os extratos importados se revisam no "Revisar um movimento" logo acima. A fatura do cartão se categoriza e edita na aba Cartão de Crédito.')).toBeInTheDocument()
  })

  it("a aba Cartão de Crédito mostra o resumo da fatura, busca com o mês do topo e não diz 'ainda está no Streamlit'", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    fireEvent.click(screen.getByRole("tab", { name: "💳 Cartão de Crédito" }))
    expect(await screen.findByTestId("kpi-total-compras")).toBeInTheDocument()
    expect(screen.queryByText("Esta seção não está disponível nesta versão.")).not.toBeInTheDocument()
    expect(window.location.hash).toContain("aba=cartao_credito")
    expect(api.ultima("cartao")?.searchParams.get("ref_ano")).toBe("2026")
    expect(api.ultima("cartao")?.searchParams.get("ref_mes")).toBe("12")
  })

  it("seção não disponível, mesmo com rota conhecida, segue como 'ainda está no Streamlit'", async () => {
    window.location.hash = "#/controle_financeiro?aba=ipca_pessoal_v2"
    mockarApi({ ...corpos, base: { ...baseFixture, secoes: baseFixture.secoes.map((s) => (s.id === "ipca_pessoal_v2" ? { ...s, disponivel: false } : s)) } })
    render(<TelaControleFinanceiro />)
    expect(await screen.findByText("Esta seção não está disponível nesta versão.")).toBeInTheDocument()
  })

  it("?mes=2026-11 busca ano=2026 e mes=11", async () => {
    window.location.hash = "#/controle_financeiro?mes=2026-11"
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    expect(api.ultima("dashboard")?.searchParams.get("mes")).toBe("11")
  })

  it("?mes inválido cai no mês padrão", async () => {
    window.location.hash = "#/controle_financeiro?mes=lixo"
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    expect(api.ultima("dashboard")?.searchParams.get("ano")).toBe("2026")
    expect(api.ultima("dashboard")?.searchParams.get("mes")).toBe("12")
  })

  it("o seletor de mês tem 12 opções e trocar busca o mês escolhido", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleFinanceiro />)
    await screen.findByTestId("kpi-renda")
    const seletor = screen.getByLabelText("Mês") as HTMLSelectElement
    expect(seletor.options).toHaveLength(12)
    fireEvent.change(seletor, { target: { value: "2026-10" } })
    await waitFor(() => expect(api.ultima("dashboard")?.searchParams.get("mes")).toBe("10"))
    expect(window.location.hash).toContain("mes=2026-10")
  })

  it("mostra avisos da base e o aviso do que já se grava na web", async () => {
    mockarApi({ ...corpos, base: { ...baseFixture, avisos: ["Histórico indisponível."] } })
    render(<TelaControleFinanceiro />)
    expect(await screen.findByText(/Histórico indisponível\./)).toBeInTheDocument()
    expect(screen.getByText(/crie no botão abaixo e edite na aba Tabelas/)).toBeInTheDocument()
    expect(screen.queryByText(/Somente leitura/)).not.toBeInTheDocument()
  })

  it("API fora do ar mostra o erro com 'Tentar de novo'", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Não foi possível ler o controle financeiro." }), { status: 503 })))
    render(<TelaControleFinanceiro />)
    expect(await screen.findByText(/Não foi possível ler o controle financeiro/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
