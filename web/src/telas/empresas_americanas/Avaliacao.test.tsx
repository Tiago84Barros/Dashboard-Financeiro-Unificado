import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { AbaAvaliacao } from "./Avaliacao"
import type { AnaliseLlmEua, AvaliacaoEua } from "./tipos"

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
  nota: "Nota sintética da análise por LLM.",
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

const chat = {
  titulo: "💬 Tire Dúvidas sobre o Portfólio", intro: "Introdução sintética do chat.",
  tem_posicoes: true, disponivel: true, mensagem_indisponivel: "Indisponível.", sugestoes: [],
  placeholder: "Pergunte sobre o portfólio…", espera: "Consultando…", lembradas: 0, aviso_memoria: null,
}

const analise: AnaliseLlmEua = {
  avisos: [], detalhes: ["Fontes sintéticas da análise."], falha: null, consolidado: null,
  alocacao: { nota: "Nota sintética.", cards: [
    { ticker: "USBB", nome: "Bravo Inc", peso: "60.0%", delta: "▲ 20.0pp", delta_tom: "pos", forca: "FRACA",
      perspectiva: "fraca", logo: null },
  ] },
  empresas: [{
    ticker: "USBB", cabecalho: "🔴 USBB  —  INDETERMINADA", veto: null, ressalva: null,
    balanco_quebrado: "Balanço quebrado: patrimônio líquido negativo.", sintese: null, kpis_dossie: [], secoes: [],
    flags: [], riscos: [], sensibilidade: [], catalisadores: [], monitoramento: null, cenarios: [], score_detalhado: [],
    adequacao: null, alerta: null, conclusao: null, metricas: [],
  }],
  conclusao: null,
}

let posts: { caminho: string; corpo: unknown; cabecalhos: Record<string, string> }[] = []

/** Devolve as chamadas da avaliação; o chat e o token têm respostas próprias. */
function mockar(corpo: unknown, status = 200) {
  posts = []
  const fn = vi.fn(async (u: string, init?: RequestInit) => {
    const caminho = new URL(u, "http://localhost").pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (caminho === "/api/chat/portfolio-eua/mensagem") {
      posts.push({ caminho, corpo: JSON.parse(String(init!.body)), cabecalhos: init!.headers as Record<string, string> })
      return new Response(JSON.stringify({ resposta: "Resposta sintética.", aviso_ancoragem: null,
                                           aviso_memoria: null, lembradas: 2 }))
    }
    if (caminho === "/api/chat/portfolio-eua/analise") {
      posts.push({ caminho, corpo: JSON.parse(String(init!.body)), cabecalhos: init!.headers as Record<string, string> })
      return new Response(JSON.stringify(analise))
    }
    if (caminho.startsWith("/api/chat/")) return new Response(JSON.stringify(chat))
    return new Response(JSON.stringify(corpo), { status })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost"))
}
const doChat = (chamadas: () => URL[]) => chamadas().filter((u) => u.pathname.startsWith("/api/chat/"))

async function perguntar(texto: string) {
  const secao = (await screen.findByText(chat.titulo)).closest("section")!
  const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
  fireEvent.change(caixa, { target: { value: texto } })
  fireEvent.submit(caixa.closest("form")!)
  expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
  return secao
}

describe("AbaAvaliacao", () => {
  it("monta carteira, portão, câmbio, macro e avaliação quantitativa", async () => {
    const chamadas = mockar(ok)
    render(<AbaAvaliacao />)
    expect(await screen.findByRole("heading", { name: ok.titulo })).toBeTruthy()
    expect(screen.queryByText(ok.intro)).toBeNull()
    expect(screen.queryByText(ok.nota)).toBeNull()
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
    expect(await screen.findByText(chat.titulo)).toBeTruthy()
  })

  it("o chat da carteira salva vem por último e pergunta no cenário observado", async () => {
    mockar(ok)
    render(<AbaAvaliacao />)
    const secao = await perguntar("Qual o P/L médio?")
    expect(within(secao).getByText(chat.intro)).toBeTruthy()
    expect(within(secao).getByRole("textbox", { name: "Sua pergunta" }).getAttribute("placeholder")).toBe(chat.placeholder)
    expect(posts).toHaveLength(1)
    expect(posts[0].corpo).toEqual({ pergunta: "Qual o P/L médio?", cenario: {} })
    expect(posts[0].cabecalhos["X-Token"]).toBe("t")
  })

  it("o chat conversa no cenário macro do endereço", async () => {
    window.location.hash = "#/empresas_americanas?aba=avaliacao&fed_funds=6.5&cpi_yoy=-1&ticker=USAA"
    mockar(ok)
    render(<AbaAvaliacao />)
    await perguntar("E com juro alto?")
    expect(posts[0].corpo).toEqual({ pergunta: "E com juro alto?", cenario: { fed_funds: 6.5, cpi_yoy: -1 } })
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
    expect(screen.queryByText(chat.titulo)).toBeNull()
  })

  it("carteira defasada não abre o chat", async () => {
    const chamadas = mockar({ ...ok, estado: "defasada", mensagem: "Carteira salva com a versão X.", avisos: [],
                              detalhes: [], carteira: null, portao: null, cambio: null, macro: null, quantitativa: null })
    render(<AbaAvaliacao />)
    expect(await screen.findByText("Carteira salva com a versão X.")).toBeTruthy()
    expect(doChat(chamadas)).toEqual([])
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

describe("AbaAvaliacao — 🚀 Executar Análise LLM", () => {
  it("só chama a LLM no clique, no cenário do endereço, e desenha o balanço quebrado", async () => {
    window.location.hash = "#/empresas_americanas?aba=avaliacao&fed_funds=6.5"
    const chamadas = mockar(ok)
    render(<AbaAvaliacao />)
    expect(await screen.findByRole("heading", { name: "🤖 Análise Qualitativa via LLM" })).toBeTruthy()
    expect(screen.getByText(/universo americano/)).toBeTruthy()
    expect(chamadas().some((u) => u.pathname.endsWith("/analise"))).toBe(false)

    fireEvent.click(screen.getByRole("button", { name: "🚀 Executar Análise LLM" }))
    expect(await screen.findByRole("heading", { name: "🎯 Alocação do Modelo (Quanti + Quali)" })).toBeTruthy()
    expect(posts).toHaveLength(1)
    expect(posts[0].caminho).toBe("/api/chat/portfolio-eua/analise")
    expect(posts[0].corpo).toEqual({
      cenario: { fed_funds: 6.5 }, acompanhamento: expect.stringMatching(/^[a-f0-9-]{36}$/),
    })
    expect(posts[0].cabecalhos["X-Token"]).toBe("t")
    expect(screen.getByTestId("balanco-USBB").textContent).toContain("patrimônio líquido negativo")
  })

  it("carteira defasada não mostra o botão", async () => {
    mockar({ ...ok, estado: "defasada", mensagem: "Carteira salva com a versão X.", avisos: [], detalhes: [],
             carteira: null, portao: null, cambio: null, macro: null, quantitativa: null })
    render(<AbaAvaliacao />)
    expect(await screen.findByText("Carteira salva com a versão X.")).toBeTruthy()
    expect(screen.queryByRole("button", { name: "🚀 Executar Análise LLM" })).toBeNull()
  })
})
