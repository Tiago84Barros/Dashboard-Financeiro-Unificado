import { act, fireEvent, render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { dashboardFixture } from "@/test/fixture"

const api = vi.hoisted(() => ({
  buscarSessao: vi.fn(),
  entrar: vi.fn(),
  sair: vi.fn(),
}))

// Sem a leitura das seções ocultas (API fora), o menu mostra todas.
vi.mock("@/lib/api", () => ({
  SESSAO_EXPIROU: "app4:sessao-expirou",
  buscarSessao: api.buscarSessao,
  entrar: api.entrar,
  sair: api.sair,
  buscarDashboard: vi.fn().mockResolvedValue(dashboardFixture),
  buscarJson: vi.fn().mockRejectedValue(new Error("API fora")),
  postarJson: vi.fn(),
}))

import App from "./App"

const DENTRO = { logado: true, nome: "TITULAR TESTE" }
const FORA = { logado: false, nome: null }

describe("App", () => {
  beforeEach(() => {
    window.location.hash = ""
    api.buscarSessao.mockReset()
    api.entrar.mockReset()
    api.sair.mockReset()
  })

  it("com sessão abre no Dashboard Geral, com o menu das nove telas", async () => {
    api.buscarSessao.mockResolvedValue(DENTRO)
    render(<App />)
    expect(await screen.findByLabelText("Indicadores financeiros principais")).toBeInTheDocument()
    expect(screen.getAllByRole("link")).toHaveLength(9)
  })

  it("sem sessão mostra só a entrada; entrar abre o app", async () => {
    api.buscarSessao.mockResolvedValue(FORA)
    api.entrar.mockResolvedValue(DENTRO)
    render(<App />)
    expect(await screen.findByLabelText("Senha de acesso")).toBeInTheDocument()
    expect(screen.queryAllByRole("link")).toHaveLength(0)
    fireEvent.change(screen.getByLabelText("Senha de acesso"), { target: { value: "senha-sintetica" } })
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }))
    expect(await screen.findByTestId("sair")).toBeInTheDocument()
  })

  it("Sair volta para a entrada", async () => {
    api.buscarSessao.mockResolvedValue(DENTRO)
    api.sair.mockResolvedValue(FORA)
    render(<App />)
    fireEvent.click(await screen.findByTestId("sair"))
    expect(await screen.findByLabelText("Senha de acesso")).toBeInTheDocument()
    expect(api.sair).toHaveBeenCalledTimes(1)
  })

  it("um 401 de qualquer tela devolve à entrada", async () => {
    api.buscarSessao.mockResolvedValue(DENTRO)
    render(<App />)
    await screen.findByTestId("sair")
    act(() => { window.dispatchEvent(new Event("app4:sessao-expirou")) })
    expect(await screen.findByLabelText("Senha de acesso")).toBeInTheDocument()
  })

  it("sem resposta da API mostra o erro e tenta de novo", async () => {
    api.buscarSessao.mockRejectedValueOnce(new Error("API fora do ar")).mockResolvedValueOnce(FORA)
    render(<App />)
    expect((await screen.findByRole("alert")).textContent).toContain("API fora do ar")
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByLabelText("Senha de acesso")).toBeInTheDocument()
  })
})
