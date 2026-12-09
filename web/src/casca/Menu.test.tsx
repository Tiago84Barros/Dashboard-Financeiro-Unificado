import { fireEvent, render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { Menu } from "./Menu"

const telas = [
  { id: "a", rotulo: "📊 Alfa", Componente: null },
  { id: "b", rotulo: "💰 Beta", Componente: null },
]

describe("Menu", () => {
  it("lista as telas como links para a hash e marca a atual", () => {
    render(<Menu telas={telas} atual="b" tema="claro" alternar={() => {}} />)
    expect(screen.getByRole("link", { name: "📊 Alfa" }).getAttribute("href")).toBe("#/a")
    expect(screen.getByRole("link", { name: "💰 Beta" }).getAttribute("aria-current")).toBe("page")
    expect(screen.getByRole("link", { name: "📊 Alfa" }).getAttribute("aria-current")).toBeNull()
  })
  it("o botão chama alternar e o rótulo acompanha o tema", () => {
    const alternar = vi.fn()
    const { rerender } = render(<Menu telas={telas} atual="a" tema="claro" alternar={alternar} />)
    expect(screen.getByTestId("alternar-tema").textContent).toContain("Escuro")
    fireEvent.click(screen.getByTestId("alternar-tema"))
    expect(alternar).toHaveBeenCalledTimes(1)
    rerender(<Menu telas={telas} atual="a" tema="escuro" alternar={alternar} />)
    expect(screen.getByTestId("alternar-tema").textContent).toContain("Claro")
  })
})
