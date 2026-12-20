import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const entrar = vi.fn()
vi.mock("@/lib/api", () => ({ entrar: (...a: unknown[]) => entrar(...a) }))

import { Entrar } from "./Entrar"

function preencher(email: string, senha: string) {
  fireEvent.change(screen.getByLabelText("E-mail ou administrador"), { target: { value: email } })
  fireEvent.change(screen.getByLabelText("Senha de acesso"), { target: { value: senha } })
}

describe("Entrar", () => {
  beforeEach(() => { entrar.mockReset() })

  it("tem os campos do Streamlit, com a senha escondida", () => {
    render(<Entrar aoEntrar={() => {}} />)
    expect(screen.getByRole("heading", { name: "Dashboard Financeiro" })).toBeInTheDocument()
    const senha = screen.getByLabelText("Senha de acesso")
    expect(senha.getAttribute("type")).toBe("password")
    expect(senha.getAttribute("placeholder")).toBe("Digite sua senha")
  })

  it("mostra a logo do app acima do título", () => {
    render(<Entrar aoEntrar={() => {}} />)
    expect(screen.getByTestId("logo-entrar").getAttribute("src")).toMatch(/svg/)
  })
  it("sem senha avisa e não chama a API", () => {
    render(<Entrar aoEntrar={() => {}} />)
    preencher("titular@exemplo.test", "")
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }))
    expect(screen.getByRole("status").textContent).toBe("Informe a senha.")
    expect(entrar).not.toHaveBeenCalled()
  })

  it("entrada certa passa a sessão adiante e limpa a senha", async () => {
    entrar.mockResolvedValue({ logado: true, nome: "TITULAR TESTE" })
    const aoEntrar = vi.fn()
    render(<Entrar aoEntrar={aoEntrar} />)
    preencher("  titular@exemplo.test ", "senha-sintetica")
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }))
    await waitFor(() => expect(aoEntrar).toHaveBeenCalledWith({ logado: true, nome: "TITULAR TESTE" }))
    expect(entrar).toHaveBeenCalledWith("titular@exemplo.test", "senha-sintetica")
    expect((screen.getByLabelText("Senha de acesso") as HTMLInputElement).value).toBe("")
  })

  it("entrada recusada mostra a mensagem da API", async () => {
    entrar.mockImplementation(async () => { throw new Error("Credenciais inválidas ou acesso temporariamente bloqueado.") })
    const aoEntrar = vi.fn()
    render(<Entrar aoEntrar={aoEntrar} />)
    preencher("x@exemplo.test", "errada")
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }))
    expect((await screen.findByRole("alert")).textContent).toBe("Credenciais inválidas ou acesso temporariamente bloqueado.")
    expect(aoEntrar).not.toHaveBeenCalled()
  })
})
