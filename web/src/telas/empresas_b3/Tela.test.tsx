import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { TelaEmpresasB3 } from "./Tela"
import { relatorioFixture } from "@/test/relatorio"
import type { SetoresB3 } from "./tipos"

// Dados 100% sintéticos (repositório público): tickers e nomes inventados.
beforeEach(() => { window.location.hash = "#/empresas_b3" })
afterEach(() => vi.unstubAllGlobals())

const base: SetoresB3 = {
  titulo: "Empresas B3",
  subtitulo: "Análise fundamentalista e construção quantitativa de portfólios brasileiros.",
  nota: "Na web, esta tela lista as empresas por setor.",
  metadados: [{ rotulo: "Mercado", valor: "B3 · Brasil" }],
  avisos: [],
  detalhes: [],
  vazio: null,
  total: 3,
  mostradas: 2,
  restantes: 1,
  limite: 2,
  pagina: 2,
  setores: [
    { titulo: "Financeiro", classificado: true, total: 1, cards: [
      { ticker: "BBBB4", nome: "Banco Beta", tag: "Intermediários Financeiros · Bancos", logo: "https://exemplo.test/BBBB4.png" },
    ] },
    { titulo: "Utilidade Pública", classificado: true, total: 1, cards: [
      { ticker: "AAAA3", nome: "Alfa Energia", tag: "—", logo: "" },
    ] },
  ],
}

const completo: SetoresB3 = {
  ...base, mostradas: 3, restantes: 0, limite: 4,
  setores: [...base.setores, { titulo: "Sem classificação setorial B3", classificado: false, total: 1, cards: [
    { ticker: "EEEE4", nome: "Empresa Épsilon", tag: "—", logo: "" },
  ] }],
}

function mockar(resposta: (u: URL) => { corpo: unknown; status?: number }) {
  const fn = vi.fn(async (entrada: string) => {
    const u = new URL(entrada)
    // A seção do score da empresa tem rota própria e não é o assunto destes testes.
    const r = u.pathname.endsWith("/score")
      ? { corpo: { ticker: "AAAA3", vazio: "Score sintético indisponível.", avisos: [], detalhes: [], aviso_escala: "" } }
      : u.pathname.endsWith("/relatorio") ? { corpo: relatorioFixture } : resposta(u)
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u))
}

describe("TelaEmpresasB3", () => {
  it("omite a nota do modo legado e o aviso de trimestre defasado, preservando os demais avisos", async () => {
    const nota = "Na web, as cinco abas desta tela só leem."
    const defasagem = "Fundamentos com trimestre defasado: dados de teste."
    mockar(() => ({ corpo: { ...base, nota, avisos: [defasagem, "Fonte de reserva em uso."] } }))
    render(<TelaEmpresasB3 />)
    expect(await screen.findByText(/Fonte de reserva em uso/)).toBeVisible()
    expect(screen.queryByText(nota)).toBeNull()
    expect(screen.queryByText(/Fundamentos com trimestre defasado/)).toBeNull()
  })

  it("mostra cabeçalho, setores e cards, e pede a lista sem limite na URL", async () => {
    const chamadas = mockar(() => ({ corpo: base }))
    render(<TelaEmpresasB3 />)
    expect(await screen.findByRole("heading", { name: "Empresas B3" })).toBeTruthy()
    expect(screen.queryByText("B3 · Brasil")).toBeNull()
    const setor = screen.getByRole("region", { name: "Financeiro" })
    expect(within(setor).getByText("1 empresa")).toBeTruthy()
    const card = screen.getByTestId("card-BBBB4")
    expect(within(card).getByText("Banco Beta")).toBeTruthy()
    expect(card.querySelector("img")?.getAttribute("src")).toBe("https://exemplo.test/BBBB4.png")
    expect(screen.getByTestId("card-AAAA3").querySelector("img")).toBeNull()
    expect(screen.getByText("Mostrando 2 de 3 empresas.")).toBeTruthy()
    expect(chamadas()[0].pathname).toBe("/api/empresas-b3/setores")
    expect(chamadas()[0].searchParams.has("limite")).toBe(false)
  })

  it("Mostrar mais pede o limite somado à página", async () => {
    const chamadas = mockar((u) => ({ corpo: u.searchParams.get("limite") === "4" ? completo : base }))
    render(<TelaEmpresasB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar mais empresas (1 restantes)" }))
    expect(await screen.findByTestId("card-EEEE4")).toBeTruthy()
    expect(screen.getByRole("region", { name: "Sem classificação setorial B3" })).toBeTruthy()
    expect(screen.queryByRole("button", { name: /Mostrar mais/ })).toBeNull()
    expect(chamadas()[1].searchParams.get("limite")).toBe("4")
  })

  it("Mostrar mais troca também os avisos e detalhes pelos da resposta nova", async () => {
    mockar((u) => ({ corpo: u.searchParams.get("limite") === "4"
      ? { ...completo, avisos: ["Aviso sintético da reserva."], detalhes: ["Detalhe sintético da reserva."] }
      : base }))
    render(<TelaEmpresasB3 />)
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar mais empresas (1 restantes)" }))
    expect(await screen.findByText(/Aviso sintético da reserva\./)).toBeTruthy()
    expect(screen.getByText("Detalhe sintético da reserva.")).toBeTruthy()
  })

  it("lista vazia mostra a frase da API; avisos e detalhes aparecem", async () => {
    mockar(() => ({ corpo: { ...base, vazio: "Esta análise não está disponível no momento.", setores: [], total: 0,
      mostradas: 0, restantes: 0, avisos: ["A lista de empresas da B3 não pôde ser lida agora."],
      detalhes: ["Leitura dos setores: RuntimeError."] } }))
    render(<TelaEmpresasB3 />)
    expect(await screen.findByText("Esta análise não está disponível no momento.")).toBeTruthy()
    expect(screen.getByText(/A lista de empresas da B3 não pôde ser lida agora/)).toBeTruthy()
    expect(screen.queryByText(/Mostrando/)).toBeNull()
  })

  it("card abre a aba Análise de Empresa com o ticker do card", async () => {
    mockar((u) => ({ corpo: u.pathname.endsWith("/empresa/AAAA3")
      ? { ticker: "AAAA3", encontrada: true, vazio: null, fora: null, avisos: [], detalhes: [],
          nome: "Alfa Energia SA", setor: "Energia", subsetor: "Geração",
          cotacao: { texto: "R$ 10,00", legenda: "Cotação do dia" }, indicadores: [] }
      : base }))
    render(<TelaEmpresasB3 />)
    fireEvent.click(await screen.findByTestId("card-AAAA3"))
    expect(window.location.hash).toContain("aba=empresa")
    expect(window.location.hash).toContain("ticker=AAAA3")
    expect(await screen.findByRole("heading", { name: "AAAA3 — Alfa Energia SA" })).toBeTruthy()
  })

  it("tem as cinco abas da barra do Streamlit, na mesma ordem", async () => {
    mockar(() => ({ corpo: base }))
    render(<TelaEmpresasB3 />)
    await screen.findByRole("heading", { name: "Empresas B3" })
    expect(screen.getAllByRole("tab").map((t) => t.getAttribute("aria-label"))).toEqual([
      "🏢 Empresas por Setor", "🔍 Análise de Empresa", "🚀 Criação de Portfólio", "🧠 Avaliação de Portfólio", "📒 Carteira 20",
    ])
  })
})
