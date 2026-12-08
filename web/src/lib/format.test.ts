import { describe, expect, it } from "vitest"
import { dataCurta, moeda, moedaCompacta, percentual } from "./format"

const n = (s: string) => s.replace(/ /g, " ")

describe("format pt-BR", () => {
  it("moeda", () => {
    expect(n(moeda(1234.5))).toBe("R$ 1.234,50")
    expect(moeda(null)).toBe("N/D")
  })
  it("moedaCompacta", () => {
    expect(n(moedaCompacta(1_500_000))).toMatch(/R\$ 1,5\s?mi/i)
    expect(n(moedaCompacta(950))).toBe("R$ 950")
  })
  it("percentual", () => {
    expect(percentual(8.5)).toBe("8,5%")
    expect(percentual(8.5, true)).toBe("+8,5%")
    expect(percentual(-2.25, true)).toBe("-2,3%")
  })
  it("dataCurta", () => {
    expect(dataCurta("2026-12-07")).toBe("07/12")
  })
})
