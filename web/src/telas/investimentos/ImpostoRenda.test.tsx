import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { impostoRendaFixture, mockarApi } from "@/test/investimentos"
import { ImpostoRenda } from "./ImpostoRenda"
import type { ImpostoRendaPayload } from "./tipos"

beforeEach(() => { window.location.hash = "#/investimentos?aba=imposto_renda" })
afterEach(() => vi.unstubAllGlobals())

const chamadas = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map(([u]) => new URL(u))

describe("ImpostoRenda", () => {
  it("recolhe avisos por venda e evento sem esconder os demais alertas", async () => {
    const venda = "Venda de AAAA3 sem custo de aquisição conhecido."
    const evento = "Evento da Movimentação não aplicado: desdobramento."
    mockarApi({ ir: { ...impostoRendaFixture, avisos: [venda, evento, "Fonte indisponível."] } })
    render(<ImpostoRenda />)
    expect(await screen.findByText(/Fonte indisponível/)).toBeVisible()
    for (const texto of [venda, evento]) expect(screen.getByText(texto)).not.toBeVisible()
    fireEvent.click(screen.getByText("Detalhe técnico"))
    for (const texto of [venda, evento]) expect(screen.getByText(texto)).toBeVisible()
  })

  it("mostra título, cards com a explicação ao passar o mouse e o ano sugerido pela API", async () => {
    mockarApi({ ir: impostoRendaFixture })
    render(<ImpostoRenda />)
    expect(await screen.findByText("🧾 Imposto de Renda — renda variável")).toBeInTheDocument()
    expect(within(screen.getByTestId("kpi-ir-darf")).getByText("R$ 150,00")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-ir-darf").parentElement).toHaveAttribute("title", "Soma dos DARFs do ano.")
    expect(screen.getByTestId("kpi-ir-isento").parentElement).not.toHaveAttribute("title")
    expect(screen.getByLabelText("Ano-calendário")).toHaveValue("2025")
    // Sem ano na URL, a web pede o padrão da API (sem `?ano=`).
    expect(chamadas()[0].pathname).toBe("/api/investimentos/ir")
    expect(chamadas()[0].searchParams.has("ano")).toBe(false)
  })

  it("trocar o ano grava na URL e busca de novo com ?ano=", async () => {
    mockarApi({ ir: impostoRendaFixture })
    render(<ImpostoRenda />)
    fireEvent.change(await screen.findByLabelText("Ano-calendário"), { target: { value: "geral" } })
    expect(window.location.hash).toContain("irpf_ano=geral")
    await vi.waitFor(() => expect(chamadas().at(-1)?.searchParams.get("ano")).toBe("geral"))
  })

  it("declaração em fichas: tabela estática com o texto da API e lista sem HTML", async () => {
    mockarApi({ ir: impostoRendaFixture })
    render(<ImpostoRenda />)
    expect(await screen.findByRole("tablist", { name: "Fichas da declaração" })).toBeInTheDocument()
    const t1 = screen.getByRole("table", { name: "Renda variável — tabela 2" })
    expect(within(t1).getByText("-200,00")).toHaveClass("text-right")
    expect(within(t1).getByText("jan")).toHaveClass("text-left")
    // Ficha estática: o cabeçalho não vira botão de ordenar.
    expect(within(t1).queryByRole("button")).toBeNull()
    fireEvent.click(screen.getByRole("tab", { name: "Bens e Direitos" }))
    expect(window.location.hash).toContain("ficha=bens")
    expect(await screen.findByText("100 ações AAAA3, CNPJ 11.111.111/0001-11")).toBeInTheDocument()
    expect(screen.getByText("AAAA3", { selector: "strong" })).toBeInTheDocument()
    expect(document.querySelector("img")).toBeNull()
    expect(screen.getByText(/<img src=x onerror=alert\(1\)>/)).toBeInTheDocument()
    // O asterisco do rodapé é literal.
    expect(screen.getByText("* Código a conferir no programa da Receita.")).toBeInTheDocument()
  })

  it("apuração: R$ só nas colunas que a API marca; nulo vira N/D; regras dobradas", async () => {
    mockarApi({ ir: impostoRendaFixture })
    render(<ImpostoRenda />)
    const t = await screen.findByRole("table", { name: "Apuração mensal de 2025" })
    expect(within(t).getByText(/R\$\s30\.000,00/)).toBeInTheDocument()
    expect(within(t).getByText(/R\$\s100,00/)).toBeInTheDocument()
    expect(within(t).getByText("N/D")).toBeInTheDocument()
    expect(within(t).getByText("Incompleto: venda sem custo")).toBeInTheDocument()
    expect(within(t).getByText("mar/2025")).toBeInTheDocument()
    expect(screen.getByText("Como o cálculo é feito").closest("details")).not.toHaveAttribute("open")
    expect(screen.getByText("Ações:", { selector: "strong" })).toBeInTheDocument()
    expect(screen.getByText(/1 venda sem custo de aquisição\./)).toBeInTheDocument()
    expect(screen.getByText(/Negociações lidas: 4\./)).toBeInTheDocument()
  })

  it("visão geral: sem declaração, com o resumo por ano", async () => {
    const tela = impostoRendaFixture.tela!
    const geral: ImpostoRendaPayload = {
      ...impostoRendaFixture, ano: "geral",
      tela: { ...tela, declaracao: null, apuracao: { ...tela.apuracao!, titulo: "Apuração mensal — todos os anos",
        resumo: { titulo: "Resumo por ano", colunas: ["Ano", "DARFs do ano", "Meses incompletos"], colunas_moeda: ["DARFs do ano"],
                  linhas: [{ Ano: "2025", "DARFs do ano": 150, "Meses incompletos": 1 }] } } },
    }
    mockarApi({ ir: geral })
    render(<ImpostoRenda />)
    const r = await screen.findByRole("table", { name: "Resumo por ano" })
    expect(within(r).getByText(/R\$\s150,00/)).toBeInTheDocument()
    expect(within(r).getByText("1")).toBeInTheDocument()
    expect(screen.queryByRole("tablist", { name: "Fichas da declaração" })).toBeNull()
  })

  it("sem vendas: mostra o recado e a apuração vazia", async () => {
    const tela = impostoRendaFixture.tela!
    mockarApi({ ir: { ...impostoRendaFixture, tela: { ...tela, info: "2026 ainda não terminou: a tela mostra o ano até hoje.", cards: [],
      declaracao: null, apuracao: { ...tela.apuracao!, linhas: [], vazio: "Nenhuma venda em 2026." } } } })
    render(<ImpostoRenda />)
    expect(await screen.findByText(/2026 ainda não terminou/)).toBeInTheDocument()
    expect(screen.getByText("Nenhuma venda em 2026.")).toBeInTheDocument()
    expect(screen.queryByRole("table", { name: "Apuração mensal de 2025" })).toBeNull()
  })

  it("sem banco: só o recado, sem seletor de ano", async () => {
    mockarApi({ ir: { ...impostoRendaFixture, info: "Banco de dados não configurado.", anos: [], ano: null, tela: null, avisos: [], detalhes: [] } })
    render(<ImpostoRenda />)
    expect(await screen.findByText(/Banco de dados não configurado\./)).toBeInTheDocument()
    expect(screen.queryByLabelText("Ano-calendário")).toBeNull()
  })

  it("falha da API vira mensagem de erro", async () => {
    mockarApi({}, { ir: 503 })
    render(<ImpostoRenda />)
    expect(await screen.findByText(/Carteira indisponível\./)).toBeInTheDocument()
  })
})
