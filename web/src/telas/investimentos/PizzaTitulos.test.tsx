import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { PizzaTitulos } from "./PizzaTitulos"
import type { GrupoIA } from "./tipos"

const grupo = (partes: (number | null)[]): GrupoIA => ({
  chave: "renda_fixa", rotulo: "Renda fixa", icone: "🏦", valor: "R$ 1.000,00", peso: "50,0%", meta: null,
  lista: true, vazio: null, ativos: [],
  titulos: partes.map((p, i) => ({
    ticker: `T${i + 1}`, nome: `Título ${i + 1}`, peso: "5,0%", valor: `R$ ${i + 1},00`,
    parte: p, parte_texto: p === null ? null : `${p}% do grupo`,
  })),
})
const corDe = (ticker: string) =>
  (screen.getByTestId(`titulo-${ticker}`).querySelector("[aria-hidden]") as HTMLElement | null)?.style.background

describe("PizzaTitulos", () => {
  it("cada título tem a sua cor, o valor e os dois pesos, do maior para o menor", () => {
    render(<PizzaTitulos g={grupo([30, 70])} />)
    expect(screen.getByRole("img", { name: "Pizza: Renda fixa por título" })).toBeInTheDocument()
    const itens = within(screen.getByRole("list", { name: "Títulos: Renda fixa" })).getAllByRole("listitem")
    expect(itens[0]).toHaveTextContent("T2 Título 2R$ 2,0070% do grupo5,0% da carteira")
    expect(itens[1]).toHaveTextContent("T1 Título 1R$ 1,0030% do grupo")
    expect(corDe("T1")).not.toBe(corDe("T2"))
    expect(screen.getByText("2 títulos")).toBeInTheDocument()
    expect(screen.queryByText(/em cinza/)).not.toBeInTheDocument()
  })

  it("mais de sete títulos: os menores ficam juntos em cinza e nenhum some da legenda", () => {
    render(<PizzaTitulos g={grupo([20, 15, 14, 13, 12, 10, 8, 5, 2, 1])} />)
    expect(screen.getByText(/Os 3 menores aparecem juntos, em cinza/)).toBeInTheDocument()
    expect(screen.getAllByRole("listitem")).toHaveLength(10)
    const cores = Array.from({ length: 10 }, (_, i) => corDe(`T${i + 1}`))
    expect(new Set(cores.slice(0, 7)).size).toBe(7)
    expect(new Set(cores.slice(7))).toEqual(new Set(["var(--texto-suave)"]))
  })

  it("um título, ou algum sem valor: fica a lista, sem pizza", () => {
    const { unmount } = render(<PizzaTitulos g={grupo([100])} />)
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
    unmount()
    render(<PizzaTitulos g={grupo([null, null])} />)
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
    expect(screen.getAllByRole("listitem")).toHaveLength(2)
  })
})
