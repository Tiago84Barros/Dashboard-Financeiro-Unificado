import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { AbaEmpresa } from "./Empresa"
import { relatorioFixture } from "@/test/relatorio"
import type { AnaliseEmpresa, BuscaEmpresa } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original())
})

// Dados 100% sintéticos (repositório público): tickers e números inventados.
beforeEach(() => {
  window.location.hash = "#/empresas_americanas?aba=empresa"
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} }))
})
afterEach(() => vi.unstubAllGlobals())

const serie = (chaves: string[], padrao: string[]) => ({
  opcoes: chaves.map((c) => ({ chave: c, rotulo: c.toUpperCase() })),
  padrao,
  linhas: [{ ano: 2022, ...Object.fromEntries(chaves.map((c) => [c, 10])) },
           { ano: 2023, ...Object.fromEntries(chaves.map((c) => [c, 20])) }],
})

const card = (rotulo: string, valor: string, tom: "positivo" | "negativo" | "neutro" = "positivo") =>
  ({ rotulo, valor, legenda: "Último ano · 2023", tom })

const analise: AnaliseEmpresa = {
  symbol: "USAA", encontrada: true, vazio: null, avisos: ["Preço com lacuna recente."], detalhes: ["Leitura: ok."],
  aviso_escala: "Nota relativa ao universo comparável desta aba.",
  nome: "Alpha Corp", setor: "Tecnologia", industria: "Software", logo: "", preco_texto: "US$ 20.00",
  precos: [{ data: "2020-01-02", preco: 10 }, { data: "2023-06-01", preco: 15 }, { data: "2023-12-29", preco: 20 }],
  periodos: [{ rotulo: "1A", inicio: "2022-12-29" }, { rotulo: "Máx", inicio: null }],
  periodo_padrao: "Máx",
  retornos: [{ ano: "2022", retorno: -10, texto: "-10.00%", alta: null, queda: -10 },
             { ano: "2023", retorno: 30, texto: "+30.00%", alta: 30, queda: null }],
  cagr: [card("Receita Líquida", "+10.00%")],
  ultimo: [card("Receita", "US$ 1.46B")],
  caixa: [card("Fluxo de caixa operacional", "US$ 263.54M")],
  capital: [card("Dívida líquida", "US$ 180.38M", "negativo")],
  rentabilidade: [card("ROE", "12.50%")],
  valuation: [card("P/L", "20.00", "neutro")],
  estrutura: [card("Dívida / patrimônio", "0.34", "negativo")],
  demonstracoes: serie(["revenue", "net_income", "ebit"], ["revenue", "net_income"]),
  multiplos: serie(["net_margin", "roe"], ["net_margin"]),
  fluxo: serie(["operating_cash_flow", "free_cash_flow"], ["operating_cash_flow", "free_cash_flow"]),
  capital_grafico: serie(["cash_and_equivalents", "long_term_debt"], ["cash_and_equivalents", "long_term_debt"]),
  dividendos: [{ ano: 2022, valor: 0.1 }, { ano: 2023, valor: 0.12 }],
  score: {
    selo: { rotulo: "Forte", tipo: "info", tom: "info" },
    principais: [{ rotulo: "Pontuação fundamentalista", valor: "72.0/100" }, { rotulo: "Cobertura", valor: "90%" },
                 { rotulo: "ROIC", valor: "20.0%" }, { rotulo: "Retorno do fluxo de caixa livre", valor: "5.0%" }],
    acionista: [{ rotulo: "Remuneração em ações / receita", valor: "1.0%" }, { rotulo: "Recompras", valor: "2.0%" },
                { rotulo: "Emissões", valor: "3.0%" }],
    diluicao: "⚠️ Diluição: a emissão de ações supera as recompras.",
    radar: [{ rotulo: "Qualidade", nota: 80 }, { rotulo: "Crescimento", nota: 70 }, { rotulo: "Solidez", nota: 60 }],
  },
}

const busca = (extra: Partial<BuscaEmpresa>): BuscaEmpresa =>
  ({ busca: "", candidatos: [], abrir: null, aviso: null, vazio: null, detalhes: [], ...extra })

function mockar(resposta: (u: URL) => { corpo: unknown; status?: number }) {
  const fn = vi.fn(async (entrada: string) => {
    const u = new URL(entrada)
    // O relatório do analista tem rota própria e não é o assunto destes testes.
    const r = u.pathname.endsWith("/relatorio") ? { corpo: relatorioFixture } : resposta(u)
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u))
}

const ticker = () => new URLSearchParams(window.location.hash.split("?")[1]).get("ticker")

describe("AbaEmpresa", () => {
  it("sem ticker mostra a orientação, com o negrito sem HTML cru", () => {
    const chamadas = mockar(() => ({ corpo: {} }))
    render(<AbaEmpresa />)
    const nota = screen.getByRole("note")
    expect(nota.textContent).toBe("🔍 Digite um ticker ou o nome da empresa e clique em Analisar.")
    expect(within(nota).getByText("Analisar").tagName).toBe("STRONG")
    expect(chamadas()).toHaveLength(0)
  })

  it("um candidato abre direto e põe o ticker no endereço", async () => {
    const chamadas = mockar((u) => (u.pathname.endsWith("/empresa/USAA")
      ? { corpo: analise } : { corpo: busca({ busca: "alpha", abrir: "USAA" }) }))
    render(<AbaEmpresa />)
    fireEvent.change(screen.getByRole("searchbox", { name: "Ticker ou nome da empresa" }), { target: { value: " alpha " } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect(await screen.findByRole("heading", { name: "USAA — Alpha Corp" })).toBeTruthy()
    expect(ticker()).toBe("USAA")
    expect(chamadas()[0].searchParams.get("busca")).toBe("alpha")
  })

  it("vários candidatos viram botões de escolha", async () => {
    mockar((u) => (u.pathname.endsWith("/empresa/USBC")
      ? { corpo: { ...analise, symbol: "USBC", nome: "Bravo Cloud" } }
      : { corpo: busca({ busca: "bravo", candidatos: [
          { ticker: "USBB", nome: "Bravo Systems", rotulo: "USBB · Bravo Systems" },
          { ticker: "USBC", nome: "Bravo Cloud", rotulo: "USBC · Bravo Cloud" }] }) }))
    render(<AbaEmpresa />)
    fireEvent.change(screen.getByRole("searchbox", { name: "Ticker ou nome da empresa" }), { target: { value: "bravo" } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect(await screen.findByText("2 empresas encontradas — escolha uma:")).toBeTruthy()
    expect(screen.queryByRole("note")).toBeNull()
    fireEvent.click(screen.getByRole("button", { name: "USBC · Bravo Cloud" }))
    expect(await screen.findByRole("heading", { name: "USBC — Bravo Cloud" })).toBeTruthy()
    expect(screen.queryByText(/empresas encontradas/)).toBeNull()
  })

  it("nada achado mostra o aviso da API e mantém a empresa aberta", async () => {
    window.location.hash = "#/empresas_americanas?aba=empresa&ticker=USAA"
    mockar((u) => (u.pathname.endsWith("/empresa/USAA") ? { corpo: analise }
      : { corpo: busca({ busca: "zzz", aviso: "Nenhuma empresa com esse ticker ou nome no universo americano publicado." }) }))
    render(<AbaEmpresa />)
    expect(await screen.findByRole("heading", { name: "USAA — Alpha Corp" })).toBeTruthy()
    fireEvent.change(screen.getByRole("searchbox", { name: "Ticker ou nome da empresa" }), { target: { value: "zzz" } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect(await screen.findByText(/Nenhuma empresa com esse ticker/)).toBeTruthy()
    expect(screen.getByRole("heading", { name: "USAA — Alpha Corp" })).toBeTruthy()
    expect(ticker()).toBe("USAA")
  })

  it("monta a análise: cabeçalho, seções, cards, score e notas", async () => {
    window.location.hash = "#/empresas_americanas?aba=empresa&ticker=usaa"
    const chamadas = mockar(() => ({ corpo: analise }))
    render(<AbaEmpresa />)
    expect(await screen.findByRole("heading", { name: "USAA — Alpha Corp" })).toBeTruthy()
    expect(chamadas()[0].pathname).toMatch(/\/empresa\/USAA$/)
    expect(screen.getByText("Tecnologia · Software")).toBeTruthy()
    expect(screen.getByTestId("preco-atual").textContent).toBe("US$ 20.00")
    for (const titulo of ["📉 Preço da Ação", "📊 Retorno Anual do Preço", "📈 Crescimento Médio Anual (CAGR)",
      "📋 Último Exercício Disponível", "📊 Demonstrações Financeiras — Histórico", "💰 Dividendos por ação",
      "📊 Gráfico de Múltiplos — Histórico", "💰 Fluxo de Caixa", "🏛️ Estrutura de Capital e Dívida",
      "📐 Rentabilidade", "💹 Valuation", "🏗️ Estrutura de Capital", "🏆 Score e critérios de avaliação"]) {
      expect(screen.getByRole("heading", { name: titulo })).toBeTruthy()
    }
    expect(within(screen.getByTestId("kpi-cagr-0")).getByText("+10.00%")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-capital-0")).getByText("US$ 180.38M")).toBeTruthy()
    expect(screen.getByTestId("selo-score").textContent).toBe("Forte")
    expect(screen.getByText("Nota relativa ao universo comparável desta aba.")).toBeTruthy()
    expect(screen.getByText(/Diluição: a emissão/)).toBeTruthy()
    expect(screen.getByText(/Preço com lacuna recente/)).toBeTruthy()
    expect(await screen.findByTestId("relatorio-cabecalho")).toBeTruthy()
    expect(chamadas().map((u) => u.pathname)).toContain("/api/empresas-americanas/empresa/USAA/relatorio")
    // Dossiê fica fechado sob o score e só é pedido ao abrir.
    expect((screen.getByTestId("dossie-eua") as HTMLDetailsElement).open).toBe(false)
    expect(screen.getByText(/Leitura: ok/)).toBeTruthy()
  })

  it("indicadores de séries começam no padrão da API e ligam/desligam", async () => {
    window.location.hash = "#/empresas_americanas?aba=empresa&ticker=USAA"
    mockar(() => ({ corpo: analise }))
    render(<AbaEmpresa />)
    const grupo = await screen.findByRole("group", { name: "Indicadores — Demonstrações financeiras (US$)" })
    const botao = (nome: string) => within(grupo).getByRole("button", { name: nome })
    expect(botao("REVENUE").getAttribute("aria-pressed")).toBe("true")
    expect(botao("NET_INCOME").getAttribute("aria-pressed")).toBe("true")
    expect(botao("EBIT").getAttribute("aria-pressed")).toBe("false")
    fireEvent.click(botao("EBIT"))
    fireEvent.click(botao("REVENUE"))
    expect(botao("EBIT").getAttribute("aria-pressed")).toBe("true")
    expect(botao("REVENUE").getAttribute("aria-pressed")).toBe("false")
  })

  it("período do preço começa no padrão e troca", async () => {
    window.location.hash = "#/empresas_americanas?aba=empresa&ticker=USAA"
    mockar(() => ({ corpo: analise }))
    render(<AbaEmpresa />)
    const grupo = await screen.findByRole("radiogroup", { name: "Período" })
    expect(within(grupo).getByRole("radio", { name: "Máx" }).getAttribute("aria-checked")).toBe("true")
    fireEvent.click(within(grupo).getByRole("radio", { name: "1A" }))
    expect(within(grupo).getByRole("radio", { name: "1A" }).getAttribute("aria-checked")).toBe("true")
  })

  it("empresa fora da vitrine mostra o vazio da API", async () => {
    window.location.hash = "#/empresas_americanas?aba=empresa&ticker=USCC"
    mockar(() => ({ corpo: { symbol: "USCC", encontrada: false, vazio: "Ticker não encontrado no universo americano publicado.",
                             avisos: ["Varredura: não consultado."], detalhes: [], aviso_escala: "" } }))
    render(<AbaEmpresa />)
    expect(await screen.findByText("Ticker não encontrado no universo americano publicado.")).toBeTruthy()
    expect(screen.getByText("Varredura: não consultado.")).toBeTruthy()
    expect(screen.queryByRole("heading", { name: /USCC —/ })).toBeNull()
  })

  it("erro da busca aparece como alerta", async () => {
    mockar(() => ({ corpo: { detail: "Falhou." }, status: 500 }))
    render(<AbaEmpresa />)
    fireEvent.change(screen.getByRole("searchbox", { name: "Ticker ou nome da empresa" }), { target: { value: "x" } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect((await screen.findByRole("alert")).textContent).toMatch(/Não foi possível buscar/)
  })
})

describe("Chat do ativo na análise", () => {
  const chat = {
    titulo: "💬 Converse sobre USAA", intro: "Introdução sintética do chat.",
    tem_posicoes: true, disponivel: true, mensagem_indisponivel: "Indisponível.", sugestoes: ["Quais os riscos?"],
    placeholder: "Pergunte sobre USAA…", espera: "Consultando…", lembradas: 0, aviso_memoria: null,
  }
  let posts: { caminho: string; corpo: unknown }[] = []

  function mockarComChat(info: unknown = chat) {
    posts = []
    const fn = vi.fn(async (u: string, init?: RequestInit) => {
      const caminho = new URL(u, "http://localhost").pathname
      if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
      if (caminho.endsWith("/mensagem") || caminho.endsWith("/limpar")) {
        posts.push({ caminho, corpo: init?.body ? JSON.parse(String(init.body)) : null })
        return new Response(JSON.stringify(caminho.endsWith("/limpar") ? { ok: true }
          : { resposta: "Resposta sintética.", aviso_ancoragem: null, aviso_memoria: null, lembradas: 2 }))
      }
      if (caminho.startsWith("/api/chat/")) return new Response(JSON.stringify(info))
      if (caminho.endsWith("/relatorio")) return new Response(JSON.stringify(relatorioFixture))
      return new Response(JSON.stringify(analise))
    })
    vi.stubGlobal("fetch", fn)
    return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost").pathname)
  }

  it("fecha a análise com o chat da empresa e manda só a pergunta", async () => {
    window.location.hash = "#/empresas_americanas?aba=empresa&ticker=USAA"
    const chamadas = mockarComChat()
    render(<AbaEmpresa />)
    // A análise (com gráficos) vem antes do chat: sob a suíte inteira passa de 1 s.
    const secao = (await screen.findByText(chat.titulo, {}, { timeout: 5000 })).closest("section")!
    expect(secao.getAttribute("aria-label")).toBe("Chat sobre USAA")
    expect(chamadas()).toContain("/api/chat/ativo/us/USAA")
    const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
    fireEvent.change(caixa, { target: { value: "Como está a dívida?" } })
    fireEvent.submit(caixa.closest("form")!)
    expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
    expect(posts).toEqual([{ caminho: "/api/chat/ativo/us/USAA/mensagem", corpo: { pergunta: "Como está a dívida?" } }])
  })

  it("sem provedor mostra a mensagem do servidor", async () => {
    window.location.hash = "#/empresas_americanas?aba=empresa&ticker=USAA"
    mockarComChat({ ...chat, disponivel: false })
    render(<AbaEmpresa />)
    expect(await screen.findByText("Indisponível.", {}, { timeout: 5000 })).toBeTruthy()
    expect(screen.queryByRole("textbox", { name: "Sua pergunta" })).toBeNull()
  })
})
