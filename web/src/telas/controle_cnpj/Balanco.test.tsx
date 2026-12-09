import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { balancoFixture, mockarApi } from "@/test/cnpj"
import { Balanco } from "./Balanco"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("Balanço", () => {
  it("abre na data de hoje (sem parâmetro) e mostra ativo, passivo e patrimônio líquido", async () => {
    const api = mockarApi({ balanco: balancoFixture })
    render(<Balanco />)
    expect(n((await screen.findByTestId("kpi-ativo")).textContent)).toContain("R$ 20.000,00")
    expect(n(screen.getByTestId("kpi-passivo").textContent)).toContain("R$ 5.000,00")
    expect(n(screen.getByTestId("kpi-pl").textContent)).toContain("R$ 15.000,00")
    expect(screen.getByText("Caixa")).toBeInTheDocument()
    expect(screen.getByText("Contas a pagar")).toBeInTheDocument()
    expect(screen.getByText("Capital e lucros")).toBeInTheDocument()
    expect(n(screen.getByTestId("balanco-passivo-mais-pl").textContent)).toContain("R$ 20.000,00")
    expect(api.ultima("balanco")!.searchParams.has("data")).toBe(false)
    expect(screen.getByText("Balanço gerencial, montado com o que o app tem.")).toBeInTheDocument()
  })

  it("escolher outra data guarda na URL e busca de novo", async () => {
    const api = mockarApi({ balanco: balancoFixture })
    render(<Balanco />)
    await screen.findByTestId("kpi-ativo")
    fireEvent.change(screen.getByLabelText("Data do balanço"), { target: { value: "2026-11-30" } })
    await waitFor(() => expect(api.ultima("balanco")!.searchParams.get("data")).toBe("2026-11-30"))
    expect(window.location.hash).toContain("data=2026-11-30")
  })

  it("data da URL que não existe mais cai em hoje", async () => {
    window.location.hash = "#/controle_cnpj?data=1999-01-01"
    const api = mockarApi({ balanco: balancoFixture })
    render(<Balanco />)
    await screen.findByTestId("kpi-ativo")
    await waitFor(() => expect(api.ultima("balanco")!.searchParams.has("data")).toBe(false))
  })

  it.each(["2026-02-30", "lixo", "2026-13-01"])("data inválida na URL (%s) nem chega à API: abre em hoje", async (ruim) => {
    window.location.hash = `#/controle_cnpj?data=${ruim}`
    const api = mockarApi({ balanco: balancoFixture })
    render(<Balanco />)
    expect(await screen.findByTestId("kpi-ativo")).toBeInTheDocument()
    expect(api.chamadas.filter((u) => u.pathname.endsWith("/balanco")).every((u) => !u.searchParams.has("data"))).toBe(true)
    expect(screen.getByLabelText("Data do balanço")).toBeInTheDocument()
  })

  it("sem saldo de abertura (balanco nulo), mostra a frase da API e nenhum total", async () => {
    mockarApi({ balanco: { ...balancoFixture, balanco: null, balanco_tom: null, notas: ["Sem saldo de abertura não há caixa, e sem caixa não há balanço."] } })
    render(<Balanco />)
    expect(await screen.findByText(/Sem saldo de abertura não há caixa/)).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-ativo")).not.toBeInTheDocument()
    expect(screen.queryByText(/R\$/)).not.toBeInTheDocument()
  })
})
