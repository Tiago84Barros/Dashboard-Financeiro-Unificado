import { render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mockarApi, visaoGeralFixture } from "@/test/cnpj"
import type { VisaoGeral as Dados } from "./tipos"
import { VisaoGeral } from "./VisaoGeral"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const com = (kpis: Partial<Dados["kpis"]>, resto: Partial<Dados> = {}): Dados =>
  ({ ...visaoGeralFixture, ...resto, kpis: { ...visaoGeralFixture.kpis, ...kpis } })

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("Visão geral", () => {
  it("mostra os quatro KPIs com o tom que a API mandou", async () => {
    mockarApi({ "visao-geral": visaoGeralFixture })
    render(<VisaoGeral />)
    expect(n((await screen.findByTestId("kpi-receita")).textContent)).toContain("R$ 120.000,00")
    expect(n(screen.getByTestId("kpi-resultado").textContent)).toContain("R$ 30.000,00")
    expect(screen.getByTestId("kpi-resultado").textContent).toContain("margem 25%")
    expect(screen.getByText("R$ 30.000,00").getAttribute("style")).toContain("var(--cor-positivo)")
    expect(n(screen.getByTestId("kpi-saldo").textContent)).toContain("R$ 45.000,50")
    expect(screen.getByTestId("kpi-sem-categoria").textContent).toContain("2")
    expect(screen.getByTestId("kpi-sem-categoria").textContent).toContain("R$ 800,00".replace(" ", " "))
    expect(screen.getByText("2").getAttribute("style")).toContain("var(--cor-negativo)")
  })

  it("saldo nulo mostra N/D e nunca R$ 0,00", async () => {
    mockarApi({ "visao-geral": com({ saldo: null }) })
    render(<VisaoGeral />)
    const saldo = await screen.findByTestId("kpi-saldo")
    expect(saldo.textContent).toContain("N/D")
    expect(saldo.textContent).not.toContain("0,00")
  })

  it("margem nula diz que não há receita; tudo classificado sem pendência", async () => {
    mockarApi({ "visao-geral": com({ margem: null, sem_categoria_n: 0, sem_categoria_total: 0 },
      { kpis_tom: { resultado_ano: "negativo", sem_categoria: null }, nota_sem_categoria: null }) })
    render(<VisaoGeral />)
    expect((await screen.findByTestId("kpi-resultado")).textContent).toContain("sem receita")
    expect(screen.getByTestId("kpi-sem-categoria").textContent).toContain("tudo classificado")
    expect(screen.queryByText(/fica fora da DRE/)).not.toBeInTheDocument()
  })

  it("a conferência leva o texto e o tom da API", async () => {
    mockarApi({ "visao-geral": com({}, { conferencia: { ...visaoGeralFixture.conferencia!, tom: "alerta", texto: "Conferência: diferença de R$ 10,00." } }) })
    render(<VisaoGeral />)
    const conf = await screen.findByTestId("conferencia")
    expect(conf.textContent).toContain("Conferência: diferença de R$ 10,00.")
    expect(conf.getAttribute("data-tom")).toBe("alerta")
  })

  it("sem conferência, não desenha o bloco", async () => {
    mockarApi({ "visao-geral": com({}, { conferencia: null }) })
    render(<VisaoGeral />)
    await screen.findByTestId("kpi-receita")
    expect(screen.queryByTestId("conferencia")).not.toBeInTheDocument()
  })

  it("mostra a nota de movimento sem categoria e os avisos de fonte", async () => {
    mockarApi({ "visao-geral": com({}, { avisos: ["Fonte indisponível: saldos do extrato (Erro)."] }) })
    render(<VisaoGeral />)
    expect(await screen.findByText(/fica fora da DRE/)).toBeInTheDocument()
    expect(screen.getByText(/Fonte indisponível: saldos do extrato/)).toBeInTheDocument()
  })

  it("desenha os gráficos do ano", async () => {
    mockarApi({ "visao-geral": visaoGeralFixture })
    render(<VisaoGeral />)
    expect(await screen.findByRole("img", { name: /entradas e saídas/i })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: /resultado/i })).toBeInTheDocument()
  })
})
