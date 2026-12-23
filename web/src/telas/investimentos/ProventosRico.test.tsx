import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi } from "@/test/investimentos"
import { ProventosRico } from "./ProventosRico"
import type { ProventosRicoPayload } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})
afterEach(() => vi.unstubAllGlobals())

const dados: ProventosRicoPayload = {
  subtitulo: "Créditos que a Rico informou.", vazio: null,
  resumo: { total: 15.5, total_mes: 5.5, pagamentos: 2, ativos: 1, incluidos: 1, desde: "2025-12-24", atualizado_em: "2026-03-09" },
  mensal: [{ rotulo: "Fev/26", total: 10 }, { rotulo: "Mar/26", total: 5.5 }],
  linhas: [
    { id: "b", data: "2026-03-02", ticker: "AAAA11", nome: "Fundo A", tipo: "Rendimento FII", quantidade: 10, total: 5.5, situacao: "Incluído pela Rico" },
    { id: "a", data: "2026-02-02", ticker: "AAAA11", nome: "Fundo A", tipo: "Rendimento FII", quantidade: null, total: 10, situacao: "Já estava no app" },
  ],
}

describe("ProventosRico", () => {
  it("mostra os totais e a lista de pagamentos", async () => {
    mockarApi({ "proventos-rico": dados })
    render(<ProventosRico />)
    expect(within(await screen.findByTestId("kpi-rico-total")).getByText("R$ 15,50")).toBeInTheDocument()
    const linhas = within(screen.getByRole("table", { name: "Pagamentos da Rico" })).getAllByRole("row")
    expect(linhas).toHaveLength(3)
    expect(linhas[1]).toHaveTextContent("Incluído pela Rico")
    expect(linhas[2]).toHaveTextContent("—")
    expect(screen.getByText(/Última leitura na Rico: 09\/03\/2026/)).toBeInTheDocument()
  })

  it("sem proventos, mostra o aviso e nenhum card", async () => {
    mockarApi({ "proventos-rico": { ...dados, vazio: "Nada ainda.", resumo: null, mensal: [], linhas: [] } })
    render(<ProventosRico />)
    expect(await screen.findByText("Nada ainda.")).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-rico-total")).toBeNull()
  })
})
