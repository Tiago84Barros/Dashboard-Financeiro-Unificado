import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { AbaEmpresaB3 } from "./Empresa"
import { relatorioFixture } from "@/test/relatorio"
import type { AnaliseEmpresaB3, BuscaEmpresaB3 } from "./tipos"

vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original())
})

// Dados 100% sintéticos (repositório público): tickers, nomes e números inventados.
beforeEach(() => {
  window.location.hash = "#/empresas_b3?aba=empresa"
  vi.stubGlobal("matchMedia", (q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} }))
})
afterEach(() => vi.unstubAllGlobals())

const serie = (chaves: string[], padrao: string[]) => ({
  opcoes: chaves.map((c) => ({ chave: c, rotulo: c.replace("_", " ") })),
  padrao,
  linhas: [{ data: "2022-12-31", ...Object.fromEntries(chaves.map((c) => [c, 10])) },
           { data: "2023-12-31", ...Object.fromEntries(chaves.map((c) => [c, 20])) }],
})

const card = (rotulo: string, valor: string, tom: "positivo" | "negativo" | "neutro" = "positivo") =>
  ({ rotulo, valor, legenda: "Último exercício", tom })

const analise: AnaliseEmpresaB3 = {
  ticker: "AAAA3", encontrada: true, vazio: null, fora: null,
  avisos: ["Preço com lacuna recente."], detalhes: ["Leitura: ok."],
  nome: "Alfa Energia SA", setor: "Energia", subsetor: "Geração", logo: "",
  cotacao: { texto: "R$ 10,00", legenda: "Cotação do dia (yfinance)" },
  legenda_indicadores: "Indicadores de referência: último exercício.",
  precos: [{ data: "2020-01-02", preco: 5 }, { data: "2023-06-01", preco: 8 }, { data: "2023-12-29", preco: 10 }],
  periodos: [{ rotulo: "1A", inicio: "2022-12-29" }, { rotulo: "Máx", inicio: null }],
  periodo_padrao: "Máx",
  retornos: [{ ano: "2022", retorno: -10, texto: "-10.00%", alta: null, queda: -10 },
             { ano: "2023", retorno: 25, texto: "+25.00%", alta: 25, queda: null }],
  sem_precos: null,
  fundamentos: true,
  cagr: [card("Receita Líquida", "+10.00%")],
  ultimo: [card("Receita Líquida", "R$ 1,00 bi")],
  titulo_dre: true,
  dre: serie(["Receita_Liquida", "Lucro_Liquido", "EBIT"], ["Receita_Liquida", "Lucro_Liquido"]),
  dividendos: [{ data: "2022-12-31", valor: 0.5 }, { data: "2023-12-31", valor: 0.6 }],
  titulo_multiplos: true,
  multiplos: serie(["ROE", "Margem_Liquida"], ["ROE"]),
  fluxo: { cards: [card("FCO (Operacional)", "R$ 200,00 mi"), card("FCF (Livre)", "R$ 50,00 mi")],
           serie: serie(["FCO", "FCF"], ["FCO", "FCF"]) },
  capital: { cards: [card("Dívida Líquida", "R$ 300,00 mi", "negativo")], serie: serie(["Caixa", "Divida"], ["Caixa", "Divida"]) },
  indicadores: [
    { grupo: "rentabilidade", titulo: "📐 Rentabilidade", colunas: 3, cards: [card("ROE", "12,50%")], legenda: null },
    { grupo: "valuation", titulo: "💹 Valuation", colunas: 4, cards: [], legenda: "Dados de valuation não disponíveis." },
    { grupo: "estrutura", titulo: "🏗️ Estrutura de Capital", colunas: 3, cards: [card("Dív. Líq./EBITDA", "1,20", "negativo")], legenda: null },
  ],
}

const scoreVazio = { ticker: "AAAA3", vazio: "Score sintético indisponível.", avisos: [], detalhes: [], aviso_escala: "" }

const busca = (extra: Partial<BuscaEmpresaB3>): BuscaEmpresaB3 =>
  ({ busca: "", candidatos: [], legenda: null, abrir: null, aviso: null, detalhes: [], ...extra })

function mockar(resposta: (u: URL) => { corpo: unknown; status?: number }) {
  const fn = vi.fn(async (entrada: string) => {
    const u = new URL(entrada, "http://127.0.0.1")
    // A seção do score tem rota própria: sem resposta específica, ela vem vazia.
    const r = u.pathname.endsWith("/score") ? { corpo: scoreVazio }
      : u.pathname.endsWith("/relatorio") ? { corpo: relatorioFixture } : resposta(u)
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u, "http://127.0.0.1"))
}

const ticker = () => new URLSearchParams(window.location.hash.split("?")[1]).get("ticker")
const caixaBusca = () => screen.getByRole("searchbox", { name: "Ticker ou nome da empresa" })

describe("AbaEmpresaB3", () => {
  it("sem ticker mostra a orientação, com o negrito sem HTML cru, e não chama a API", () => {
    const chamadas = mockar(() => ({ corpo: {} }))
    render(<AbaEmpresaB3 />)
    const nota = screen.getByRole("note")
    expect(nota.textContent).toBe("🔍 Digite um ticker ou o nome da empresa e clique em Analisar.")
    expect(within(nota).getByText("Analisar").tagName).toBe("STRONG")
    expect(caixaBusca().getAttribute("placeholder")).toBe("Ex.: ticker ou nome da empresa")
    expect(chamadas()).toHaveLength(0)
  })

  it("um candidato abre direto e põe o ticker no endereço", async () => {
    const chamadas = mockar((u) => (u.pathname.endsWith("/empresa/AAAA3")
      ? { corpo: analise } : { corpo: busca({ busca: "alfa", abrir: "AAAA3" }) }))
    render(<AbaEmpresaB3 />)
    fireEvent.change(caixaBusca(), { target: { value: " alfa " } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect(await screen.findByRole("heading", { name: "AAAA3 — Alfa Energia SA" })).toBeTruthy()
    expect(ticker()).toBe("AAAA3")
    expect(chamadas()[0].pathname).toBe("/api/empresas-b3/empresa")
    expect(chamadas()[0].searchParams.get("busca")).toBe("alfa")
  })

  it("vários candidatos viram botões, com a legenda da API", async () => {
    mockar((u) => (u.pathname.endsWith("/empresa/BBBB4")
      ? { corpo: { ...analise, ticker: "BBBB4", nome: "Beta Bancos SA" } }
      : { corpo: busca({ busca: "beta", legenda: "2 empresas encontradas. Escolha uma:", candidatos: [
          { ticker: "BBBB3", nome: "Beta Bancos SA", rotulo: "BBBB3 — Beta Bancos SA" },
          { ticker: "BBBB4", nome: "Beta Bancos SA", rotulo: "BBBB4 — Beta Bancos SA" }] }) }))
    render(<AbaEmpresaB3 />)
    fireEvent.change(caixaBusca(), { target: { value: "beta" } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect(await screen.findByText("2 empresas encontradas. Escolha uma:")).toBeTruthy()
    expect(screen.queryByRole("note")).toBeNull()
    fireEvent.click(screen.getByRole("button", { name: "BBBB4 — Beta Bancos SA" }))
    expect(await screen.findByRole("heading", { name: "BBBB4 — Beta Bancos SA" })).toBeTruthy()
    expect(screen.queryByText(/empresas encontradas/)).toBeNull()
    expect(ticker()).toBe("BBBB4")
  })

  it("busca sem candidato mostra o aviso da API e mantém a empresa aberta", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=AAAA3"
    mockar((u) => (u.pathname.endsWith("/empresa/AAAA3") ? { corpo: analise }
      : { corpo: busca({ busca: "zzz", aviso: "Nenhuma empresa encontrada para esta busca." }) }))
    render(<AbaEmpresaB3 />)
    expect(await screen.findByRole("heading", { name: "AAAA3 — Alfa Energia SA" })).toBeTruthy()
    fireEvent.change(caixaBusca(), { target: { value: "zzz" } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect(await screen.findByText("Nenhuma empresa encontrada para esta busca.")).toBeTruthy()
    expect(screen.getByRole("heading", { name: "AAAA3 — Alfa Energia SA" })).toBeTruthy()
    expect(ticker()).toBe("AAAA3")
  })

  it("monta a análise na ordem do Streamlit, com o Score e o relatório antes do chat", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=aaaa3"
    const chamadas = mockar(() => ({ corpo: analise }))
    render(<AbaEmpresaB3 />)
    expect(await screen.findByRole("heading", { name: "AAAA3 — Alfa Energia SA" })).toBeTruthy()
    expect(chamadas()[0].pathname).toBe("/api/empresas-b3/empresa/AAAA3")
    expect(screen.getByText("Energia · Geração")).toBeTruthy()
    expect(screen.getByTestId("preco-atual").textContent).toBe("R$ 10,00")
    expect(screen.getByText("Cotação do dia (yfinance)")).toBeTruthy()
    expect(screen.getByText("Indicadores de referência: último exercício.")).toBeTruthy()
    // Só os títulos das seções: os subtítulos (h4) do relatório aparecem quando ele chega.
    const titulos = screen.getAllByRole("heading").filter((h) => h.tagName !== "H4")
      .map((h) => h.textContent).slice(1)
    expect(titulos).toEqual(["📉 Preço da Ação", "📊 Retorno Anual do Preço", "📈 Crescimento Médio Anual (CAGR)",
      "📋 Último Exercício Disponível", "📊 Demonstrações Financeiras — Histórico", "💰 Dividendos por ação",
      "📊 Gráfico de Múltiplos — Histórico", "💰 Fluxo de Caixa", "🏛️ Estrutura de Capital e Dívida",
      "📐 Rentabilidade", "💹 Valuation", "🏗️ Estrutura de Capital", "🏆 Score e critérios de avaliação",
      "🧭 Relatório do analista"])
    expect(within(screen.getByTestId("kpi-cagr-0")).getByText("+10.00%")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-fluxo-1")).getByText("R$ 50,00 mi")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-capital-0")).getByText("R$ 300,00 mi")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-rentabilidade-0")).getByText("12,50%")).toBeTruthy()
    expect(screen.getByText("Dados de valuation não disponíveis.")).toBeTruthy()
    expect(screen.queryByTestId("kpi-valuation-0")).toBeNull()
    expect(await screen.findByText("Score sintético indisponível.")).toBeTruthy()
    expect(chamadas().map((u) => u.pathname)).toContain("/api/empresas-b3/empresa/AAAA3/score")
    expect(screen.getByText(/Preço com lacuna recente/)).toBeTruthy()
    expect(await screen.findByTestId("relatorio-cabecalho")).toBeTruthy()
    expect(chamadas().map((u) => u.pathname)).toContain("/api/empresas-b3/empresa/AAAA3/relatorio")
    expect(screen.getByText(/Leitura: ok/)).toBeTruthy()
  })

  it("indicadores das séries começam no padrão da API e ligam/desligam", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=AAAA3"
    mockar(() => ({ corpo: analise }))
    render(<AbaEmpresaB3 />)
    const grupo = await screen.findByRole("group", { name: "Indicadores — Demonstrações financeiras (R$, valores absolutos)" })
    const botao = (nome: string) => within(grupo).getByRole("button", { name: nome })
    expect(botao("Receita Liquida").getAttribute("aria-pressed")).toBe("true")
    expect(botao("EBIT").getAttribute("aria-pressed")).toBe("false")
    fireEvent.click(botao("EBIT"))
    fireEvent.click(botao("Receita Liquida"))
    expect(botao("EBIT").getAttribute("aria-pressed")).toBe("true")
    expect(botao("Receita Liquida").getAttribute("aria-pressed")).toBe("false")
    const mult = screen.getByRole("group", { name: "Indicadores — Múltiplos históricos (%)" })
    expect(within(mult).getByRole("button", { name: "ROE" }).getAttribute("aria-pressed")).toBe("true")
    expect(within(mult).getByRole("button", { name: "Margem Liquida" }).getAttribute("aria-pressed")).toBe("false")
  })

  it("período do preço começa no padrão e troca", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=AAAA3"
    mockar(() => ({ corpo: analise }))
    render(<AbaEmpresaB3 />)
    const grupo = await screen.findByRole("radiogroup", { name: "Período" })
    expect(within(grupo).getByRole("radio", { name: "Máx" }).getAttribute("aria-checked")).toBe("true")
    fireEvent.click(within(grupo).getByRole("radio", { name: "1A" }))
    expect(within(grupo).getByRole("radio", { name: "1A" }).getAttribute("aria-checked")).toBe("true")
  })

  it("sem preços: sem gráficos de preço, com a caixa de informação e a varredura", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=AAAA3"
    mockar(() => ({ corpo: { ...analise, precos: [], retornos: [], fundamentos: false, cagr: [], ultimo: [],
      titulo_dre: false, dre: null, dividendos: [], titulo_multiplos: false, multiplos: null, fluxo: null, capital: null,
      sem_precos: { info: "O histórico de preços não está disponível no momento.", varredura: "Armazém local: 0 linhas." } } }))
    render(<AbaEmpresaB3 />)
    expect(await screen.findByText("O histórico de preços não está disponível no momento.")).toBeTruthy()
    expect(screen.getByText("Armazém local: 0 linhas.")).toBeTruthy()
    expect(screen.queryByRole("heading", { name: "📉 Preço da Ação" })).toBeNull()
    expect(screen.queryByRole("heading", { name: "📈 Crescimento Médio Anual (CAGR)" })).toBeNull()
    expect(screen.getByRole("heading", { name: "📐 Rentabilidade" })).toBeTruthy()
  })

  it("ticker fora do universo: erro, sugestões que abrem a análise e varredura", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=ZZZZ9"
    mockar((u) => (u.pathname.endsWith("/empresa/AAAA3") ? { corpo: analise } : { corpo: {
      ticker: "ZZZZ9", encontrada: false, vazio: null, avisos: ["Ticker fora do universo B3."], detalhes: [],
      fora: { erro: "ZZZZ9 não está no universo de ações da B3.", sugestoes: ["AAAA3"],
        varredura: "Varredura do armazém: não consultado." } } }))
    render(<AbaEmpresaB3 />)
    expect(await screen.findByText(/ZZZZ9 não está no universo/)).toBeTruthy()
    expect(screen.getByText("Varredura do armazém: não consultado.")).toBeTruthy()
    expect(screen.getByText(/Ticker fora do universo B3/)).toBeTruthy()
    fireEvent.click(screen.getByRole("button", { name: "AAAA3" }))
    expect(await screen.findByRole("heading", { name: "AAAA3 — Alfa Energia SA" })).toBeTruthy()
    expect(ticker()).toBe("AAAA3")
  })

  it("vazio da API (falha de leitura) aparece no lugar da análise", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=AAAA3"
    mockar(() => ({ corpo: { ticker: "AAAA3", encontrada: false, vazio: "A análise desta empresa não pôde ser montada agora.",
      fora: null, avisos: [], detalhes: ["Leitura: RuntimeError."] } }))
    render(<AbaEmpresaB3 />)
    expect(await screen.findByText("A análise desta empresa não pôde ser montada agora.")).toBeTruthy()
    expect(screen.queryByRole("heading", { name: /AAAA3 —/ })).toBeNull()
  })

  it("erro da busca aparece como alerta", async () => {
    mockar(() => ({ corpo: { detail: "Falhou." }, status: 500 }))
    render(<AbaEmpresaB3 />)
    fireEvent.change(caixaBusca(), { target: { value: "x" } })
    fireEvent.click(screen.getByRole("button", { name: "Analisar" }))
    expect((await screen.findByRole("alert")).textContent).toMatch(/Não foi possível buscar/)
  })
})

describe("Chat do ativo na análise", () => {
  const chat = {
    titulo: "💬 Converse sobre AAAA3", intro: "Introdução sintética do chat.",
    tem_posicoes: true, disponivel: true, mensagem_indisponivel: "Indisponível.", sugestoes: ["Quais os riscos?"],
    placeholder: "Pergunte sobre AAAA3…", espera: "Consultando…", lembradas: 0, aviso_memoria: null,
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
      if (caminho.endsWith("/score")) return new Response(JSON.stringify(scoreVazio))
      if (caminho.endsWith("/relatorio")) return new Response(JSON.stringify(relatorioFixture))
      return new Response(JSON.stringify(analise))
    })
    vi.stubGlobal("fetch", fn)
    return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost").pathname)
  }

  it("fecha a análise com o chat da empresa e manda só a pergunta", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=AAAA3"
    const chamadas = mockarComChat()
    render(<AbaEmpresaB3 />)
    // A análise (com gráficos) vem antes do chat: sob a suíte inteira passa de 1 s.
    const secao = (await screen.findByText(chat.titulo, {}, { timeout: 5000 })).closest("section")!
    expect(secao.getAttribute("aria-label")).toBe("Chat sobre AAAA3")
    expect(chamadas()).toContain("/api/chat/ativo/b3/AAAA3")
    const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
    fireEvent.change(caixa, { target: { value: "Como está a dívida?" } })
    fireEvent.submit(caixa.closest("form")!)
    expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
    expect(posts).toEqual([{ caminho: "/api/chat/ativo/b3/AAAA3/mensagem", corpo: { pergunta: "Como está a dívida?" } }])
  })

  it("sem provedor mostra a mensagem do servidor", async () => {
    window.location.hash = "#/empresas_b3?aba=empresa&ticker=AAAA3"
    mockarComChat({ ...chat, disponivel: false })
    render(<AbaEmpresaB3 />)
    expect(await screen.findByText("Indisponível.", {}, { timeout: 5000 })).toBeTruthy()
    expect(screen.queryByRole("textbox", { name: "Sua pergunta" })).toBeNull()
  })
})
