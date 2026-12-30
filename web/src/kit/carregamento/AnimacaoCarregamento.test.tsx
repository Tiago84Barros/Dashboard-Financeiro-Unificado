import { render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { Carregando } from "@/kit/CarregaDados"
import { AnimacaoCarregamento } from "./AnimacaoCarregamento"
import { preco, quadro, vela } from "./velas"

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

  it("não se mexe para quem pediu menos movimento", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener() {}, removeEventListener() {} }))
    const pede = vi.spyOn(window, "requestAnimationFrame")
    render(<AnimacaoCarregamento />)
    expect(pede).not.toHaveBeenCalled()
  })
})

describe("gráfico de velas", () => {
  it("cada vela abre onde a anterior fechou e cabe na grade", () => {
    for (let i = 0; i < 300; i++) {
      const v = vela(i)
      expect(v.abre).toBe(vela(i - 1).fecha)
      expect(v.alta).toBeGreaterThanOrEqual(Math.max(v.abre, v.fecha))
      expect(v.baixa).toBeLessThanOrEqual(Math.min(v.abre, v.fecha))
      expect(preco(i)).toBeGreaterThanOrEqual(0)
      expect(preco(i)).toBeLessThanOrEqual(1)
    }
  })

  it("todas as letras ficam dentro da grade, também no celular", () => {
    for (const [colunas, linhas] of [[51, 17], [22, 13]]) {
      for (const s of [0, 20, 33.3, 5000]) {
        const q = quadro(colunas, linhas, s)
        expect(q.every((c) => c.letra && c.coluna < colunas && c.linha >= 0 && c.linha < linhas)).toBe(true)
        expect(new Set(q.map((c) => c.papel))).toEqual(new Set(["chuva", "sobe", "desce", "agora"]))
      }
    }
  })
})
