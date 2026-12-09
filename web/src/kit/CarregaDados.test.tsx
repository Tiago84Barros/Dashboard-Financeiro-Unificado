import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { CarregaDados } from "./CarregaDados"

describe("CarregaDados", () => {
  it("mostra carregando e depois o conteúdo", async () => {
    render(<CarregaDados buscar={() => Promise.resolve({ nome: "Alfa" })}>{(d) => <p>Olá {d.nome}</p>}</CarregaDados>)
    expect(screen.getByRole("status").textContent).toContain("Carregando")
    expect(await screen.findByText("Olá Alfa")).toBeInTheDocument()
  })
  it("erro mostra a mensagem e deixa tentar de novo", async () => {
    const buscar = vi.fn<() => Promise<{ nome: string }>>()
      .mockRejectedValueOnce(new Error("Visão geral indisponível."))
      .mockResolvedValueOnce({ nome: "Beta" })
    render(<CarregaDados buscar={buscar}>{(d) => <p>Olá {d.nome}</p>}</CarregaDados>)
    expect((await screen.findByRole("alert")).textContent).toContain("Visão geral indisponível.")
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByText("Olá Beta")).toBeInTheDocument()
  })
  it("vazio mostra a mensagem em vez do conteúdo", async () => {
    render(
      <CarregaDados buscar={() => Promise.resolve({ itens: [] as string[] })}
                    vazio={(d) => d.itens.length === 0} mensagemVazio="Nada por aqui.">
        {() => <p>conteúdo</p>}
      </CarregaDados>,
    )
    expect(await screen.findByText("Nada por aqui.")).toBeInTheDocument()
    expect(screen.queryByText("conteúdo")).not.toBeInTheDocument()
  })
  it("lambda inline não gera loop de busca, e mudar a chave busca de novo", async () => {
    const chamadas = vi.fn()
    const Tela = ({ ano }: { ano: string }) => (
      <CarregaDados chave={ano} buscar={() => { chamadas(ano); return Promise.resolve(`dados ${ano}`) }}>
        {(d) => <p>{d}</p>}
      </CarregaDados>
    )
    const { rerender } = render(<Tela ano="2025" />)
    expect(await screen.findByText("dados 2025")).toBeInTheDocument()
    rerender(<Tela ano="2025" />)
    await new Promise((r) => setTimeout(r, 20))
    expect(chamadas).toHaveBeenCalledTimes(1)
    rerender(<Tela ano="2026" />)
    expect(await screen.findByText("dados 2026")).toBeInTheDocument()
    await waitFor(() => expect(chamadas).toHaveBeenCalledTimes(2))
  })
})
