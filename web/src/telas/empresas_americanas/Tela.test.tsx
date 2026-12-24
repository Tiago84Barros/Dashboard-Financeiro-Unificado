import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { TelaEmpresasAmericanas } from "./Tela"
import type { SetoresEua } from "./tipos"

// Dados 100% sintéticos (repositório público): tickers inventados.
beforeEach(() => { window.location.hash = "#/empresas_americanas" })
afterEach(() => vi.unstubAllGlobals())

const base: SetoresEua = {
  titulo: "Empresas Americanas",
  subtitulo: "Análise fundamentalista e portfólios.",
  nota: "Na web, esta tela por enquanto só lista as empresas por setor.",
  metadados: [{ rotulo: "Mercado", valor: "NYSE · Nasdaq · AMEX" }, { rotulo: "Vitrine", valor: "" }],
  avisos: [],
  detalhes: [],
  vazio: null,
  busca: "",
  nota_busca: null,
  abrir: null,
  nota_abrir: null,
  total: 3,
  mostradas: 2,
  restantes: 1,
  limite: 2,
  pagina: 2,
  setores: [
    { titulo: "Tecnologia", classificado: true, total: 2, cards: [
      { ticker: "USBB", nome: "Bravo Systems", tag: "Tecnologia · Hardware", logo: "https://exemplo.test/usbb.png" },
      { ticker: "USCC", nome: "Charlie Software", tag: "Tecnologia · Software", logo: "" },
    ] },
  ],
}

const completo: SetoresEua = {
  ...base, mostradas: 3, restantes: 0, limite: 4,
  setores: [...base.setores, { titulo: "Sem classificação setorial", classificado: false, total: 1, cards: [
    { ticker: "USAA", nome: "Alpha Bank Corp", tag: "—", logo: "" },
  ] }],
}

function mockar(resposta: (u: URL) => { corpo: unknown; status?: number }) {
  const fn = vi.fn(async (entrada: string) => {
    const r = resposta(new URL(entrada))
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u))
}

describe("TelaEmpresasAmericanas", () => {
  it("mostra cabeçalho, setores, cards e logo com a inicial por baixo", async () => {
    mockar(() => ({ corpo: base }))
    render(<TelaEmpresasAmericanas />)
    expect(await screen.findByRole("heading", { name: "Empresas Americanas" })).toBeTruthy()
    expect(screen.queryByText("NYSE · Nasdaq · AMEX")).toBeNull()
    expect(screen.queryByText(base.subtitulo)).toBeNull()
    expect(screen.queryByText(base.nota)).toBeNull()
    expect(screen.queryByText(/Vitrine:/)).toBeNull()
    const setor = screen.getByRole("region", { name: "Tecnologia" })
    expect(within(setor).getByText("2 empresas")).toBeTruthy()
    const card = screen.getByTestId("card-USBB")
    expect(within(card).getByText("Bravo Systems")).toBeTruthy()
    expect(card.querySelector("img")?.getAttribute("src")).toBe("https://exemplo.test/usbb.png")
    expect(screen.getByTestId("card-USCC").querySelector("img")).toBeNull()
    expect(screen.getByText("Mostrando 2 de 3 empresas.")).toBeTruthy()
  })

  it("Mostrar mais busca com o limite somado à página e mantém a busca", async () => {
    const chamadas = mockar((u) => ({ corpo: u.searchParams.get("limite") === "4" ? completo : base }))
    render(<TelaEmpresasAmericanas />)
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar mais empresas (1 restantes)" }))
    expect(await screen.findByTestId("card-USAA")).toBeTruthy()
    expect(screen.getByText("1 empresa")).toBeTruthy()
    expect(screen.queryByRole("button", { name: /Mostrar mais/ })).toBeNull()
    expect(chamadas()[1].searchParams.get("limite")).toBe("4")
    expect(chamadas()[1].searchParams.has("busca")).toBe(false)
  })

  it("Mostrar mais troca também os avisos e detalhes pelos da resposta nova", async () => {
    mockar((u) => ({ corpo: u.searchParams.get("limite") === "4"
      ? { ...completo, avisos: ["Aviso sintético novo."], detalhes: ["Detalhe sintético novo."] }
      : base }))
    render(<TelaEmpresasAmericanas />)
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar mais empresas (1 restantes)" }))
    expect(await screen.findByText(/Aviso sintético novo\./)).toBeTruthy()
    expect(screen.getByText("Detalhe sintético novo.")).toBeTruthy()
  })

  it("busca pela caixa e mostra a nota de nomes parecidos", async () => {
    const chamadas = mockar((u) => ({ corpo: u.searchParams.get("busca") === "brav"
      ? { ...base, busca: "brav", nota_busca: "Nenhuma correspondência exata — mostrando nomes parecidos." }
      : base }))
    render(<TelaEmpresasAmericanas />)
    fireEvent.change(await screen.findByRole("searchbox", { name: "Buscar empresa" }), { target: { value: "  brav " } })
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }))
    expect(await screen.findByText(/mostrando nomes parecidos/)).toBeTruthy()
    expect(chamadas()[1].searchParams.get("busca")).toBe("brav")
    expect((screen.getByRole("searchbox", { name: "Buscar empresa" }) as HTMLInputElement).value).toBe("brav")
  })

  it("busca nova depois do Mostrar mais volta à resposta da busca", async () => {
    mockar((u) => ({ corpo: u.searchParams.get("busca") === "brav"
      ? { ...base, busca: "brav", avisos: ["Aviso sintético da busca."] }
      : u.searchParams.get("limite") === "4" ? { ...completo, avisos: ["Aviso sintético da página."] } : base }))
    render(<TelaEmpresasAmericanas />)
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar mais empresas (1 restantes)" }))
    expect(await screen.findByText(/Aviso sintético da página\./)).toBeTruthy()
    fireEvent.change(screen.getByRole("searchbox", { name: "Buscar empresa" }), { target: { value: "brav" } })
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }))
    expect(await screen.findByText(/Aviso sintético da busca\./)).toBeTruthy()
    expect(screen.queryByText(/Aviso sintético da página/)).toBeNull()
    expect(screen.queryByTestId("card-USAA")).toBeNull()
    expect(screen.getByRole("button", { name: "Mostrar mais empresas (1 restantes)" })).toBeTruthy()
  })

  it("ticker exato na busca abre a aba de análise com o ticker no endereço", async () => {
    mockar((u) => (u.pathname.endsWith("/empresa/USBB")
      ? { corpo: { symbol: "USBB", encontrada: false, vazio: "Ticker não encontrado no universo americano publicado.",
                   avisos: [], detalhes: [], aviso_escala: "" } }
      : { corpo: u.searchParams.get("busca") === "usbb"
        ? { ...base, busca: "usbb", abrir: "USBB", nota_abrir: "Abrindo a análise de USBB." } : base }))
    render(<TelaEmpresasAmericanas />)
    fireEvent.change(await screen.findByRole("searchbox", { name: "Buscar empresa" }), { target: { value: "usbb" } })
    fireEvent.click(screen.getByRole("button", { name: "Buscar" }))
    expect(await screen.findByText("Ticker não encontrado no universo americano publicado.")).toBeTruthy()
    const params = new URLSearchParams(window.location.hash.split("?")[1])
    expect(params.get("aba")).toBe("empresa")
    expect(params.get("ticker")).toBe("USBB")
  })

  it("clicar no card abre a análise daquela empresa", async () => {
    mockar(() => ({ corpo: base }))
    render(<TelaEmpresasAmericanas />)
    fireEvent.click(await screen.findByRole("button", { name: "Analisar USCC — Charlie Software" }))
    const params = new URLSearchParams(window.location.hash.split("?")[1])
    expect(params.get("aba")).toBe("empresa")
    expect(params.get("ticker")).toBe("USCC")
  })

  it("estado vazio, avisos e detalhes vêm da API", async () => {
    mockar(() => ({ corpo: { ...base, setores: [], vazio: "Sem dados locais para listar as empresas.",
                             avisos: ["Sem dados locais: sincronize o armazém."], detalhes: ["Leitura: RuntimeError."] } }))
    render(<TelaEmpresasAmericanas />)
    expect(await screen.findByText("Sem dados locais para listar as empresas.")).toBeTruthy()
    expect(within(screen.getByRole("list", { name: "Avisos" })).getByText(/sincronize o armazém/)).toBeTruthy()
    expect(screen.getByText(/Leitura: RuntimeError/)).toBeTruthy()
    expect(screen.queryByRole("button", { name: /Mostrar mais/ })).toBeNull()
  })

  it("a aba de avaliação pede a carteira salva à API", async () => {
    const chamadas = mockar((u) => u.pathname.endsWith("/avaliacao")
      ? { corpo: { titulo: "🧠 Avaliação de Portfólio — Estados Unidos", intro: "Intro sintética.", estado: "sem_carteira",
                   mensagem: "Nenhuma carteira salva.", nota: "Nota sintética.", avisos: [], detalhes: [], carteira: null,
                   portao: null, cambio: null, macro: null, quantitativa: null } }
      : { corpo: base })
    render(<TelaEmpresasAmericanas />)
    fireEvent.click(await screen.findByRole("tab", { name: "🧠 Avaliação de Portfólio" }))
    expect(await screen.findByText("Nenhuma carteira salva.")).toBeTruthy()
    expect(screen.queryByTestId("card-USBB")).toBeNull()
    expect(chamadas().some((u) => u.pathname === "/api/empresas-americanas/avaliacao")).toBe(true)
  })

  it("a aba de criação abre sem esperar a lista de setores", async () => {
    window.location.hash = "#/empresas_americanas?aba=criacao"
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})))
    render(<TelaEmpresasAmericanas />)
    expect(screen.getByRole("heading", { name: "Empresas Americanas" })).toBeTruthy()
    expect(screen.getByRole("heading", { name: "🚀 Criação de Portfólio" })).toBeTruthy()
  })

  it("erro da API mostra a mensagem e o botão de tentar de novo", async () => {
    mockar(() => ({ corpo: { detail: "Falhou." }, status: 500 }))
    render(<TelaEmpresasAmericanas />)
    expect(await screen.findByRole("alert")).toBeTruthy()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeTruthy()
  })
})
