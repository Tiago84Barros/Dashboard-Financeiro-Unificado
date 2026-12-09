import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import {
  balancoFixture, baseFixture, dreFixture, impostosFixture, lancamentosFixture, mockarApi,
  previstosFixture, visaoGeralFixture,
} from "@/test/cnpj"
import { TelaControleCnpj } from "./Tela"

const corpos = {
  base: baseFixture, "visao-geral": visaoGeralFixture, lancamentos: lancamentosFixture,
  previstos: previstosFixture, dre: dreFixture, balanco: balancoFixture, impostos: impostosFixture,
}

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("Tela Controle CNPJ", () => {
  it("cabeçalho com razão social e CNPJ formatado", async () => {
    mockarApi(corpos)
    render(<TelaControleCnpj />)
    expect(await screen.findByRole("heading", { name: "Controle CNPJ" })).toBeInTheDocument()
    expect(screen.getByText("Empresa Exemplo Ltda")).toBeInTheDocument()
    expect(screen.getByText(/11\.222\.333\/0001-81/)).toBeInTheDocument()
  })

  it("seis abas, na ordem e com os rótulos do Streamlit", async () => {
    mockarApi(corpos)
    render(<TelaControleCnpj />)
    await screen.findByRole("tablist")
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
      "📊 Visão geral", "🧾 Lançamentos", "📅 A pagar e receber", "📈 DRE", "⚖️ Balanço", "🧮 Impostos",
    ])
  })

  it("avisa que a tela é só de leitura e não tem formulário", async () => {
    mockarApi(corpos)
    const { container } = render(<TelaControleCnpj />)
    expect(await screen.findByText(/Somente leitura\. Para lançar, classificar ou dar baixa, use o app Streamlit/)).toBeInTheDocument()
    expect(container.querySelector("form")).toBeNull()
  })

  it("abre na Visão geral e só busca a rota da aba aberta", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleCnpj />)
    await screen.findByTestId("kpi-receita")
    const rotas = api.chamadas.map((u) => u.pathname.split("/").pop())
    expect(rotas.sort()).toEqual(["base", "visao-geral"])
  })

  it("trocar de aba busca só a rota dela e guarda a aba na URL", async () => {
    const api = mockarApi(corpos)
    render(<TelaControleCnpj />)
    await screen.findByTestId("kpi-receita")
    fireEvent.click(screen.getByRole("tab", { name: "📈 DRE" }))
    await screen.findByTestId("dre-resultado")
    expect(window.location.hash).toContain("aba=dre")
    const rotas = api.chamadas.map((u) => u.pathname.split("/").pop())
    expect(rotas.sort()).toEqual(["base", "dre", "visao-geral"])
  })

  it("a aba da URL abre direto", async () => {
    window.location.hash = "#/controle_cnpj?aba=impostos"
    mockarApi(corpos)
    render(<TelaControleCnpj />)
    expect(await screen.findByTestId("kpi-das")).toBeInTheDocument()
  })

  it("sem lançamentos, mostra a mensagem da API e as abas continuam", async () => {
    mockarApi({ ...corpos, base: { ...baseFixture, n_lancamentos: 0, mensagem_sem_lancamentos: "Nenhum lançamento da empresa ainda." } })
    render(<TelaControleCnpj />)
    expect(await screen.findByText("Nenhum lançamento da empresa ainda.")).toBeInTheDocument()
    expect(screen.getAllByRole("tab")).toHaveLength(6)
  })

  it("sem empresa cadastrada, o cabeçalho usa o nome padrão e não inventa CNPJ", async () => {
    mockarApi({ ...corpos, base: { ...baseFixture, empresa: null } })
    render(<TelaControleCnpj />)
    expect(await screen.findByText("Financeiro da empresa")).toBeInTheDocument()
    expect(screen.queryByText(/CNPJ \d/)).not.toBeInTheDocument()
  })

  it("API fora do ar mostra o erro com 'Tentar de novo'", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Não foi possível ler o financeiro da empresa." }), { status: 503 })))
    render(<TelaControleCnpj />)
    expect(await screen.findByText(/Não foi possível ler o financeiro da empresa/)).toBeInTheDocument()
    await waitFor(() => expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument())
  })
})
