import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { baseFixture, lancamentosFixture, mockarApi } from "@/test/cnpj"
import { Lancamentos } from "./Lancamentos"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const tela = () => render(<Lancamentos periodos={baseFixture.periodos} aoGravar={() => {}} />)

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("Lançamentos", () => {
  it("abre no mês mais novo e mostra as linhas formatadas", async () => {
    const api = mockarApi({ lancamentos: lancamentosFixture })
    tela()
    const linha = await screen.findByTestId("linha-1")
    expect(linha.textContent).toContain("03/12/2026")
    expect(n(linha.textContent)).toContain("R$ 5.000,00")
    expect(n(screen.getByTestId("linha-2").textContent)).toContain("-R$ 300,25")
    const url = api.ultima("lancamentos")!
    expect(url.searchParams.get("ano")).toBe("2026")
    expect(url.searchParams.get("mes")).toBe("12")
    expect(url.searchParams.has("categorias")).toBe(false)
  })

  it("trocar o mês grava na URL e busca de novo", async () => {
    const api = mockarApi({ lancamentos: lancamentosFixture })
    tela()
    await screen.findByTestId("linha-1")
    fireEvent.change(screen.getByLabelText("Mês"), { target: { value: "2026-11" } })
    await waitFor(() => expect(api.ultima("lancamentos")!.searchParams.get("mes")).toBe("11"))
    expect(window.location.hash).toContain("mes=2026-11")
  })

  it("'Todos os meses' busca sem ano nem mês", async () => {
    const api = mockarApi({ lancamentos: lancamentosFixture })
    tela()
    await screen.findByTestId("linha-1")
    fireEvent.change(screen.getByLabelText("Mês"), { target: { value: "todos" } })
    await waitFor(() => expect(api.ultima("lancamentos")!.searchParams.has("ano")).toBe(false))
    expect(api.ultima("lancamentos")!.searchParams.has("mes")).toBe(false)
  })

  it("a busca na descrição vai para a URL e refaz a consulta", async () => {
    const api = mockarApi({ lancamentos: lancamentosFixture })
    tela()
    await screen.findByTestId("linha-1")
    fireEvent.change(screen.getByLabelText("Buscar na descrição"), { target: { value: "alfa" } })
    await waitFor(() => expect(api.ultima("lancamentos")!.searchParams.get("busca")).toBe("alfa"))
    expect(window.location.hash).toContain("busca=alfa")
  })

  it("o filtro de categoria manda os códigos separados por vírgula, '-' para sem categoria", async () => {
    const api = mockarApi({ lancamentos: lancamentosFixture })
    tela()
    await screen.findByTestId("linha-1")
    fireEvent.click(screen.getByLabelText("Aluguel"))
    await waitFor(() => expect(api.ultima("lancamentos")!.searchParams.get("categorias")).toBe("aluguel"))
    fireEvent.click(screen.getByLabelText("Sem categoria"))
    await waitFor(() => expect(api.ultima("lancamentos")!.searchParams.get("categorias")).toBe("-,aluguel"))
    fireEvent.click(screen.getByLabelText("Aluguel"))
    await waitFor(() => expect(api.ultima("lancamentos")!.searchParams.get("categorias")).toBe("-"))
  })

  it("lê os filtros que já estão na URL", async () => {
    window.location.hash = "#/controle_cnpj?mes=2026-10&cat=aluguel&busca=beta"
    const api = mockarApi({ lancamentos: lancamentosFixture })
    tela()
    await screen.findByTestId("linha-1")
    const url = api.ultima("lancamentos")!
    expect(url.searchParams.get("mes")).toBe("10")
    expect(url.searchParams.get("categorias")).toBe("aluguel")
    expect(url.searchParams.get("busca")).toBe("beta")
    expect((screen.getByLabelText("Aluguel") as HTMLInputElement).checked).toBe(true)
  })

  it("mostra o resumo do filtro quando a API manda", async () => {
    mockarApi({ lancamentos: { ...lancamentosFixture, resumo_filtro: { mostrados: 1, total: 2, entradas: 5000, saidas: -300.25 } } })
    tela()
    expect(n((await screen.findByTestId("resumo-filtro")).textContent)).toContain("1 de 2 lançamento(s)")
    expect(n(screen.getByTestId("resumo-filtro").textContent)).toContain("entradas R$ 5.000,00")
  })

  it("sem linhas, mostra a mensagem da API", async () => {
    mockarApi({ lancamentos: { ...lancamentosFixture, linhas: [], mensagem_vazio: "Nenhum lançamento em Dezembro/2026." } })
    tela()
    expect(await screen.findByText("Nenhum lançamento em Dezembro/2026.")).toBeInTheDocument()
  })

  it("avisa quantos lançamentos do período estão sem categoria", async () => {
    mockarApi({ lancamentos: lancamentosFixture })
    tela()
    expect(await screen.findByText(/1 lançamento\(s\) sem categoria neste período/)).toBeInTheDocument()
  })

  it("a tabela do mês só lê: o que grava fica nos painéis, que esperam as opções", async () => {
    // As opções do formulário chegam por outra rota; esperar por elas tira a corrida entre as duas.
    const api = mockarApi({ lancamentos: lancamentosFixture })
    const { container } = tela()
    const tabela = (await screen.findByTestId("linha-1")).closest("table")!
    expect(tabela.querySelector("form, input, select, textarea")).toBeNull()
    await waitFor(() => expect(container.querySelector("form")).not.toBeNull())
    expect(api.ultima("opcoes")).toBeDefined()
    expect(tabela.querySelector("form, input, select, textarea")).toBeNull()
  })
})
