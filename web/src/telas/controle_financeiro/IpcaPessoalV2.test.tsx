import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ipcaOkSintetica, ipcaSemCestaSintetica, mockarApi, retrospectivaSintetica } from "@/test/controle_financeiro"
import { IpcaPessoalV2 } from "./IpcaPessoalV2"
import type { EstadoIpcaV2, IpcaPessoalV2 as Dados } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

async function abrir(dados: Dados = ipcaOkSintetica) {
  const api = mockarApi({ "ipca-pessoal-v2": dados, retrospectiva: retrospectivaSintetica })
  render(<IpcaPessoalV2 />)
  await screen.findByText("Dados de demonstração")
  return api
}

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=ipca_pessoal_v2" })
afterEach(() => vi.unstubAllGlobals())

describe("aba Inflação pessoal", () => {
  it("mostra título, legenda, selo, aviso beta, KPIs, janela e gráfico", async () => {
    await abrir()
    expect(screen.getByRole("heading", { name: "Inflação pessoal" })).toBeTruthy()
    expect(screen.getByText("A inflação da sua cesta declarada de subitens, medida pelo método Laspeyres puro com variações oficiais do IBGE.")).toBeTruthy()
    expect(screen.getByText("Dados de demonstração")).toBeTruthy()
    expect(screen.getByRole("note").querySelector("strong")?.textContent).toBe("Validação pendente.")
    expect(within(screen.getByTestId("kpi-ipca-pessoal")).getByText("4,62%")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-ipca-oficial")).getByText("3,02%")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-ipca-diferenca")).getByText("+1,60 p.p.")).toBeTruthy()
    expect(screen.getByText("Janela: 01/2022 a 02/2022.")).toBeTruthy()
    // O acumulado começa na vigência (início da janela), não no mês-base.
    expect(within(screen.getByTestId("kpi-ipca-pessoal")).getByText("Acumulado desde 01/2022")).toBeTruthy()
    expect(screen.queryByText(/mês-base/)).toBeNull()
    expect(screen.getByRole("img", { name: (n) => /IPCA/.test(n) && !/Acumulado em 12 meses/.test(n) })).toBeTruthy()
  })

  it("KPI sem valor mostra N/D, nunca 0,00%", async () => {
    const k = ipcaOkSintetica.kpis!
    await abrir({ ...ipcaOkSintetica, kpis: { ...k, pessoal: { valor: null, tom: "info" } } })
    const card = screen.getByTestId("kpi-ipca-pessoal")
    expect(within(card).getByText("N/D")).toBeTruthy()
    expect(card.textContent).not.toContain("0,00%")
  })

  it("sem cesta: mostra a mensagem, mantém aviso beta e selo, e não mostra KPIs nem gráfico", async () => {
    await abrir(ipcaSemCestaSintetica)
    expect(screen.getByText(/Nenhuma cesta criada ainda/).getAttribute("role")).toBe("status")
    expect(screen.getByRole("note")).toBeTruthy()
    expect(screen.queryByTestId("kpi-ipca-pessoal")).toBeNull()
    expect(screen.queryByRole("img", { name: (n) => !/Acumulado em 12 meses/.test(n) })).toBeNull()
  })

  it.each<[EstadoIpcaV2]>([["cesta_indisponivel"], ["aguardando_ibge"], ["catalogo_diferente"], ["sem_pontos"]])(
    "estado %s mostra a própria mensagem, em alerta ou em status conforme o tom",
    async (estado) => {
      for (const tom of ["alerta", "negativo", "info"] as const) {
        const texto = `Mensagem de ${estado} (${tom}).`
        mockarApi({ "ipca-pessoal-v2": { ...ipcaSemCestaSintetica, estado, mensagem: { texto, tom } } })
        const r = render(<IpcaPessoalV2 />)
        const el = await screen.findByText(texto)
        expect(el.getAttribute("role")).toBe(tom === "info" ? "status" : "alert")
        expect(screen.queryByTestId("kpi-ipca-pessoal")).toBeNull()
        r.unmount()
      }
    },
  )

  it("limitações e pré-registro ficam fechados e abrem ao clicar", async () => {
    await abrir()
    const lim = screen.getByText("Limitações e metodologia completa").closest("details")!
    const pre = screen.getByText("Pré-registro da validação de identidade").closest("details")!
    expect(lim.open).toBe(false)
    expect(pre.open).toBe(false)
    fireEvent.click(screen.getByText("Limitações e metodologia completa"))
    fireEvent.click(screen.getByText("Pré-registro da validação de identidade"))
    expect(lim.querySelector("ol strong")?.textContent).toBe("IPCA oficial")
    expect(pre.textContent).toContain('"mes_base": "2021-12"')
  })

  it("oferece o formulário da cesta, fechado, e não fala mais em Streamlit", async () => {
    await abrir()
    expect(screen.getByRole("button", { name: "🧺 Criar nova cesta pessoal" })).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByText(/Streamlit/)).toBeNull()
  })

  it("erro da API mostra a falha e o botão para tentar de novo", async () => {
    mockarApi({})
    render(<IpcaPessoalV2 />)
    expect((await screen.findAllByText(/Não foi possível carregar/)).length).toBeGreaterThan(0)
    expect(screen.getAllByRole("button", { name: "Tentar de novo" }).length).toBeGreaterThan(0)
  })

  it("mostra os avisos da API", async () => {
    await abrir({ ...ipcaOkSintetica, avisos: ["Aviso de teste do IBGE."] })
    expect(screen.getByText(/Aviso de teste do IBGE\./)).toBeTruthy()
  })
})

describe("seus últimos 12 meses, pelos gastos reais", () => {
  it("mostra os três números, a janela, a tabela por grupo e o aviso", async () => {
    await abrir()
    await screen.findByText("Seus últimos 12 meses, pelos gastos reais")
    const cartao = await screen.findByTestId("kpi-retro-pessoal")
    expect(within(cartao).getByText("5,11%")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-retro-oficial")).getByText("4,82%")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-retro-diferenca")).getByText("+0,29 p.p.")).toBeTruthy()
    expect(screen.getByText(/Preços de 12\/2025 a 11\/2026/)).toBeTruthy()
    expect(screen.getByText("Grupo A teste")).toBeTruthy()
    expect(screen.getByText("60,0%")).toBeTruthy()
    expect(screen.getByText(/Simulação para trás/)).toBeTruthy()
  })

  it("sem gasto na janela, mostra o recado e nenhum número", async () => {
    mockarApi({
      "ipca-pessoal-v2": ipcaOkSintetica,
      retrospectiva: { estado: "sem_gasto", mensagem: "Sem gasto na janela.", aviso: "x" },
    })
    render(<IpcaPessoalV2 />)
    expect(await screen.findByText("Sem gasto na janela.")).toBeTruthy()
    expect(screen.queryByTestId("kpi-retro-pessoal")).toBeNull()
  })
})
