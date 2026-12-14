import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { extratosSintetica, opcoesExtratoSintetica as opcoes } from "@/test/controle_financeiro"
import { mockarGravacao } from "@/test/lancamento"
import { Extratos } from "./Extratos"
import { MSG_CATEGORIA_PUBLICA, MSG_SEM_MOVIMENTO } from "./RevisarMovimento"

beforeEach(() => { window.location.hash = "#/controle_financeiro?aba=tabelas" })
afterEach(() => vi.unstubAllGlobals())

const EDITAR = "/api/configuracoes/controle-financeiro/extrato/editar"
const CONFIRMAR = "/api/configuracoes/controle-financeiro/extrato/confirmar"

async function abrir(respostas = {}, gets: Record<string, unknown> = {}, aoGravar?: (m: string) => void) {
  const api = mockarGravacao({ extratos: extratosSintetica, opcoes, ...gets }, respostas)
  render(<Extratos aoGravar={aoGravar} />)
  await screen.findByRole("table", { name: "Extratos bancários importados" })
  fireEvent.click(screen.getByText("Revisar um movimento"))
  return api
}

const movimento = () => screen.findByLabelText("Movimento")
const formEditar = async () => within(await screen.findByRole("form", { name: "Editar movimento" }))

describe("revisão de movimento do extrato", () => {
  it("lista só os movimentos com id e abre o primeiro preenchido", async () => {
    await abrir()
    const sel = (await movimento()) as HTMLSelectElement
    expect([...sel.options].map((o) => o.value)).toEqual(["e1", "e2", "e3"])
    const f = await formEditar()
    expect(f.getByLabelText("Descrição")).toHaveValue("PAGAMENTO EXEMPLO 1")
    expect(f.getByLabelText("Direção")).toHaveValue("saida")
    expect(f.getByLabelText("Categoria")).toHaveValue("x-mor")
    expect(f.getByLabelText("Valor (R$)")).toHaveValue(50)
    expect(screen.getByText(MSG_CATEGORIA_PUBLICA)).toBeInTheDocument()
  })

  it("categorias com os rótulos únicos e Pendente primeiro", async () => {
    await abrir()
    const f = await formEditar()
    const opts = [...(f.getByLabelText("Categoria") as HTMLSelectElement).options].map((o) => o.textContent)
    expect(opts).toEqual(["Pendente", "Mercado", "Moradia", "Outros (despesa)", "Outros (receita)"])
  })

  it("movimento confirmado não oferece a confirmação", async () => {
    await abrir()
    await formEditar()
    expect(screen.queryByRole("form", { name: "Confirmar lançamento importado" })).not.toBeInTheDocument()
    expect(screen.getByText(/já está confirmado/)).toBeInTheDocument()
  })

  it("edita com o id, valor positivo e categoria por id; relê a lista e avisa a tela", async () => {
    const aoGravar = vi.fn()
    const { posts, lidos } = await abrir({}, {}, aoGravar)
    const f = await formEditar()
    fireEvent.change(f.getByLabelText("Descrição"), { target: { value: "  PAGAMENTO EDITADO  " } })
    fireEvent.change(f.getByLabelText("Categoria"), { target: { value: "x-out-d" } })
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "55.5" } })
    const antes = lidos.filter((c) => c.endsWith("/extratos")).length
    fireEvent.click(f.getByRole("button", { name: "Salvar movimento" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({ caminho: EDITAR, corpo: {
      id: "e1", descricao: "PAGAMENTO EDITADO", direcao: "saida", valor: 55.5, categoria_id: "x-out-d" } })
    await waitFor(() => expect(lidos.filter((c) => c.endsWith("/extratos")).length).toBe(antes + 1))
    expect(aoGravar).toHaveBeenCalledWith("gravado (teste)")
    expect(await screen.findByText("gravado (teste)")).toBeInTheDocument()
  })

  it("Pendente vai como categoria nula", async () => {
    const { posts } = await abrir()
    const f = await formEditar()
    fireEvent.change(f.getByLabelText("Categoria"), { target: { value: "" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar movimento" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].corpo.categoria_id).toBeNull()
  })

  it("valor zero ou acima do teto não chega à API", async () => {
    const { posts } = await abrir()
    const f = await formEditar()
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "0" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar movimento" }))
    expect(await screen.findByText("Informe um valor maior que zero.")).toBeInTheDocument()
    fireEvent.change(f.getByLabelText("Valor (R$)"), { target: { value: "2000000000" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar movimento" }))
    expect(await screen.findByText(/Valor acima do teto/)).toBeInTheDocument()
    expect(posts).toHaveLength(0)
  })

  it("recusa do banco vira alerta e não relê a lista", async () => {
    const aoGravar = vi.fn()
    const { posts } = await abrir({ [EDITAR]: { status: 200, corpo: { ok: false, mensagem: "Erro: recusado (teste)." } } }, {}, aoGravar)
    const f = await formEditar()
    fireEvent.click(f.getByRole("button", { name: "Salvar movimento" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(await screen.findByRole("alert")).toHaveTextContent("Erro: recusado (teste).")
    expect(aoGravar).not.toHaveBeenCalled()
  })

  it("trocar de movimento recarrega os campos; pendente oferece a confirmação", async () => {
    await abrir()
    fireEvent.change(await movimento(), { target: { value: "e2" } })
    const f = await formEditar()
    expect(f.getByLabelText("Descrição")).toHaveValue("DEPÓSITO EXEMPLO 2")
    expect(f.getByLabelText("Direção")).toHaveValue("entrada")
    expect(f.getByLabelText("Categoria")).toHaveValue("")
    const c = within(screen.getByRole("form", { name: "Confirmar lançamento importado" }))
    expect(c.getByLabelText("Salvar regra para próximas importações")).toBeChecked()
    expect(c.getByLabelText("Palavra-chave")).toHaveValue("DEPÓSITO EXEMPLO 2")
  })

  it("enquanto a edição grava, a confirmação do mesmo movimento fica travada", async () => {
    let soltar = () => {}
    const espera = new Promise<void>((r) => { soltar = r })
    const { posts } = await abrir({ [EDITAR]: { status: 200, corpo: { ok: true, mensagem: "gravado (teste)" }, espera } })
    fireEvent.change(await movimento(), { target: { value: "e2" } })
    const f = await formEditar()
    const c = within(screen.getByRole("form", { name: "Confirmar lançamento importado" }))
    fireEvent.change(c.getByLabelText("Categoria real"), { target: { value: "x-out-r" } })
    fireEvent.click(f.getByRole("button", { name: "Salvar movimento" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    const botao = c.getByRole("button", { name: "Confirmar lançamento importado" })
    expect(botao).toBeDisabled()
    expect(screen.getByLabelText("Movimento")).toBeDisabled()
    fireEvent.submit(screen.getByRole("form", { name: "Confirmar lançamento importado" }))
    soltar()
    await waitFor(() => expect(screen.getByLabelText("Movimento")).not.toBeDisabled())
    expect(posts.map((p) => p.caminho)).toEqual([EDITAR])
  })

  it("confirmação exige categoria e manda regra e palavra-chave", async () => {
    const { posts } = await abrir()
    fireEvent.change(await movimento(), { target: { value: "e2" } })
    const c = within(await screen.findByRole("form", { name: "Confirmar lançamento importado" }))
    fireEvent.click(c.getByRole("button", { name: "Confirmar lançamento importado" }))
    expect(await screen.findByText("Escolha a categoria real.")).toBeInTheDocument()
    expect(posts).toHaveLength(0)
    fireEvent.change(c.getByLabelText("Categoria real"), { target: { value: "x-out-r" } })
    fireEvent.change(c.getByLabelText("Palavra-chave"), { target: { value: " DEPOSITO " } })
    fireEvent.click(c.getByRole("button", { name: "Confirmar lançamento importado" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0]).toEqual({ caminho: CONFIRMAR, corpo: {
      id: "e2", categoria_id: "x-out-r", salvar_regra: true, palavra_chave: "DEPOSITO" } })
  })

  it("sem salvar regra, a palavra-chave fica travada", async () => {
    const { posts } = await abrir()
    fireEvent.change(await movimento(), { target: { value: "e2" } })
    const c = within(await screen.findByRole("form", { name: "Confirmar lançamento importado" }))
    fireEvent.click(c.getByLabelText("Salvar regra para próximas importações"))
    expect(c.getByLabelText("Palavra-chave")).toBeDisabled()
    fireEvent.change(c.getByLabelText("Categoria real"), { target: { value: "x-mer" } })
    fireEvent.click(c.getByRole("button", { name: "Confirmar lançamento importado" }))
    await waitFor(() => expect(posts).toHaveLength(1))
    expect(posts[0].corpo.salvar_regra).toBe(false)
  })

  it("edição indisponível mostra o aviso da API", async () => {
    await abrir({}, { opcoes: { ...opcoes, disponivel: false, aviso: "A edição não está disponível no momento.", categorias: [] } })
    expect(await screen.findByText("A edição não está disponível no momento.")).toBeInTheDocument()
    expect(screen.queryByRole("form")).not.toBeInTheDocument()
  })

  it("lista sem ids: nada a revisar", async () => {
    const semId = { ...extratosSintetica, linhas: extratosSintetica.linhas.map((l) => ({ ...l, id: null })) }
    await abrir({}, { extratos: semId })
    expect(await screen.findByText(MSG_SEM_MOVIMENTO)).toBeInTheDocument()
  })
})
