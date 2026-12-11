import { render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { inteligenciaFixture, inteligenciaOnboardingFixture, mockarApi } from "@/test/investimentos"
import { Inteligencia } from "./Inteligencia"
import type { InteligenciaPayload } from "./tipos"

beforeEach(() => { window.location.hash = "#/investimentos?aba=inteligencia" })
afterEach(() => vi.unstubAllGlobals())

const chamadas = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map(([u]) => new URL(u))

describe("Inteligencia", () => {
  it("portão fechado: mostra o cartão de configurar a estratégia com checklist e progresso", async () => {
    mockarApi({ inteligencia: inteligenciaOnboardingFixture })
    render(<Inteligencia />)
    expect(await screen.findByRole("heading", { name: "Configure sua estratégia" })).toBeInTheDocument()
    expect(chamadas()[0].pathname).toBe("/api/investimentos/inteligencia")
    expect(screen.getByText("Na web, esta aba só lê.")).toBeInTheDocument()
    expect(screen.getByText("(feito)", { exact: false }).closest("li")).toHaveTextContent("Objetivo definido")
    expect(screen.getByText("(falta)", { exact: false }).closest("li")).toHaveTextContent("Metas por classe")
    const barra = screen.getByRole("progressbar")
    expect(barra).toHaveAttribute("aria-valuenow", "50")
    expect(screen.getByText("1 de 2 passos")).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Ações" })).not.toBeInTheDocument()
  })

  it("página resumida: cenário, grupos em lista e ativos com os cartões e o técnico recolhido", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    expect(await screen.findByText("Cenário de agora")).toBeInTheDocument()
    expect(screen.getByText("▼ caindo")).toBeInTheDocument()
    expect(screen.getByText("sem dado")).toBeInTheDocument()

    const rf = screen.getByRole("region", { name: "Renda fixa" })
    expect(within(rf).getByText("TIPCA2029")).toBeInTheDocument()
    expect(within(rf).getByText("meta da renda fixa: 20,0%")).toBeInTheDocument()
    expect(within(rf).getByText("100% do grupo")).toBeInTheDocument()

    const ativo = screen.getByTestId("ativo-AAAA3")
    expect(within(ativo).getByText("AAAA3 · Empresa A — Manter")).toBeInTheDocument()
    expect(within(ativo).getByText("+10,0 p.p.")).toBeInTheDocument()
    expect(within(ativo).getByText("A empresa segue dentro do esperado.")).toBeInTheDocument()
    expect(within(ativo).getByText("A favor:")).toBeInTheDocument()
    expect(within(ativo).getByText("Ver a análise técnica completa")).toBeInTheDocument()
    expect(within(ativo).getByText("Peso acima do alvo")).toBeInTheDocument()
    expect(within(ativo).getByText("Margem estável")).toBeInTheDocument()
  })

  it("régua da métrica põe o ativo, os pares e o típico na posição da API", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    const ponto = await screen.findByTestId("ponto-ativo")
    expect(ponto).toHaveStyle({ left: "40%" })
    expect(ponto).toHaveAttribute("title", "AAAA3: 10,0")
    expect(screen.getByTestId("ponto-par")).toHaveStyle({ left: "60%" })
    expect(screen.getByTitle("Típico dos pares")).toHaveStyle({ left: "50%" })
    expect(screen.getByText("10,0", { selector: "b" }).closest("[title]")).toHaveAttribute("title", "Na média")
  })

  it("só vira link o endereço http(s); o resto fica como texto", async () => {
    mockarApi({ inteligencia: inteligenciaFixture })
    render(<Inteligencia />)
    const link = await screen.findByRole("link", { name: "Manchete com link" })
    expect(link).toHaveAttribute("href", "https://exemplo.test/a")
    expect(link).toHaveAttribute("rel", "noopener noreferrer")
    expect(screen.queryByRole("link", { name: "Manchete sem link seguro" })).not.toBeInTheDocument()
    expect(screen.getByText("Manchete sem link seguro").tagName).toBe("SPAN")
  })

  it("sem ativos: mostra só o recado da API, mais avisos e detalhe técnico", async () => {
    const p: InteligenciaPayload = { ...inteligenciaFixture, resumida: null, info: "Você ainda não tem ativos na carteira.",
                                     avisos: ["Notícias indisponíveis no momento."], detalhes: ["Premissa: estratégia versão 1"] }
    mockarApi({ inteligencia: p })
    render(<Inteligencia />)
    expect((await screen.findByText(/Você ainda não tem ativos na carteira\./)).closest("[role=status]")).not.toBeNull()
    expect(screen.getByText(/Dados que faltaram nesta análise \(1\)/)).toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Avisos", hidden: true })).toHaveTextContent("Notícias indisponíveis no momento.")
    expect(screen.getByText("Detalhe técnico")).toBeInTheDocument()
    expect(screen.queryByText("Cenário de agora")).not.toBeInTheDocument()
  })

  it("falha da API (503) mostra o erro com nova tentativa", async () => {
    mockarApi({}, { inteligencia: 503 })
    render(<Inteligencia />)
    expect(await screen.findByRole("alert")).toHaveTextContent("Carteira indisponível.")
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
