import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { TelaFiis } from "./Tela"
import type { DisponiveisFii } from "./tipos"

// Dados 100% sintéticos (repositório público): códigos, nomes e números inventados.
beforeEach(() => { window.location.hash = "#/fiis" })
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

const base: DisponiveisFii = {
  titulo: "Seleção de FIIs",
  subtitulo: "Subtítulo sintético.",
  nota: "Na web, esta tela só lê a aba FIIs Disponíveis.",
  metadados: [{ rotulo: "Validação", valor: "Selo X" }, { rotulo: "Excesso vs IFIX", valor: "Intervalo sintético" }],
  legenda: "Legenda do intervalo.",
  avisos: [],
  detalhes: ["Versão da metodologia sintética."],
  vazio: null,
  aprovado: null,
  filtros: { categorias: ["Logística", "Recebíveis"], tipos: ["papel", "tijolo"] },
  contagem: "3 FIIs no universo com os filtros atuais.",
  total: 3,
  mostradas: 2,
  restantes: 1,
  limite: 2,
  pagina: 2,
  grupos: [
    { titulo: "Logística", total: 1, cards: [
      { ticker: "CCCC11", nome: "Fundo Gama", categoria: "Logística", score: "75", faixa: "alto",
        dy: "9.0%", pvp: "0.95", liquidez: "R$ 100k", logo: "https://exemplo.test/CCCC11.png" },
    ] },
    { titulo: "Recebíveis", total: 2, cards: [
      { ticker: "DDDD11", nome: "Fundo Delta", categoria: "Recebíveis", score: "30", faixa: "baixo",
        dy: "—", pvp: "—", liquidez: "—", logo: "" },
    ] },
  ],
  rodape: "Rodapé sintético.",
  aviso_escala: "Escala sintética.",
}

const completo: DisponiveisFii = {
  ...base, mostradas: 3, restantes: 0, limite: 4, avisos: ["Aviso da segunda página."], detalhes: ["Detalhe novo."],
  grupos: [base.grupos[0], { ...base.grupos[1], cards: [...base.grupos[1].cards,
    { ticker: "FFFF11", nome: "Fundo Fi", categoria: "Recebíveis", score: "50", faixa: "medio",
      dy: "8.0%", pvp: "1.00", liquidez: "R$ 50k", logo: "" }] }],
}

function mockar(resposta: (u: URL) => { corpo: unknown; status?: number }) {
  const fn = vi.fn(async (entrada: string) => {
    const r = resposta(new URL(entrada))
    return new Response(JSON.stringify(r.corpo), { status: r.status ?? 200 })
  })
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u))
}

describe("TelaFiis", () => {
  it("mostra cabeçalho, categorias e cards, e pede a lista sem filtro na URL", async () => {
    const chamadas = mockar(() => ({ corpo: base }))
    render(<TelaFiis />)
    expect(await screen.findByRole("heading", { name: "Seleção de FIIs" })).toBeTruthy()
    expect(screen.queryByText(base.subtitulo)).toBeNull()
    expect(screen.queryByText("Selo X")).toBeNull()
    expect(screen.queryByText("Intervalo sintético")).toBeNull()
    expect(screen.queryByText(/Excesso vs IFIX/)).toBeNull()
    expect(screen.queryByText(base.legenda)).toBeNull()
    expect(screen.queryByText(base.nota)).toBeNull()
    expect(screen.getByText("3 FIIs no universo com os filtros atuais.")).toBeTruthy()
    const grupo = screen.getByRole("region", { name: "Recebíveis" })
    expect(within(grupo).getByText("2 fundos")).toBeTruthy()
    expect(within(screen.getByRole("region", { name: "Logística" })).getByText("1 fundo")).toBeTruthy()
    const card = screen.getByTestId("card-CCCC11")
    expect(within(card).getByText("Fundo Gama")).toBeTruthy()
    expect(within(card).getByText("9.0%")).toBeTruthy()
    expect(within(card).getByText("R$ 100k")).toBeTruthy()
    expect(card.querySelector("img")?.getAttribute("src")).toBe("https://exemplo.test/CCCC11.png")
    expect(screen.getByTestId("card-DDDD11").querySelector("img")).toBeNull()
    expect(screen.getByTestId("score-CCCC11").dataset.faixa).toBe("alto")
    expect(screen.getByTestId("score-DDDD11").dataset.faixa).toBe("baixo")
    expect(screen.getByText("Rodapé sintético.")).toBeTruthy()
    expect(screen.getByText("Escala sintética.")).toBeTruthy()
    expect(screen.queryByRole("status", { name: /apta/ })).toBeNull()
    const [u] = chamadas()
    expect(u.pathname).toBe("/api/fiis/disponiveis")
    expect(u.search).toBe("")
  })

  it("filtros da URL vão para a API e voltam aos seletores", async () => {
    window.location.hash = "#/fiis?categoria=Log%C3%ADstica&tipo=papel&dy_min=6.5&pvp_max=1.1"
    const chamadas = mockar(() => ({ corpo: base }))
    render(<TelaFiis />)
    await screen.findByTestId("card-CCCC11")
    const u = chamadas()[0]
    expect(u.searchParams.get("categoria")).toBe("Logística")
    expect(u.searchParams.get("tipo")).toBe("papel")
    expect(u.searchParams.get("dy_min")).toBe("6.5")
    expect(u.searchParams.get("pvp_max")).toBe("1.1")
    expect((await screen.findByLabelText("Categoria") as HTMLSelectElement).value).toBe("Logística")
    expect((screen.getByLabelText("Tipo") as HTMLSelectElement).value).toBe("papel")
    expect((screen.getByLabelText("DY 12m mín. (%)") as HTMLInputElement).value).toBe("6.5")
  })

  it("valor fora da faixa ou opção que não existe vale o padrão", async () => {
    window.location.hash = "#/fiis?categoria=Inexistente&dy_min=99&pvp_max=abc"
    const chamadas = mockar(() => ({ corpo: base }))
    render(<TelaFiis />)
    await screen.findByTestId("card-CCCC11")
    // A primeira busca não conhece as opções; a segunda já descarta a categoria que não existe.
    await waitFor(() => expect(chamadas()).toHaveLength(2))
    expect(chamadas()[1].search).toBe("")
    expect((screen.getByLabelText("Categoria") as HTMLSelectElement).value).toBe("")
    expect((screen.getByLabelText("P/VP máx.") as HTMLInputElement).value).toBe("1.3")
  })

  it("trocar a categoria grava na URL e busca de novo", async () => {
    const chamadas = mockar(() => ({ corpo: base }))
    render(<TelaFiis />)
    fireEvent.change(await screen.findByLabelText("Categoria"), { target: { value: "Recebíveis" } })
    await waitFor(() => expect(window.location.hash).toBe("#/fiis?categoria=Receb%C3%ADveis"))
    await waitFor(() => expect(chamadas().at(-1)?.searchParams.get("categoria")).toBe("Recebíveis"))
    // O cabeçalho e os seletores ficam na tela enquanto a lista nova carrega.
    expect(screen.getByRole("heading", { name: "Seleção de FIIs" })).toBeTruthy()
  })

  it("o deslizante grava na URL depois de uma pausa; o padrão limpa a chave", async () => {
    mockar(() => ({ corpo: base }))
    render(<TelaFiis />)
    const pvp = await screen.findByLabelText("P/VP máx.")
    vi.useFakeTimers()
    fireEvent.change(pvp, { target: { value: "1.05" } })
    expect(window.location.hash).toBe("#/fiis")
    act(() => { vi.advanceTimersByTime(400) })
    expect(window.location.hash).toBe("#/fiis?pvp_max=1.05")
    fireEvent.change(pvp, { target: { value: "1.3" } })
    act(() => { vi.advanceTimersByTime(400) })
    expect(window.location.hash).toBe("#/fiis")
  })

  it("Mostrar mais pede limite + página com os mesmos filtros e troca avisos e detalhes", async () => {
    window.location.hash = "#/fiis?tipo=papel"
    const chamadas = mockar((u) => ({ corpo: u.searchParams.get("limite") === "4" ? completo : base }))
    render(<TelaFiis />)
    fireEvent.click(await screen.findByRole("button", { name: "Mostrar mais FIIs (1 restantes)" }))
    expect(await screen.findByTestId("card-FFFF11")).toBeTruthy()
    const ultima = chamadas().at(-1)!
    expect(ultima.searchParams.get("limite")).toBe("4")
    expect(ultima.searchParams.get("tipo")).toBe("papel")
    expect(screen.getByTestId("score-FFFF11").dataset.faixa).toBe("medio")
    expect(screen.getByText("⚠️ Aviso da segunda página.")).toBeTruthy()
    expect(screen.queryByRole("button", { name: /Mostrar mais/ })).toBeNull()
    fireEvent.click(screen.getByText("Detalhe técnico"))
    expect(screen.getByText("Detalhe novo.")).toBeTruthy()
    expect(screen.queryByText("Versão da metodologia sintética.")).toBeNull()
  })

  it("Mostrar mais que falha mostra o erro e mantém os cards", async () => {
    mockar((u) => (u.searchParams.get("limite") ? { corpo: { detail: "Falhou." }, status: 500 } : { corpo: base }))
    render(<TelaFiis />)
    fireEvent.click(await screen.findByRole("button", { name: /Mostrar mais FIIs/ }))
    expect((await screen.findByRole("alert")).textContent).toContain("Falhou.")
    expect(screen.getByTestId("card-CCCC11")).toBeTruthy()
  })

  it("filtro sem resultado mostra o texto do core em destaque", async () => {
    const semResultado = { ...base, contagem: "Nenhum FII com esses filtros.", total: 0, mostradas: 0, restantes: 0, grupos: [] }
    mockar(() => ({ corpo: semResultado }))
    render(<TelaFiis />)
    expect((await screen.findByText("Nenhum FII com esses filtros.")).getAttribute("role")).toBe("status")
    expect(screen.queryByRole("button", { name: /Mostrar mais/ })).toBeNull()
  })

  it("universo indisponível mostra o vazio e o aviso, sem filtros", async () => {
    const vazio = { ...base, vazio: "Universo indisponível.", avisos: ["Ainda não há FIIs."], contagem: null, grupos: [],
                    total: 0, mostradas: 0, restantes: 0, limite: 0, rodape: null }
    mockar(() => ({ corpo: vazio }))
    render(<TelaFiis />)
    expect(await screen.findByText("Universo indisponível.")).toBeTruthy()
    expect(screen.getByText("⚠️ Ainda não há FIIs.")).toBeTruthy()
    expect(screen.queryByLabelText("Categoria")).toBeNull()
  })

  it("aprovado aparece no cabeçalho", async () => {
    mockar(() => ({ corpo: { ...base, aprovado: "Seleção apta à publicação." } }))
    render(<TelaFiis />)
    expect(await screen.findByText("Seleção apta à publicação.")).toBeTruthy()
  })

  it("erro da API mostra a mensagem e tenta de novo", async () => {
    let falhar = true
    mockar(() => (falhar ? { corpo: { detail: "Fora do ar." }, status: 503 } : { corpo: base }))
    render(<TelaFiis />)
    expect((await screen.findByRole("alert")).textContent).toContain("Fora do ar.")
    falhar = false
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByTestId("card-CCCC11")).toBeTruthy()
  })
})
