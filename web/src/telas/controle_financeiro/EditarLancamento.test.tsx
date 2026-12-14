import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { corposTabelas, opcoesLancamentoSintetica as opcoes, tabelasSintetica } from "@/test/controle_financeiro"
import { mockarGravacao } from "@/test/lancamento"
import { pelaIdentidade, tipoDaLinha } from "./EditarLancamento"
import { Tabelas } from "./Tabelas"

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=tabelas" })
afterEach(() => vi.unstubAllGlobals())

const ATUALIZAR = "/api/configuracoes/controle-financeiro/lancamento/atualizar"
const linhaCartao = { id: "l5", data: "2026-12-06", descricao: "Compra exemplo", categoria: "Mercado",
  tipo: "saída", tom: "negativo" as const, valor: -80, conta: "Cartão Teste" }

async function abrir(respostas = {}, tabelas = tabelasSintetica) {
  const api = mockarGravacao({ ...corposTabelas, tabelas, opcoes }, respostas)
  render(<Tabelas ano={2026} mes={12} />)
  await screen.findByTestId("kpi-total-filtrado")
  return api
}

function editar(id: string) {
  fireEvent.click(within(screen.getByTestId(`linha-${id}`)).getByRole("button", { name: /^Editar o lançamento/ }))
}

describe("edição de lançamento na aba Tabelas", () => {
  it("rótulo da linha vira o tipo da edição; rótulo desconhecido vale saída", () => {
    const tipos = opcoes.edicao.tipos
    expect(tipoDaLinha("Transferência", tipos)).toBe("transferência")
    expect(tipoDaLinha("entrada", tipos)).toBe("entrada")
    expect(tipoDaLinha("outro", tipos)).toBe("saída")
  })

  it("não lê as opções antes de abrir uma linha", async () => {
    const { lidos } = await abrir()
    expect(lidos.some((c) => c.endsWith("/opcoes"))).toBe(false)
  })

  it("abre a linha preenchida com os valores dela", async () => {
    await abrir()
    editar("l2")
    const form = await screen.findByRole("form", { name: "Editar lançamento" })
    const f = within(form)
    expect(f.getByLabelText("Tipo")).toHaveValue("saída")
    expect(f.getByLabelText("Categoria")).toHaveValue("c-alu")
    expect(f.getByLabelText("Data")).toHaveValue("2026-12-04")
    expect(f.getByLabelText("Valor (R$)")).toHaveValue(3200.5)
    expect(f.getByLabelText("Conta")).toHaveValue("k-a")
    expect(f.queryAllByRole("option", { name: "Cartão Teste" })).toHaveLength(0)
  })

  it("salva com o id da linha e o valor positivo, mostra a mensagem e relê a consulta", async () => {
    const { posts, lidos } = await abrir()
    editar("l2")
    const f = within(await screen.findByRole("form", { name: "Editar lançamento" }))
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "3100" } })
    fireEvent.change(f.getByLabelText("Conta"), { target: { value: "k-b" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({ caminho: ATUALIZAR, corpo: {
      id: "l2", tipo: "saída", categoria_id: "c-alu", data: "2026-12-04", valor: 3100,
      descricao: tabelasSintetica.linhas[1].descricao, conta_id: "k-b" } })
    expect(await screen.findByText("gravado (teste)")).toHaveAttribute("role", "status")
    await waitFor(() => expect(lidos.filter((c) => c.endsWith("/tabelas"))).toHaveLength(2))
  })

  it("linha sem data ou sem valor não salva", async () => {
    const { posts } = await abrir()
    editar("l4")
    const f = within(await screen.findByRole("form", { name: "Editar lançamento" }))
    expect(f.getByLabelText("Tipo")).toHaveValue("transferência")
    expect(f.getByLabelText("Categoria")).toHaveValue("c-tra")
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(await f.findByRole("alert")).toHaveTextContent("Informe um valor maior que zero.")
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "50" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(await f.findByRole("alert")).toHaveTextContent("Informe a data.")
    expect(posts).toEqual([])
  })

  it("ok: false da API vira alerta e não relê", async () => {
    const { lidos } = await abrir({ [ATUALIZAR]: { status: 200, corpo: { ok: false, mensagem: "Lançamento, conta ou categoria indisponível (teste)." } } })
    editar("l1")
    const f = within(await screen.findByRole("form", { name: "Editar lançamento" }))
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(await f.findByRole("alert")).toHaveTextContent("indisponível (teste)")
    expect(lidos.filter((c) => c.endsWith("/tabelas"))).toHaveLength(1)
  })

  it("linha da fatura do cartão não abre formulário: aponta para a aba Cartão", async () => {
    const { posts } = await abrir({}, { ...tabelasSintetica, linhas: [...tabelasSintetica.linhas, linhaCartao] })
    editar("l5")
    expect(await screen.findByText(/a edição dele fica na aba Cartão de Crédito/)).toBeInTheDocument()
    expect(screen.queryByRole("form", { name: "Editar lançamento" })).toBeNull()
    expect(posts).toEqual([])
  })

  it("categoria pelo id da linha; nome repetido sem id não escolhe ninguém", () => {
    const cats = [{ id: "c-o1", nome: "Outros" }, { id: "c-o2", nome: "Outros" }, { id: "c-alu", nome: "Aluguel" }]
    expect(pelaIdentidade(cats, "c-o2", "Outros")?.id).toBe("c-o2")
    expect(pelaIdentidade(cats, null, "Outros")).toBeUndefined()
    expect(pelaIdentidade(cats, undefined, "Aluguel")?.id).toBe("c-alu")
    expect(pelaIdentidade(cats, "c-sumiu", "Aluguel")).toBeUndefined()
  })

  it("abre com a categoria do id mesmo quando outra categoria tem o mesmo nome", async () => {
    const outros = { ...opcoes, edicao: { ...opcoes.edicao, categorias: [
      ...opcoes.edicao.categorias,
      { id: "c-o1", nome: "Outros", tipo: "income" },
      { id: "c-o2", nome: "Outros", tipo: "expense" },
    ] } }
    const linhas = tabelasSintetica.linhas.map((l) => l.id === "l2"
      ? { ...l, categoria: "Outros", categoria_id: "c-o2", conta_id: "k-b" } : l)
    const api = mockarGravacao({ ...corposTabelas, tabelas: { ...tabelasSintetica, linhas }, opcoes: outros })
    render(<Tabelas ano={2026} mes={12} />)
    await screen.findByTestId("kpi-total-filtrado")
    editar("l2")
    const f = within(await screen.findByRole("form", { name: "Editar lançamento" }))
    expect(f.getByLabelText("Categoria")).toHaveValue("c-o2")
    expect(f.getByLabelText("Conta")).toHaveValue("k-b")
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    await waitFor(() => expect(api.posts).toHaveLength(1))
    expect(api.posts[0].corpo).toMatchObject({ categoria_id: "c-o2", conta_id: "k-b" })
  })

  it("depois de gravar, a conciliação do mês também relê", async () => {
    const { lidos } = await abrir()
    expect(lidos.filter((c) => c.endsWith("/conciliacao"))).toHaveLength(1)
    editar("l1")
    const f = within(await screen.findByRole("form", { name: "Editar lançamento" }))
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    await waitFor(() => expect(lidos.filter((c) => c.endsWith("/conciliacao"))).toHaveLength(2))
  })

  it("Fechar recolhe o formulário", async () => {
    await abrir()
    editar("l1")
    const f = within(await screen.findByRole("form", { name: "Editar lançamento" }))
    fireEvent.click(f.getByRole("button", { name: "Fechar" }))
    expect(screen.queryByRole("form", { name: "Editar lançamento" })).toBeNull()
  })
})
