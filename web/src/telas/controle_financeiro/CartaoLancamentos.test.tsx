import { render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { cartaoSintetica as c } from "@/test/controle_financeiro"
import { CartaoEvolucao, CartaoInsights, CartaoTabelaLancamentos } from "./CartaoLancamentos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")

describe("CartaoTabelaLancamentos", () => {
  it("tem as 10 colunas e o valor da fatura com sinal", () => {
    render(<CartaoTabelaLancamentos lancamentos={c.lancamentos} />)
    const t = screen.getByRole("table", { name: "Lançamentos do cartão" })
    expect(within(t).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
      ["Vencimento", "Compra", "Final", "Tipo", "Descrição", "Categoria", "Parcela", "Recorrência", "Valor fatura", "Origem"])
    const estorno = within(t).getByText("ESTORNO EXEMPLO").closest("tr")!
    expect(n(estorno.textContent)).toContain("-R$ 80,00")
  })
  it("data e valor nulos viram N/D", () => {
    render(<CartaoTabelaLancamentos lancamentos={c.lancamentos} />)
    const nulo = screen.getByText("LOJA EXEMPLO ELETRO").closest("tr")!
    expect(nulo.textContent).toContain("N/D")
    expect(nulo.textContent).toContain("3/10")
  })
  it("linhas sem id não colidem (uma linha por registro)", () => {
    const linhas = c.lancamentos.linhas.map((l) => ({ ...l, id: null }))
    render(<CartaoTabelaLancamentos lancamentos={{ ...c.lancamentos, linhas }} />)
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(4)
  })
  it("legenda de corte só quando o total passa do limite", () => {
    const { rerender } = render(<CartaoTabelaLancamentos lancamentos={c.lancamentos} />)
    expect(screen.queryByText(/Exibindo/)).toBeNull()
    rerender(<CartaoTabelaLancamentos lancamentos={{ ...c.lancamentos, total: 812 }} />)
    expect(screen.getByText("Exibindo 500 de 812 lançamentos.")).toBeTruthy()
  })
})

describe("CartaoEvolucao", () => {
  it("com 2 meses ou mais, desenha a linha", () => {
    render(<CartaoEvolucao evolucao={c.evolucao} />)
    expect(screen.getByRole("img", { name: "Evolução mensal dos gastos no cartão" })).toBeTruthy()
  })
  it("sem meses suficientes, diz isso", () => {
    render(<CartaoEvolucao evolucao={[]} />)
    expect(screen.getByText("Ainda não há meses suficientes para comparar a evolução.")).toBeTruthy()
  })
})

describe("CartaoInsights", () => {
  it("um item por insight, com o tom da API", () => {
    render(<CartaoInsights insights={c.insights} />)
    const itens = within(screen.getByRole("list", { name: "Insights automáticos" })).getAllByRole("listitem")
    expect(itens.map((i) => i.getAttribute("data-tom"))).toEqual(["alerta", "positivo", "info"])
    expect(itens[0].textContent).toBe("Insight de alerta exemplo.")
  })
})
