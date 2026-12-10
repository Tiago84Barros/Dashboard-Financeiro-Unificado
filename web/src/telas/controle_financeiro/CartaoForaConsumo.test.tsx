import { render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { cartaoSintetica as c } from "@/test/controle_financeiro"
import { CartaoForaConsumo } from "./CartaoForaConsumo"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")

describe("CartaoForaConsumo", () => {
  it("barras por tipo e tabela com as 5 colunas", () => {
    render(<CartaoForaConsumo fora={c.fora_do_consumo} />)
    expect(screen.getByRole("img", { name: "Total por tipo de lançamento" })).toBeTruthy()
    const t = screen.getByRole("table", { name: "Tarifas, estornos e pagamentos" })
    expect(within(t).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Data", "Tipo", "Descrição", "Categoria", "Valor (R$)"])
    expect(n(t.textContent)).toContain("R$ 45,90")
  })
  it("data e valor nulos viram N/D", () => {
    render(<CartaoForaConsumo fora={c.fora_do_consumo} />)
    const linha = within(screen.getByRole("table", { name: "Tarifas, estornos e pagamentos" })).getByText("AJUSTE EXEMPLO").closest("tr")!
    expect(linha.textContent).toContain("N/D")
  })
  it("sem linhas: só o texto", () => {
    render(<CartaoForaConsumo fora={{ por_tipo: [], linhas: [] }} />)
    expect(screen.getByText("Nenhuma tarifa, estorno, pagamento ou ajuste no filtro atual.")).toBeTruthy()
  })
})
