import { describe, expect, it } from "vitest"
import { fireEvent, render, screen, within } from "@testing-library/react"
import { CarteiraVisual } from "./CarteiraVisual"

const MARGEM = "Valor justo acima do preço (%)"
const coluna = (chave: string, casas: number | null) => ({ chave, rotulo: chave, casas, ajuda: `Ajuda: ${chave}.` })
const tabela = {
  colunas: [coluna("Ticker", null), coluna("Nota da rota", 1), coluna(MARGEM, 1), coluna("Folga de solvência", 1), coluna("Por quê", null)],
  linhas: [
    { Ticker: "CCCC3", "Nota da rota": 96.84, [MARGEM]: 50, "Folga de solvência": 91.9,
      "Por quê": "Valor justo 50% acima do preço, com solvência preservada — atenção: lucro abaixo da Selic (10,0%); dado antigo" },
    { Ticker: "AAAA3", "Nota da rota": 90, [MARGEM]: 300, "Folga de solvência": 60.2,
      "Por quê": "Valor justo 300% acima do preço, com solvência preservada" },
    { Ticker: "BBBB4", "Nota da rota": null, [MARGEM]: null, "Folga de solvência": null, "Por quê": "Motivo B." },
  ],
}
const ordem = () => screen.getAllByRole("listitem").map((l) => l.getAttribute("data-testid")?.replace("empresa-", ""))

describe("CarteiraVisual", () => {
  it("mostra todos os números, o motivo e cada ressalva da empresa", () => {
    render(<CarteiraVisual rotulo="Carteira" tabela={tabela} empresas={[{ ticker: "CCCC3", nome: "Gama", logo: "" }]} />)
    const c = within(screen.getByTestId("empresa-CCCC3"))
    for (const t of ["CCCC3", "Gama", "96,8", "+50,0%", "91,9", "Valor justo 50% acima do preço, com solvência preservada",
      "Lucro abaixo da Selic (10,0%)", "Dado antigo"]) expect(c.getByText(t)).toBeInTheDocument()
    expect(within(screen.getByTestId("empresa-AAAA3")).queryByText(/Atenção/)).toBeNull()
  })

  it("dado ausente vira N/D e nunca zero", () => {
    render(<CarteiraVisual rotulo="Carteira" tabela={tabela} />)
    expect(within(screen.getByTestId("empresa-BBBB4")).getAllByText("N/D")).toHaveLength(3)
  })

  it("mantém a ajuda das colunas", () => {
    render(<CarteiraVisual rotulo="Carteira" tabela={tabela} />)
    for (const c of tabela.colunas) expect(screen.getByTitle(c.ajuda)).toHaveTextContent(c.rotulo)
  })

  it("ordena por qualquer medida, nos dois sentidos, com o ausente no fim", () => {
    render(<CarteiraVisual rotulo="Carteira" tabela={tabela} />)
    expect(ordem()).toEqual(["CCCC3", "AAAA3", "BBBB4"])
    fireEvent.change(screen.getByLabelText("Ordenar por"), { target: { value: MARGEM } })
    expect(ordem()).toEqual(["AAAA3", "CCCC3", "BBBB4"])
    fireEvent.click(screen.getByRole("button", { name: "Maior primeiro" }))
    expect(ordem()).toEqual(["CCCC3", "AAAA3", "BBBB4"])
    fireEvent.change(screen.getByLabelText("Ordenar por"), { target: { value: "Ticker" } })
    expect(ordem()).toEqual(["AAAA3", "BBBB4", "CCCC3"])
  })
})
