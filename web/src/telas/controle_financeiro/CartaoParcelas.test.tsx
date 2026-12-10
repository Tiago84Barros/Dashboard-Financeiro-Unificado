import { render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { cartaoSintetica as c } from "@/test/controle_financeiro"
import { CartaoParcelas } from "./CartaoParcelas"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")

describe("CartaoParcelas", () => {
  it("tabela de parcelas com as 8 colunas e valores formatados", () => {
    render(<CartaoParcelas parcelas={c.parcelas} />)
    const t = screen.getByRole("table", { name: "Compras parceladas" })
    const cab = within(t).getAllByRole("columnheader").map((h) => h.textContent)
    expect(cab).toEqual(["Estabelecimento", "Categoria", "Final", "Parcela atual", "Total parcelas", "Valor no mês", "Restantes", "Pendente estimado"])
    const linhas = within(t).getAllByRole("row")
    expect(n(linhas[1].textContent)).toContain("R$ 90,00")
    expect(n(linhas[1].textContent)).toContain("R$ 630,00")
  })
  it("projeção das faturas futuras: gráfico e tabela", () => {
    render(<CartaoParcelas parcelas={c.parcelas} />)
    expect(screen.getByText("Projeção de faturas futuras pelas parcelas restantes")).toBeTruthy()
    expect(screen.getByRole("img", { name: "Projeção de faturas futuras" })).toBeTruthy()
    const t = screen.getByRole("table", { name: "Projeção de faturas futuras" })
    expect(t.textContent).toContain("Jan/2027")
    expect(n(t.textContent)).toContain("R$ 240,50")
  })
  it("sem parcelas: só o texto", () => {
    render(<CartaoParcelas parcelas={{ linhas: [], grafico: [], projecao: [] }} />)
    expect(screen.getByText("Nenhuma compra parcelada no filtro atual.")).toBeTruthy()
    expect(screen.queryByRole("table")).toBeNull()
  })
  it("parcelas sem projeção: avisa que não há parcela futura", () => {
    render(<CartaoParcelas parcelas={{ ...c.parcelas, projecao: [] }} />)
    expect(screen.getByText("Não há parcelas futuras a projetar no filtro atual.")).toBeTruthy()
  })
})
