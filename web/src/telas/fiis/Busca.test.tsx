import { waitFor, fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { TelaFiis } from "./Tela"
import { relatorioFixture } from "@/test/relatorio"
import type { BuscaFii, DisponiveisFii } from "./tipos"

// Dados 100% sintéticos (repositório público): códigos, nomes e números inventados.
beforeEach(() => { window.location.hash = "#/fiis?aba=busca&ticker=CCCC11" })
afterEach(() => { vi.unstubAllGlobals() })

const disponiveis: DisponiveisFii = {
  titulo: "Seleção de FIIs", subtitulo: "Subtítulo sintético.", nota: "Nota sintética.",
  metadados: [{ rotulo: "Validação", valor: "Selo X" }], legenda: "Legenda do intervalo.",
  avisos: [], detalhes: [], vazio: null, aprovado: null,
  filtros: { categorias: ["Logística"], tipos: ["tijolo"] },
  contagem: "1 FII no universo com os filtros atuais.", total: 1, mostradas: 1, restantes: 0, limite: 24, pagina: 24,
  grupos: [{ titulo: "Logística", total: 1, cards: [
    { ticker: "CCCC11", nome: "Fundo Gama", categoria: "Logística", score: "75", faixa: "alto",
      dy: "9.0%", pvp: "0.95", liquidez: "R$ 100k", logo: "" },
  ] }],
  rodape: "Rodapé sintético.", aviso_escala: "Escala sintética.",
}

const rotulos = {
  pvp: "P/VP mensal", vpa: "VPA mensal (R$/cota)", proventos: "Proventos pagos (R$/cota)",
  composicao: "Participação por classe de ativo.", por_regiao: "Imóveis por região",
}

const busca: BuscaFii = {
  titulo: "Seleção de FIIs", subtitulo: "Subtítulo sintético.", nota: "Nota sintética.",
  legenda: "Legenda da busca.", avisos: [], detalhes: ["Vacância: dado de 2026-11."], vazio: null,
  opcoes: [{ valor: "CCCC11", rotulo: "CCCC11 · Fundo Gama" }, { valor: "DDDD11", rotulo: "DDDD11 · Fundo Delta" }],
  ticker: "CCCC11", cabecalho: "CCCC11 · Fundo Gama", tags: "Logística · tijolo",
  kpis: [
    { id: "preco", rotulo: "Preço", valor: "R$ 100,00", sub: null },
    { id: "pvp", rotulo: "P/VP", valor: "0.95", sub: "abaixo do VPA" },
    { id: "dy", rotulo: "DY 12m", valor: "9.00%", sub: null },
    { id: "vpa", rotulo: "VPA", valor: "R$ 105,00", sub: null },
    { id: "patrimonio", rotulo: "Patrimônio", valor: "R$ 1,0 bi", sub: null },
    { id: "cotistas", rotulo: "Cotistas", valor: "10.000", sub: null },
    { id: "vacancia", rotulo: "Vacância", valor: "5.00%", sub: "física" },
    { id: "liquidez", rotulo: "Liquidez/dia", valor: "R$ 100k", sub: null },
  ],
  historico: { vazio: null, pvp: [{ data: "2026-10-31", valor: 0.9 }, { data: "2026-11-30", valor: 0.95 }],
               vpa: [{ data: "2026-10-31", valor: 104 }, { data: "2026-11-30", valor: 105 }], pvp_indisponivel: null },
  proventos: [{ data: "2026-11-15", valor: 0.8 }],
  composicao: [{ classe: "Imóveis", valor: 0.9 }, { classe: "Caixa", valor: 0.1 }],
  imoveis: {
    detem: true, texto: null, resumo: { n: 2, regioes: 1, area: "30.000" },
    linhas: [
      { id: 0, imovel: "Galpão A", area: "10000", vacancia: "0.00%", cidade: "Cidade X", uf: "SP", regiao: "Sudeste",
        segmento: "Logística", receita: "40.00%", fonte: "Relatório" },
      { id: 1, imovel: "Galpão B", area: "20000", vacancia: "10.00%", cidade: "Cidade Y", uf: "SP", regiao: "Sudeste",
        segmento: "Logística", receita: "60.00%", fonte: "Relatório" },
    ],
    por_regiao: [{ regiao: "Sudeste", n: 2 }],
  },
  rotulos,
}

const chat = {
  titulo: "💬 Converse sobre CCCC11", intro: "Introdução sintética do chat.",
  tem_posicoes: true, disponivel: true, mensagem_indisponivel: "Indisponível.", sugestoes: ["Como está a vacância?"],
  placeholder: "Pergunte sobre CCCC11…", espera: "Consultando…", lembradas: 0, aviso_memoria: null,
}
let posts: { caminho: string; corpo: unknown }[] = []

function mockar(resposta: (u: URL) => { corpo: unknown; status?: number }, infoChat: unknown = chat) {
  posts = []
  const fn = vi.fn(async (entrada: string, init?: RequestInit) => {
    const u = new URL(entrada, "http://localhost")
    if (u.pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (u.pathname.endsWith("/mensagem") || u.pathname.endsWith("/limpar")) {
      posts.push({ caminho: u.pathname, corpo: init?.body ? JSON.parse(String(init.body)) : null })
      return new Response(JSON.stringify(u.pathname.endsWith("/limpar") ? { ok: true }
        : { resposta: "Resposta sintética.", aviso_ancoragem: null, aviso_memoria: null, lembradas: 2 }))
    }
    if (u.pathname.startsWith("/api/chat/")) return new Response(JSON.stringify(infoChat))
    const r = u.pathname.includes("/relatorio/") ? { corpo: { ...relatorioFixture, ticker: "CCCC11" } } : resposta(u)
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost"))
}

const rota = (u: URL, b: BuscaFii = busca) =>
  ({ corpo: u.pathname.endsWith("/busca") ? b : disponiveis })

describe("Busca de ativo (FIIs)", () => {
  it("aguarda a escolha do FII e permite limpar o seletor sem perder os filtros", async () => {
    window.location.hash = "#/fiis?aba=busca&dy_min=4"
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    const seletor = await screen.findByRole("combobox", { name: "FII" })
    expect(seletor).toHaveValue("")
    expect(screen.getByText("Selecione um FII")).toBeTruthy()
    expect(screen.queryByTestId("kpi-pvp")).toBeNull()
    expect(chamadas().some(u => /relatorio|chat/.test(u.pathname))).toBe(false)
    fireEvent.change(seletor, { target: { value: "CCCC11" } })
    expect(await screen.findByTestId("kpi-pvp")).toBeTruthy()
    fireEvent.change(screen.getByRole("combobox", { name: "FII" }), { target: { value: "" } })
    await waitFor(() => expect(screen.getByRole("combobox", { name: "FII" })).toHaveValue(""))
    expect(window.location.hash).not.toContain("ticker=")
    expect(window.location.hash).toContain("dy_min=4")
    expect(screen.queryByTestId("kpi-pvp")).toBeNull()
  })

  it("abre na aba da URL com cabeçalho, KPIs, gráficos, imóveis e detalhes", async () => {
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    expect(await screen.findByRole("heading", { name: "CCCC11 · Fundo Gama" })).toBeTruthy()
    expect(screen.getByRole("tab", { name: "🔎 Busca de ativo" }).getAttribute("aria-selected")).toBe("true")
    // Cabeçalho comum da tela vem da leitura dos FIIs Disponíveis.
    expect(await screen.findByRole("heading", { name: "Seleção de FIIs" })).toBeTruthy()
    expect(screen.queryByText("Selo X")).toBeNull()
    expect(screen.getByText("Legenda da busca.")).toBeTruthy()
    expect(screen.getByText("Logística · tijolo")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-pvp")).getByText("0.95")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-pvp")).getByText("abaixo do VPA")).toBeTruthy()
    expect(within(screen.getByTestId("kpi-vacancia")).getByText("física")).toBeTruthy()
    expect(screen.getAllByTestId(/^kpi-(preco|pvp|dy|vpa|patrimonio|cotistas|vacancia|liquidez)$/)).toHaveLength(8)
    expect(screen.getByRole("img", { name: "P/VP mensal" })).toBeTruthy()
    expect(screen.getByRole("img", { name: "VPA mensal (R$/cota)" })).toBeTruthy()
    expect(screen.getByRole("img", { name: "Proventos pagos (R$/cota)" })).toBeTruthy()
    expect(screen.getByRole("img", { name: "Participação por classe de ativo." })).toBeTruthy()
    expect(screen.getByRole("img", { name: "Imóveis por região" })).toBeTruthy()
    expect(within(screen.getByTestId("kpi-imoveis-area")).getByText("30.000")).toBeTruthy()
    expect(screen.getByText("Galpão B")).toBeTruthy()
    expect((await screen.findByTestId("relatorio-cabecalho")).textContent).toContain("CCCC11")
    expect(chamadas().map((u) => u.pathname)).toContain("/api/fiis/relatorio/CCCC11")
    expect(screen.getByText("Vacância: dado de 2026-11.")).toBeTruthy()
    const pedida = chamadas().find((u) => u.pathname.endsWith("/busca"))
    expect(pedida?.searchParams.get("ticker")).toBe("CCCC11")
  })

  it("ticker da URL vai para a API; trocar o FII grava na URL e busca de novo", async () => {
    window.location.hash = "#/fiis?aba=busca&ticker=cccc11"
    const chamadas = mockar((u) => rota(u, u.searchParams.get("ticker") === "DDDD11"
      ? { ...busca, ticker: "DDDD11", cabecalho: "DDDD11 · Fundo Delta" } : busca))
    render(<TelaFiis />)
    const seletor = await screen.findByRole("combobox", { name: "FII" })
    expect(chamadas().find((u) => u.pathname.endsWith("/busca"))?.searchParams.get("ticker")).toBe("CCCC11")
    fireEvent.change(seletor, { target: { value: "DDDD11" } })
    expect(window.location.hash).toContain("ticker=DDDD11")
    await screen.findByRole("heading", { name: "DDDD11 · Fundo Delta" })
    expect(chamadas().filter((u) => u.pathname.endsWith("/busca")).map((u) => u.searchParams.get("ticker")))
      .toContain("DDDD11")
  })

  it("Analisar no card leva à Busca com o FII", async () => {
    window.location.hash = "#/fiis"
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    fireEvent.click(await screen.findByRole("button", { name: "Analisar CCCC11" }))
    expect(window.location.hash).toContain("aba=busca")
    expect(window.location.hash).toContain("ticker=CCCC11")
    expect(await screen.findByRole("heading", { name: "CCCC11 · Fundo Gama" })).toBeTruthy()
    expect(chamadas().find((u) => u.pathname.endsWith("/busca"))?.searchParams.get("ticker")).toBe("CCCC11")
  })

  it("FII de papel mostra o texto do core no lugar dos imóveis", async () => {
    const papel: BuscaFii = { ...busca, imoveis: {
      detem: false, texto: "Este FII é do tipo papel — não detém imóveis diretamente.", resumo: null, linhas: [], por_regiao: [] } }
    mockar((u) => rota(u, papel))
    render(<TelaFiis />)
    expect(await screen.findByText("Este FII é do tipo papel — não detém imóveis diretamente.")).toBeTruthy()
    expect(screen.queryByTestId("kpi-imoveis-n")).toBeNull()
  })

  it("série de P/VP indisponível, histórico vazio e avisos aparecem como o core manda", async () => {
    const sem: BuscaFii = { ...busca, avisos: ["Os imóveis deste FII ainda não foram coletados."],
      historico: { vazio: null, pvp: [], vpa: busca.historico!.vpa, pvp_indisponivel: "— série indisponível." } }
    mockar((u) => rota(u, sem))
    render(<TelaFiis />)
    expect(await screen.findByText("— série indisponível.")).toBeTruthy()
    expect(screen.queryByRole("img", { name: "P/VP mensal" })).toBeNull()
    expect(screen.getByText(/Os imóveis deste FII ainda não foram coletados\./)).toBeTruthy()
  })

  it("universo vazio mostra o texto do core e nenhum seletor", async () => {
    const vazio: BuscaFii = { ...busca, opcoes: [], ticker: null, cabecalho: null, kpis: [], historico: null,
      proventos: [], composicao: [], imoveis: null, vazio: "Sem dados do universo.", avisos: ["Nenhum FII na vitrine."] }
    mockar((u) => rota(u, vazio))
    render(<TelaFiis />)
    expect(await screen.findByText("Sem dados do universo.")).toBeTruthy()
    expect(screen.queryByRole("combobox", { name: "FII" })).toBeNull()
    expect(screen.getByText(/Nenhum FII na vitrine\./)).toBeTruthy()
  })
})

describe("Chat do FII na Busca de ativo", () => {
  it("fecha a Busca com o chat do fundo e manda só a pergunta", async () => {
    const chamadas = mockar((u) => rota(u))
    render(<TelaFiis />)
    const secao = (await screen.findByText(chat.titulo, {}, { timeout: 5000 })).closest("section")!
    expect(secao.getAttribute("aria-label")).toBe("Chat sobre CCCC11")
    expect(chamadas().map((u) => u.pathname)).toContain("/api/chat/ativo/fii/CCCC11")
    const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
    fireEvent.change(caixa, { target: { value: "E a vacância?" } })
    fireEvent.submit(caixa.closest("form")!)
    expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
    expect(posts).toEqual([{ caminho: "/api/chat/ativo/fii/CCCC11/mensagem", corpo: { pergunta: "E a vacância?" } }])
  })

  it("sem provedor mostra a mensagem do servidor", async () => {
    mockar((u) => rota(u), { ...chat, disponivel: false })
    render(<TelaFiis />)
    expect(await screen.findByText("Indisponível.", {}, { timeout: 5000 })).toBeTruthy()
    expect(screen.queryByRole("textbox", { name: "Sua pergunta" })).toBeNull()
  })

  it("universo vazio não abre chat", async () => {
    const vazio: BuscaFii = { ...busca, opcoes: [], ticker: null, cabecalho: null, kpis: [], historico: null,
      proventos: [], composicao: [], imoveis: null, vazio: "Sem dados do universo." }
    const chamadas = mockar((u) => rota(u, vazio))
    render(<TelaFiis />)
    expect(await screen.findByText("Sem dados do universo.")).toBeTruthy()
    expect(chamadas().some((u) => u.pathname.startsWith("/api/chat/"))).toBe(false)
  })
})
