import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { extratosSintetica, mockarApi } from "@/test/controle_financeiro"
import { Extratos } from "./Extratos"
import type { Extratos as Dados } from "./tipos"

const n = (s: string | null) => (s ?? "").replace(/ /g, " ")
const com = (resto: Partial<Dados>): Dados => ({ ...extratosSintetica, ...resto })

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=tabelas" })
afterEach(() => vi.unstubAllGlobals())

describe("Extratos bancários importados", () => {
  it("sem filtro e sem período, a busca não leva parâmetro", async () => {
    const api = mockarApi({ extratos: extratosSintetica })
    render(<Extratos />)
    await screen.findByRole("table", { name: "Extratos bancários importados" })
    expect([...api.ultima("extratos")!.searchParams.keys()]).toEqual([])
  })

  it("ano e mês vão na busca", async () => {
    const api = mockarApi({ extratos: extratosSintetica })
    render(<Extratos ano={2026} mes={12} />)
    await screen.findByRole("table", { name: "Extratos bancários importados" })
    const p = api.ultima("extratos")!.searchParams
    expect(p.get("ano")).toBe("2026")
    expect(p.get("mes")).toBe("12")
  })

  it("tabela de 7 colunas na ordem do Streamlit", async () => {
    mockarApi({ extratos: extratosSintetica })
    render(<Extratos />)
    const tabela = await screen.findByRole("table", { name: "Extratos bancários importados" })
    expect(within(tabela).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(
      ["Data", "Banco", "Descrição", "Direção", "Categoria", "Status", "Valor (R$)"])
    expect(within(tabela).getAllByRole("row")).toHaveLength(4)
  })

  it("formata data e valor pelo formato do app; dado ausente vira N/D", async () => {
    mockarApi({ extratos: extratosSintetica })
    render(<Extratos />)
    await screen.findByRole("table", { name: "Extratos bancários importados" })
    const l1 = within(screen.getByTestId("linha-extrato-e1")).getAllByRole("cell").map((c) => n(c.textContent))
    expect(l1).toEqual(["02/12/2026", "Banco A", "PAGAMENTO EXEMPLO 1", "saida", "Moradia", "confirmada", "-R$ 50,00"])
    const l3 = within(screen.getByTestId("linha-extrato-e3")).getAllByRole("cell").map((c) => n(c.textContent))
    expect(l3).toEqual(["N/D", "N/D", "N/D", "N/D", "Pendente", "N/D", "N/D"])
  })

  it("mostra só a contagem de linhas, nunca 'Exibindo 400 de N'", async () => {
    mockarApi({ extratos: com({ total: 400, limite: 400 }) })
    render(<Extratos />)
    expect(await screen.findByText("3 movimentação(ões) listada(s).")).toBeInTheDocument()
    expect(screen.queryByText(/Exibindo/)).not.toBeInTheDocument()
  })

  it("linhas sem id não colidem", async () => {
    const semId = com({ linhas: [{ ...extratosSintetica.linhas[0], id: null }, { ...extratosSintetica.linhas[1], id: null }] })
    mockarApi({ extratos: semId })
    render(<Extratos />)
    await screen.findByRole("table", { name: "Extratos bancários importados" })
    expect(screen.getByTestId("linha-extrato-sem-id-0")).toBeInTheDocument()
    expect(screen.getByTestId("linha-extrato-sem-id-1")).toBeInTheDocument()
  })

  it("módulo indisponível: mostra o aviso da API e nenhum filtro", async () => {
    mockarApi({ extratos: com({ disponivel: false, aviso: "Módulo de extratos fora do ar.", linhas: [] }) })
    render(<Extratos />)
    expect(await screen.findByText("Módulo de extratos fora do ar.")).toBeInTheDocument()
    expect(screen.queryByLabelText("Banco")).not.toBeInTheDocument()
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
  })

  it("módulo indisponível sem texto: aviso padrão", async () => {
    mockarApi({ extratos: com({ disponivel: false, aviso: null, linhas: [] }) })
    render(<Extratos />)
    expect(await screen.findByText("Os extratos bancários não estão disponíveis no momento.")).toBeInTheDocument()
  })

  it("sem movimentações: mensagem e os filtros continuam", async () => {
    mockarApi({ extratos: com({ linhas: [], total: 0 }) })
    render(<Extratos />)
    expect(await screen.findByText("Nenhuma movimentação bancária importada para os filtros atuais.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    expect(screen.getByLabelText("Banco")).toBeInTheDocument()
  })

  it("quatro filtros com as opções da API", async () => {
    mockarApi({ extratos: extratosSintetica })
    render(<Extratos />)
    const status = (await screen.findByLabelText("Status do extrato")) as HTMLSelectElement
    expect([...status.options].map((o) => o.value)).toEqual(["Todos", "pendente", "sugerida", "confirmada"])
    expect([...(screen.getByLabelText("Banco") as HTMLSelectElement).options].map((o) => o.value)).toEqual(["Todos", "Banco A", "Banco B"])
    expect([...(screen.getByLabelText("Direção") as HTMLSelectElement).options].map((o) => o.value)).toEqual(["Todos", "entrada", "saida"])
    expect([...(screen.getByLabelText("Categoria do extrato") as HTMLSelectElement).options].map((o) => o.value))
      .toEqual(["Todas", "Mercado", "Moradia", "Pendente"])
  })

  it("cada filtro busca de novo com o parâmetro e grava na URL", async () => {
    const api = mockarApi({ extratos: extratosSintetica })
    render(<Extratos />)
    const q = () => api.ultima("extratos")!.searchParams
    fireEvent.change(await screen.findByLabelText("Status do extrato"), { target: { value: "pendente" } })
    await waitFor(() => expect(q().get("status")).toBe("pendente"))
    fireEvent.change(await screen.findByLabelText("Banco"), { target: { value: "Banco B" } })
    await waitFor(() => expect(q().get("banco")).toBe("Banco B"))
    fireEvent.change(await screen.findByLabelText("Direção"), { target: { value: "entrada" } })
    await waitFor(() => expect(q().get("direcao")).toBe("entrada"))
    fireEvent.change(await screen.findByLabelText("Categoria do extrato"), { target: { value: "Pendente" } })
    await waitFor(() => expect(q().get("categoria")).toBe("Pendente"))
    for (const k of ["x_status=pendente", "x_banco=Banco+B", "x_dir=entrada", "x_cat=Pendente"]) {
      expect(decodeURIComponent(window.location.hash).replace(/\+/g, " ")).toContain(k.replace(/\+/g, " "))
    }
  })

  it("filtros da URL viram a primeira busca; status inválido não vai para a API", async () => {
    window.location.hash = "#/controle_financeiro?aba=tabelas&x_status=lixo&x_banco=Banco%20A"
    const api = mockarApi({ extratos: extratosSintetica })
    render(<Extratos />)
    await screen.findByRole("table", { name: "Extratos bancários importados" })
    const p = api.chamadas.find((u) => u.pathname.endsWith("/extratos"))!.searchParams
    expect(p.has("status")).toBe(false)
    expect(p.get("banco")).toBe("Banco A")
  })

  it("erro da API mostra a mensagem e a nova tentativa", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Falha." }), { status: 503 })))
    render(<Extratos />)
    expect(await screen.findByRole("alert")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})
