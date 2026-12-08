import { act, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/telas/registro", () => ({
  TELAS: [
    { id: "a", rotulo: "📊 Alfa", Componente: () => <p>conteúdo da alfa</p> },
    { id: "b", rotulo: "💰 Beta", Componente: null },
  ],
  TELA_PADRAO: "a",
}))

import { Casca } from "./Casca"

describe("Casca", () => {
  beforeEach(() => { window.location.hash = "" })

  it("sem hash mostra a tela padrão", () => {
    render(<Casca />)
    expect(screen.getByText("conteúdo da alfa")).toBeInTheDocument()
  })
  it("hash desconhecida cai na tela padrão", () => {
    window.location.hash = "#/nao_existe"
    render(<Casca />)
    expect(screen.getByText("conteúdo da alfa")).toBeInTheDocument()
  })
  it("tela ainda não migrada mostra 'em breve' com o nome dela", async () => {
    render(<Casca />)
    act(() => { window.location.hash = "#/b" })
    await waitFor(() => expect(screen.getByText(/Em breve/)).toBeInTheDocument())
    expect(screen.getAllByText("💰 Beta").length).toBeGreaterThan(0)
  })
})
