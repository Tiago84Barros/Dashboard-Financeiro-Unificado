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

describe("corCategoria", () => {
  it("usa a variável CSS do tema, pelo índice, e repete a cada 10", async () => {
    const { corCategoria } = await import("./tons")
    expect(corCategoria(0)).toBe("var(--cat-1)")
    expect(corCategoria(9)).toBe("var(--cat-10)")
    expect(corCategoria(10)).toBe("var(--cat-1)")
  })
})
