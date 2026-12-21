import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ipcaOkSintetica, ipcaSemCestaSintetica, mockarApi } from "@/test/controle_financeiro"
import { IpcaPessoalV2 } from "./IpcaPessoalV2"
import type { EstadoIpcaV2, IpcaPessoalV2 as Dados } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

async function abrir(dados: Dados = ipcaOkSintetica) {
  const api = mockarApi({ "ipca-pessoal-v2": dados })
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
    expect(screen.getByRole("img", { name: /IPCA/ })).toBeTruthy()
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
    expect(screen.queryByRole("img")).toBeNull()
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
    expect(await screen.findByText(/Não foi possível carregar/)).toBeTruthy()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeTruthy()
  })

  it("mostra os avisos da API", async () => {
    await abrir({ ...ipcaOkSintetica, avisos: ["Aviso de teste do IBGE."] })
    expect(screen.getByText(/Aviso de teste do IBGE\./)).toBeTruthy()
  })
})
