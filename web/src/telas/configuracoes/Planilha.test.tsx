import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { type Post, mockarGravacao } from "@/test/gravacao"
import { Planilha } from "./Planilha"
import type { PlanilhaTela, RespostaPlanilha, ResumoPlanilha } from "./tipos"

// Tudo sintético (repositório público): tickers, nomes de arquivo e contagens inventados.
const tela = (extra: Partial<PlanilhaTela> = {}): PlanilhaTela => ({
  tipos: [
    { chave: "transacoes", rotulo: "Transações (receitas e despesas)", obrigatorias: ["descricao", "valor", "data_competencia", "tipo"],
      opcionais: ["data_pagamento", "status"], valores_tipo: ["receita", "despesa", "transferencia"],
      modelo_csv: "descricao;valor;data_competencia;tipo\nSalario teste;1000;2026-01-05;receita\n" },
    { chave: "operacoes", rotulo: "Operações de investimento (compra e venda)", obrigatorias: ["ticker", "tipo", "quantidade", "preco_unitario", "data_operacao"],
      opcionais: ["taxas", "corretora"], valores_tipo: ["compra", "venda"],
      modelo_csv: "ticker;tipo;quantidade;preco_unitario;data_operacao\nAAAA3;compra;10;20;2026-01-05\n" },
  ],
  extensoes: ["csv", "xlsx"], linhas_maximas: 5000, tamanho_maximo: 5 * 1024 * 1024, tem_dono: true, ...extra,
})

const resumo = (extra: Partial<ResumoPlanilha> = {}): ResumoPlanilha => ({
  status: "partial_success", simulado: true, linhas_validas: 2, transactions_imported: 0, incomes_imported: 0,
  duplicates_skipped: 0, rows_skipped: 1, gravadas: 0, avisos: [], avisos_total: 0,
  erros: ["Linha 4: tipo inválido"], erros_total: 1, ...extra,
})

const simulacao: RespostaPlanilha = {
  resumo: resumo(),
  previa: { colunas: ["ticker", "tipo"], linhas: [["AAAA3", "compra"], ["BBBB4", "venda"]], total: 3 },
}

const BASE = "/api/configuracoes/importacao/csv"
type Respostas = Partial<Record<"simular" | "importar", { status?: number; corpo: unknown }>>

function mockar(respostas: Respostas = {}, leitura: PlanilhaTela = tela()) {
  return mockarGravacao({ csv: leitura }, (caminho) => {
    const nome = caminho.split("/").pop() as keyof Respostas
    const padrao = {
      simular: { corpo: simulacao },
      importar: { corpo: { resumo: resumo({ simulado: false, status: "success", transactions_imported: 2, gravadas: 2, erros: [], erros_total: 0, rows_skipped: 0 }) } },
    }
    return respostas[nome] ?? padrao[nome] ?? { status: 404, corpo: { detail: "sem mock" } }
  })
}

const escolher = (arquivo: File) =>
  fireEvent.change(screen.getByLabelText("Arquivo da planilha"), { target: { files: [arquivo] } })
const postsPara = (api: { posts: Post[] }, nome: string) => api.posts.filter((p) => p.caminho === `${BASE}/${nome}`)

afterEach(() => vi.unstubAllGlobals())

describe("Importação de planilha", () => {
  it("mostra as colunas do tipo escolhido e troca ao mudar o tipo", async () => {
    mockar()
    render(<Planilha />)
    await screen.findByLabelText("Arquivo da planilha")
    expect(screen.getByText(/descricao, valor, data_competencia, tipo/)).toBeInTheDocument()
    expect(screen.getByText(/receita, despesa, transferencia/)).toBeInTheDocument()
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "operacoes" } })
    expect(screen.getByText(/ticker, tipo, quantidade, preco_unitario, data_operacao/)).toBeInTheDocument()
    expect(screen.getByText(/compra, venda/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Simular" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled()
  })

  it("baixa o modelo do tipo escolhido como CSV", async () => {
    mockar()
    const blobs: Blob[] = []
    const nomes: string[] = []
    // O jsdom não tem createObjectURL: entra só neste teste e sai no fim.
    Object.assign(URL, { createObjectURL: (b: Blob) => { blobs.push(b); return "blob:modelo" }, revokeObjectURL: () => {} })
    const clique = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      nomes.push(this.download)
    })
    try {
      render(<Planilha />)
      await screen.findByLabelText("Arquivo da planilha")
      fireEvent.change(screen.getByRole("combobox"), { target: { value: "operacoes" } })
      fireEvent.click(screen.getByRole("button", { name: "⬇️ Baixar modelo (.csv)" }))
      expect(nomes).toEqual(["modelo_operacoes.csv"])
      expect(await blobs[0].text()).toContain("AAAA3;compra")
    } finally {
      clique.mockRestore()
      Reflect.deleteProperty(URL, "createObjectURL")
      Reflect.deleteProperty(URL, "revokeObjectURL")
    }
  })

  it("simula sem gravar e mostra a prévia e as linhas com problema", async () => {
    const api = mockar()
    render(<Planilha />)
    await screen.findByLabelText("Arquivo da planilha")
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "operacoes" } })
    escolher(new File(["sintetico"], "operacoes-teste.csv"))
    fireEvent.click(screen.getByRole("button", { name: "Simular" }))
    expect(await screen.findByText(/Simulação: 2 linha\(s\) válida\(s\) seriam importadas\. Nada foi gravado\./)).toBeInTheDocument()
    const [post] = postsPara(api, "simular")
    expect(post.corpo).toEqual({ tipo: "operacoes", nome: "operacoes-teste.csv", conteudo: btoa("sintetico") })
    expect(postsPara(api, "importar")).toHaveLength(0)
    expect(screen.getByText("Primeiras linhas do arquivo (2 de 3)")).toBeInTheDocument()
    expect(screen.getByText("BBBB4")).toBeInTheDocument()
    expect(screen.getByText("• Linha 4: tipo inválido")).toBeInTheDocument()
    expect(screen.getByTestId("kpi-planilha-validas")).toHaveTextContent("2")
    // O arquivo continua escolhido: dá para importar logo depois da simulação.
    expect(screen.getByRole("button", { name: "Importar" })).toBeEnabled()
  })

  it("importa só depois da confirmação e limpa o campo", async () => {
    const api = mockar()
    render(<Planilha />)
    await screen.findByLabelText("Arquivo da planilha")
    escolher(new File(["sintetico"], "transacoes-teste.xlsx"))
    fireEvent.click(screen.getByRole("button", { name: "Importar" }))
    expect(postsPara(api, "importar")).toHaveLength(0)
    fireEvent.click(screen.getByRole("button", { name: "Sim, importar" }))
    expect(await screen.findByText("✅ Importação concluída — 2 registros novos.")).toBeInTheDocument()
    expect(postsPara(api, "importar")[0].corpo).toEqual({ tipo: "transacoes", nome: "transacoes-teste.xlsx", conteudo: btoa("sintetico") })
    expect(screen.getByTestId("kpi-planilha-novos")).toHaveTextContent("2")
    await waitFor(() => expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled())
  })

  it("recusa arquivo grande antes de enviar", async () => {
    const api = mockar({}, tela({ tamanho_maximo: 4 }))
    render(<Planilha />)
    await screen.findByLabelText("Arquivo da planilha")
    escolher(new File(["arquivo-grande"], "grande-teste.csv"))
    expect(screen.getByText(/O arquivo passa de/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Simular" })).toBeDisabled()
    expect(api.posts).toHaveLength(0)
  })

  it("mostra o erro da API sem quebrar a tela", async () => {
    mockar({ simular: { status: 422, corpo: { detail: "Envie um arquivo .csv ou .xlsx." } } })
    render(<Planilha />)
    await screen.findByLabelText("Arquivo da planilha")
    escolher(new File(["sintetico"], "planilha-teste.csv"))
    fireEvent.click(screen.getByRole("button", { name: "Simular" }))
    expect(await screen.findByText(/Envie um arquivo \.csv ou \.xlsx\./)).toBeInTheDocument()
  })

  it("sem dono no servidor, simula mas não importa", async () => {
    mockar({}, tela({ tem_dono: false }))
    render(<Planilha />)
    await screen.findByLabelText("Arquivo da planilha")
    expect(screen.getByText(/não tem dono configurado/)).toBeInTheDocument()
    escolher(new File(["sintetico"], "planilha-teste.csv"))
    expect(screen.getByRole("button", { name: "Simular" })).toBeEnabled()
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled()
  })
})
