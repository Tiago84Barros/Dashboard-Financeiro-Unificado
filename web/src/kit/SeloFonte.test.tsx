import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { SeloFonte } from "./SeloFonte"

describe("SeloFonte", () => {
  it("mostra o rótulo", () => {
    render(<SeloFonte rotulo="Dados reais" />)
    expect(screen.getByText("Dados reais")).toBeInTheDocument()
  })
  it("sem tom fica neutro; com tom usa a variável de cor do tema", () => {
    const { rerender } = render(<SeloFonte rotulo="Fonte" />)
    expect(screen.getByText("Fonte").getAttribute("style") ?? "").not.toContain("--cor-")
    rerender(<SeloFonte rotulo="Fonte" tom="alerta" />)
    expect(screen.getByText("Fonte").getAttribute("style")).toContain("var(--cor-alerta)")
  })
})
