import { describe, expect, it } from "vitest"
import { dataCompleta, dataCurta, decimal, moeda, moedaCompacta, percentual, percentualDeFracao } from "./format"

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
  it("valor ausente ou inválido vira N/D, nunca R$ NaN", () => {
    for (const v of [null, undefined, NaN, Infinity]) {
      expect(moeda(v)).toBe("N/D")
      expect(moedaCompacta(v)).toBe("N/D")
      expect(percentual(v)).toBe("N/D")
      expect(percentual(v, true)).toBe("N/D")
    }
  })
  it("zero continua sendo número, não ausência", () => {
    expect(n(moeda(0))).toBe("R$ 0,00")
    expect(percentual(0, true)).toBe("0,0%")
  })
  it("decimal usa vírgula e uma casa; ausente vira N/D", () => {
    expect(decimal(2.34)).toBe("2,3")
    expect(decimal(0)).toBe("0,0")
    expect(decimal(null)).toBe("N/D")
    expect(decimal(NaN)).toBe("N/D")
  })
  it("dataCurta", () => {
    expect(dataCurta("2026-12-07")).toBe("07/12")
  })
})

describe("format: fração e data completa", () => {
  it("percentualDeFracao multiplica por 100 e usa as casas pedidas", () => {
    expect(percentualDeFracao(0.0603, 2)).toBe("6,03%")
    expect(percentualDeFracao(0.25, 0)).toBe("25%")
    expect(percentualDeFracao(0.256)).toBe("25,6%")
    expect(percentualDeFracao(null)).toBe("N/D")
  })
  it("dataCompleta", () => {
    expect(dataCompleta("2026-10-05")).toBe("05/10/2026")
    expect(dataCompleta(null)).toBe("N/D")
  })
})
