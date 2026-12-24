import { fireEvent, render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { Recomendacoes } from "./Recomendacoes"
import type { CardRec, RecomendacoesPg } from "./tipos"

// Dados sintéticos: nenhum ticker, peso ou valor real.
const card = (symbol: string, extra: Partial<CardRec> = {}): CardRec => ({
  symbol, acao: "aumentar", rotulo: "Aumentar", accent: "#00C896", pesos: "5.00% → 8.00%",
  custo: "custo estimado: R$ 10,00", score: "score +0.120",
  componentes: [{ nome: "momentum", valor: "+0.200" }, { nome: "valor", valor: "-0.050" }],
  macro: null, aviso_nao_calibrado: null, ...extra,
})

const cheio: RecomendacoesPg = {
  titulo: "Recomendações do motor de movimentação",
  caption: "O ajuste global considera a mudança desde a criação.",
  alvo: null,
  info: null,
  limiares: "limiares do motor",
  resumo: [
    { id: "aumentar", titulo: "Aumentar", valor: "1", accent: "#00C896" },
    { id: "reduzir", titulo: "Reduzir", valor: "1", accent: "#F97316" },
    { id: "vender", titulo: "Vender", valor: "0", accent: "#FC5C7D" },
    { id: "manter", titulo: "Manter", valor: "0", accent: "#9CA3AF" },
    { id: "indeterminado", titulo: "Indeterminado", valor: "0", accent: "#6B7280" },
  ],
  nao_calibrado: { titulo: "Recomendações com custo não calibrado", valor: "1", positivo: false, accent: "#F59E0B", ajuda: "ajuda nc" },
  cards: [
    card("AAAA3", { macro: { texto: "macro desde a criação: +1.50/100", tom: "positivo" } }),
    card("CCCC11", { acao: "reduzir", rotulo: "Reduzir", accent: "#F97316", score: null, componentes: [],
                     custo: "custo não calibrado", aviso_nao_calibrado: "⚠️ custo não calibrado — mantida em vez de executada",
                     macro: { texto: "macro desde a criação: -0.80/100", tom: "negativo" } }),
  ],
}

describe("Recomendacoes", () => {
  it("põe o logo da composição no card; sem logo ficam as letras", () => {
    render(<Recomendacoes r={cheio} aoTrocarAlvo={() => {}} logos={new Map([["AAAA3", "https://exemplo.invalid/AAAA3.png"]])} />)
    expect(screen.getByTestId("rec-AAAA3").querySelector("img")).toHaveAttribute("src", "https://exemplo.invalid/AAAA3.png")
    expect(screen.getByTestId("rec-CCCC11").querySelector("img")).toBeNull()
    expect(screen.getByTestId("rec-CCCC11")).toHaveTextContent("CCCC")
  })

  it("mostra título, legenda, resumo, cartão de não calibrado e os cards na ordem da API", () => {
    render(<Recomendacoes r={cheio} aoTrocarAlvo={() => {}} />)
    expect(screen.getByRole("heading", { name: cheio.titulo })).toBeInTheDocument()
    expect(screen.getByText(cheio.caption!)).toBeInTheDocument()
    expect(within(screen.getByTestId("rec-resumo")).getAllByText(/^(Aumentar|Reduzir|Vender|Manter|Indeterminado)$/)).toHaveLength(5)
    expect(screen.getByText("Recomendações com custo não calibrado").closest("[title]")).toHaveAttribute("title", "ajuda nc")

    const cards = within(screen.getByTestId("rec-cards")).getAllByRole("article")
    expect(cards.map((c) => c.getAttribute("data-testid"))).toEqual(["rec-AAAA3", "rec-CCCC11"])
    const a = screen.getByTestId("rec-AAAA3")
    expect(a).toHaveTextContent("5.00% → 8.00%")
    expect(a).toHaveTextContent("custo estimado: R$ 10,00")
    expect(a).toHaveTextContent("score +0.120")
    expect(a).toHaveTextContent("momentum +0.200 · valor -0.050")
    expect(within(a).getByText("macro desde a criação: +1.50/100").getAttribute("style")).toContain("var(--cor-positivo)")
    expect(screen.queryByRole("radio")).not.toBeInTheDocument()
  })

  it("card não calibrado: sem score nem sinais, com o aviso e o macro negativo", () => {
    render(<Recomendacoes r={cheio} aoTrocarAlvo={() => {}} />)
    const c = screen.getByTestId("rec-CCCC11")
    expect(c).toHaveTextContent("custo não calibrado")
    expect(c).not.toHaveTextContent("score")
    expect(within(c).getByText("⚠️ custo não calibrado — mantida em vez de executada")).toBeInTheDocument()
    expect(within(c).getByText("macro desde a criação: -0.80/100").getAttribute("style")).toContain("var(--cor-negativo)")
  })

  it("escolha do alvo: marca a opção da API e avisa a troca", () => {
    const aoTrocar = vi.fn()
    const r: RecomendacoesPg = {
      ...cheio,
      alvo: { rotulo: "Alvo do motor", ajuda: "Tilt ou BL.", escolhido: "tilt",
              opcoes: [{ id: "tilt", titulo: "Tilt por sinais (padrão)" }, { id: "bl", titulo: "Black-Litterman" }] },
    }
    render(<Recomendacoes r={r} aoTrocarAlvo={aoTrocar} />)
    expect(screen.getByRole("group", { name: "Alvo do motor" })).toHaveAttribute("title", "Tilt ou BL.")
    expect(screen.getByRole("radio", { name: "Tilt por sinais (padrão)" })).toBeChecked()
    fireEvent.click(screen.getByRole("radio", { name: "Black-Litterman" }))
    expect(aoTrocar).toHaveBeenCalledWith("bl")
  })

  it("motor sem série: só a mensagem, sem resumo nem cards", () => {
    const r: RecomendacoesPg = { ...cheio, caption: null, info: "Esta análise não está disponível no momento.",
                                 limiares: null, resumo: [], nao_calibrado: null, cards: [] }
    render(<Recomendacoes r={r} aoTrocarAlvo={() => {}} />)
    expect(screen.getByRole("status")).toHaveTextContent("Esta análise não está disponível no momento.")
    expect(screen.queryByTestId("rec-resumo")).not.toBeInTheDocument()
    expect(screen.queryByTestId("rec-cards")).not.toBeInTheDocument()
  })
})
