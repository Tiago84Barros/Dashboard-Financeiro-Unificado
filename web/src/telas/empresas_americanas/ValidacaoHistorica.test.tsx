import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type { ValidacaoHistorica } from "./tipos"
import { ValidacaoHistoricaEua } from "./ValidacaoHistorica"
import { validacaoSintetica } from "./validacaoFixture"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original())
})

type Pendente = { url: string; resolver: (v: ValidacaoHistorica) => void; falhar: (status: number) => void }
let pedidos: Pendente[]

beforeEach(() => {
  pedidos = []
  vi.stubGlobal("fetch", vi.fn((url: string) => new Promise((ok) => {
    const u = new URL(url)
    pedidos.push({
      url: `${u.pathname}${u.search}`,
      resolver: (v) => ok({ ok: true, status: 200, json: async () => v }),
      falhar: (status) => ok({ ok: false, status, json: async () => ({ detail: "falha sintética" }) }),
    })
  })))
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

const consulta = (url: string) => Object.fromEntries(new URLSearchParams(url.split("?")[1] ?? ""))

async function carregar(v = validacaoSintetica()) {
  render(<ValidacaoHistoricaEua />)
  await waitFor(() => expect(pedidos.length).toBe(1))
  await act(async () => pedidos[0].resolver(v))
}

describe("ValidacaoHistoricaEua", () => {
  it("primeira carga sem parâmetros e blocos na ordem do Streamlit", async () => {
    await carregar()
    expect(pedidos[0].url).toMatch(/^\/api\/empresas-americanas\/criacao\/validacao\?acompanhamento=[0-9a-f-]{36}$/)
    expect(screen.getByText("🧪 Teste histórico sintético")).toBeInTheDocument()
    const titulos = screen.getAllByRole("heading", { level: 4 }).map((h) => h.textContent)
    expect(titulos).toEqual(["🧪 Teste histórico sintético", "📐 Rank-IC sintético", "🇧🇷 Líquido em reais",
                             "📈 Bruto em dólar", "📊 Contra o índice", "📉 Curva de capital"])
    expect(screen.getByTestId("validacao-ic-0")).toHaveTextContent("0,05")
    expect(screen.getByRole("img", { name: "Ajuda: Ajuda do IC" })).toBeInTheDocument()
    expect(screen.getByTestId("validacao-liquido-0")).toHaveTextContent("+1,00 p.p.")
    expect(screen.getByTestId("validacao-liquido-indice-0")).toHaveTextContent("8,00%")
    expect(screen.getByTestId("validacao-indice-0")).toHaveTextContent("+2,00 p.p.")
    expect(screen.getByRole("alert")).toHaveTextContent("Alerta de concentração sintético.")
    expect(screen.getByRole("img", { name: "Curva de capital" })).toBeInTheDocument()
    // Textos que o usuário tirou da tela: a API ainda os manda para o Streamlit.
    const v = validacaoSintetica()
    for (const texto of [v.rank_ic!.legenda, v.rank_ic!.leitura, v.rank_ic!.escala, v.liquido!.legenda, v.bruto!.legenda, v.curva!.legenda]) {
      expect(texto).toBeTruthy()
      expect(screen.queryByText(texto!)).not.toBeInTheDocument()
    }
    expect(screen.getByText(/Aviso sintético da validação/)).toBeInTheDocument()
    expect(screen.getByText("Detalhe sintético da validação.")).toBeInTheDocument()
    // detalhe do índice já vem em `detalhes`: não aparece duas vezes
    expect(screen.queryByText("Detalhe do índice.")).not.toBeInTheDocument()
  })

  it("controles vêm da API e mudar um deles roda o teste de novo, depois da pausa", async () => {
    await carregar()
    vi.useFakeTimers()
    fireEvent.change(screen.getByLabelText("Top N por período"), { target: { value: "25" } })
    fireEvent.change(screen.getByLabelText("Ponderação"), { target: { value: "equal" } })
    expect(pedidos.length).toBe(1)
    await act(async () => { vi.advanceTimersByTime(450) })
    expect(pedidos.length).toBe(2)
    expect(consulta(pedidos[1].url)).toEqual({ top_n: "25", ponderacao: "equal", benchmark: "LIDER", acompanhamento: expect.any(String) })
    expect(screen.getByRole("status")).toHaveTextContent("Calculando o teste histórico…")
    // o resultado anterior segue na tela enquanto calcula
    expect(screen.getByText("📐 Rank-IC sintético")).toBeInTheDocument()
    vi.useRealTimers()
    const novo = validacaoSintetica({ titulo: "Teste recalculado" })
    novo.controles.top_n.valor = 25
    novo.controles.ponderacao.valor = "equal"
    await act(async () => pedidos[1].resolver(novo))
    expect(screen.getByText("🧪 Teste recalculado")).toBeInTheDocument()
    expect(screen.queryByRole("status")).not.toBeInTheDocument()
  })

  it("só a resposta mais nova vale", async () => {
    await carregar()
    vi.useFakeTimers()
    fireEvent.change(screen.getByLabelText("Índice de comparação"), { target: { value: "COADJUVANTE" } })
    await act(async () => { vi.advanceTimersByTime(450) })
    fireEvent.change(screen.getByLabelText("Top N por período"), { target: { value: "10" } })
    await act(async () => { vi.advanceTimersByTime(450) })
    vi.useRealTimers()
    expect(pedidos.length).toBe(3)
    await act(async () => pedidos[2].resolver(validacaoSintetica({ titulo: "Mais nova" })))
    await act(async () => pedidos[1].resolver(validacaoSintetica({ titulo: "Velha" })))
    expect(screen.getByText("🧪 Mais nova")).toBeInTheDocument()
    expect(screen.queryByText("🧪 Velha")).not.toBeInTheDocument()
  })

  it("vazio mostra a mensagem e nenhum bloco", async () => {
    await carregar(validacaoSintetica({ vazio: "Sem painel PIT sintético.", rank_ic: null, liquido: null, bruto: null, benchmark: null, alerta: null, curva: null }))
    expect(screen.getByText("🧪 Sem painel PIT sintético.")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: "Curva de capital" })).not.toBeInTheDocument()
  })

  it("líquido indisponível e índice com erro viram alertas", async () => {
    const v = validacaoSintetica({ alerta: null })
    v.liquido = { ok: false, aviso: "Câmbio sintético ausente.", titulo: null, cartoes: [], cartoes_indice: [], legenda: null }
    v.benchmark = { modo: "erro", titulo: null, cartoes: [], detalhe: null, aviso: "Índice sintético falhou.", legenda: null }
    await carregar(v)
    const alertas = screen.getAllByRole("alert").map((a) => a.textContent)
    expect(alertas).toEqual(["⚠️ Câmbio sintético ausente.", "⚠️ Índice sintético falhou."])
    expect(screen.queryByText(/Líquido em reais/)).not.toBeInTheDocument()
  })

  it("sem índice mostra só a legenda", async () => {
    const v = validacaoSintetica()
    v.benchmark = { modo: "sem_indice", titulo: null, cartoes: [], detalhe: null, aviso: null, legenda: "Sem índice sintético." }
    await carregar(v)
    expect(screen.getByText("Sem índice sintético.")).toBeInTheDocument()
    expect(screen.queryByText(/Contra o índice/)).not.toBeInTheDocument()
  })

  it("erro mostra a falha e Tentar de novo pede outra vez", async () => {
    render(<ValidacaoHistoricaEua />)
    await waitFor(() => expect(pedidos.length).toBe(1))
    await act(async () => pedidos[0].falhar(500))
    expect(screen.getByRole("alert")).toHaveTextContent("Não foi possível carregar")
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    await waitFor(() => expect(pedidos.length).toBe(2))
    expect(pedidos[1].url).toMatch(/^\/api\/empresas-americanas\/criacao\/validacao\?acompanhamento=[0-9a-f-]{36}$/)
    await act(async () => pedidos[1].resolver(validacaoSintetica()))
    expect(screen.queryByRole("button", { name: "Tentar de novo" })).not.toBeInTheDocument()
    expect(screen.getByText("📐 Rank-IC sintético")).toBeInTheDocument()
  })
})
