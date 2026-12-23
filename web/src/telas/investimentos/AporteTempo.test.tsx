import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { AporteTempo } from "./AporteTempo"
import type { AporteInicial, CalculoAporte } from "./estrategiaApi"

// Dados 100% sintéticos (repositório público). A conta é da API: aqui só o que a tela mostra e envia.
afterEach(() => vi.unstubAllGlobals())

const ROTA = "/api/configuracoes/estrategia/aporte-tempo"

function inicial(extra: Partial<AporteInicial> = {}): AporteInicial {
  return {
    inicial: 50000, aporte: 1000, anos: 20, prazo: "Longo prazo", rascunho: null, avisos: [],
    avisos_fixos: ["FIXO CONTA", "FIXO RECOMENDA"], origem: "ORIGEM DA CONTA", ...extra,
  }
}

function calculo(extra: Partial<CalculoAporte> = {}): CalculoAporte {
  return {
    falta: [], pergunta: null, resumo: "RESUMO DA CONTA",
    cenarios: [
      { taxa_pct: 2, final: 361000, colocado: 290000, rendimento: 71000, virada: null, virada_texto: "não chega" },
      { taxa_pct: 4, final: 474000, colocado: 290000, rendimento: 184000, virada: 27, virada_texto: "no ano 27" },
    ],
    alavancas: [
      { chave: "aporte", texto: "Aportar 20% a mais", controla: true, final: 547000, diferenca: 73000, diferenca_pct: 15.4 },
      { chave: "imposto", texto: "Pagar imposto", controla: true, final: 440000, diferenca: -34000, diferenca_pct: -7.2 },
      { chave: "retorno", texto: "Render um ponto a mais", controla: false, final: 540000, diferenca: 66000, diferenca_pct: 13.9 },
    ],
    queda: "TEXTO DA QUEDA", sobra: { alerta: false, texto: "TEXTO DA SOBRA" }, mudou: {}, ...extra,
  }
}

function mockar(dados: AporteInicial, conta: CalculoAporte | null = calculo()) {
  const posts: { caminho: string; corpo: Record<string, unknown> }[] = []
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const { pathname } = new URL(u, "http://localhost")
    if (pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho: pathname, corpo: JSON.parse(String(init.body)) })
      return conta ? new Response(JSON.stringify(conta))
        : new Response(JSON.stringify({ detail: "FALHA NEUTRA" }), { status: 503 })
    }
    return new Response(JSON.stringify(dados))
  }))
  return posts
}

const campo = (nome: RegExp) => screen.getByRole("textbox", { name: nome })
const escrever = (nome: RegExp, texto: string) => fireEvent.change(campo(nome), { target: { value: texto } })

describe("AporteTempo", () => {
  it("abre com o que está salvo e mostra a conta da API", async () => {
    const posts = mockar(inicial())
    render(<AporteTempo revisao="r1" />)
    expect(await screen.findByText("RESUMO DA CONTA")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: ROTA, corpo: { inicial: 50000, aporte: 1000, anos: 20 } }])
    const depende = screen.getByRole("table", { name: "O que depende de você" })
    expect(within(depende).getByText("Aportar 20% a mais")).toBeInTheDocument()
    expect(within(depende).getByText("+15%")).toBeInTheDocument()
    expect(within(depende).getByText("-7%")).toBeInTheDocument()
    expect(within(depende).queryByText("Render um ponto a mais")).toBeNull()
    expect(within(screen.getByRole("table", { name: "O que não depende de você" }))
      .getByText("Render um ponto a mais")).toBeInTheDocument()
    expect(within(screen.getByRole("table", { name: /Valor no fim/ })).getByText("não chega")).toBeInTheDocument()
    for (const t of ["TEXTO DA QUEDA", "TEXTO DA SOBRA", "FIXO CONTA", "FIXO RECOMENDA", "ORIGEM DA CONTA"])
      expect(screen.getByText(t)).toBeVisible()
  })

  it("campo vazio vai como sem resposta e a tela mostra a pergunta", async () => {
    const posts = mockar(inicial({ aporte: null, anos: null }), calculo({
      falta: ["aporte", "anos"], pergunta: "PERGUNTA DA API", resumo: null, cenarios: [], alavancas: [], queda: null,
      sobra: null }))
    render(<AporteTempo revisao="r1" />)
    expect(await screen.findByText("PERGUNTA DA API")).toBeInTheDocument()
    expect(posts[0].corpo).toEqual({ inicial: 50000, aporte: null, anos: null })
    expect(screen.queryByRole("table")).toBeNull()
    expect(screen.getByText("ORIGEM DA CONTA")).toBeVisible()
  })

  it("entende o número escrito à brasileira", async () => {
    const posts = mockar(inicial())
    render(<AporteTempo revisao="r1" />)
    await screen.findByText("RESUMO DA CONTA")
    escrever(/Aporte por mês/, "1.500,50")
    await vi.waitFor(() => expect(posts.at(-1)?.corpo).toEqual({ inicial: 50000, aporte: 1500.5, anos: 20 }))
  })

  it("texto que não é número e prazo acima de 80 avisam e não vão para a API", async () => {
    const posts = mockar(inicial())
    render(<AporteTempo revisao="r1" />)
    await screen.findByText("RESUMO DA CONTA")
    escrever(/quantos anos/, "81")
    expect(screen.getByText(/de 0 a 80/)).toBeInTheDocument()
    escrever(/Aporte por mês/, "mil")
    await new Promise((r) => setTimeout(r, 400))
    expect(posts).toHaveLength(1)
    expect(screen.queryByText("RESUMO DA CONTA")).toBeNull()
  })

  it("salva só o que a API disse que mudou, com edição aberta", async () => {
    mockar(inicial({ rascunho: { id: "id-1", revisao: "rev-1" } }), calculo({ mudou: { monthly_contribution: 1500 } }))
    const salvar = vi.fn()
    render(<AporteTempo revisao="r1" salvar={salvar} />)
    fireEvent.click(await screen.findByRole("button", { name: /Salvar aporte e prazo/ }))
    expect(salvar).toHaveBeenCalledWith("rev-1", { monthly_contribution: 1500 })
  })

  it("sem mudança não oferece salvar; sem edição aberta diz que é teste", async () => {
    mockar(inicial())
    const { unmount } = render(<AporteTempo revisao="r1" salvar={vi.fn()} />)
    await screen.findByText("RESUMO DA CONTA")
    expect(screen.queryByRole("button", { name: /Salvar/ })).toBeNull()
    expect(screen.queryByText(/só um teste/)).toBeNull()
    unmount()
    mockar(inicial(), calculo({ mudou: { time_horizon_years: 30 } }))
    render(<AporteTempo revisao="r1" />)
    expect(await screen.findByText(/só um teste/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /Salvar/ })).toBeNull()
  })

  it("aporte acima da sobra aparece como aviso", async () => {
    mockar(inicial(), calculo({ sobra: { alerta: true, texto: "ACIMA DA SOBRA" } }))
    render(<AporteTempo revisao="r1" />)
    expect(await screen.findByText(/ACIMA DA SOBRA/)).toBeInTheDocument()
    expect(screen.getByRole("note")).toHaveTextContent("ACIMA DA SOBRA")
  })

  it("falha da conta aparece e não deixa resultado velho", async () => {
    mockar(inicial(), null)
    render(<AporteTempo revisao="r1" />)
    expect(await screen.findByRole("alert")).toHaveTextContent("FALHA NEUTRA")
    expect(screen.queryByText("RESUMO DA CONTA")).toBeNull()
  })
})
