import { act, fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { FiltroBusca, FiltroMarca, FiltroSelecao, useFiltroUrl } from "./Filtros"

beforeEach(() => { window.location.hash = "#/tela" })
afterEach(() => vi.useRealTimers())

describe("useFiltroUrl", () => {
  it("usa o padrão sem parâmetro e grava mudanças na URL", async () => {
    const { result } = renderHook(() => useFiltroUrl("ano", "2026"))
    expect(result.current[0]).toBe("2026")
    act(() => result.current[1]("2025"))
    await waitFor(() => expect(result.current[0]).toBe("2025"))
    expect(window.location.hash).toBe("#/tela?ano=2025")
  })
  it("gravar o padrão limpa a chave", async () => {
    window.location.hash = "#/tela?ano=2025"
    const { result } = renderHook(() => useFiltroUrl("ano", "2026"))
    act(() => result.current[1]("2026"))
    await waitFor(() => expect(window.location.hash).toBe("#/tela"))
  })
})

describe("FiltroSelecao", () => {
  const opcoes = [{ valor: "2026", rotulo: "2026" }, { valor: "2025", rotulo: "2025" }]
  it("valor da URL fora das opções cai no padrão, no campo e no estado", () => {
    window.location.hash = "#/tela?ano=1999"
    render(<FiltroSelecao nome="ano" rotulo="Ano" padrao="2026" opcoes={opcoes} />)
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("2026")
    const { result } = renderHook(() => useFiltroUrl("ano", "2026", ["2026", "2025"]))
    expect(result.current[0]).toBe("2026")
  })
  it("padrão fora das opções cai na primeira opção", () => {
    render(<FiltroSelecao nome="ano" rotulo="Ano" padrao="1999" opcoes={opcoes} />)
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("2026")
  })
  it("troca a opção e grava na URL", async () => {
    render(<FiltroSelecao nome="ano" rotulo="Ano" padrao="2026"
                          opcoes={[{ valor: "2026", rotulo: "2026" }, { valor: "2025", rotulo: "2025" }]} />)
    fireEvent.change(screen.getByLabelText("Ano"), { target: { value: "2025" } })
    await waitFor(() => expect(window.location.hash).toBe("#/tela?ano=2025"))
    expect((screen.getByLabelText("Ano") as HTMLSelectElement).value).toBe("2025")
  })
})

describe("FiltroBusca", () => {
  it("só grava na URL depois da pausa na digitação", () => {
    vi.useFakeTimers()
    render(<FiltroBusca nome="q" rotulo="Buscar" atrasoMs={250} />)
    const campo = screen.getByLabelText("Buscar") as HTMLInputElement
    fireEvent.change(campo, { target: { value: "al" } })
    act(() => { vi.advanceTimersByTime(100) })
    expect(window.location.hash).toBe("#/tela")
    fireEvent.change(campo, { target: { value: "alfa" } })
    act(() => { vi.advanceTimersByTime(250) })
    expect(window.location.hash).toBe("#/tela?q=alfa")
    expect(campo.value).toBe("alfa")
  })

  it("nova digitação cancela o timer anterior (só o último valor é gravado)", () => {
    vi.useFakeTimers()
    render(<FiltroBusca nome="q" rotulo="Buscar" atrasoMs={250} />)
    const campo = screen.getByLabelText("Buscar") as HTMLInputElement
    fireEvent.change(campo, { target: { value: "al" } })
    act(() => { vi.advanceTimersByTime(50) })
    fireEvent.change(campo, { target: { value: "alfa" } })
    // 200 ms depois do 2º change o timer de "al" (disparo em 250 ms) já teria vencido
    act(() => { vi.advanceTimersByTime(200) })
    expect(window.location.hash).toBe("#/tela")
    act(() => { vi.advanceTimersByTime(50) })
    expect(window.location.hash).toBe("#/tela?q=alfa")
  })

  it("acompanha a URL quando ela muda por fora (voltar/avançar)", async () => {
    render(<FiltroBusca nome="q" rotulo="Buscar" atrasoMs={10} />)
    const campo = screen.getByLabelText("Buscar") as HTMLInputElement
    expect(campo.value).toBe("")
    act(() => { window.location.hash = "#/tela?q=beta" })
    await waitFor(() => expect(campo.value).toBe("beta"))
  })

  it("não sobrescreve o que o usuário digitou e ainda não foi gravado", async () => {
    vi.useFakeTimers()
    render(<FiltroBusca nome="q" rotulo="Buscar" atrasoMs={250} />)
    const campo = screen.getByLabelText("Buscar") as HTMLInputElement
    fireEvent.change(campo, { target: { value: "gam" } })
    act(() => { window.location.hash = "#/tela?q=beta" })
    act(() => { vi.advanceTimersByTime(100) })
    expect(campo.value).toBe("gam")
  })
})

describe("FiltroMarca", () => {
  it("começa desmarcada e marcar grava 1 na URL", async () => {
    render(<FiltroMarca nome="f" rotulo="Incluir fatura" />)
    const caixa = screen.getByLabelText("Incluir fatura") as HTMLInputElement
    expect(caixa.checked).toBe(false)
    fireEvent.click(caixa)
    await waitFor(() => expect(window.location.hash).toBe("#/tela?f=1"))
    expect(caixa.checked).toBe(true)
  })

  it("desmarcar limpa a chave da URL", async () => {
    window.location.hash = "#/tela?f=1&outro=x"
    render(<FiltroMarca nome="f" rotulo="Incluir fatura" />)
    const caixa = screen.getByLabelText("Incluir fatura") as HTMLInputElement
    expect(caixa.checked).toBe(true)
    fireEvent.click(caixa)
    await waitFor(() => expect(window.location.hash).toBe("#/tela?outro=x"))
    expect(caixa.checked).toBe(false)
  })

  it("lê a URL: só 1 marca; outro valor cai em desmarcada", () => {
    window.location.hash = "#/tela?f=sim"
    render(<FiltroMarca nome="f" rotulo="Incluir fatura" />)
    expect((screen.getByLabelText("Incluir fatura") as HTMLInputElement).checked).toBe(false)
  })

  it("acompanha a URL quando ela muda por fora", async () => {
    render(<FiltroMarca nome="f" rotulo="Incluir fatura" />)
    act(() => { window.location.hash = "#/tela?f=1" })
    await waitFor(() => expect((screen.getByLabelText("Incluir fatura") as HTMLInputElement).checked).toBe(true))
  })
})
