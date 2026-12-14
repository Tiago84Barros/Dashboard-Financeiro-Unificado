import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { type Post, mockarGravacao } from "@/test/gravacao"
import { ExtratoBancario } from "./ExtratoBancario"
import type { ConciliacaoExtrato, ExtratoTela, PreviaExtrato } from "./tipos"

// Tudo sintético (repositório público): banco, conta, lojas e valores inventados.
const tela: ExtratoTela = {
  bancos: ["Banco Teste", "Banco Teste Dois"],
  mock: false,
  aviso_mock: null,
  tamanho_maximo: 5 * 1024 * 1024,
  conferencias: [],
}

const previa = (extra: Partial<PreviaExtrato> = {}): PreviaExtrato => ({
  arquivo: "extrato_teste.pdf",
  linhas: [
    { indice: 0, data: "2026-05-04", tipo_banco: "Pix enviado", descricao: "LOJA TESTE", direcao: "saida",
      categoria: "Mercado", valor: -37.8 },
    { indice: 1, data: "2026-05-05", tipo_banco: "Pix recebido", descricao: "PESSOA TESTE", direcao: "entrada",
      categoria: "Pendente", valor: 500 },
  ],
  erros: [],
  aviso: null,
  resumo: {
    movimentos: 2, entradas: 1, saidas: 1, total_entradas: 500, total_saidas: -37.8,
    classificados: 1, pendentes: 1, periodo_inicio: "2026-05-04", periodo_fim: "2026-05-05",
  },
  categorias: ["Pendente", "Mercado", "Salário"],
  saldo_detectado: { data: "2026-05-06", valor: 2462.2 },
  pode_importar: true,
  ...extra,
})

const conferencia = {
  data_saldo: "2026-05-06", saldo_extrato: 2462.2, saldo_app: 2000, a_lancar: 462.2, saldo_projetado: 2462.2,
  pendente: 0, diferenca: 0, fecha: true, explicada_por_pendentes: false,
}

const conciliacao = (extra: Partial<Extract<ConciliacaoExtrato, { ok: true }>> = {}): ConciliacaoExtrato => ({
  ok: true, conta: "Conta Teste", janela_dias: 3, ja_importados: [],
  vinculos: [{
    indice: 0, data_movimento: "2026-05-04", descricao_movimento: "LOJA TESTE", valor_movimento: -37.8,
    previsto: false, data: "2026-05-03", descricao: "Compra LOJA TESTE", forca: "par forte", marcado: true,
  }],
  conferencia,
  assinatura: "a".repeat(32),
  ...extra,
})

const BASE = "/api/configuracoes/importacao/extrato"
const PDF = "%PDF-sintetico"

type Respostas = Partial<Record<"previa" | "conciliacao" | "importar", { status?: number; corpo: unknown }>>

function mockar(respostas: Respostas = {}, leitura: ExtratoTela = tela) {
  return mockarGravacao({ extrato: leitura }, (caminho) => {
    const nome = caminho.split("/").pop() as keyof Respostas
    const padrao = { previa: { corpo: previa() }, conciliacao: { corpo: conciliacao() },
                     importar: { corpo: { ok: true, mensagem: "Extrato importado: 2 movimento(s)." } } }
    return respostas[nome] ?? padrao[nome] ?? { status: 404, corpo: { detail: "sem mock" } }
  })
}

function escolherArquivo(nome = "extrato_teste.pdf", conteudo = PDF) {
  const arquivo = new File([conteudo], nome, { type: "application/pdf" })
  fireEvent.change(screen.getByLabelText("Arquivo PDF do extrato"), { target: { files: [arquivo] } })
}

const postsPara = (api: { posts: Post[] }, nome: string) =>
  api.posts.filter((p) => p.caminho === `${BASE}/${nome}`)

async function abrirPrevia(api: { posts: Post[] }) {
  render(<ExtratoBancario />)
  await screen.findByLabelText("Arquivo PDF do extrato")
  escolherArquivo()
  await screen.findByTestId("extrato-previa")
  await waitFor(() => expect(postsPara(api, "conciliacao")).toHaveLength(1))
  await screen.findByTestId("extrato-conciliacao")
}

afterEach(() => vi.unstubAllGlobals())

describe("Extrato bancário", () => {
  it("antes do arquivo mostra os bancos e o recado; não grava nada", async () => {
    const api = mockar()
    render(<ExtratoBancario />)
    expect(await screen.findByText("Selecione um PDF para visualizar a prévia antes de gravar.")).toBeInTheDocument()
    expect(within(screen.getByLabelText("Banco do extrato")).getAllByRole("option").map((o) => o.textContent))
      .toEqual(["Banco Teste", "Banco Teste Dois"])
    expect(screen.queryByRole("button", { name: "Importar extrato" })).not.toBeInTheDocument()
    expect(api.gets).toEqual([BASE])
    expect(api.posts).toEqual([])
  })

  it("leitura antiga que termina depois da nova é descartada: vale o último arquivo escolhido", async () => {
    const leitores: { nome: string; terminar: () => void }[] = []
    class LeitorLento {
      result: string | null = null
      onload: (() => void) | null = null
      onerror: (() => void) | null = null
      readAsDataURL(f: File) {
        leitores.push({ nome: f.name, terminar: () => { this.result = `data:application/pdf;base64,${btoa(f.name)}`; this.onload?.() } })
      }
    }
    vi.stubGlobal("FileReader", LeitorLento)
    const api = mockar()
    render(<ExtratoBancario />)
    await screen.findByLabelText("Arquivo PDF do extrato")
    escolherArquivo("extrato_a.pdf")
    escolherArquivo("extrato_b.pdf")
    leitores[1].terminar()
    expect(await screen.findByTestId("extrato-previa")).toBeInTheDocument()
    leitores[0].terminar()
    await new Promise((r) => setTimeout(r, 20))
    expect(postsPara(api, "previa")).toEqual([
      { caminho: `${BASE}/previa`, corpo: { nome: "extrato_b.pdf", conteudo: btoa("extrato_b.pdf"), banco: "Banco Teste" } },
    ])
  })

  it("prévia: cards, período, tabela editável e o saldo lido do extrato", async () => {
    const api = mockar()
    await abrirPrevia(api)
    expect(postsPara(api, "previa")[0].corpo).toEqual({ nome: "extrato_teste.pdf", conteudo: btoa(PDF), banco: "Banco Teste" })
    expect(screen.getByTestId("kpi-extrato-arquivo").textContent).toContain("2 movimento(s) lido(s)")
    expect(screen.getByTestId("kpi-extrato-entradas").textContent).toContain("500,00")
    expect(screen.getByTestId("kpi-extrato-saidas").textContent).toContain("37,80")
    expect(screen.getByTestId("kpi-extrato-pendentes").textContent).toContain("1 classificados")
    expect(screen.getByText("Período identificado: 04/05/2026 a 05/05/2026.")).toBeInTheDocument()
    const tabela = screen.getByRole("table", { name: "Prévia do extrato" })
    expect(within(tabela).getByText("Pix enviado")).toBeInTheDocument()
    expect(screen.getByLabelText("Descrição da linha 1")).toHaveValue("LOJA TESTE")
    expect(screen.getByLabelText("Categoria da linha 2")).toHaveValue("Pendente")
    expect(screen.getByLabelText("Data do saldo final")).toHaveValue("2026-05-06")
    expect(screen.getByLabelText("Saldo final do extrato (R$)")).toHaveValue(2462.2)
    expect(screen.getByText(/Saldo lido do próprio extrato/)).toBeInTheDocument()
    expect(postsPara(api, "conciliacao")[0].corpo).toMatchObject({
      banco: "Banco Teste", data_saldo: "2026-05-06", valor_saldo: 2462.2, desmarcar: [],
      edicoes: [
        { descricao: "LOJA TESTE", direcao: "saida", valor: -37.8, categoria: "Mercado" },
        { descricao: "PESSOA TESTE", direcao: "entrada", valor: 500, categoria: "Pendente" },
      ],
    })
    expect(screen.getByText(/Conta conciliada:/).textContent).toContain("Conta Teste")
    expect(screen.getByText("O saldo do app fecha com o do banco nesta data.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Importar extrato" })).toBeEnabled()
  })

  it("editar uma linha pede a conciliação de novo com a edição", async () => {
    const api = mockar()
    await abrirPrevia(api)
    fireEvent.change(screen.getByLabelText("Categoria da linha 2"), { target: { value: "Salário" } })
    await waitFor(() => expect(postsPara(api, "conciliacao")).toHaveLength(2))
    const edicoes = postsPara(api, "conciliacao")[1].corpo.edicoes as { categoria: string }[]
    expect(edicoes[1].categoria).toBe("Salário")
  })

  it("valor que não é número não vai à API e trava a importação", async () => {
    const api = mockar()
    await abrirPrevia(api)
    fireEvent.change(screen.getByLabelText("Valor da linha 1"), { target: { value: "" } })
    expect(await screen.findByText("Confira o valor da linha 1: ele precisa ser um número.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Importar extrato" })).toBeDisabled()
    await new Promise((r) => setTimeout(r, 400))
    expect(postsPara(api, "conciliacao")).toHaveLength(1)
  })

  it("desmarcar um par manda `desmarcar` e a importação segue o que a API marcou", async () => {
    let concs = 0
    const api = mockarGravacao({ extrato: tela }, (caminho) => {
      if (caminho.endsWith("/previa")) return { corpo: previa() }
      if (caminho.endsWith("/conciliacao")) {
        concs += 1
        const base = conciliacao() as Extract<ConciliacaoExtrato, { ok: true }>
        return { corpo: { ...base, vinculos: base.vinculos.map((v) => ({ ...v, marcado: concs === 1 })) } }
      }
      return { corpo: { ok: true, mensagem: "Extrato importado." } }
    })
    await abrirPrevia(api)
    const caixa = screen.getByRole("checkbox", { name: /LOJA TESTE/ })
    expect(caixa).toBeChecked()
    fireEvent.click(caixa)
    expect(caixa).not.toBeChecked()
    await waitFor(() => expect(postsPara(api, "conciliacao")).toHaveLength(2))
    expect(postsPara(api, "conciliacao")[1].corpo.desmarcar).toEqual([0])
    const botao = screen.getByRole("button", { name: "Importar extrato" })
    await waitFor(() => expect(botao).toBeEnabled())
    fireEvent.click(botao)
    await waitFor(() => expect(postsPara(api, "importar")).toHaveLength(1))
    expect(postsPara(api, "importar")[0].corpo).toMatchObject({ vincular: [] })
  })

  it("importar manda as edições, o saldo e os pares marcados; depois relê a aba e limpa o arquivo", async () => {
    const api = mockar()
    await abrirPrevia(api)
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    expect(await screen.findByText("Extrato importado: 2 movimento(s).")).toBeInTheDocument()
    expect(postsPara(api, "importar")[0].corpo).toMatchObject({
      nome: "extrato_teste.pdf", conteudo: btoa(PDF), banco: "Banco Teste", vincular: [0],
      assinatura: "a".repeat(32), data_saldo: "2026-05-06", valor_saldo: 2462.2,
    })
    await waitFor(() => expect(api.gets).toEqual([BASE, BASE]))
    expect(screen.queryByTestId("extrato-previa")).not.toBeInTheDocument()
  })

  it("importação recusada mostra a mensagem da API", async () => {
    const api = mockar({ importar: { corpo: { ok: false, mensagem: "Nada para importar." } } })
    await abrirPrevia(api)
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    expect(await screen.findByText("Nada para importar.")).toBeInTheDocument()
    expect(screen.getByTestId("extrato-previa")).toBeInTheDocument()
  })

  it.each([
    [{ ...conferencia, fecha: false, explicada_por_pendentes: true, pendente: 500, diferenca: 500 },
     "A diferença é exatamente o total dos movimentos sem categoria", "500,00"],
    [{ ...conferencia, fecha: false, diferenca: 12.5, pendente: 0 }, "algum lançamento falta ou sobra no app", "12,50"],
  ])("conferência que não fecha explica a diferença", async (conf, texto, diferenca) => {
    const api = mockar({ conciliacao: { corpo: conciliacao({ conferencia: conf }) } })
    await abrirPrevia(api)
    expect(screen.getByText(new RegExp(texto))).toBeInTheDocument()
    expect(screen.getByTestId("kpi-extrato-conf-diferenca").textContent).toContain(diferenca)
    expect(screen.queryByText("O saldo do app fecha com o do banco nesta data.")).not.toBeInTheDocument()
  })

  it("linhas já importadas e extrato sem par aparecem como recado", async () => {
    const api = mockar({ conciliacao: { corpo: conciliacao({ ja_importados: [0, 1], vinculos: [] }) } })
    await abrirPrevia(api)
    expect(screen.getByText("2 linha(s) deste extrato já foram importadas antes e serão ignoradas.")).toBeInTheDocument()
    expect(screen.getByText(/Nenhum movimento deste extrato tem par/).textContent).toContain("3 dias")
  })

  it("conciliação indisponível mostra o aviso e deixa importar", async () => {
    const aviso = "Conciliação indisponível agora (sem banco conectado). A importação segue normal."
    const api = mockar({ conciliacao: { corpo: { ok: false, aviso, janela_dias: 3 } } })
    render(<ExtratoBancario />)
    await screen.findByLabelText("Arquivo PDF do extrato")
    escolherArquivo()
    expect(await screen.findByText(aviso)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    await waitFor(() => expect(postsPara(api, "importar")).toHaveLength(1))
    expect(postsPara(api, "importar")[0].corpo).toMatchObject({ vincular: [], assinatura: null })
  })

  it("pares que mudaram desde a conferência: a API recusa, a tela refaz a conciliação e importa com a nova", async () => {
    const recado = "Os lançamentos do app mudaram desde a conferência dos pares. Confira os pares de novo antes de importar."
    let concs = 0
    let imports = 0
    const api = mockarGravacao({ extrato: tela }, (caminho) => {
      if (caminho.endsWith("/previa")) return { corpo: previa() }
      if (caminho.endsWith("/conciliacao")) {
        concs += 1
        return { corpo: conciliacao({ assinatura: (concs === 1 ? "a" : "b").repeat(32) }) }
      }
      imports += 1
      return imports === 1 ? { status: 422, corpo: { detail: recado } }
        : { corpo: { ok: true, mensagem: "Extrato importado." } }
    })
    await abrirPrevia(api)
    fireEvent.click(screen.getByRole("button", { name: "Importar extrato" }))
    expect(await screen.findByText(recado)).toBeInTheDocument()
    await waitFor(() => expect(postsPara(api, "conciliacao")).toHaveLength(2))
    // A prévia fica na tela; o botão volta quando a conciliação nova chega.
    expect(screen.getByTestId("extrato-previa")).toBeInTheDocument()
    const botao = screen.getByRole("button", { name: "Importar extrato" })
    await waitFor(() => expect(botao).toBeEnabled())
    fireEvent.click(botao)
    expect(await screen.findByText("Extrato importado.")).toBeInTheDocument()
    expect(postsPara(api, "importar").map((p) => p.corpo.assinatura)).toEqual(["a".repeat(32), "b".repeat(32)])
  })

  it("arquivo acima do limite não chega à API", async () => {
    const api = mockar({}, { ...tela, tamanho_maximo: 4 })
    render(<ExtratoBancario />)
    await screen.findByLabelText("Arquivo PDF do extrato")
    escolherArquivo()
    expect(await screen.findByText(/O arquivo passa do limite de/)).toBeInTheDocument()
    expect(api.posts).toEqual([])
  })

  it("PDF sem texto mostra o aviso da prévia e não oferece importar", async () => {
    const aviso = "O PDF parece ser escaneado ou uma imagem; não foi possível ler o texto."
    const vazio = previa({ linhas: [], aviso, pode_importar: false,
      resumo: { ...previa().resumo, movimentos: 0, entradas: 0, saidas: 0 } })
    const api = mockar({ previa: { corpo: vazio } })
    render(<ExtratoBancario />)
    await screen.findByLabelText("Arquivo PDF do extrato")
    escolherArquivo()
    expect(await screen.findByText(aviso)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Importar extrato" })).not.toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 400))
    expect(postsPara(api, "conciliacao")).toEqual([])
  })

  it("modo de demonstração mostra o aviso e trava a importação", async () => {
    const aviso = "A gravação está desabilitada neste ambiente; a prévia continua disponível."
    const api = mockar({}, { ...tela, mock: true, aviso_mock: aviso })
    await abrirPrevia(api)
    expect(screen.getByText(aviso)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Importar extrato" })).toBeDisabled()
  })

  it("trocar o banco pede a prévia de novo", async () => {
    const api = mockar()
    await abrirPrevia(api)
    fireEvent.change(screen.getByLabelText("Banco do extrato"), { target: { value: "Banco Teste Dois" } })
    await waitFor(() => expect(postsPara(api, "previa")).toHaveLength(2))
    expect(postsPara(api, "previa")[1].corpo).toMatchObject({ banco: "Banco Teste Dois" })
  })

  it("últimas conferências: as que fecham e as que mostram a diferença", async () => {
    mockar({}, { ...tela, conferencias: [
      { conta: "Conta Teste", data_saldo: "2026-05-06", saldo_extrato: 100, saldo_app: 100, diferenca: 0, fecha: true },
      { conta: "Conta Teste", data_saldo: "2026-04-30", saldo_extrato: 100, saldo_app: 90, diferenca: 10, fecha: false },
    ] })
    render(<ExtratoBancario />)
    const lista = await screen.findByTestId("extrato-ultimas-conferencias")
    const itens = within(lista).getAllByRole("listitem").map((li) => li.textContent ?? "")
    expect(itens[0]).toMatch(/^✅ 06\/05\/2026 · Conta Teste · banco/)
    expect(itens[0]).not.toContain("diferença")
    expect(itens[1]).toMatch(/^⚠️ 30\/04\/2026/)
    expect(itens[1]).toContain("diferença")
  })

  it("conferências que não puderam ser lidas viram um recado curto", async () => {
    mockar({}, { ...tela, conferencias: null })
    render(<ExtratoBancario />)
    expect(await screen.findByText("As últimas conferências de saldo não puderam ser lidas agora.")).toBeInTheDocument()
  })
})
