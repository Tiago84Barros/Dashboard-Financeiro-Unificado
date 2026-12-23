import { describe, expect, it } from "vitest"
import { dataCompleta, dataCurta, decimal, mesAno, moeda, moedaCompacta, moedaInteira, percentual, percentualDeFracao, pontosPercentuais } from "./format"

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

describe("format: mês/ano e pontos percentuais", () => {
  it("mesAno", () => {
    expect(mesAno("2026-03-01")).toBe("03/2026")
    expect(mesAno(null)).toBe("N/D")
  })
  it("pontosPercentuais mostra o sinal sempre", () => {
    expect(pontosPercentuais(0.012)).toBe("+1,20 p.p.")
    expect(pontosPercentuais(null)).toBe("N/D")
  })
  it("pontosPercentuais negativo: caractere do sinal que o ICU do Node produz", () => {
    // Registra o caractere real (hífen-menos U+002D ou sinal de menos U+2212) em vez de assumir.
    const saida = pontosPercentuais(-0.0034)
    expect(saida.endsWith("0,34 p.p.")).toBe(true)
    expect(saida.codePointAt(0)).toBe(0x2d)
    expect(saida).toBe("-0,34 p.p.")
  })
  it("pontosPercentuais: valor que arredonda para zero mantém o sinal de origem", () => {
    // signDisplay "always" preserva o sinal mesmo quando o arredondamento zera os dígitos.
    expect(pontosPercentuais(0.00001)).toBe("+0,00 p.p.")
    expect(pontosPercentuais(-0.00001)).toBe("-0,00 p.p.")
    expect(pontosPercentuais(0)).toBe("+0,00 p.p.")
  })
  it("moedaInteira: reais sem centavos, com sinal e N/D", () => {
    expect(n(moedaInteira(1234.56))).toBe("R$ 1.235")
    expect(n(moedaInteira(-34000))).toBe("-R$ 34.000")
    expect(moedaInteira(null)).toBe("N/D")
  })
})
