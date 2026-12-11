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

  it("por padrão o valor fica numa linha só", () => {
    render(<KpiCard id="a" titulo="T" valor="R$ 1,00" detalhe="d" tom="info" />)
    expect(screen.getByText("R$ 1,00").className).toContain("whitespace-nowrap")
  })

  it("com quebraValor o valor longo quebra em vez de estourar", () => {
    render(<KpiCard id="a" titulo="T" valor="Nome muito comprido de categoria" detalhe="d" tom="info" quebraValor />)
    const v = screen.getByText("Nome muito comprido de categoria")
    expect(v.className).toContain("break-words")
    expect(v.className).not.toContain("whitespace-nowrap")
  })

  it("com cor, o cartão ganha a borda esquerda nessa cor; sem cor, não", () => {
    const { rerender } = render(<KpiCard id="a" titulo="T" valor="1" detalhe="d" tom="info" cor="#123456" />)
    expect(screen.getByTestId("kpi-a").style.borderLeft).toContain("4px solid")
    expect(screen.getByTestId("kpi-a").style.borderLeft).toMatch(/#123456|rgb\(18, 52, 86\)/)
    expect(screen.getByText("1").getAttribute("style")).toContain("var(--cor-info)")
    rerender(<KpiCard id="a" titulo="T" valor="1" detalhe="d" tom="info" />)
    expect(screen.getByTestId("kpi-a").style.borderLeft).toBe("")
  })
})
