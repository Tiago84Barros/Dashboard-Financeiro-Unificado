import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { type Post, mockarGravacao } from "@/test/gravacao"
import { ExtratoCnpj } from "./ExtratoCnpj"
import type { CnpjTela, ConciliacaoCnpj, ConferenciaCnpj, PreviaCnpj } from "./tipos"

// Tudo sintético (repositório público): banco, contrapartes e valores inventados.
const tela: CnpjTela = { extensoes: ["ofx"], mock: false, aviso_mock: null, tamanho_maximo: 5 * 1024 * 1024 }

const previa = (extra: Partial<PreviaCnpj> = {}): PreviaCnpj => ({
  arquivo: "extrato_teste.ofx", formato: "OFX", banco: "Banco Teste", conta: "0001",
  movimentos: 3, periodo_inicio: "2026-05-01", periodo_fim: "2026-05-10", avisos: [], ja_importados: 1,
  linhas: [
    { indice: 1, data: "2026-05-04", descricao: "EMPRESA TESTE", valor: 1500, categoria: "Receita de serviços" },
    { indice: 2, data: "2026-05-05", descricao: "LOJA TESTE", valor: -80, categoria: "Sem categoria" },
  ],
  categorias: ["Sem categoria", "Receita de serviços", "Despesas gerais"],
  tem_saldo: true, pode_importar: true, ...extra,
})

const comparada: ConferenciaCnpj = {
  tipo: "comparada", data: "2026-05-10", saldo_banco: 2420, saldo_app: 2420, diferenca: 0, fecha: true,
}

const conciliacao = (extra: Partial<ConciliacaoCnpj> = {}): ConciliacaoCnpj => ({
  ok: true, assinatura: "a".repeat(32),
  vinculos: [{
    indice: 1, data_movimento: "2026-05-04", descricao_movimento: "EMPRESA TESTE", valor_movimento: 1500,
    previsto: true, data: "2026-05-03", descricao: "Nota EMPRESA TESTE", forca: "par forte", marcado: true,
  }],
  conferencia: comparada, ...extra,
})

const BASE = "/api/configuracoes/importacao/cnpj"
const OFX = "OFXHEADER:100 sintetico"

type Respostas = Partial<Record<"previa" | "conciliacao" | "importar", { status?: number; corpo: unknown }>>

function mockar(respostas: Respostas = {}, leitura: CnpjTela = tela) {
  return mockarGravacao({ cnpj: leitura }, (caminho) => {
    const nome = caminho.split("/").pop() as keyof Respostas
    const padrao = { previa: { corpo: previa() }, conciliacao: { corpo: conciliacao() },
                     importar: { corpo: { ok: true, mensagem: "2 movimento(s) importado(s)." } } }
    return respostas[nome] ?? padrao[nome] ?? { status: 404, corpo: { detail: "sem mock" } }
  })
}

const ROTULO = "Extrato da conta da empresa (OFX)"

function escolherArquivo(nome = "extrato_teste.ofx", conteudo = OFX) {
  const arquivo = new File([conteudo], nome, { type: "application/x-ofx" })
  fireEvent.change(screen.getByLabelText(ROTULO), { target: { files: [arquivo] } })
}

const postsPara = (api: { posts: Post[] }, nome: string) =>
  api.posts.filter((p) => p.caminho === `${BASE}/${nome}`)

async function abrirPrevia(api: { posts: Post[] }) {
  render(<ExtratoCnpj />)
  await screen.findByLabelText(ROTULO)
  escolherArquivo()
  await screen.findByTestId("cnpj-previa")
  await waitFor(() => expect(postsPara(api, "conciliacao")).toHaveLength(1))
  await screen.findByTestId("cnpj-conciliacao")
}

afterEach(() => vi.unstubAllGlobals())

describe("Extrato da empresa (CNPJ)", () => {
  it("antes do arquivo mostra o campo, a dica do Cora e o recado; não grava nada", async () => {
    const api = mockar()
    render(<ExtratoCnpj />)
    expect(await screen.findByText("Selecione o arquivo para ver a prévia antes de gravar.")).toBeInTheDocument()
    expect(screen.getByLabelText(ROTULO)).toHaveAttribute("accept", ".ofx")
    expect(screen.getByText("No Cora: Extrato › Exportar › OFX.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Importar extrato" })).not.toBeInTheDocument()
    expect(api.gets).toEqual([BASE])
    expect(api.posts).toEqual([])
  })

  it("modo mock mostra o aviso e não deixa importar", async () => {
    const aviso = "A gravação está desabilitada neste ambiente; a prévia continua disponível."
    mockar({ previa: { corpo: previa({ pode_importar: false }) } }, { ...tela, mock: true, aviso_mock: aviso })
    render(<ExtratoCnpj />)
    expect(await screen.findByText(aviso)).toBeInTheDocument()
    escolherArquivo()
    await screen.findByTestId("cnpj-conciliacao")
    expect(screen.getByRole("button", { name: "Importar extrato" })).toBeDisabled()
  })

  it("arquivo acima do limite não vai à API", async () => {
    const api = mockar({}, { ...tela, tamanho_maximo: 4 })
    render(<ExtratoCnpj />)
    await screen.findByLabelText(ROTULO)
    escolherArquivo()
    expect(await screen.findByText(/O arquivo passa do limite de/)).toBeInTheDocument()
    expect(api.posts).toEqual([])
  })

  it("prévia: resumo do arquivo, já importados, categorias, par e conferência que fecha", async () => {
    const api = mockar()
    await abrirPrevia(api)
    expect(postsPara(api, "previa")[0].corpo).toEqual({ nome: "extrato_teste.ofx", conteudo: btoa(OFX) })
    expect(screen.getByText(/OFX · Banco Teste · conta 0001 · 3 movimento\(s\) de 01\/05\/2026 a 10\/05\/2026/))
      .toBeInTheDocument()
    expect(screen.getByText("1 movimento(s) deste arquivo já foram importados e serão ignorados.")).toBeInTheDocument()
    expect(screen.getByRole("table", { name: "Movimentos novos do extrato da empresa" })).toBeInTheDocument()
    expect(screen.getByLabelText("Categoria da linha 1")).toHaveValue("Receita de serviços")
    expect(screen.getByLabelText("Categoria da linha 2")).toHaveValue("Sem categoria")
    const caixa = screen.getByRole("checkbox", { name: /EMPRESA TESTE/ })
    expect(caixa).toBeChecked()
    expect(caixa.closest("label")?.textContent).toContain("previsto, vence")
    expect(postsPara(api, "conciliacao")[0].corpo).toEqual({ nome: "extrato_teste.ofx", conteudo: btoa(OFX), desmarcar: [] })
    expect(screen.getByTestId("kpi-cnpj-conf-banco").textContent).toContain("2.420,00")
    expect(screen.getByText("O saldo do app fecha com o do banco.")).toBeInTheDocument()
    expect(screen.getByText(/1 movimento\(s\) sem categoria entram no caixa/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Importar extrato" })).toBeEnabled()
  })

  it("trocar a categoria não pede outra conciliação e some do aviso de pendentes", async () => {
    const api = mockar()
    await abrirPrevia(api)
    fireEvent.change(screen.getByLabelText("Categoria da linha 2"), { target: { value: "Despesas gerais" } })
    await new Promise((r) => setTimeout(r, 400))
    expect(postsPara(api, "conciliacao")).toHaveLength(1)
    expect(screen.queryByText(/sem categoria entram no caixa/)).not.toBeInTheDocument()
  })

  it("desmarcar o par manda `desmarcar` e importa com os pares que a API marcou", async () => {
    let concs = 0
    const api = mockarGravacao({ cnpj: tela }, (caminho) => {
      if (caminho.endsWith("/previa")) return { corpo: previa() }
      if (caminho.endsWith("/conciliacao")) {
        concs += 1
        const base = conciliacao()
        return { corpo: { ...base, vinculos: base.vinculos.map((v) => ({ ...v, marcado: concs === 1 })) } }
      }
      return { corpo: { ok: true, mensagem: "Importado." } }
    })
    await abrirPrevia(api)
    const caixa = screen.getByRole("checkbox", { name: /EMPRESA TESTE/ })
    fireEvent.click(caixa)
    expect(caixa).not.toBeChecked()
    await waitFor(() => expect(postsPara(api, "conciliacao")).toHaveLength(2))
    expect(postsPara(api, "conciliacao")[1].corpo.desmarcar).toEqual([1])
    const botao = screen.getByRole("button", { name: "Importar extrato" })
    await waitFor(() => expect(botao).toBeEnabled())
    fireEvent.click(botao)
    await waitFor(() => expect(postsPara(api, "importar")).toHaveLength(1))
    expect(postsPara(api, "importar")[0].corpo).toMatchObject({ vincular: [] })
  })

  it("importar manda as categorias escolhidas, os pares e a assinatura; depois relê e limpa", async () => {
    const api = mockar()
    await abrirPrevia(api)
    fireEvent.change(screen.getByLabelText("Categoria da linha 2"), { target: { value: "Despesas gerais" } })
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    expect(await screen.findByText("2 movimento(s) importado(s).")).toBeInTheDocument()
    expect(postsPara(api, "importar")[0].corpo).toEqual({
      nome: "extrato_teste.ofx", conteudo: btoa(OFX),
      categorias: [{ indice: 1, categoria: "Receita de serviços" }, { indice: 2, categoria: "Despesas gerais" }],
      vincular: [1], assinatura: "a".repeat(32),
    })
    await waitFor(() => expect(api.gets).toEqual([BASE, BASE]))
    expect(screen.queryByTestId("cnpj-previa")).not.toBeInTheDocument()
  })

  it("importação recusada mostra a mensagem e mantém a prévia", async () => {
    const api = mockar({ importar: { corpo: { ok: false, mensagem: "Banco indisponível." } } })
    await abrirPrevia(api)
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    expect(await screen.findByText("Banco indisponível.")).toBeInTheDocument()
    expect(screen.getByTestId("cnpj-previa")).toBeInTheDocument()
  })

  it("pares que mudaram: a API recusa, a tela refaz a conciliação e importa com a nova assinatura", async () => {
    const recado = "Os lançamentos mudaram desde a conferência. Confira os pares de novo."
    let concs = 0
    let imports = 0
    const api = mockarGravacao({ cnpj: tela }, (caminho) => {
      if (caminho.endsWith("/previa")) return { corpo: previa() }
      if (caminho.endsWith("/conciliacao")) {
        concs += 1
        return { corpo: conciliacao({ assinatura: (concs === 1 ? "a" : "b").repeat(32) }) }
      }
      imports += 1
      return imports === 1 ? { status: 422, corpo: { detail: recado } } : { corpo: { ok: true, mensagem: "Importado." } }
    })
    await abrirPrevia(api)
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    expect(await screen.findByText(recado)).toBeInTheDocument()
    await waitFor(() => expect(postsPara(api, "conciliacao")).toHaveLength(2))
    const botao = screen.getByRole("button", { name: "Importar extrato" })
    await waitFor(() => expect(botao).toBeEnabled())
    fireEvent.click(botao)
    expect(await screen.findByText("Importado.")).toBeInTheDocument()
    expect(postsPara(api, "importar")[1].corpo.assinatura).toBe("b".repeat(32))
  })

  it.each([
    [{ ...comparada, saldo_app: 2400, diferenca: 20, fecha: false }, /Diferença de R\$\s20,00: falta ou sobra lançamento até 10\/05\/2026/],
    [{ ...comparada, tipo: "primeiro" as const, saldo_app: null, diferenca: null, fecha: null },
     /Primeiro extrato com saldo: R\$\s2\.420,00 em 10\/05\/2026/],
    [{ tipo: "sem_saldo" as const, data: null, saldo_banco: null, saldo_app: null, diferenca: null, fecha: null },
     /O arquivo não trouxe saldo final/],
  ])("conferência %#", async (conf, texto) => {
    const api = mockar({ conciliacao: { corpo: conciliacao({ conferencia: conf }) } })
    await abrirPrevia(api)
    expect(screen.getByText(texto)).toBeInTheDocument()
    expect(screen.queryByText("O saldo do app fecha com o do banco.")).not.toBeInTheDocument()
  })

  it("sem movimento novo e com saldo: só o botão de gravar o saldo", async () => {
    const api = mockar({ previa: { corpo: previa({ linhas: [], ja_importados: 3 }) },
                         conciliacao: { corpo: conciliacao({ vinculos: [] }) } })
    await abrirPrevia(api)
    expect(screen.getByText("Nenhum movimento novo neste arquivo.")).toBeInTheDocument()
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Gravar o saldo do extrato" }))
    await waitFor(() => expect(postsPara(api, "importar")).toHaveLength(1))
    expect(postsPara(api, "importar")[0].corpo).toMatchObject({ categorias: [], vincular: [] })
  })

  it("conciliação indisponível avisa e importa sem pares e sem assinatura", async () => {
    const api = mockar({ conciliacao: { corpo: conciliacao({ ok: false, vinculos: [] }) } })
    await abrirPrevia(api)
    expect(screen.getByText(/Não foi possível procurar os pares/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    await waitFor(() => expect(postsPara(api, "importar")).toHaveLength(1))
    expect(postsPara(api, "importar")[0].corpo).toMatchObject({ vincular: [], assinatura: null })
  })

  it("avisos da leitura aparecem como recado", async () => {
    const api = mockar({ previa: { corpo: previa({ avisos: ["Linha 7 ignorada: data inválida."] }) } })
    await abrirPrevia(api)
    expect(screen.getByText("Linha 7 ignorada: data inválida.")).toBeInTheDocument()
  })
})
