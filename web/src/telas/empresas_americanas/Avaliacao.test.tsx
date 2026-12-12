import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { AbaAvaliacao } from "./Avaliacao"
import type { AvaliacaoEua } from "./tipos"

// Dados 100% sintéticos (repositório público): tickers e números inventados.
beforeEach(() => { window.location.hash = "#/empresas_americanas?aba=avaliacao" })
afterEach(() => vi.unstubAllGlobals())

const campos = [
  { chave: "fed_funds", rotulo: "Fed funds (%)", minimo: 0, maximo: 12, passo: 0.25, valor: 4, atual: 4 },
  { chave: "cpi_yoy", rotulo: "CPI a/a (%)", minimo: -2, maximo: 15, passo: 0.1, valor: 3, atual: 3 },
]

const ok: AvaliacaoEua = {
  titulo: "🧠 Avaliação de Portfólio — Estados Unidos",
  intro: "Intro sintética.",
  estado: "ok",
  mensagem: null,
  nota: "A análise por LLM continua no Streamlit.",
  avisos: ["Aviso sintético."],
  detalhes: ["Detalhe sintético."],
  carteira: {
    nome: "Carteira SYNTH",
    cards: [
      { rotulo: "Empresas", valor: "2", sub: "na carteira", mod: "neu" },
      { rotulo: "Score de entrada", valor: "70.0", sub: "média das selecionadas", mod: "pos" },
    ],
    itens: [
      { ticker: "USAA", nome: "Alpha Corp", setor: "Tecnologia", industria: "Software", peso: "60.0%", logo: "https://exemplo.test/usaa.png" },
      { ticker: "USBB", nome: "Bravo Inc", setor: "Saúde", industria: "", peso: "40.0%", logo: null },
    ],
  },
  portao: { titulo: "Portão de inteligência", aberto: true, nota: null, legenda: "Legenda sintética.",
            linhas: [{ tipo: "vetado", texto: "**USCC** vetada (motivo sintético)." }] },
  cambio: { titulo: "Câmbio.", texto: "Valores em dólar.", referencia: " (referência na base: R$ 5.00)." },
  macro: {
    titulo: "Cenário Macroeconômico",
    selo: { observado: true, texto: "📡 observado · 2026-01-15" },
    cards: [
      { rotulo: "Fed funds", valor: "4.00%", sub: "taxa de política monetária", cor: null },
      { rotulo: "Regime", valor: "60/100", sub: "expansão", cor: true },
    ],
    legenda_setores: "Impulso do regime por setor",
    impulsos: [{ setor: "Tecnologia", valor: 1.5, texto: "Tecnologia +1.5" }],
    controles: { titulo: "Ajustar cenário", texto: "Cenário hipotético.", campos },
    ajustado: false,
  },
  quantitativa: {
    titulo: "Avaliação quantitativa",
    cards: [{ rotulo: "Diversificação", valor: "50/100", sub: "1.9 ativos efetivos", mod: "neg" }],
    sem_pontuacao: null,
  },
}

function mockar(corpo: unknown, status = 200) {
  const fn = vi.fn(async (_u: string) => new Response(JSON.stringify(corpo), { status }))
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost"))
}

describe("AbaAvaliacao", () => {
  it("monta carteira, portão, câmbio, macro e avaliação quantitativa", async () => {
    const chamadas = mockar(ok)
    render(<AbaAvaliacao />)
    expect(await screen.findByRole("heading", { name: ok.titulo })).toBeTruthy()
    expect(chamadas()[0].search).toBe("")

    const carteira = screen.getByRole("region", { name: "Carteira SYNTH" })
    expect(within(carteira).getByTestId("kpi-carteira-1").textContent).toContain("70.0")
    const itens = within(screen.getByRole("list", { name: "Empresas da carteira" })).getAllByRole("listitem")
    expect(itens.map((li) => li.textContent)).toEqual(["UUSAA60.0%", "UUSBB40.0%"])
    expect(screen.getByTestId("item-USAA").getAttribute("title")).toBe("Alpha Corp · Tecnologia · Software")

    const portao = screen.getByText("Portão de inteligência").closest("details")!
    expect(portao.open).toBe(true)
    expect(within(portao).getByText("USCC").tagName).toBe("STRONG")

    expect(screen.getByTestId("cambio").textContent).toBe("💱 Câmbio. Valores em dólar. (referência na base: R$ 5.00).")
    expect(screen.getByTestId("selo-macro").textContent).toBe("📡 observado · 2026-01-15")
    expect(screen.getByText("Tecnologia +1.5")).toBeTruthy()
    expect(screen.getByTestId("kpi-quant-0").textContent).toContain("50/100")
    expect(within(screen.getByRole("list", { name: "Avisos" })).getByText(/Aviso sintético/)).toBeTruthy()
    expect(screen.getByText(/Detalhe sintético/)).toBeTruthy()
    expect(screen.queryByRole("button", { name: "Voltar ao cenário observado" })).toBeNull()
  })

  it("aplicar leva ao endereço só o controle que mudou", async () => {
    mockar(ok)
    render(<AbaAvaliacao />)
    const fed = await screen.findByLabelText(/Fed funds \(%\)/)
    fireEvent.change(fed, { target: { value: "6.5" } })
    fireEvent.click(screen.getByRole("button", { name: "Aplicar cenário" }))
    const params = new URLSearchParams(window.location.hash.split("?")[1])
    expect(params.get("fed_funds")).toBe("6.5")
    expect(params.has("cpi_yoy")).toBe(false)
    expect(params.get("aba")).toBe("avaliacao")
  })

  it("controles do endereço vão para a API; voltar limpa", async () => {
    window.location.hash = "#/empresas_americanas?aba=avaliacao&fed_funds=6.5&ticker=USAA"
    const ajustado = {
      ...ok,
      macro: { ...ok.macro!, selo: { observado: false, texto: "📐 premissa de simulação" }, ajustado: true,
               controles: { ...ok.macro!.controles, campos: [{ ...campos[0], atual: 6.5 }, campos[1]] } },
    }
    const chamadas = mockar(ajustado)
    render(<AbaAvaliacao />)
    expect(await screen.findByText("📐 premissa de simulação")).toBeTruthy()
    expect(chamadas()[0].search).toBe("?fed_funds=6.5")
    expect((screen.getByLabelText(/Fed funds \(%\)/) as HTMLInputElement).value).toBe("6.5")
    fireEvent.click(screen.getByRole("button", { name: "Voltar ao cenário observado" }))
    const params = new URLSearchParams(window.location.hash.split("?")[1])
    expect(params.has("fed_funds")).toBe(false)
    expect(params.get("ticker")).toBe("USAA")
  })

  it("sem carteira mostra só a mensagem", async () => {
    mockar({ ...ok, estado: "sem_carteira", mensagem: "Nenhuma carteira salva.", avisos: [], detalhes: [],
             carteira: null, portao: null, cambio: null, macro: null, quantitativa: null })
    render(<AbaAvaliacao />)
    expect(await screen.findByText("Nenhuma carteira salva.")).toBeTruthy()
    expect(screen.queryByRole("button", { name: "Aplicar cenário" })).toBeNull()
    expect(screen.queryByTestId("cambio")).toBeNull()
  })

  it("portão sem log mostra a nota e fica fechado", async () => {
    mockar({ ...ok, portao: { titulo: "Portão de inteligência", aberto: false, nota: "Sem registro do portão.",
                              legenda: null, linhas: [] } })
    render(<AbaAvaliacao />)
    const nota = await screen.findByText("Sem registro do portão.")
    expect(nota.closest("details")!.open).toBe(false)
  })

  it("controle inválido no endereço mostra o erro da API", async () => {
    window.location.hash = "#/empresas_americanas?aba=avaliacao&fed_funds=99"
    mockar({ detail: "Fed funds fora da faixa." }, 422)
    render(<AbaAvaliacao />)
    expect(await screen.findByRole("alert")).toBeTruthy()
  })
})
