import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { cartaoSintetica as c } from "@/test/controle_financeiro"
import { CartaoResumo } from "./CartaoResumo"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const kpis = c.kpis!

describe("CartaoResumo", () => {
  it("mostra os 8 indicadores com título, valor formatado e texto da API", () => {
    render(<CartaoResumo kpis={kpis} />)
    const esperado: [string, string, string][] = [
      ["total-compras", "Total de compras reais", "R$ 3.200,50"],
      ["total-liquido", "Total líquido da fatura", "R$ 2.900,00"],
      ["ticket-medio", "Ticket médio", "R$ 266,71"],
      ["maior-compra", "Maior compra", "R$ 900,00"],
      ["parceladas", "Compras parceladas", "R$ 1.200,25"],
      ["tarifas", "Tarifas e encargos", "R$ 45,90"],
      ["estornos", "Estornos", "R$ 80,00"],
      ["categoria-dominante", "Categoria dominante", "Mercado"],
    ]
    for (const [id, titulo, valor] of esperado) {
      const card = screen.getByTestId(`kpi-${id}`)
      expect(card.textContent).toContain(titulo)
      expect(n(card.textContent)).toContain(valor)
    }
    expect(screen.getByTestId("kpi-maior-compra").textContent).toContain("LOJA EXEMPLO ELETRO")
    expect(screen.getByTestId("kpi-estornos").innerHTML).toContain("var(--cor-positivo)")
    expect(screen.getByTestId("kpi-tarifas").innerHTML).toContain("var(--cor-alerta)")
  })

  it("valor nulo da API aparece como N/D, nunca como zero", () => {
    render(<CartaoResumo kpis={{ ...kpis, ticket_medio: { ...kpis.ticket_medio, valor: null }, categoria_dominante: { ...kpis.categoria_dominante, valor: "" } }} />)
    expect(screen.getByTestId("kpi-ticket-medio").textContent).toContain("N/D")
    expect(screen.getByTestId("kpi-categoria-dominante").textContent).toContain("N/D")
  })
})
