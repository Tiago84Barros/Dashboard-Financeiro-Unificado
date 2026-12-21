import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarGravacao } from "@/test/lancamento"
import { CriarCestaIpca } from "./CriarCestaIpca"
import type { GruposCestaIpca } from "./tipos"

afterEach(() => vi.unstubAllGlobals())

const CESTA = "/api/configuracoes/controle-financeiro/ipca-v2/cesta-grupos"

const grupos: GruposCestaIpca = {
  grupos: [
    { nome: "Alimentação teste", gasto: 600, peso: 0.6 },
    { nome: "Transportes teste", gasto: 400, peso: 0.4 },
    { nome: "Educação teste", gasto: 0, peso: 0 },
  ],
  total: 1000,
  janela: { inicio: "2025-12-01", fim: "2026-12-01" },
  fora: [{ categoria: "Pagamento de Cartão", motivo: "paga fatura já contada", total: 500 }],
  gravacao_desligada: null,
}

async function abrir(g: GruposCestaIpca = grupos, respostas = {}) {
  const aoGravar = vi.fn()
  const api = mockarGravacao({ grupos: g }, respostas)
  render(<CriarCestaIpca aoGravar={aoGravar} />)
  expect(api.lidos).toEqual([])
  fireEvent.click(screen.getByRole("button", { name: "🧺 Criar nova cesta pessoal" }))
  await screen.findByLabelText("Alimentação teste")
  return { ...api, aoGravar }
}

const marcar = (nome: string) => fireEvent.click(screen.getByLabelText(nome))
const criar = () => fireEvent.click(screen.getByRole("button", { name: "Criar cesta e calcular" }))

describe("Criar cesta do IPCA Pessoal v2 por grupos", () => {
  it("fechado não busca nada; aberto mostra cada grupo com gasto e peso reais", async () => {
    const { lidos } = await abrir()
    expect(lidos).toEqual(["/api/configuracoes/controle-financeiro/ipca-v2/grupos"])
    expect(screen.getByText(/60,0% do gasto mapeado/)).toBeInTheDocument()
    expect(screen.getByText("Ficou fora da conta (1)")).toBeInTheDocument()
  })

  it("cria só com os grupos marcados, avisa a tela e limpa as marcas", async () => {
    const { posts, aoGravar } = await abrir()
    marcar("Alimentação teste")
    marcar("Transportes teste")
    criar()
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: CESTA, corpo: { grupos: ["Alimentação teste", "Transportes teste"] } }])
    expect(aoGravar).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText("Alimentação teste")).not.toBeChecked()
  })

  it("sem grupo marcado, ou só grupo sem gasto, não chama a API", async () => {
    const { posts } = await abrir()
    criar()
    expect(screen.getByRole("alert")).toHaveTextContent("Marque pelo menos um grupo.")
    marcar("Educação teste")
    criar()
    expect(screen.getByRole("alert")).toHaveTextContent("Os grupos marcados não têm gasto no período.")
    expect(posts).toEqual([])
  })

  it("recusa da API aparece como erro e não avisa a tela", async () => {
    const { aoGravar } = await abrir(grupos, { [CESTA]: { status: 200, corpo: { ok: false, mensagem: "Modo mock ativo: a cesta não é gravada." } } })
    marcar("Alimentação teste")
    criar()
    expect(await screen.findByRole("alert")).toHaveTextContent("Modo mock ativo: a cesta não é gravada.")
    expect(aoGravar).not.toHaveBeenCalled()
  })

  it("gravação desligada aparece no topo do formulário", async () => {
    await abrir({ ...grupos, gravacao_desligada: "Modo mock ativo: a cesta não é gravada." })
    expect(screen.getByRole("status")).toHaveTextContent("Modo mock ativo: a cesta não é gravada.")
  })

  it("enquanto grava, o botão trava e muda o texto", async () => {
    let soltar: (v?: unknown) => void = () => {}
    const espera = new Promise((r) => { soltar = r })
    await abrir(grupos, { [CESTA]: { status: 200, corpo: { ok: true, mensagem: "ok (teste)" }, espera } })
    marcar("Alimentação teste")
    criar()
    expect(await screen.findByRole("button", { name: "Criando…" })).toBeDisabled()
    soltar()
    expect(await screen.findByText("ok (teste)")).toBeInTheDocument()
  })
})
