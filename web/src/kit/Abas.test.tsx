import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it } from "vitest"
import { Abas } from "./Abas"

const abas = [
  { id: "um", rotulo: "Um", conteudo: <p>conteúdo um</p> },
  { id: "dois", rotulo: "Dois", conteudo: <p>conteúdo dois</p> },
]

describe("Abas", () => {
  beforeEach(() => { window.location.hash = "#/tela" })

  it("abre na primeira aba e só monta o conteúdo dela", () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByRole("tab", { name: "Um" }).getAttribute("aria-selected")).toBe("true")
    expect(screen.getByText("conteúdo um")).toBeInTheDocument()
    expect(screen.queryByText("conteúdo dois")).not.toBeInTheDocument()
  })
  it("clicar numa aba troca o conteúdo e grava a escolha na URL", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    fireEvent.click(screen.getByRole("tab", { name: "Dois" }))
    expect(await screen.findByText("conteúdo dois")).toBeInTheDocument()
    expect(window.location.hash).toBe("#/tela?aba=dois")
  })
  it("a URL manda: aba da query abre direto, e id inválido cai na primeira", async () => {
    window.location.hash = "#/tela?aba=dois"
    const { unmount } = render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByText("conteúdo dois")).toBeInTheDocument()
    unmount()
    window.location.hash = "#/tela?aba=nao_existe"
    render(<Abas rotulo="Seções" abas={abas} />)
    expect(screen.getByText("conteúdo um")).toBeInTheDocument()
  })
  it("seta direita seleciona a próxima aba", async () => {
    render(<Abas rotulo="Seções" abas={abas} />)
    fireEvent.keyDown(screen.getByRole("tab", { name: "Um" }), { key: "ArrowRight" })
    await waitFor(() => expect(screen.getByText("conteúdo dois")).toBeInTheDocument())
  })
  it("usa o nome do parâmetro pedido (subabas)", async () => {
    render(<Abas rotulo="Subseções" abas={abas} nome="subaba" />)
    fireEvent.click(screen.getByRole("tab", { name: "Dois" }))
    await act(async () => {})
    expect(window.location.hash).toBe("#/tela?subaba=dois")
  })
})
