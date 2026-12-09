import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { baseFixture, dreFixture, mockarApi } from "@/test/cnpj"
import { Dre } from "./Dre"

const tela = () => render(<Dre periodos={baseFixture.periodos} />)

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("DRE", () => {
  it("busca o mês mais novo no período 'mes' e põe os totais em negrito", async () => {
    const api = mockarApi({ dre: dreFixture })
    tela()
    const total = await screen.findByTestId("dre-receita_bruta")
    const url = api.ultima("dre")!
    expect(url.searchParams.get("ano")).toBe("2026")
    expect(url.searchParams.get("mes")).toBe("12")
    expect(url.searchParams.get("periodo")).toBe("mes")
    expect(total).toHaveClass("font-semibold")
    expect(screen.getByTestId("dre-resultado")).toHaveClass("font-semibold")
    expect(screen.getByTestId("dre-receita_servicos")).not.toHaveClass("font-semibold")
    expect(total.textContent?.replace(/ /g, " ")).toContain("R$ 10.000,00")
  })

  it("trocar o período refaz a busca com o código do período", async () => {
    const api = mockarApi({ dre: dreFixture })
    tela()
    await screen.findByTestId("dre-resultado")
    fireEvent.change(screen.getByLabelText("Período"), { target: { value: "12m" } })
    await waitFor(() => expect(api.ultima("dre")!.searchParams.get("periodo")).toBe("12m"))
    expect(window.location.hash).toContain("periodo=12m")
  })

  it("trocar o mês refaz a busca", async () => {
    const api = mockarApi({ dre: dreFixture })
    tela()
    await screen.findByTestId("dre-resultado")
    fireEvent.change(screen.getByLabelText("Mês"), { target: { value: "2026-10" } })
    await waitFor(() => expect(api.ultima("dre")!.searchParams.get("mes")).toBe("10"))
  })

  it("mostra fora do resultado, a nota do regime e o aviso de sem categoria", async () => {
    mockarApi({ dre: dreFixture })
    tela()
    expect(await screen.findByText("Aporte dos sócios")).toBeInTheDocument()
    expect(screen.getByText("Mexem no caixa, não no lucro.")).toBeInTheDocument()
    expect(screen.getByText(/Regime de caixa/)).toBeInTheDocument()
    expect(screen.getByText(/ficaram fora desta DRE/)).toBeInTheDocument()
  })

  it("sem fora do resultado, sem margem e sem pendência, esconde essas partes", async () => {
    mockarApi({ dre: { ...dreFixture, fora_do_resultado: [], nota_fora_do_resultado: null, nota_regime: null, aviso_sem_categoria: null } })
    tela()
    await screen.findByTestId("dre-resultado")
    expect(screen.queryByText("Fora do resultado")).not.toBeInTheDocument()
    expect(screen.queryByText(/Regime de caixa/)).not.toBeInTheDocument()
    expect(screen.queryByText(/ficaram fora desta DRE/)).not.toBeInTheDocument()
  })
})
