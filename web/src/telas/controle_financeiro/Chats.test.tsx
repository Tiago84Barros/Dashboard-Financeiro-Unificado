import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type { ChatInfo } from "@/kit/Chat"
import { analisesSintetica, cartaoSintetica } from "@/test/controle_financeiro"
import { Analises } from "./Analises"
import { Cartao } from "./Cartao"
import type { Cartao as DadosCartao } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

// Textos 100% sintéticos (repositório público).
const chatPessoal: ChatInfo = {
  titulo: "Analista Sintético Pessoal", intro: "Introdução sintética.", tem_posicoes: true, disponivel: true,
  mensagem_indisponivel: "Sem provedor.", sugestoes: ["Sugestão sintética"], placeholder: "Pergunte sobre o mês",
  espera: "Consultando…", lembradas: 0, aviso_memoria: null,
}
const chatCartao: ChatInfo = { ...chatPessoal, titulo: "Analista Sintético do Cartão", placeholder: "Pergunte sobre a fatura" }

interface Post { caminho: string; corpo: Record<string, unknown> }
let posts: Post[] = []
let infoPessoal: ChatInfo = chatPessoal
let infoCartao: ChatInfo = chatCartao

/** Tela, chat e token com respostas próprias; os POSTs ficam guardados para conferir o corpo. */
function mockar(cartao: DadosCartao = cartaoSintetica) {
  posts = []
  const fn = vi.fn(async (u: string, init?: RequestInit) => {
    const caminho = new URL(u, "http://localhost").pathname
    if (caminho === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho, corpo: JSON.parse(String(init.body)) })
      if (caminho.endsWith("/limpar")) return new Response(JSON.stringify({ ok: true }))
      return new Response(JSON.stringify({ resposta: "Resposta sintética.", aviso_ancoragem: null, aviso_memoria: null, lembradas: 2 }))
    }
    if (caminho === "/api/chat/controle-financeiro") return new Response(JSON.stringify(infoPessoal))
    if (caminho === "/api/chat/cartao-credito") return new Response(JSON.stringify(infoCartao))
    if (caminho.endsWith("/analises")) return new Response(JSON.stringify(analisesSintetica))
    if (caminho.endsWith("/cartao")) return new Response(JSON.stringify(cartao))
    return new Response(JSON.stringify({ detail: "rota sem corpo no teste" }), { status: 404 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost"))
}

async function perguntar(titulo: string, texto: string) {
  const secao = (await screen.findByText(titulo)).closest("section")!
  const caixa = within(secao).getByRole("textbox", { name: "Sua pergunta" })
  fireEvent.change(caixa, { target: { value: texto } })
  fireEvent.submit(caixa.closest("form")!)
  expect(await within(secao).findByText("Resposta sintética.")).toBeTruthy()
  return secao
}

beforeEach(() => { infoPessoal = chatPessoal; infoCartao = chatCartao })
afterEach(() => vi.unstubAllGlobals())

describe("chat Analista Financeiro Pessoal (aba Análises)", () => {
  it("vem por último, busca o mês do topo e pergunta nele", async () => {
    const chamadas = mockar()
    render(<Analises ano={2026} mes={11} />)
    const secao = await perguntar(chatPessoal.titulo, "Pergunta sintética")
    expect(secao.getAttribute("aria-label")).toBe("Chat financeiro")
    expect(within(secao).queryByText("Introdução sintética.")).toBeNull()
    expect(within(secao).queryByText("Sugestão sintética")).toBeNull()
    const get = chamadas().find((u) => u.pathname === "/api/chat/controle-financeiro")!
    expect(get.searchParams.get("ano")).toBe("2026")
    expect(get.searchParams.get("mes")).toBe("11")
    expect(posts).toEqual([{ caminho: "/api/chat/controle-financeiro/mensagem", corpo: { pergunta: "Pergunta sintética", ano: 2026, mes: 11 } }])
  })

  it("limpar apaga a conversa do mesmo mês", async () => {
    mockar()
    render(<Analises ano={2026} mes={11} />)
    const secao = await perguntar(chatPessoal.titulo, "Pergunta sintética")
    fireEvent.click(within(secao).getByRole("button", { name: /Limpar chat/ }))
    await waitFor(() => expect(posts.at(-1)).toEqual({ caminho: "/api/chat/controle-financeiro/limpar", corpo: { ano: 2026, mes: 11 } }))
  })

  it("sem dados para conversar, a tela não mostra o chat", async () => {
    infoPessoal = { ...chatPessoal, tem_posicoes: false }
    const chamadas = mockar()
    render(<Analises ano={2026} mes={11} />)
    await waitFor(() => expect(chamadas().some((u) => u.pathname === "/api/chat/controle-financeiro")).toBe(true))
    await screen.findByTestId("kpi-poupanca")
    expect(screen.queryByText(chatPessoal.titulo)).toBeNull()
  })
})

describe("chat Analista Financeiro do Cartão (aba Cartão)", () => {
  beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=cartao_credito&c_busca=LOJA%20TESTE&c_parc=1" })

  it("fica na última gaveta, depois dos lançamentos, e manda os filtros da aba", async () => {
    const chamadas = mockar()
    render(<Cartao ano={2026} mes={12} />)
    const secao = await perguntar(chatCartao.titulo, "Pergunta sintética")
    expect(secao.getAttribute("aria-label")).toBe("Chat do cartão")
    const tabela = screen.getByText(/^Lançamentos da fatura \(/)
    expect(tabela.compareDocumentPosition(secao) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const get = chamadas().find((u) => u.pathname === "/api/chat/cartao-credito")!
    expect(get.searchParams.get("texto")).toBe("LOJA TESTE")
    expect(get.searchParams.get("parceladas")).toBe("true")
    expect(get.searchParams.get("ref_mes")).toBe("12")
    // Só os filtros informados vão no corpo: o resto é o padrão da API, que recusa chave a mais.
    expect(posts).toEqual([{ caminho: "/api/chat/cartao-credito/mensagem",
                             corpo: { ref_ano: 2026, ref_mes: 12, texto: "LOJA TESTE", parceladas: true, pergunta: "Pergunta sintética" } }])
  })

  it("limpar manda os mesmos filtros, sem a pergunta", async () => {
    mockar()
    render(<Cartao ano={2026} mes={12} />)
    const secao = await perguntar(chatCartao.titulo, "Pergunta sintética")
    fireEvent.click(within(secao).getByRole("button", { name: /Limpar chat/ }))
    await waitFor(() => expect(posts.at(-1)).toEqual({ caminho: "/api/chat/cartao-credito/limpar",
                                                        corpo: { ref_ano: 2026, ref_mes: 12, texto: "LOJA TESTE", parceladas: true } }))
  })

  it("sem fatura importada, nem busca o chat", async () => {
    const chamadas = mockar({ ...cartaoSintetica, vazio: true, kpis: null })
    render(<Cartao ano={2026} mes={12} />)
    await screen.findByText(/Importe uma fatura/)
    expect(chamadas().some((u) => u.pathname.startsWith("/api/chat/"))).toBe(false)
  })
})
