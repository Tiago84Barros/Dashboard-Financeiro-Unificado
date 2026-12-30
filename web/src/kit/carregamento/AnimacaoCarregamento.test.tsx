import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Carregando } from "@/kit/CarregaDados"
import { AnimacaoCarregamento } from "./AnimacaoCarregamento"
import { ALTURA, CICLO, ESPESSURA, PILHAS, PRONTO, enquadrar, letrasDaMoeda, quadro } from "./moedas"

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

describe("animação de carregamento", () => {
  it("anima a tela em branco e mantém o aviso para leitores de tela", () => {
    render(<Carregando />)
    expect(screen.getByRole("status")).toHaveTextContent("Carregando…")
    expect(screen.getByTestId("animacao-carregamento")).toHaveAttribute("aria-hidden", "true")
  })

  it("no trecho pequeno fica só o texto", () => {
    render(<Carregando discreto />)
    expect(screen.getByRole("status")).toHaveTextContent("Carregando…")
    expect(screen.queryByTestId("animacao-carregamento")).toBeNull()
  })

  it("só uma anima quando várias partes carregam juntas, e a vaga é devolvida", () => {
    const { unmount } = render(<><Carregando /><Carregando /></>)
    expect(screen.getAllByRole("status")).toHaveLength(2)
    expect(screen.getAllByTestId("animacao-carregamento")).toHaveLength(1)
    unmount()
    render(<Carregando />)
    expect(screen.getAllByTestId("animacao-carregamento")).toHaveLength(1)
  })

  it("para de desenhar ao sair da tela", () => {
    vi.spyOn(window, "requestAnimationFrame").mockReturnValue(77)
    const cancela = vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => {})
    render(<AnimacaoCarregamento />).unmount()
    expect(cancela).toHaveBeenCalledWith(77)
  })

  it("ocupa o que sobra da janela abaixo do que já está na tela, mesmo com a página rolada", () => {
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ top: 120 } as DOMRect)
    vi.stubGlobal("scrollY", 80)
    render(<AnimacaoCarregamento />)
    expect(screen.getByRole("status").parentElement!.style.minHeight).toContain("200px")
  })

  it("não se mexe para quem pediu menos movimento", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {}, removeEventListener() {} }))
    const pede = vi.spyOn(window, "requestAnimationFrame")
    render(<AnimacaoCarregamento />)
    expect(pede).not.toHaveBeenCalled()
  })
})

describe("moedas que viram patrimônio", () => {
  const total = PILHAS.reduce((a, b) => a + b, 0)

  it("as moedas chegam aos poucos, cada pilha com a sua altura, e só depois vem a linha", () => {
    expect(quadro(560, 0).moedas).toHaveLength(0)
    const meio = quadro(560, 2)
    expect(meio.moedas.length).toBeGreaterThan(0)
    expect(meio.moedas.length).toBeLessThan(total)
    expect(meio.linha).toHaveLength(0)

    const fim = quadro(560, PRONTO)
    const porPilha = new Map<number, number>()
    for (const m of fim.moedas) porPilha.set(m.x, (porPilha.get(m.x) ?? 0) + 1)
    expect([...porPilha.values()]).toEqual(PILHAS)
    expect(fim.linha).toHaveLength(PILHAS.length)
    expect(fim.opacidade).toBe(1)
  })

  it("a linha de alta nunca desce nem encosta nas moedas", () => {
    const { linha, moedas } = quadro(560, PRONTO)
    linha.forEach(([x, y], i) => {
      if (i) expect(y).toBeLessThanOrEqual(linha[i - 1][1])
      expect(y).toBeLessThan(Math.min(...moedas.filter((m) => m.x === x).map((m) => m.y)) - ESPESSURA)
    })
  })

  it("cabe na tela, também no celular, e as pilhas não se tocam", () => {
    for (const largura of [250, 320, 560]) {
      for (let s = 0; s < CICLO; s += 0.1) {
        for (const m of quadro(largura, s).moedas) {
          expect(m.x - m.raio).toBeGreaterThanOrEqual(0)
          expect(m.x + m.raio).toBeLessThanOrEqual(largura)
          expect(m.y + m.raio * 0.3).toBeLessThan(ALTURA)
        }
      }
      const { moedas } = quadro(largura, PRONTO)
      expect(moedas[PILHAS[0]].x - moedas[0].x).toBeGreaterThan(moedas[0].raio * 2)
    }
  })

  it("amplia para encher a tela, com o chão embaixo e as pilhas inteiras", () => {
    for (const [w, h] of [[960, 400], [343, 281], [260, 281], [800, 210]]) {
      const { escala, largura, topo } = enquadrar(w, h)
      expect(escala).toBeGreaterThanOrEqual(1)
      expect(topo).toBeGreaterThanOrEqual(0)
      expect(topo + ALTURA * escala).toBeCloseTo(h)
      for (const m of quadro(largura, PRONTO).moedas) {
        expect((m.x - m.raio) * escala).toBeGreaterThanOrEqual(0)
        expect((m.x + m.raio) * escala).toBeLessThanOrEqual(w)
      }
    }
  })

  it("as letras ficam dentro da moeda, giram e trocam com o tempo", () => {
    const moeda = quadro(560, PRONTO).moedas[0]
    const letras = letrasDaMoeda(moeda, 0, 1)
    expect(letras.length).toBeGreaterThan(4)
    for (const l of letras) {
      expect(Math.abs(l.x - moeda.x)).toBeLessThanOrEqual(moeda.raio)
      expect(l.letra).toBeTruthy()
      expect(l.brilho).toBeGreaterThan(0)
      expect(l.brilho).toBeLessThanOrEqual(1)
    }
    expect(letrasDaMoeda(moeda, 0, 1)).toEqual(letras)
    expect(letrasDaMoeda(moeda, 0, 1.5)[0].x).not.toBe(letras[0].x)
  })

  it("some antes de recomeçar", () => {
    expect(quadro(560, CICLO - 0.05).opacidade).toBe(0)
    expect(quadro(560, CICLO)).toEqual(quadro(560, 0))
  })
})
