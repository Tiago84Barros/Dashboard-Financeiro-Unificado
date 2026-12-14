import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { baseFixture, impostosFixture, mockarApi } from "@/test/cnpj"
import type { Impostos as Dados } from "./tipos"
import { Impostos } from "./Impostos"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const tela = () => render(<Impostos periodos={baseFixture.periodos} aoGravar={() => {}} />)
const com = (kpis: Partial<Dados["kpis"]>, resto: Partial<Dados> = {}): Dados =>
  ({ ...impostosFixture, ...resto, kpis: { ...impostosFixture.kpis, ...kpis } })

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("Impostos", () => {
  it("mostra os quatro KPIs e a nota fixa de estimativa", async () => {
    const api = mockarApi({ impostos: impostosFixture })
    tela()
    expect(n((await screen.findByTestId("kpi-receita-mes")).textContent)).toContain("R$ 12.000,00")
    expect(n(screen.getByTestId("kpi-rbt12").textContent)).toContain("R$ 100.000,00")
    expect(screen.getByTestId("kpi-rbt12").textContent).toContain("12 meses anteriores")
    expect(screen.getByTestId("kpi-aliquota").textContent).toContain("6,03%")
    expect(screen.getByTestId("kpi-aliquota").textContent).toContain("Anexo III, faixa 2")
    expect(n(screen.getByTestId("kpi-das").textContent)).toContain("R$ 723,60")
    expect(screen.getByTestId("kpi-das").textContent).toContain("vence em Janeiro/2027")
    expect(screen.getByText(/Estimativa\. O valor oficial é o do PGDAS-D/)).toBeInTheDocument()
    expect(screen.getByText(/Fator R: 30,0%/)).toBeInTheDocument()
    const url = api.ultima("impostos")!
    expect(url.searchParams.get("ano")).toBe("2026")
    expect(url.searchParams.get("mes")).toBe("12")
  })

  it("DAS e alíquota nulos mostram N/D, nunca R$ 0,00", async () => {
    mockarApi({ impostos: com({ das_estimado: null, aliquota_efetiva: null, faixa: null }) })
    tela()
    const das = await screen.findByTestId("kpi-das")
    expect(das.textContent).toContain("N/D")
    expect(das.textContent).not.toContain("0,00")
    expect(screen.getByTestId("kpi-aliquota").textContent).toContain("N/D")
    expect(screen.getByTestId("kpi-aliquota").textContent).toContain("fora do Simples")
  })

  it("mostra o aviso da estimativa e o DAS pago quando a API manda", async () => {
    mockarApi({ impostos: com({}, { aviso_estimativa: "RBT12 acima do teto do Simples.", nota_das_pago: "DAS pago em Janeiro/2027: R$ 700,00." }) })
    tela()
    expect(await screen.findByText("RBT12 acima do teto do Simples.")).toBeInTheDocument()
    expect(screen.getByText("DAS pago em Janeiro/2027: R$ 700,00.")).toBeInTheDocument()
  })

  it("sem aviso nem fator R, esconde essas linhas", async () => {
    mockarApi({ impostos: com({}, { fator_r: null, nota_fator_r: null }) })
    tela()
    await screen.findByTestId("kpi-das")
    expect(screen.queryByText(/Fator R:/)).not.toBeInTheDocument()
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })

  it("o detalhe do RBT12 é o texto pronto da API, sem decisão no front; trocar o mês refaz a busca", async () => {
    const api = mockarApi({ impostos: com({ rbt12_proporcional: true, rbt12_detalhe: "proporcional (menos de 12 meses)" }) })
    tela()
    expect((await screen.findByTestId("kpi-rbt12")).textContent).toContain("proporcional (menos de 12 meses)")
    fireEvent.change(screen.getByLabelText("Mês"), { target: { value: "2026-10" } })
    await waitFor(() => expect(api.ultima("impostos")!.searchParams.get("mes")).toBe("10"))
  })
})
