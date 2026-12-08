import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import { Cabecalho } from "./Cabecalho"

describe("Cabecalho", () => {
  it("mostra fonte, período e mês parcial", () => {
    render(<Cabecalho meta={d.meta} tema="claro" alternar={() => {}} />)
    expect(screen.getByText("Dados reais")).toBeInTheDocument()
    expect(screen.getByText(/Período · Dez 2026/)).toBeInTheDocument()
    expect(screen.getByText(/Mês parcial · até 07\/12/)).toBeInTheDocument()
  })
  it("sem parcial_ate, não mostra o chip de mês parcial", () => {
    render(<Cabecalho meta={{ ...d.meta, parcial_ate: null }} tema="claro" alternar={() => {}} />)
    expect(screen.queryByText(/Mês parcial/)).toBeNull()
  })
  it("o botão chama alternar e o rótulo acompanha o tema", () => {
    const alternar = vi.fn()
    const { rerender } = render(<Cabecalho meta={d.meta} tema="claro" alternar={alternar} />)
    expect(screen.getByTestId("alternar-tema").textContent).toContain("Escuro")
    fireEvent.click(screen.getByTestId("alternar-tema"))
    expect(alternar).toHaveBeenCalledTimes(1)
    rerender(<Cabecalho meta={d.meta} tema="escuro" alternar={alternar} />)
    expect(screen.getByTestId("alternar-tema").textContent).toContain("Claro")
  })
})
