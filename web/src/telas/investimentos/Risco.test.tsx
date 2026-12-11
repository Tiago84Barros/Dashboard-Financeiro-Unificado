import { render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarApi, riscoFixture, riscoIndisponivelFixture } from "@/test/investimentos"
import { Risco } from "./Risco"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

afterEach(() => vi.unstubAllGlobals())

const montar = (corpo: unknown = riscoFixture) => {
  mockarApi({ risco: corpo })
  return render(<Risco />)
}

describe("Risco da carteira", () => {
  it("seis cards com valor e detalhe", async () => {
    montar()
    expect(await screen.findByRole("heading", { name: "Risco da carteira" })).toBeInTheDocument()
    await screen.findByTestId("kpi-risco-twr")
    for (const c of riscoFixture.cartoes) {
      const card = screen.getByTestId(`kpi-risco-${c.id}`)
      expect(card).toHaveTextContent(c.titulo)
      expect(card).toHaveTextContent(c.valor)
      expect(card).toHaveTextContent(c.detalhe)
    }
  })

  it("legenda, faixa do alerta com o tom da API e avisos", async () => {
    montar()
    expect(await screen.findByText(riscoFixture.legenda)).toBeInTheDocument()
    const faixa = screen.getByRole("note", { name: "Alerta de queda" })
    expect(faixa).toHaveTextContent("A queda máxima ficou dentro da tolerância de 20%.")
    expect(faixa).toHaveAttribute("data-tom", "positivo")
    expect(within(screen.getByRole("list", { name: "Avisos" })).getByText(/AAAA3 ficou fora da série/)).toBeInTheDocument()
  })

  it("explicações dentro do expansor, com negrito e R$ limpo", async () => {
    montar()
    const resumo = await screen.findByText("📖 Como ler estes números, com os valores da sua carteira")
    const expansor = resumo.closest("details")!
    expect(within(expansor).getByRole("heading", { name: "Rendimento (TWR)" })).toBeInTheDocument()
    expect(within(expansor).getByRole("heading", { name: "Oscilação (volatilidade)" })).toBeInTheDocument()
    expect(within(expansor).getAllByText("Na sua carteira:")[0].tagName).toBe("STRONG")
    expect(within(expansor).getByText(/cada R\$ 100 viraram R\$ 110/)).toBeInTheDocument()
  })

  it("gráfico e detalhe técnico", async () => {
    montar()
    expect(await screen.findByRole("img", { name: "TWR acumulado e queda desde o pico" })).toBeInTheDocument()
    const detalhe = screen.getByText("Detalhe técnico").closest("details")!
    expect(within(detalhe).getByText("Série de 02/01/2026 a 06/01/2026.")).toBeInTheDocument()
    expect(within(detalhe).getByText(/Fórmulas: TWR é o produto/)).toBeInTheDocument()
  })

  it("indisponível mostra o texto e o aviso, sem cards", async () => {
    montar(riscoIndisponivelFixture)
    expect(await screen.findByText("Esta análise não está disponível no momento.")).toBeInTheDocument()
    expect(screen.getByText(/Risco da carteira indisponível: sem série diária\./)).toBeInTheDocument()
    expect(screen.queryByTestId("kpi-risco-twr")).toBeNull()
    expect(screen.queryByRole("img")).toBeNull()
  })
})
