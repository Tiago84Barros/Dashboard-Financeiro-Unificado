import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/investimentos"
import { TelaPortfolioGlobal } from "./Tela"
import type { PortfolioGlobal } from "./tipos"

beforeEach(() => { window.location.hash = "#/portfolio_global" })
afterEach(() => vi.unstubAllGlobals())

const chamadas = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map(([u]) => new URL(u))

const base = {
  titulo: "🌐 Portfólio Global",
  subtitulo: "As três carteiras lidas como um único patrimônio.",
  nota: "Na web, esta tela só lê.",
}

const cheio: PortfolioGlobal = {
  ...base,
  info: null,
  avisos: ["P/L agregado: sem dado disponível"],
  detalhes: ["Qualidade Empresas B3: cobertura 100% · 2 ativos"],
  alocacao: {
    alvos: [{ id: "b3", titulo: "Empresas B3", valor: "50,0%" }, { id: "fii", titulo: "FIIs", valor: "25,0%" }],
    total: "R$ 100.000",
    renda_fixa: "10,0%",
  },
  leitura: {
    concentracao: [
      { id: "posicoes", titulo: "Posições efetivas", cor: "#5B8DEF", valor: "3,9", detalhe: "maior: AAAA3 · 30.0%", ajuda: "1/HHI" },
      { id: "gini", titulo: "Desigualdade (Gini)", cor: "#F472B6", valor: "0,07", detalhe: null, ajuda: "0 = iguais" },
    ],
    top_n: [{ id: "top1", titulo: "Top 1", cor: "#F97316", valor: "30,0%", ajuda: "a maior" }],
    metricas: {
      cartoes: [{ id: "pl", titulo: "P/L agregado", valor: "—", cor: "#5B8DEF" }],
      nota: "Usa **earnings yield ponderado**.",
    },
    qualidade: { nota: "Escalas diferentes.", itens: [{ id: "b3", titulo: "Empresas B3", valor: "62,0", cor: "#A78BFA" }], vazio: null },
    composicao: {
      classes: [{
        id: "b3", titulo: "Empresas B3 · 50.0% do patrimônio · 2 ativos",
        ativos: [
          { symbol: "AAAA3", peso: "30,00%", apoio: "Alfa SA · Empresas B3 · Financeiro · R$ 30.000", logo: "https://exemplo.invalid/AAAA3.png" },
          { symbol: "BBBB4", peso: "20,00%", apoio: "Beta SA · Empresas B3 · Outros · R$ 20.000", logo: null },
        ],
      }],
      setores: [{ rotulo: "Financeiro", peso: 30, n_ativos: 1 }, { rotulo: "Outros", peso: 20, n_ativos: 1 }],
      paises: [{ rotulo: "BR", peso: 75, n_ativos: 3 }],
    },
  },
}

describe("TelaPortfolioGlobal", () => {
  it("lê a rota e mostra cabeçalho, alocação salva e as seções da leitura", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByRole("heading", { name: "🌐 Portfólio Global" })).toBeInTheDocument()
    expect(chamadas()[0].pathname).toBe("/api/portfolio-global")
    expect(screen.getByText("Na web, esta tela só lê.")).toBeInTheDocument()

    const aloc = screen.getByTestId("alocacao")
    expect(aloc).toHaveTextContent("Empresas B3: 50,0%")
    expect(aloc).toHaveTextContent("Renda fixa: 10,0%")
    expect(aloc).toHaveTextContent("Total de referência: R$ 100.000")

    const conc = screen.getByTestId("kpi-concentracao-posicoes")
    expect(conc).toHaveTextContent("3,9")
    expect(conc).toHaveTextContent("maior: AAAA3 · 30.0%")
    expect(conc.parentElement).toHaveAttribute("title", "1/HHI")
    expect(screen.getByTestId("kpi-top-top1")).toHaveTextContent("30,0%")
    expect(screen.getByTestId("kpi-metricas-pl")).toHaveTextContent("—")
    expect(screen.getByText("earnings yield ponderado").tagName).toBe("STRONG")
    expect(screen.getByTestId("kpi-qualidade-b3")).toHaveTextContent("62,0")
  })

  it("composição por ativo agrupa por classe, com logo quando há", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    const secao = await screen.findByRole("region", { name: "Empresas B3 · 50.0% do patrimônio · 2 ativos" })
    const a = within(secao).getByTestId("ativo-AAAA3")
    expect(a).toHaveTextContent("30,00%")
    expect(a).toHaveTextContent("Alfa SA · Empresas B3 · Financeiro · R$ 30.000")
    expect(a.querySelector("img")).toHaveAttribute("src", "https://exemplo.invalid/AAAA3.png")
    expect(within(secao).getByTestId("ativo-BBBB4").querySelector("img")).toBeNull()
  })

  it("abas Por setor e Por país mostram as tabelas da API", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    fireEvent.click(await screen.findByRole("tab", { name: "Por setor" }))
    const setor = await screen.findByRole("table", { name: "Por setor" })
    expect(within(setor).getByText("Financeiro")).toBeInTheDocument()
    expect(within(setor).getByText("Outros")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "Por país" }))
    expect(within(await screen.findByRole("table", { name: "Por país" })).getByText("BR")).toBeInTheDocument()
  })

  it("avisos recolhidos com contagem e detalhe técnico à parte", async () => {
    mockarApi({ "portfolio-global": cheio })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByText("⚠️ Dados que faltaram nesta análise (1)")).toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Avisos" })).toHaveTextContent("P/L agregado: sem dado disponível")
    expect(screen.getByText("Detalhe técnico")).toBeInTheDocument()
    expect(screen.getByText("Qualidade Empresas B3: cobertura 100% · 2 ativos")).toBeInTheDocument()
  })

  it("sem alvo: mostra só a mensagem, sem seções nem alocação", async () => {
    mockarApi({ "portfolio-global": { ...base, info: "Defina a alocação-alvo.", avisos: [], detalhes: [],
                                      alocacao: { alvos: [], total: null, renda_fixa: null }, leitura: null } })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByText("Defina a alocação-alvo.")).toBeInTheDocument()
    expect(screen.queryByTestId("alocacao")).not.toBeInTheDocument()
    expect(screen.queryByText("Concentração")).not.toBeInTheDocument()
    expect(screen.queryByText(/Dados que faltaram/)).not.toBeInTheDocument()
  })

  it("qualidade sem score mostra o texto da API no lugar dos cartões", async () => {
    mockarApi({ "portfolio-global": { ...cheio, leitura: { ...cheio.leitura!, qualidade: { nota: "n", itens: [], vazio: "Sem score." } } } })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByText("Sem score.")).toBeInTheDocument()
    expect(screen.queryByTestId("qualidade")).not.toBeInTheDocument()
  })

  it("API fora do ar: mostra o erro e o botão de tentar de novo", async () => {
    mockarApi({}, { "portfolio-global": 503 })
    render(<TelaPortfolioGlobal />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar")
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
