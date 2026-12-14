import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { opcoesLancamentoSintetica as opcoes } from "@/test/controle_financeiro"
import { mockarGravacao } from "@/test/lancamento"
import { NovoLancamento } from "./NovoLancamento"

afterEach(() => vi.unstubAllGlobals())

const CRIAR = "/api/configuracoes/controle-financeiro/lancamento/criar"

async function abrir(o = opcoes, respostas = {}) {
  const aoGravar = vi.fn()
  const api = mockarGravacao({ opcoes: o }, respostas)
  render(<NovoLancamento ano={2026} mes={12} aoGravar={aoGravar} />)
  expect(api.lidos).toEqual([])
  fireEvent.click(screen.getByRole("button", { name: "➕ Novo lançamento" }))
  await screen.findByLabelText("Categoria")
  return { ...api, aoGravar }
}

describe("Novo lançamento", () => {
  it("fechado não busca nada; aberto lê as opções do mês do topo e mostra conta, avisos e data padrão", async () => {
    const { lidos } = await abrir()
    expect(lidos).toEqual(["/api/configuracoes/controle-financeiro/lancamento/opcoes"])
    expect(screen.getByText(/Conta:/)).toHaveTextContent("Conta: Conta A · Status: Pago")
    expect(screen.getByText(opcoes.aviso_cartao)).toBeInTheDocument()
    expect(screen.getByLabelText("Data")).toHaveValue("2026-12-10")
    expect(screen.getByLabelText("Categoria")).toHaveValue("c-sal")
  })

  it("trocar o tipo troca as categorias e lista as que não têm cadastro", async () => {
    await abrir()
    fireEvent.change(screen.getByLabelText("Tipo"), { target: { value: "saida" } })
    expect(screen.getByLabelText("Categoria")).toHaveValue("c-alu")
    expect(screen.getAllByRole("option", { name: "Mercado" })).toHaveLength(1)
    expect(screen.getByText(/Categorias sem cadastro no banco/)).toHaveTextContent("(Lazer)")
  })

  it("salva com o corpo certo, mostra a mensagem e avisa a tela para reler", async () => {
    const { posts, aoGravar } = await abrir()
    fireEvent.change(screen.getByLabelText("Tipo"), { target: { value: "saida" } })
    fireEvent.change(screen.getByLabelText("Categoria"), { target: { value: "c-mer" } })
    fireEvent.change(screen.getByLabelText("Valor (R$)"), { target: { value: "45.9" } })
    fireEvent.change(screen.getByLabelText(/Descrição/), { target: { value: "  LOJA TESTE  " } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: CRIAR, corpo: {
      tipo: "saida", categoria_id: "c-mer", data: "2026-12-10", valor: 45.9, descricao: "LOJA TESTE" } }])
    expect(aoGravar).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText("Valor (R$)")).toHaveValue(null)
  })

  it("valor vazio ou zero não chega à API", async () => {
    const { posts } = await abrir()
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Informe um valor maior que zero.")
    fireEvent.change(screen.getByLabelText("Valor (R$)"), { target: { value: "0" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    expect(posts).toEqual([])
  })

  it("valor acima do teto é recusado na tela", async () => {
    const { posts } = await abrir({ ...opcoes, valor_maximo: 100 })
    fireEvent.change(screen.getByLabelText("Valor (R$)"), { target: { value: "100.01" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    expect(await screen.findByRole("alert")).toHaveTextContent(/acima do teto/)
    expect(posts).toEqual([])
  })

  it("ok: false da API vira alerta com a mensagem e não relê a tela", async () => {
    const { aoGravar } = await abrir(opcoes, { [CRIAR]: { status: 200, corpo: { ok: false, mensagem: "Erro: conta indisponível (teste)." } } })
    fireEvent.change(screen.getByLabelText("Valor (R$)"), { target: { value: "10" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Erro: conta indisponível (teste).")
    expect(aoGravar).not.toHaveBeenCalled()
  })

  it("erro HTTP (pedido inválido) mostra o detalhe da API", async () => {
    await abrir(opcoes, { [CRIAR]: { status: 422, corpo: { detail: "Informe a categoria." } } })
    fireEvent.change(screen.getByLabelText("Valor (R$)"), { target: { value: "10" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Informe a categoria."))
  })

  it("sem conta de movimentação, avisa e trava o formulário", async () => {
    const { posts } = await abrir({ ...opcoes, conta_padrao: null, aviso_sem_conta: "Cadastre uma conta corrente (teste)." })
    expect(screen.getByRole("alert")).toHaveTextContent("Cadastre uma conta corrente (teste).")
    expect(screen.getByRole("button", { name: "Salvar lançamento" })).toBeDisabled()
    expect(screen.getByLabelText("Valor (R$)")).toBeDisabled()
    expect(posts).toEqual([])
  })
})
