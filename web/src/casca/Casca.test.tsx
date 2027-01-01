import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/telas/registro", () => ({
  TELAS: [
    { id: "a", rotulo: "📊 Alfa", Componente: () => <p>conteúdo da alfa</p> },
    { id: "b", rotulo: "💰 Beta", Componente: null },
  ],
  TELA_PADRAO: "a",
}))

import { Casca } from "./Casca"

/** Seções ocultas que a API devolve; null = a leitura falha (rede fora). */
let ocultas: string[] | null = null
let leituraFalhou = false

describe("Casca", () => {
  beforeEach(() => {
    window.location.hash = ""
    ocultas = null
    leituraFalhou = false
    vi.stubGlobal("fetch", vi.fn(async (u: string) => {
      if (!new URL(u, "http://localhost").pathname.endsWith("/api/configuracoes/secoes") || ocultas === null) {
        throw new TypeError("Failed to fetch")
      }
      return new Response(JSON.stringify({
        fixas: [{ modulo: "a", nome: "Alfa", rotulo: "📊 Alfa" }], opcionais: [], conta_nova: [],
        ocultas, leitura_falhou: leituraFalhou,
      }))
    }))
  })
  afterEach(() => vi.unstubAllGlobals())

  it("sem hash mostra a tela padrão", () => {
    render(<Casca />)
    expect(screen.getByText("conteúdo da alfa")).toBeInTheDocument()
  })
  it("o conteúdo usa a largura toda, sem limite nem centralização", () => {
    render(<Casca />)
    const caixa = screen.getByTestId("conteudo")
    expect(caixa).toHaveTextContent("conteúdo da alfa")
    expect(caixa.className).not.toMatch(/max-w-|mx-auto/)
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

  it("seção tirada do menu some do menu e da rota", async () => {
    ocultas = ["b"]
    window.location.hash = "#/b"
    render(<Casca />)
    await waitFor(() => expect(screen.queryByText("💰 Beta")).toBeNull())
    expect(screen.getByText("conteúdo da alfa")).toBeInTheDocument()
  })
  it("seção fixa nunca sai, mesmo se a lista a trouxer", async () => {
    ocultas = ["a"]
    render(<Casca />)
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    expect(screen.getAllByText("📊 Alfa").length).toBeGreaterThan(0)
  })
  it("leitura que falhou mostra todas as seções", async () => {
    ocultas = ["b"]
    leituraFalhou = true
    render(<Casca />)
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    expect(screen.getAllByText("💰 Beta").length).toBeGreaterThan(0)
  })
  it("celular: o botão abre a gaveta; escolher tela, Esc ou o fundo fecham", () => {
    render(<Casca />)
    const botao = screen.getByTestId("abrir-menu")
    const nav = screen.getByRole("navigation", { name: "Menu principal" })
    expect(botao.getAttribute("aria-expanded")).toBe("false")
    expect(botao.getAttribute("aria-controls")).toBe(nav.id)
    expect(screen.queryByTestId("fundo-menu")).toBeNull()

    fireEvent.click(botao)
    expect(botao.getAttribute("aria-expanded")).toBe("true")
    expect(nav.getAttribute("data-aberto")).toBe("sim")
    fireEvent.click(screen.getByRole("link", { name: "💰 Beta" }))
    expect(nav.getAttribute("data-aberto")).toBe("nao")

    fireEvent.click(botao)
    fireEvent.keyDown(window, { key: "Escape" })
    expect(nav.getAttribute("data-aberto")).toBe("nao")

    fireEvent.click(botao)
    fireEvent.click(screen.getByTestId("fundo-menu"))
    expect(nav.getAttribute("data-aberto")).toBe("nao")
    expect(screen.queryByTestId("fundo-menu")).toBeNull()
  })
  it("celular: com a gaveta aberta o foco fica nela e a página de trás sai do Tab; ao fechar, volta ao botão", () => {
    window.location.hash = "#/b"
    render(<Casca />)
    const botao = screen.getByTestId("abrir-menu")
    const main = screen.getByRole("main")
    expect(main.hasAttribute("inert")).toBe(false)

    fireEvent.click(botao)
    expect(document.activeElement).toBe(screen.getByRole("link", { name: "💰 Beta" }))
    expect(main.hasAttribute("inert")).toBe(true)
    expect(botao.closest("header")?.hasAttribute("inert")).toBe(true)

    fireEvent.keyDown(window, { key: "Escape" })
    expect(main.hasAttribute("inert")).toBe(false)
    expect(document.activeElement).toBe(botao)
  })
  it("a barra do topo mostra o nome da tela atual", () => {
    window.location.hash = "#/b"
    render(<Casca />)
    expect(screen.getByRole("banner").textContent).toContain("💰 Beta")
  })
  it("relê depois que a aba Geral grava", async () => {
    render(<Casca />)
    expect(screen.getAllByText("💰 Beta").length).toBeGreaterThan(0)
    ocultas = ["b"]
    act(() => { window.dispatchEvent(new Event("app4:secoes")) })
    await waitFor(() => expect(screen.queryByText("💰 Beta")).toBeNull())
  })
})
