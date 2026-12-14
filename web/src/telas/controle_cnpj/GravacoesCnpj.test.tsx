import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import {
  balancoFixture, baseFixture, dreFixture, impostosFixture, lancamentosFixture, opcoesFixture,
  previstosFixture, visaoGeralFixture,
} from "@/test/cnpj"
import { mockarGravacao } from "@/test/lancamento"
import { TelaControleCnpj } from "./Tela"

const P = "/api/configuracoes/controle-cnpj"
const gets = {
  base: baseFixture, "visao-geral": visaoGeralFixture, lancamentos: lancamentosFixture,
  previstos: previstosFixture, dre: dreFixture, balanco: balancoFixture, impostos: impostosFixture,
  opcoes: opcoesFixture,
}
const naAba = (aba: string) => { window.location.hash = `#/controle_cnpj?aba=${aba}` }
const lidas = (lidos: string[], nome: string) => lidos.filter((c) => c.endsWith(`/${nome}`)).length
const abrir = (titulo: RegExp) => fireEvent.click(screen.getByRole("button", { name: titulo }))

beforeEach(() => { window.location.hash = "#/controle_cnpj" })
afterEach(() => vi.unstubAllGlobals())

describe("Controle CNPJ — gravações", () => {
  it("Classificar manda os ids como texto, só os escolhidos, e relê a tela inteira", async () => {
    naAba("lancamentos")
    const { posts, lidos } = mockarGravacao(gets, {
      [`${P}/lancamento/classificar`]: { status: 200, corpo: { ok: true, mensagem: "Categorias salvas." } },
    })
    render(<TelaControleCnpj />)
    const linha = await screen.findByTestId("pendente-2")
    fireEvent.change(within(linha).getByRole("combobox"), { target: { value: "aluguel" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar categorias" }))
    expect(await screen.findByText("Categorias salvas.")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: `${P}/lancamento/classificar`, corpo: { escolhas: [{ id: "2", categoria: "aluguel" }] } }])
    await waitFor(() => expect(lidas(lidos, "base")).toBe(2))
    await waitFor(() => expect(lidas(lidos, "lancamentos")).toBe(2))
  })

  it("Classificar sem escolher nada avisa e não grava", async () => {
    naAba("lancamentos")
    const { posts } = mockarGravacao(gets)
    render(<TelaControleCnpj />)
    await screen.findByTestId("pendente-2")
    fireEvent.click(screen.getByRole("button", { name: "Salvar categorias" }))
    expect(await screen.findByText("Escolha a categoria de pelo menos um lançamento.")).toBeInTheDocument()
    expect(posts).toEqual([])
  })

  it("gravação parcial (gravou) mostra o erro e também relê", async () => {
    naAba("lancamentos")
    const { lidos } = mockarGravacao(gets, {
      [`${P}/lancamento/classificar`]: {
        status: 200, corpo: { ok: false, gravou: true, mensagem: "1 de 2 categorias salvas; tente de novo as demais." },
      },
    })
    render(<TelaControleCnpj />)
    const linha = await screen.findByTestId("pendente-2")
    fireEvent.change(within(linha).getByRole("combobox"), { target: { value: "aluguel" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar categorias" }))
    expect(await screen.findByRole("alert")).toHaveTextContent("1 de 2 categorias salvas")
    await waitFor(() => expect(lidas(lidos, "base")).toBe(2))
  })

  it("recusa do banco vira recado de erro e não relê", async () => {
    naAba("lancamentos")
    const { lidos } = mockarGravacao(gets, {
      [`${P}/lancamento/excluir`]: { status: 200, corpo: { ok: false, mensagem: "Não foi possível gravar agora." } },
    })
    render(<TelaControleCnpj />)
    await screen.findByTestId("pendente-2")
    abrir(/Excluir lançamento manual/)
    const excluir = screen.getByRole("button", { name: "Excluir" })
    expect(excluir).toBeDisabled()
    fireEvent.click(screen.getByLabelText("Confirmo: excluir este lançamento"))
    fireEvent.click(excluir)
    expect(await screen.findByText("Não foi possível gravar agora.")).toBeInTheDocument()
    expect(lidas(lidos, "base")).toBe(1)
  })

  it("categoria em uso não tem botão de excluir", async () => {
    naAba("lancamentos")
    mockarGravacao({ ...gets, opcoes: { ...opcoesFixture, proprias: [{ ...opcoesFixture.proprias[0], usos: 3 }] } })
    render(<TelaControleCnpj />)
    await screen.findByTestId("pendente-2")
    abrir(/Categorias da empresa/)
    expect(screen.getByText(/Só categoria sem lançamento/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Excluir" })).toBeNull()
  })

  it("Dar baixa lista todos os previstos, até os além dos 90 dias, e manda o valor digitado", async () => {
    naAba("previstos")
    const { posts } = mockarGravacao(gets, {
      [`${P}/previsto/baixa`]: { status: 200, corpo: { ok: true, mensagem: "Baixa feita." } },
    })
    render(<TelaControleCnpj />)
    const previsto = await screen.findByRole("combobox", { name: "Previsto" })
    expect(within(previsto).getAllByRole("option")).toHaveLength(3)
    fireEvent.change(previsto, { target: { value: "12" } })
    expect(screen.getByLabelText("Valor pago (R$)")).toHaveValue("250,50")
    fireEvent.change(screen.getByLabelText("Valor pago (R$)"), { target: { value: "260" } })
    fireEvent.click(screen.getByRole("button", { name: "Dar baixa" }))
    expect(await screen.findByText("Baixa feita.")).toBeInTheDocument()
    expect(posts).toEqual([{
      caminho: `${P}/previsto/baixa`, corpo: { id: "12", data_pagamento: "2026-12-14", valor_pago: 260 },
    }])
  })

  it("Excluir previsto só com a confirmação, e manda confirmar: true", async () => {
    naAba("previstos")
    const { posts } = mockarGravacao(gets)
    render(<TelaControleCnpj />)
    await screen.findByRole("combobox", { name: "Previsto" })
    const excluir = screen.getByRole("button", { name: "Excluir previsto" })
    expect(excluir).toBeDisabled()
    fireEvent.click(screen.getByLabelText("Confirmo: excluir este previsto"))
    fireEvent.click(excluir)
    await waitFor(() => expect(posts).toEqual([{ caminho: `${P}/previsto/excluir`, corpo: { id: "10", confirmar: true } }]))
  })

  it("sem previsto, a nova conta abre sozinha e já vem como previsto", async () => {
    naAba("previstos")
    const { posts } = mockarGravacao({ ...gets, previstos: { ...previstosFixture, vazio: true, linhas: [], para_baixa: [] } })
    render(<TelaControleCnpj />)
    const valor = await screen.findByLabelText("Valor (R$)")
    expect(screen.queryByRole("combobox", { name: "Previsto" })).toBeNull()
    fireEvent.change(valor, { target: { value: "150,25" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar lançamento" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({
      caminho: `${P}/lancamento/criar`,
      corpo: {
        tipo: "saida", data: "2026-12-14", valor: 150.25, descricao: "", categoria: "receita_servicos",
        situacao: "previsto", repeticoes: 1,
      },
    })
  })

  it("Dados da empresa: aberto sem CNPJ, grava e relê o cabeçalho", async () => {
    naAba("impostos")
    const { posts, lidos } = mockarGravacao(gets, {
      [`${P}/empresa/salvar`]: { status: 200, corpo: { ok: true, mensagem: "Dados da empresa salvos." } },
    })
    render(<TelaControleCnpj />)
    const cnpj = await screen.findByLabelText("CNPJ")
    const fake = "0".repeat(12) + "91"
    fireEvent.change(cnpj, { target: { value: fake } })
    fireEvent.change(screen.getByLabelText("Anexo do Simples Nacional"), { target: { value: "V" } })
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Dados da empresa salvos.")).toBeInTheDocument()
    expect(posts).toEqual([{
      caminho: `${P}/empresa/salvar`, corpo: { cnpj: fake, razao_social: "Empresa Exemplo Ltda", anexo: "V" },
    }])
    await waitFor(() => expect(lidas(lidos, "base")).toBe(2))
  })

  it("Dados da empresa: com CNPJ cadastrado, começa fechado", async () => {
    naAba("impostos")
    mockarGravacao({ ...gets, opcoes: { ...opcoesFixture, empresa: { ...opcoesFixture.empresa, cnpj: "0".repeat(12) + "91" } } })
    render(<TelaControleCnpj />)
    expect(await screen.findByRole("button", { name: /Dados da empresa/ })).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByLabelText("CNPJ")).toBeNull()
  })

  it("erro HTTP da API vira recado, sem reler", async () => {
    naAba("impostos")
    const { lidos } = mockarGravacao(gets, {
      [`${P}/empresa/salvar`]: { status: 422, corpo: { detail: "CNPJ inválido." } },
    })
    render(<TelaControleCnpj />)
    await screen.findByLabelText("CNPJ")
    fireEvent.click(screen.getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText(/CNPJ inválido/)).toBeInTheDocument()
    expect(lidas(lidos, "base")).toBe(1)
  })
})
