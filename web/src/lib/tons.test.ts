import { describe, expect, it } from "vitest"
import { PALETA_CATEGORIAS, corDoTom } from "./tons"

describe("tons", () => {
  it("corDoTom devolve a variável CSS do tom", () => {
    expect(corDoTom("positivo")).toBe("var(--cor-positivo)")
    expect(corDoTom("negativo")).toBe("var(--cor-negativo)")
  })
  it("a paleta tem 10 cores hexadecimais", () => {
    expect(PALETA_CATEGORIAS).toHaveLength(10)
    PALETA_CATEGORIAS.forEach((c) => expect(c).toMatch(/^#[0-9a-fA-F]{6}$/))
  })
})
