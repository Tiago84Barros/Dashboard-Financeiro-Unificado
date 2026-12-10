import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { corNaEscala } from "@/lib/escala"
import { MapaCalor } from "./MapaCalor"

const escalas = {
  claro: [[0, "#000000"], [1, "#ffffff"]] as [number, string][],
  escuro: [[0, "#ffffff"], [1, "#000000"]] as [number, string][],
}
const fmt = (v: number) => String(v).replace(".", ",")

describe("corNaEscala", () => {
  const e: [number, string][] = [[0, "#000000"], [1, "#ffffff"]]
  it("pontas e meio", () => {
    expect(corNaEscala(e, 0)).toBe("#000000")
    expect(corNaEscala(e, 1)).toBe("#ffffff")
    expect(corNaEscala(e, 0.5)).toBe("#808080")
  })
  it("limita fora de 0 a 1 e usa a parada vizinha", () => {
    expect(corNaEscala(e, -3)).toBe("#000000")
    expect(corNaEscala(e, 9)).toBe("#ffffff")
    expect(corNaEscala([[0, "#000000"], [0.5, "#ff0000"], [1, "#ffffff"]], 0.25)).toBe("#800000")
  })
})

describe("MapaCalor", () => {
  const valores = [[1, 0.5, null], [0.5, 1, -0.5], [null, -0.5, 1]]
  const ativos = ["AAAA3", "BBBB4", "CCCC11"]
  const abrir = () => render(<MapaCalor rotulo="Mapa" ativos={ativos} valores={valores} escalas={escalas} formatar={fmt} />)

  it("n cabeçalhos de coluna e n linhas", () => {
    abrir()
    const t = screen.getByRole("table", { name: "Mapa" })
    expect(within(t).getAllByRole("columnheader")).toHaveLength(3)
    expect(within(t).getAllByRole("rowheader")).toHaveLength(3)
  })
  it("célula mostra o valor formatado e o title", () => {
    abrir()
    const c = screen.getAllByText("0,5")[0]
    expect(c).toHaveAttribute("title", "AAAA3 x BBBB4 · Correlação: 0,5")
    expect(c.style.getPropertyValue("--mc-claro")).toBe("#bfbfbf")
  })
  it("null fica sem texto", () => {
    abrir()
    const linha = screen.getAllByRole("row")[1]
    const cel = within(linha).getAllByRole("cell")[2]
    expect(cel.textContent).toBe("")
  })
})
