import { render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { conciliacaoSintetica, mockarApi } from "@/test/controle_financeiro"
import { Conciliacao } from "./Conciliacao"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=tabelas" })
afterEach(() => vi.unstubAllGlobals())

describe("Conciliação manual × extrato", () => {
  it("busca com ano e mês do topo da tela", async () => {
    const api = mockarApi({ conciliacao: conciliacaoSintetica })
    render(<Conciliacao ano={2026} mes={12} />)
    await screen.findByText(/possível\(is\) lançamento\(s\) em dobro/)
    const p = api.ultima("conciliacao")!.searchParams
    expect(p.get("ano")).toBe("2026")
    expect(p.get("mes")).toBe("12")
  })

  it("mostra o selo de procedência junto dos pares", async () => {
    mockarApi({ conciliacao: conciliacaoSintetica })
    render(<Conciliacao ano={2026} mes={12} />)
    await screen.findByText(/possível\(is\) lançamento\(s\) em dobro/)
    expect(screen.getByText("Modo mock")).toBeInTheDocument()
  })

  it("sem pares, não mostra nada (nem o resumo, nem a lista)", async () => {
    const api = mockarApi({ conciliacao: { ...conciliacaoSintetica, pares: [], total: 0 } })
    const { container } = render(<Conciliacao ano={2026} mes={12} />)
    await vi.waitFor(() => expect(api.ultima("conciliacao")).toBeDefined())
    await vi.waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument())
    expect(screen.queryByText(/em dobro/)).not.toBeInTheDocument()
    expect(container.querySelector("details")).toBeNull()
  })

  it("resumo: contagem é o tamanho da lista; o total é a soma em R$", async () => {
    mockarApi({ conciliacao: conciliacaoSintetica })
    render(<Conciliacao ano={2026} mes={12} />)
    expect(n((await screen.findByText(/possível\(is\) lançamento\(s\) em dobro/)).textContent))
      .toBe("⚠️ 2 possível(is) lançamento(s) em dobro no mês (R$ 349,90)")
  })

  it("explica a tolerância em dias e avisa que ainda não há como apagar o lançamento manual", async () => {
    mockarApi({ conciliacao: conciliacaoSintetica })
    render(<Conciliacao ano={2026} mes={12} />)
    const txt = (await screen.findByText(/a até 3 dias/)).textContent ?? ""
    expect(txt).toContain("o app ainda não tem como apagar um lançamento manual, nem na web nem no modo legado")
    expect(txt).not.toContain("Streamlit")
  })

  it("lista cada par: valor, conta, e as duas datas com descrição", async () => {
    mockarApi({ conciliacao: conciliacaoSintetica })
    render(<Conciliacao ano={2026} mes={12} />)
    const lista = await screen.findByRole("list", { name: "Possíveis lançamentos em dobro" })
    expect(within(lista).getAllByRole("listitem")).toHaveLength(2)
    const p0 = n(screen.getByTestId("par-0").textContent)
    expect(p0).toContain("R$ 250,00")
    expect(p0).toContain("Conta A")
    expect(p0).toContain("Manual 03/12/2026: Mercado manual exemplo")
    expect(p0).toContain("Extrato 04/12/2026: MERCADO EXTRATO EXEMPLO")
  })

  it("dado ausente vira N/D (conta, data e descrição)", async () => {
    mockarApi({ conciliacao: conciliacaoSintetica })
    render(<Conciliacao ano={2026} mes={12} />)
    await screen.findByTestId("par-1")
    const p1 = n(screen.getByTestId("par-1").textContent)
    expect(p1).toContain("R$ 99,90 · N/D")
    expect(p1).toContain("Extrato N/D: N/D")
    expect(p1).toContain("Manual 10/12/2026: Farmácia manual exemplo")
  })

  it("mostra os avisos da API", async () => {
    mockarApi({ conciliacao: { ...conciliacaoSintetica, avisos: ["Extratos parciais."] } })
    render(<Conciliacao ano={2026} mes={12} />)
    expect(await screen.findByText(/Extratos parciais\./)).toBeInTheDocument()
  })

  it("avisos aparecem mesmo sem pares", async () => {
    mockarApi({ conciliacao: { ...conciliacaoSintetica, pares: [], total: 0, avisos: ["Extratos parciais."] } })
    render(<Conciliacao ano={2026} mes={12} />)
    expect(await screen.findByText(/Extratos parciais\./)).toBeInTheDocument()
  })

  it("trocar o mês busca de novo", async () => {
    const api = mockarApi({ conciliacao: conciliacaoSintetica })
    const { rerender } = render(<Conciliacao ano={2026} mes={12} />)
    await screen.findByTestId("par-0")
    rerender(<Conciliacao ano={2026} mes={11} />)
    await vi.waitFor(() => expect(api.ultima("conciliacao")!.searchParams.get("mes")).toBe("11"))
  })

  it("erro da API mostra a mensagem e a nova tentativa", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Falha." }), { status: 503 })))
    render(<Conciliacao ano={2026} mes={12} />)
    expect(await screen.findByRole("alert")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
