import { cleanup, fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it } from "vitest"
import { CardsFundos } from "./CardsFundos"

const col = (chave: string, formato: string | null = null) => ({ chave, formato, ajuda: null })
const COLUNAS = [
  col("Ticker"), col("Tipo"), col("Segmento"), col("Peso", "percent"), col("Score", "score"),
  col("DY recorrente", "percent"), col("P/VP", "dec2"), col("Liquidez/dia", "reais0"),
]
const LINHAS = [
  { Ticker: "AAAA11", Tipo: "Tijolo", Segmento: "Logística", Peso: 0.1, Score: 71.2, "DY recorrente": 0.08, "P/VP": null, "Liquidez/dia": 1000 },
  { Ticker: "BBBB11", Tipo: "Papel", Segmento: "Recebíveis", Peso: 0.05, Score: 65, "DY recorrente": 0.11, "P/VP": 0.97, "Liquidez/dia": 2000 },
]

afterEach(cleanup)

describe("CardsFundos", () => {
  it("fechado mostra só o essencial, e o ausente continua ausente", () => {
    render(<CardsFundos colunas={COLUNAS} linhas={LINHAS} />)
    const card = within(screen.getByTestId("fundo-AAAA11"))
    expect(card.getByText("10,00%")).toBeTruthy()
    expect(card.getByText("71,2")).toBeTruthy()
    expect(card.getByText("—")).toBeTruthy()
    expect(screen.queryByText("Liquidez/dia")).toBeNull()
  })

  it("abre e fecha só o fundo pedido", () => {
    render(<CardsFundos colunas={COLUNAS} linhas={LINHAS} />)
    fireEvent.click(screen.getByRole("button", { name: "Ver detalhes de AAAA11" }))
    const botao = screen.getByRole("button", { name: "Ocultar detalhes de AAAA11" })
    expect(botao.getAttribute("aria-expanded")).toBe("true")
    expect(screen.getByText("R$ 1.000")).toBeTruthy()
    expect(screen.queryByText("R$ 2.000")).toBeNull()
    fireEvent.click(botao)
    expect(screen.queryByText("R$ 1.000")).toBeNull()
  })

  it("sem fundos não desenha nada", () => {
    const { container } = render(<CardsFundos colunas={COLUNAS} linhas={[]} />)
    expect(container.innerHTML).toBe("")
  })
})
