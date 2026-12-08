import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { KpiCard } from "./KpiCard"

describe("KpiCard", () => {
  it("mostra título, valor e detalhe, e a cor segue o tom", () => {
    render(<KpiCard id="saldo" titulo="Saldo" valor="R$ 10,00" detalhe="Mês" tom="negativo" />)
    const card = screen.getByTestId("kpi-saldo")
    expect(card.textContent).toContain("Saldo")
    expect(card.textContent).toContain("Mês")
    expect(screen.getByText("R$ 10,00").getAttribute("style")).toContain("var(--cor-negativo)")
  })
})
