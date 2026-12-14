import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarGravacao } from "@/test/lancamento"
import { CriarCestaIpca } from "./CriarCestaIpca"
import type { OpcoesCestaIpca } from "./tipos"

afterEach(() => vi.unstubAllGlobals())

const CESTA = "/api/configuracoes/controle-financeiro/ipca-v2/cesta"

const opcoes: OpcoesCestaIpca = {
  grupos: [
    { nome: "Alimentação teste", subitens: [{ codigo: "101", nome: "Item teste A" }, { codigo: "102", nome: "Item teste B" }] },
    { nome: "Outros", subitens: [{ codigo: "201", nome: "Item teste C" }] },
  ],
  n_subitens: 3,
  mensagem_vazia: null,
  tolerancia_soma: 0.001,
  gravacao_desligada: null,
}

async function abrir(o: OpcoesCestaIpca = opcoes, respostas = {}) {
  const aoGravar = vi.fn()
  const api = mockarGravacao({ opcoes: o }, respostas)
  render(<CriarCestaIpca aoGravar={aoGravar} />)
  expect(api.lidos).toEqual([])
  fireEvent.click(screen.getByRole("button", { name: "🧺 Criar nova cesta pessoal" }))
  if (!o.mensagem_vazia) await screen.findByLabelText("Peso de Item teste A")
  return { ...api, aoGravar }
}

const peso = (nome: string, valor: string) =>
  fireEvent.change(screen.getByLabelText(`Peso de ${nome}`), { target: { value: valor } })

describe("Criar cesta do IPCA Pessoal v2", () => {
  it("fechado não busca nada; aberto lê as opções e mostra os grupos com a contagem", async () => {
    const { lidos } = await abrir()
    expect(lidos).toEqual(["/api/configuracoes/controle-financeiro/ipca-v2/opcoes"])
    expect(screen.getByText("Alimentação teste (2 subitens)")).toBeInTheDocument()
    expect(screen.getByText("Outros (1 subitens)")).toBeInTheDocument()
    expect(screen.queryByText(/Soma dos pesos/)).toBeNull()
  })

  it("mostra a soma e avisa que normaliza quando ela foge de 1", async () => {
    await abrir()
    peso("Item teste A", "0.3")
    peso("Item teste C", "0,2")
    expect(screen.getByText("Soma dos pesos informados: 0.5000")).toBeInTheDocument()
    expect(screen.getByText("Os pesos devem somar 1.0 (atual: 0.5000). Serão normalizados ao confirmar.")).toBeInTheDocument()
    peso("Item teste B", "0.5")
    expect(screen.getByText("Soma dos pesos informados: 1.0000")).toBeInTheDocument()
    expect(screen.queryByText(/Serão normalizados/)).toBeNull()
  })

  it("cria com só os pesos > 0, mostra a mensagem, limpa e avisa a tela para reler", async () => {
    const { posts, aoGravar } = await abrir()
    peso("Item teste A", "0.6")
    peso("Item teste B", "0")
    peso("Item teste C", "0.4")
    fireEvent.click(screen.getByRole("button", { name: "Criar cesta e calcular" }))
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: CESTA, corpo: { pesos: { "101": 0.6, "201": 0.4 } } }])
    expect(aoGravar).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText("Peso de Item teste A")).toHaveValue("")
  })

  it("sem peso nenhum ou com peso fora de 0 a 1, não chama a API", async () => {
    const { posts } = await abrir()
    fireEvent.click(screen.getByRole("button", { name: "Criar cesta e calcular" }))
    expect(screen.getByRole("alert")).toHaveTextContent("Selecione pelo menos um subitem com peso > 0.")
    peso("Item teste A", "1.5")
    fireEvent.click(screen.getByRole("button", { name: "Criar cesta e calcular" }))
    expect(screen.getByRole("alert")).toHaveTextContent("Cada peso vai de 0 a 1.")
    expect(posts).toEqual([])
  })

  it("recusa da API aparece como erro e não avisa a tela", async () => {
    const { aoGravar } = await abrir(opcoes, { [CESTA]: { status: 200, corpo: { ok: false, mensagem: "Modo mock ativo: a cesta não é gravada." } } })
    peso("Item teste A", "1")
    fireEvent.click(screen.getByRole("button", { name: "Criar cesta e calcular" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("Modo mock ativo: a cesta não é gravada.")
    expect(aoGravar).not.toHaveBeenCalled()
  })

  it("gravação desligada aparece no topo do formulário", async () => {
    await abrir({ ...opcoes, gravacao_desligada: "Modo mock ativo: a cesta não é gravada." })
    expect(screen.getByRole("status")).toHaveTextContent("Modo mock ativo: a cesta não é gravada.")
  })

  it("catálogo sem subitens mostra a mensagem no lugar do formulário", async () => {
    await abrir({ ...opcoes, grupos: [], n_subitens: 0, mensagem_vazia: "Catálogo sem subitens folha." })
    expect(await screen.findByRole("alert")).toHaveTextContent("Catálogo sem subitens folha.")
    expect(screen.queryByRole("button", { name: "Criar cesta e calcular" })).toBeNull()
  })

  it("enquanto grava, o botão trava e muda o texto", async () => {
    let soltar: (v?: unknown) => void = () => {}
    const espera = new Promise((r) => { soltar = r })
    await abrir(opcoes, { [CESTA]: { status: 200, corpo: { ok: true, mensagem: "ok (teste)" }, espera } })
    peso("Item teste A", "1")
    fireEvent.click(screen.getByRole("button", { name: "Criar cesta e calcular" }))
    expect(await screen.findByRole("button", { name: "Criando…" })).toBeDisabled()
    soltar()
    expect(await screen.findByText("ok (teste)")).toBeInTheDocument()
  })
})
