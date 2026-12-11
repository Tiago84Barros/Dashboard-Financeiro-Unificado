import { describe, expect, it } from "vitest"
import type { KpiInvest } from "./tipos"
import { valorKpi } from "./valorKpi"

const k = (valor: number | null): KpiInvest => ({ id: "x", titulo: "x", valor, formato: "pct_aa", detalhe: "", tom: "texto" })

describe("valorKpi pct_aa", () => {
  it("positivo com sinal", () => expect(valorKpi(k(0.1234))).toBe("+12,34% a.a."))
  it("negativo", () => expect(valorKpi(k(-0.05))).toBe("-5,00% a.a."))
  it("nulo", () => expect(valorKpi(k(null))).toBe("—"))
})
