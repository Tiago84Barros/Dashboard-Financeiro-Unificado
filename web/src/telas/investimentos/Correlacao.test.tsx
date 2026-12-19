import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { corrInvFixture, mockarApi } from "@/test/investimentos"
import { Correlacao } from "./Correlacao"

afterEach(() => vi.unstubAllGlobals())
beforeEach(() => { window.location.hash = "#/investimentos" })

describe("Correlação entre ativos", () => {
  it("cartões, mapa, abas, primeira tabela, legendas e avisos", async () => {
    mockarApi({ correlacao: corrInvFixture })
    render(<Correlacao />)
    expect(await screen.findByText("\u{1F9EC} Correlação entre ativos")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-correlacao-dependencia")).toHaveTextContent("0,62")
    expect(screen.getByTestId("kpi-correlacao-inversa_mais_forte")).toHaveTextContent("-0,25")
    expect(screen.getAllByRole("tab")).toHaveLength(3)
    const mapa = screen.getByRole("table", { name: "Mapa de correlação entre ativos" })
    expect(within(mapa).getAllByRole("columnheader")).toHaveLength(3)
    const t = screen.getByRole("table", { name: "Pares positivas" })
    expect(within(t).getByText("AAAA3 x BBBB4")).toBeInTheDocument()
    expect(within(t).getByText("24")).toBeInTheDocument()
    expect(screen.getByText(corrInvFixture.legenda_intervalo)).toBeInTheDocument()
    expect(screen.getByText("Janela comum de 24 meses.")).toBeInTheDocument()
    expect(screen.queryByText(/Fora da matriz de correlação: DDDD3/)).not.toBeInTheDocument()
    expect(screen.getByText(/Sem câmbio histórico e fora da matriz de correlação/)).toBeInTheDocument()
    expect(screen.getAllByText("Detalhe técnico")).toHaveLength(2)
  })

  it("trocar de aba mostra os pares inversos", async () => {
    mockarApi({ correlacao: corrInvFixture })
    render(<Correlacao />)
    fireEvent.click(await screen.findByRole("tab", { name: "Inversas" }))
    expect(await screen.findByText("CCCC11 x AAAA3")).toBeInTheDocument()
    expect(screen.queryByText("AAAA3 x BBBB4", { selector: "td" })).toBeNull()
  })

  it("vazio mostra só o aviso e o texto de indisponível", async () => {
    mockarApi({ correlacao: { ...corrInvFixture, matriz: null, kpis: [], grupos: [], detalhe_ic: null, metodologia: null,
      legenda_janela: null, avisos: [], vazio: "Sem séries de preço.", indisponivel: "Preços indisponíveis." } })
    render(<Correlacao />)
    expect(await screen.findByText(/Sem séries de preço\./)).toBeInTheDocument()
    expect(screen.getByText("Preços indisponíveis.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).toBeNull()
    expect(screen.queryByText("Relações entre os pares")).toBeNull()
  })

  it("erro 503 mostra a mensagem do servidor", async () => {
    mockarApi({}, { correlacao: 503 })
    render(<Correlacao />)
    expect(await screen.findByText(/Carteira indisponível\./)).toBeInTheDocument()
  })
})
