import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { Recolhivel } from "./Recolhivel"

describe("Recolhivel", () => {
  it("começa escondido e abre e fecha no botão", () => {
    render(<Recolhivel><p>conteúdo</p></Recolhivel>)
    expect(screen.queryByText("conteúdo")).toBeNull()
    const botao = screen.getByRole("button", { name: "Mostrar valores" })
    expect(botao).toHaveAttribute("aria-expanded", "false")
    fireEvent.click(botao)
    expect(screen.getByText("conteúdo")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Esconder valores" })).toHaveAttribute("aria-expanded", "true")
    fireEvent.click(screen.getByRole("button", { name: "Esconder valores" }))
    expect(screen.queryByText("conteúdo")).toBeNull()
  })

  it("aceita rótulos próprios e começar aberto", () => {
    render(<Recolhivel mostrar="Ver" esconder="Ocultar" abertoInicial><p>x</p></Recolhivel>)
    expect(screen.getByText("x")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Ocultar" })).toBeInTheDocument()
  })
})
