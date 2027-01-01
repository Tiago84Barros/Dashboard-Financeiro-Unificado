import { describe, expect, it } from "vitest"
import { posicionarNomes } from "./nomesNoGrafico"

const area = { x: 0, y: 0, width: 600, height: 300 }

describe("posicionarNomes", () => {
  it("ponto sozinho leva o nome ao lado, sem traço", () => {
    const [n] = posicionarNomes([{ x: 100, y: 100, nome: "SINT0011" }], [], area)
    expect(n).toMatchObject({ ancora: "start", ligado: false, y: 100 })
  })
  it("pontos amontoados não têm nomes um em cima do outro", () => {
    const pontos = Array.from({ length: 6 }, (_, i) => ({ x: 300 + 8 * i, y: 150 + 5 * (i % 3), nome: `SINT001${i}` }))
    const nomes = posicionarNomes(pontos, [], area)
    expect(nomes).toHaveLength(6)
    const caixas = nomes.map((n) => {
      const l = n.nome.length * 6.6
      const x0 = n.ancora === "start" ? n.x : n.ancora === "end" ? n.x - l : n.x - l / 2
      return { x0, x1: x0 + l, y: n.y }
    })
    caixas.forEach((a, i) => caixas.slice(i + 1).forEach((b) =>
      expect(a.x0 < b.x1 && b.x0 < a.x1 && Math.abs(a.y - b.y) < 12).toBe(false)))
  })
  it("na borda direita o nome vai para dentro do gráfico", () => {
    const [n] = posicionarNomes([{ x: 595, y: 100, nome: "SINT0011" }], [], area)
    expect(n.ancora).toBe("end")
  })
  it("foge de um ponto sem nome quando há lugar livre", () => {
    const [n] = posicionarNomes([{ x: 100, y: 100, nome: "SINT0011" }], [{ x: 125, y: 100 }], area)
    expect(n.ancora).toBe("end")
  })
})
