import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cartaoSintetica, opcoesCartaoSintetica as opcoes } from "@/test/controle_financeiro"
import { mockarGravacao } from "@/test/lancamento"
import { Cartao } from "./Cartao"
import { MSG_ESCOLHA_CATEGORIA, MSG_SEM_LANCAMENTO_CARTAO } from "./CartaoEdicao"
import type { Cartao as Dados } from "./tipos"

// jsdom não mede layout: o ResponsiveContainer vira um contêiner de tamanho fixo.
vi.mock("recharts", async (original) => {
  const { comContainerFixo } = await import("@/test/recharts")
  return comContainerFixo(await original<typeof import("recharts")>())
})

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=cartao_credito" })
afterEach(() => vi.unstubAllGlobals())

const EDITAR = "/api/configuracoes/controle-financeiro/cartao/editar"
const CATEGORIZAR = "/api/configuracoes/controle-financeiro/cartao/categorizar"
const A_REVISAR = [
  { id: 31, compra: "2026-12-01", descricao: "LOJA TESTE", valor: 120 },
  { id: 32, compra: null, descricao: "MERCADO TESTE", valor: 45.5 },
  { id: null, compra: null, descricao: "SEM ID", valor: 1 },
]
const com = (resto: Partial<Dados>): Dados => ({ ...cartaoSintetica, ...resto })

async function abrir(dados: Dados = cartaoSintetica, respostas = {}, gets: Record<string, unknown> = {}) {
  const api = mockarGravacao({ cartao: dados, opcoes, ...gets }, respostas)
  render(<Cartao ano={2026} mes={12} />)
  await screen.findByText("Cartão de Crédito")
  return api
}

const formEditar = async () => within(await screen.findByRole("form", { name: "Editar lançamento do cartão" }))
const formCategorizar = async () => within(await screen.findByRole("form", { name: "Categorizar lançamentos" }))
const buscasDaAba = (lidos: string[]) => lidos.filter((c) => c.endsWith("/cartao")).length

describe("editar lançamento da fatura", () => {
  it("lista os lançamentos com id e abre o primeiro com os campos gravados", async () => {
    await abrir()
    const sel = (await screen.findByLabelText("Lançamento")) as HTMLSelectElement
    expect([...sel.options].map((o) => o.value)).toEqual(["11", "12", "13"])
    const f = await formEditar()
    expect(f.getByLabelText("Descrição")).toHaveValue("MERCADO EXEMPLO")
    expect(f.getByLabelText("Valor (R$)")).toHaveValue(200)
    expect(f.getByLabelText("Vencimento")).toHaveValue("2026-12-10")
    expect(f.getByLabelText("Compra")).toHaveValue("2026-11-28")
    expect(f.getByLabelText("Categoria")).toHaveValue("c1")
    expect(f.getByLabelText("Cartão")).toHaveValue("k1")
    expect(f.getByLabelText("Status")).toHaveValue("settled")
  })

  it("grava pelo id, com a magnitude e os ids; relê a aba e mostra o recado", async () => {
    const { posts, lidos } = await abrir()
    const f = await formEditar()
    fireEvent.change(f.getByLabelText("Descrição"), { target: { value: "  MERCADO EDITADO  " } })
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "210.4" } })
    fireEvent.change(f.getByLabelText("Categoria"), { target: { value: "c2" } })
    fireEvent.change(f.getByLabelText("Cartão"), { target: { value: "k2" } })
    fireEvent.change(f.getByLabelText("Status"), { target: { value: "pending" } })
    const antes = buscasDaAba(lidos)
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({ caminho: EDITAR, corpo: {
      id: "11", descricao: "MERCADO EDITADO", valor: 210.4, vencimento: "2026-12-10", compra: "2026-11-28",
      categoria_id: "c2", conta_id: "k2", parcela_atual: 1, parcela_total: 1, status: "pending" } })
    await waitFor(() => expect(buscasDaAba(lidos)).toBe(antes + 1))
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
  })

  it("sem categoria vai nulo; compra vazia vai nula", async () => {
    const { posts } = await abrir()
    const f = await formEditar()
    fireEvent.change(f.getByLabelText("Categoria"), { target: { value: "" } })
    fireEvent.change(f.getByLabelText("Compra"), { target: { value: "" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].corpo.categoria_id).toBeNull()
    expect(posts[0].corpo.compra).toBeNull()
  })

  it("sem vencimento, sem cartão, valor negativo ou parcela incoerente não chegam à API", async () => {
    const { posts } = await abrir()
    const sel = await screen.findByLabelText("Lançamento")
    fireEvent.change(sel, { target: { value: "13" } })
    const f = await formEditar()
    // O lançamento 13 não tem vencimento nem cartão: o editor pede os dois.
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(await f.findByRole("alert")).toHaveTextContent("Informe um valor válido")
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "-5" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(f.getByRole("alert")).toHaveTextContent("Informe um valor válido")
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "30" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(f.getByRole("alert")).toHaveTextContent("O vencimento é obrigatório.")
    fireEvent.change(f.getByLabelText("Vencimento"), { target: { value: "2026-12-10" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(f.getByRole("alert")).toHaveTextContent("Escolha o cartão.")
    fireEvent.change(f.getByLabelText("Cartão"), { target: { value: "k1" } })
    fireEvent.change(f.getByLabelText("Parcela atual"), { target: { value: "11" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(f.getByRole("alert")).toHaveTextContent("A parcela atual não pode passar do total")
    expect(posts).toHaveLength(0)
    fireEvent.change(f.getByLabelText("Parcela atual"), { target: { value: "3" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].corpo).toMatchObject({ id: "13", valor: 30, vencimento: "2026-12-10", conta_id: "k1", parcela_atual: 3, parcela_total: 10 })
  })

  it("valor acima do teto não chega à API", async () => {
    const { posts } = await abrir()
    const f = await formEditar()
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "2000000000" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    expect(await f.findByRole("alert")).toHaveTextContent("Valor acima do teto")
    expect(posts).toHaveLength(0)
  })

  it("recusa da API aparece no editor e a aba não recarrega", async () => {
    const { posts, lidos } = await abrir(cartaoSintetica, { [EDITAR]: { status: 200, corpo: { ok: false, mensagem: "Cartão não encontrado." } } })
    const f = await formEditar()
    const antes = buscasDaAba(lidos)
    fireEvent.click(f.getByRole("button", { name: "Salvar alterações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(await f.findByRole("alert")).toHaveTextContent("Cartão não encontrado.")
    expect(buscasDaAba(lidos)).toBe(antes)
  })

  it("status fora da lista entra como opção (é o atual da linha)", async () => {
    const linhas = cartaoSintetica.lancamentos.linhas.map((l, i) => i === 0 ? { ...l, edicao: { ...l.edicao, status: "posted" } } : l)
    await abrir(com({ lancamentos: { ...cartaoSintetica.lancamentos, linhas } }))
    const f = await formEditar()
    const opts = [...(f.getByLabelText("Status") as HTMLSelectElement).options].map((o) => o.value)
    expect(opts).toEqual(["pending", "settled", "posted"])
    expect(f.getByLabelText("Status")).toHaveValue("posted")
  })

  it("sem cartão cadastrado: mostra o aviso da API e não abre o editor", async () => {
    await abrir(cartaoSintetica, {}, { opcoes: { ...opcoes, cartoes: [], aviso_sem_cartao: "Cadastre um cartão (teste)." } })
    expect(await screen.findByText("Cadastre um cartão (teste).")).toBeInTheDocument()
    expect(screen.queryByRole("form", { name: "Editar lançamento do cartão" })).not.toBeInTheDocument()
  })

  it("sem lançamento com id: diz que nada ali se edita", async () => {
    const linhas = cartaoSintetica.lancamentos.linhas.map((l) => ({ ...l, id: null }))
    await abrir(com({ lancamentos: { ...cartaoSintetica.lancamentos, linhas } }))
    expect(await screen.findByText(MSG_SEM_LANCAMENTO_CARTAO)).toBeInTheDocument()
  })
})

describe("categorizar lançamentos A revisar", () => {
  const dados = com({ a_revisar: 3, a_revisar_linhas: A_REVISAR })

  it("mostra a faixa, as linhas com id e a regra marcada por padrão", async () => {
    await abrir(dados)
    expect(screen.getByText("🏷️ 3 lançamento(s) a categorizar")).toBeInTheDocument()
    const f = await formCategorizar()
    expect(f.getAllByRole("row")).toHaveLength(3)
    expect(f.getByText("LOJA TESTE")).toBeInTheDocument()
    expect(f.queryByText("SEM ID")).not.toBeInTheDocument()
    const cat = f.getByLabelText("Categoria de LOJA TESTE") as HTMLSelectElement
    expect([...cat.options].map((o) => o.textContent)).toEqual(["A revisar", "Casa", "Mercado"])
    expect(cat).toHaveValue("")
    expect(f.getByLabelText("Criar regra para LOJA TESTE")).toBeChecked()
  })

  it("nenhuma categoria escolhida: pede uma e não grava", async () => {
    const { posts } = await abrir(dados)
    const f = await formCategorizar()
    fireEvent.click(f.getByRole("button", { name: "Salvar categorizações" }))
    expect(await f.findByRole("alert")).toHaveTextContent(MSG_ESCOLHA_CATEGORIA)
    expect(posts).toHaveLength(0)
  })

  it("envia só as linhas com categoria, pelo nome, com a escolha da regra; relê a aba", async () => {
    const { posts, lidos } = await abrir(dados)
    const f = await formCategorizar()
    fireEvent.change(f.getByLabelText("Categoria de LOJA TESTE"), { target: { value: "Casa" } })
    fireEvent.change(f.getByLabelText("Categoria de MERCADO TESTE"), { target: { value: "Mercado" } })
    fireEvent.click(f.getByLabelText("Criar regra para MERCADO TESTE"))
    const antes = buscasDaAba(lidos)
    fireEvent.click(f.getByRole("button", { name: "Salvar categorizações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({ caminho: CATEGORIZAR, corpo: { itens: [
      { id: "31", categoria: "Casa", criar_regra: true },
      { id: "32", categoria: "Mercado", criar_regra: false },
    ] } })
    await waitFor(() => expect(buscasDaAba(lidos)).toBe(antes + 1))
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
  })

  it("voltar para A revisar tira a linha do envio", async () => {
    const { posts } = await abrir(dados)
    const f = await formCategorizar()
    fireEvent.change(f.getByLabelText("Categoria de LOJA TESTE"), { target: { value: "Casa" } })
    fireEvent.change(f.getByLabelText("Categoria de MERCADO TESTE"), { target: { value: "Mercado" } })
    fireEvent.change(f.getByLabelText("Categoria de LOJA TESTE"), { target: { value: "" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar categorizações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].corpo).toEqual({ itens: [{ id: "32", categoria: "Mercado", criar_regra: true }] })
  })

  it("falha parcial da API aparece no painel", async () => {
    const { posts } = await abrir(dados, { [CATEGORIZAR]: { status: 200, corpo: { ok: false, mensagem: "1 lançamento(s) categorizado(s). LOJA TESTE: falhou (teste)." } } })
    const f = await formCategorizar()
    fireEvent.change(f.getByLabelText("Categoria de LOJA TESTE"), { target: { value: "Casa" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar categorizações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(await f.findByRole("alert")).toHaveTextContent("falhou (teste)")
  })

  it("falha parcial com `gravou`: relê a aba (o que gravou não volta no envio) e o erro fica visível no topo", async () => {
    const msg = "1 lançamento(s) categorizado(s). Não foi possível categorizar alguns lançamentos."
    const { posts, lidos } = await abrir(dados, { [CATEGORIZAR]: { status: 200, corpo: { ok: false, gravou: true, mensagem: msg } } })
    const f = await formCategorizar()
    fireEvent.change(f.getByLabelText("Categoria de LOJA TESTE"), { target: { value: "Casa" } })
    const antes = buscasDaAba(lidos)
    fireEvent.click(f.getByRole("button", { name: "Salvar categorizações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    await waitFor(() => expect(buscasDaAba(lidos)).toBe(antes + 1))
    const alerta = await screen.findByText(msg)
    expect(alerta).toHaveAttribute("role", "alert")
    expect(alerta.getAttribute("style")).toContain("var(--cor-negativo)")
  })

  it("enquanto categoriza, a edição da fatura fica travada (os dois podem gravar o mesmo lançamento)", async () => {
    let soltar: (v?: unknown) => void = () => {}
    const espera = new Promise((r) => { soltar = r })
    const { posts } = await abrir(dados, { [CATEGORIZAR]: { status: 200, corpo: { ok: true, mensagem: "gravado (teste)" }, espera } })
    const c = await formCategorizar()
    const e = await formEditar()
    fireEvent.change(c.getByLabelText("Categoria de LOJA TESTE"), { target: { value: "Casa" } })
    fireEvent.click(c.getByRole("button", { name: "Salvar categorizações" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(c.getByRole("button", { name: "Salvando…" })).toBeDisabled()
    expect(e.getByRole("button", { name: "Salvar alterações" })).toBeDisabled()
    expect(screen.getByLabelText("Lançamento")).toBeDisabled()
    fireEvent.submit(screen.getByRole("form", { name: "Editar lançamento do cartão" }))
    soltar()
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
    expect(posts.map((p) => p.caminho)).toEqual([CATEGORIZAR])
  })

  it("sem pendência: nem faixa nem painel", async () => {
    await abrir()
    expect(screen.queryByText(/a categorizar/)).not.toBeInTheDocument()
    expect(screen.queryByRole("form", { name: "Categorizar lançamentos" })).not.toBeInTheDocument()
  })
})
