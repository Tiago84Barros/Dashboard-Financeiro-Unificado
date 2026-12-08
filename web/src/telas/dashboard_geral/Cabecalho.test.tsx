import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { dashboardFixture as d } from "@/test/fixture"
import { Cabecalho } from "./Cabecalho"

describe("Cabecalho", () => {
  it("mostra fonte, período e mês parcial", () => {
    render(<Cabecalho meta={d.meta} />)
    expect(screen.getByText("Dados reais")).toBeInTheDocument()
    expect(screen.getByText(/Período · Dez 2026/)).toBeInTheDocument()
    expect(screen.getByText(/Mês parcial · até 07\/12/)).toBeInTheDocument()
  })
  it("sem parcial_ate, não mostra o chip de mês parcial", () => {
    render(<Cabecalho meta={{ ...d.meta, parcial_ate: null }} />)
    expect(screen.queryByText(/Mês parcial/)).toBeNull()
  })
})
