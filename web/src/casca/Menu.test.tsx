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
  it("mostra a marca do app no topo: a logo e o nome", () => {
    render(<Menu telas={telas} atual="a" tema="claro" alternar={() => {}} />)
    const marca = screen.getByTestId("marca")
    expect(marca.querySelector("img")?.getAttribute("src")).toMatch(/svg/)
    expect(marca.textContent).toContain("Dashboard Financeiro")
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
  it("gaveta do celular: fechada fica invisível no estreito; escolher uma tela avisa a Casca", () => {
    const aoEscolher = vi.fn()
    const { rerender } = render(<Menu telas={telas} atual="a" tema="claro" alternar={() => {}} aoEscolher={aoEscolher} />)
    const nav = screen.getByRole("navigation", { name: "Menu principal" })
    expect(nav.getAttribute("data-aberto")).toBe("nao")
    expect(nav.className).toContain("invisible")
    expect(nav.className).toContain("md:visible")
    rerender(<Menu telas={telas} atual="a" tema="claro" alternar={() => {}} aberto aoEscolher={aoEscolher} />)
    expect(nav.getAttribute("data-aberto")).toBe("sim")
    expect(nav.className).not.toContain("invisible")
    fireEvent.click(screen.getByRole("link", { name: "💰 Beta" }))
    expect(aoEscolher).toHaveBeenCalledTimes(1)
  })
  it("sem sair não há botão Sair; com ele, mostra quem entrou e sai", () => {
    const { rerender } = render(<Menu telas={telas} atual="a" tema="claro" alternar={() => {}} />)
    expect(screen.queryByTestId("sair")).toBeNull()
    const sair = vi.fn()
    rerender(<Menu telas={telas} atual="a" tema="claro" alternar={() => {}} nome="TITULAR TESTE" sair={sair} />)
    expect(screen.getByText("TITULAR TESTE")).toBeInTheDocument()
    fireEvent.click(screen.getByTestId("sair"))
    expect(sair).toHaveBeenCalledTimes(1)
  })
})
