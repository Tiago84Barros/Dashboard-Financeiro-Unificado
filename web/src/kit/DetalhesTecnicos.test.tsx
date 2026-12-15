import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { DetalhesTecnicos } from "./DetalhesTecnicos"

describe("DetalhesTecnicos", () => {
  it("lista vazia não desenha nada", () => {
    const { container } = render(<DetalhesTecnicos detalhes={[]} />)
    expect(container).toBeEmptyDOMElement()
  })

  it("detalhes ficam recolhidos sob 'Detalhe técnico'", () => {
    render(<DetalhesTecnicos detalhes={["primeiro detalhe", "segundo detalhe"]} />)
    const caixa = screen.getByText("Detalhe técnico").closest("details")!
    expect(caixa).not.toHaveAttribute("open")
    expect(caixa).toHaveTextContent("primeiro detalhe")
    expect(caixa).toHaveTextContent("segundo detalhe")
  })
})
