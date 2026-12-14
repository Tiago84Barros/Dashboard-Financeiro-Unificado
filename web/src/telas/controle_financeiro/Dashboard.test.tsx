import { cloneElement, isValidElement, type ReactElement } from "react"
import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { dashboardFixture, mockarApi } from "@/test/controle_financeiro"
import { Dashboard } from "./Dashboard"
import type { Dashboard as Dados } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const recharts = await original<typeof import("recharts")>()
  return {
    ...recharts,
    ResponsiveContainer: ({ children }: { children: ReactElement }) =>
      isValidElement(children) ? cloneElement(children as ReactElement<{ width?: number; height?: number }>, { width: 640, height: 300 }) : null,
  }
})

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const com = (resto: Partial<Dados>): Dados => ({ ...dashboardFixture, ...resto })

async function abrir(dados: Dados) {
  mockarApi({ dashboard: dados })
  render(<Dashboard ano={2026} mes={12} />)
  await screen.findByTestId("kpi-renda")
}

afterEach(() => vi.unstubAllGlobals())

describe("Dashboard do Controle Financeiro", () => {
  it("busca o mês pedido", async () => {
    const api = mockarApi({ dashboard: dashboardFixture })
    render(<Dashboard ano={2026} mes={11} />)
    await screen.findByTestId("kpi-renda")
    expect(api.ultima("dashboard")?.searchParams.get("ano")).toBe("2026")
    expect(api.ultima("dashboard")?.searchParams.get("mes")).toBe("11")
  })

  it("mostra os 4 KPIs em pt-BR, com a cor do tom da API", async () => {
    await abrir(dashboardFixture)
    expect(n(screen.getByTestId("kpi-renda").textContent)).toContain("R$ 10.000,00")
    expect(n(screen.getByTestId("kpi-despesas").textContent)).toContain("R$ 6.000,50")
    expect(n(screen.getByTestId("kpi-saldo").textContent)).toContain("R$ 4.000,00")
    expect(screen.getByTestId("kpi-saldo").textContent).toContain("Receitas − despesas; aportes não são despesas.")
    const comprometido = screen.getByTestId("kpi-comprometido")
    expect(comprometido.textContent).toContain("60,00%")
    expect(comprometido.innerHTML).toContain("var(--cor-alerta)")
    expect(screen.getByTestId("kpi-saldo").innerHTML).toContain("var(--cor-positivo)")
  })

  it("comprometido nulo mostra N/D, nunca 0%", async () => {
    await abrir(com({ kpis: { ...dashboardFixture.kpis, comprometido: { valor: null, tom: "info", descricao: "Sem renda no mês." } } }))
    const k = screen.getByTestId("kpi-comprometido")
    expect(k.textContent).toContain("N/D")
    expect(k.textContent).not.toContain("0,0%")
  })

  it("saldo com valor nulo mostra N/D", async () => {
    await abrir(com({ kpis: { ...dashboardFixture.kpis, saldo: { valor: null, status: null, tom: "info", descricao: "x" } } }))
    expect(screen.getByTestId("kpi-saldo").textContent).toContain("N/D")
  })

  it("tabela de categorias traz % renda quando a API manda mostrar", async () => {
    await abrir(dashboardFixture)
    const tabela = screen.getByRole("table", { name: "Despesas por categoria" })
    expect(within(tabela).getByRole("button", { name: "% renda" })).toBeInTheDocument()
    expect(n(within(tabela).getByTestId("linha-Moradia").textContent)).toContain("R$ 3.000,00")
    expect(within(tabela).getByTestId("linha-Moradia").textContent).toContain("30,0%")
    expect(screen.getByRole("img", { name: "Despesas por categoria" })).toBeInTheDocument()
  })

  it("sem mostrar_pct_renda, a coluna % renda não aparece", async () => {
    await abrir(com({ categorias: { mostrar_pct_renda: false, itens: dashboardFixture.categorias.itens.map((i) => ({ ...i, pct_renda: null })) } }))
    expect(screen.queryByRole("button", { name: "% renda" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Gasto" })).toBeInTheDocument()
  })

  it("sem categorias, diz que não há despesas no mês", async () => {
    await abrir(com({ categorias: { mostrar_pct_renda: true, itens: [] } }))
    expect(screen.getByText("Sem despesas registradas neste mês.")).toBeInTheDocument()
  })

  it("histórico de 6 meses: gráfico com as séries e tabela", async () => {
    await abrir(dashboardFixture)
    expect(screen.getByRole("img", { name: "Últimos 6 meses" })).toBeInTheDocument()
    for (const nome of ["Receitas", "Despesas", "Investimentos"]) {
      expect(screen.getAllByText(nome).length).toBeGreaterThan(0)
    }
    const tabela = screen.getByRole("table", { name: "Últimos 6 meses" })
    expect(n(within(tabela).getByTestId("linha-2026-12").textContent)).toContain("R$ 6.000,50")
  })

  it("as séries do histórico usam as cores do tema", async () => {
    await abrir(dashboardFixture)
    const html = screen.getByRole("img", { name: "Últimos 6 meses" }).innerHTML
    expect(html).toContain("var(--cor-positivo)")
    expect(html).toContain("var(--cor-negativo)")
    expect(html).toContain("var(--cor-info)")
  })

  it("sem histórico, diz que não está disponível", async () => {
    await abrir(com({ historico_6m: [] }))
    expect(screen.getByText("Histórico não disponível.")).toBeInTheDocument()
  })

  it("lançamentos: data dd/mm, sinal e cor pelo tom", async () => {
    await abrir(dashboardFixture)
    const entrada = screen.getByTestId("linha-1")
    expect(entrada.textContent).toContain("05/12")
    expect(n(entrada.textContent)).toContain("+R$ 10.000,00")
    const saida = screen.getByTestId("linha-2")
    expect(n(saida.textContent)).toContain("-R$ 3.000,00")
    expect(saida.innerHTML).toContain("var(--cor-negativo)")
    const aporte = n(screen.getByTestId("linha-3").textContent)
    expect(aporte).toContain("R$ 1.200,00")
    expect(aporte).not.toMatch(/[+-]R\$/)
    const transf = screen.getByTestId("linha-4")
    expect(n(transf.textContent)).not.toMatch(/[+-]R\$/)
    expect(transf.innerHTML).toContain("var(--texto-suave)")
  })

  it("descrição de lançamento é cortada em 38 caracteres", async () => {
    const longa = "A".repeat(50)
    await abrir(com({ lancamentos: { ...dashboardFixture.lancamentos, linhas: [{ ...dashboardFixture.lancamentos.linhas[0], descricao: longa }] } }))
    expect(screen.getByText("A".repeat(38))).toBeInTheDocument()
    expect(screen.queryByText(longa)).not.toBeInTheDocument()
  })

  it("lançamento sem data mostra N/D", async () => {
    await abrir(com({ lancamentos: { ...dashboardFixture.lancamentos, linhas: [{ ...dashboardFixture.lancamentos.linhas[0], data: null }] } }))
    expect(within(screen.getByTestId("linha-1")).getAllByText("N/D").length).toBeGreaterThan(0)
  })

  it("total maior que o limite avisa quantos são exibidos", async () => {
    await abrir(com({ lancamentos: { ...dashboardFixture.lancamentos, total: 40, limite: 30 } }))
    expect(screen.getByText("Exibindo 30 de 40 lançamentos.")).toBeInTheDocument()
  })

  it("total dentro do limite não mostra o aviso de corte", async () => {
    await abrir(dashboardFixture)
    expect(screen.queryByText(/Exibindo/)).not.toBeInTheDocument()
  })

  it("sem lançamentos manuais, diz isso", async () => {
    await abrir(com({ lancamentos: { linhas: [], total: 0, limite: 30 } }))
    expect(screen.getByText("Nenhum lançamento manual cadastrado ainda.")).toBeInTheDocument()
  })

  it("aponta a edição de lançamentos para a aba Tabelas", async () => {
    await abrir(dashboardFixture)
    expect(screen.getByText(/use o Editar da aba Tabelas/i)).toBeInTheDocument()
    expect(screen.queryByText(/segue no app Streamlit/i)).not.toBeInTheDocument()
  })

  it("selo de fonte, aviso do período e avisos aparecem", async () => {
    await abrir(com({
      meta: { fonte_rotulo: "Fallback (mock)", fonte_tom: "negativo", aviso_periodo: "Não há lançamentos liquidados em Dez/2026." },
      avisos: ["Fonte indisponível: aportes."],
    }))
    const selo = screen.getByText("Fallback (mock)")
    expect(selo.getAttribute("style")).toContain("var(--cor-negativo)")
    expect(screen.getByText(/Não há lançamentos liquidados em Dez\/2026/)).toBeInTheDocument()
    expect(screen.getByText(/Fonte indisponível: aportes/)).toBeInTheDocument()
  })

  it("503 mostra a mensagem da API", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Não foi possível ler o controle financeiro." }), { status: 503 })))
    render(<Dashboard ano={2026} mes={12} />)
    expect(await screen.findByText(/Não foi possível ler o controle financeiro/)).toBeInTheDocument()
  })
})
