import { render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { acoesFixture, chatsDeClasse, desempenhoFixture, exteriorFixture, fiisFixture, mockarApi, tesouroFixture } from "@/test/investimentos"
import { AnaliseExterior } from "./AnaliseExterior"
import { AnaliseAcoes, AnaliseFiis } from "./AnaliseFundamentos"
import { AnaliseTesouro } from "./AnaliseTesouro"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

const urls = () => (fetch as unknown as { mock: { calls: string[][] } }).mock.calls.map((c) => c[0])

// Anotação do usuário (15/12/2026): cada subaba de classe mostra a oscilação
// das suas posições. O recorte é da API; a tela só passa o id da subaba.
describe("Análise › oscilação por tipo de ativo", () => {
  it.each([
    ["acoes", () => <AnaliseAcoes />, { acoes: acoesFixture }],
    ["fiis", () => <AnaliseFiis />, { fiis: fiisFixture }],
    ["tesouro", () => <AnaliseTesouro />, { tesouro: tesouroFixture }],
    ["exterior", () => <AnaliseExterior />, { exterior: exteriorFixture }],
  ] as const)("a subaba %s pede o desempenho recortado e desenha o gráfico", async (subaba, tela, corpos) => {
    mockarApi({ ...corpos, ...chatsDeClasse, desempenho: desempenhoFixture })
    render(tela())
    expect(await screen.findByRole("heading", { name: "📈 Oscilação no período" })).toBeInTheDocument()
    const pedidosDeDesempenho = () => urls().filter((u) => u.includes("/analise/desempenho"))
    await waitFor(() => expect(pedidosDeDesempenho()).toHaveLength(1))
    const pedidos = pedidosDeDesempenho()
    const consulta = new URL(pedidos[0]).searchParams
    expect(consulta.get("subaba")).toBe(subaba)
    expect(consulta.get("periodo")).toBe("12M")
  })

  it("a Visão Geral segue sem subaba na consulta", async () => {
    const { buscarAnaliseDesempenho } = await import("./api")
    mockarApi({ desempenho: desempenhoFixture })
    await buscarAnaliseDesempenho("6M")
    expect(new URL(urls()[0]).searchParams.has("subaba")).toBe(false)
  })
})
