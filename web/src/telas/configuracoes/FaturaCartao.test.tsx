import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { mockarGravacao } from "@/test/gravacao"
import { AtualizacaoApp } from "./AtualizacaoApp"
import { FaturaCartao } from "./FaturaCartao"
import type { FaturaTela, PreviaFatura } from "./tipos"

// Tudo sintético (repositório público): contas, lojas e valores inventados.
const tela: FaturaTela = {
  contas: [{ id: "conta-um", nome: "Cartão Teste Um" }, { id: "conta-dois", nome: "Cartão Teste Dois" }],
  aviso_sem_conta: null,
  vencimento_padrao: "2026-12-10",
  linhas_previa: 80,
  tamanho_maximo: 5 * 1024 * 1024,
}

const previa = (extra: Partial<PreviaFatura> = {}): PreviaFatura => ({
  arquivo: "fatura_2026-12-10.csv",
  vencimento: "2026-12-10",
  vencimento_do_nome: "2026-12-10",
  total_linhas: 2,
  linhas: [
    { linha: 1, compra: "2026-11-05", vencimento: "2026-12-10", final: "1111", categoria: "Mercado",
      descricao: "LOJA TESTE", parcela: "3/12", tipo: "despesa", valor: 37.8 },
    { linha: 2, compra: "2026-11-06", vencimento: "2026-12-10", final: "2222", categoria: "-",
      descricao: "Estorno LOJA TESTE", parcela: "", tipo: "crédito", valor: -10 },
  ],
  erros: [],
  erros_extra: 0,
  resumo: { total_bruto: 47.8, compras_reais: 37.8, tarifas: 0, pagamentos: 0, estornos: 10, creditos: 10, net_total: 27.8 },
  parceladas: 1,
  cartoes: ["1111", "2222"],
  pode_importar: true,
  ...extra,
})

const BASE = "/api/configuracoes/importacao/fatura"

function escolherArquivo(nome = "fatura_2026-12-10.csv", conteudo = "a;b\n1;2\n") {
  const arquivo = new File([conteudo], nome, { type: "text/csv" })
  fireEvent.change(screen.getByLabelText("Arquivo CSV da fatura"), { target: { files: [arquivo] } })
}

afterEach(() => vi.unstubAllGlobals())

describe("Fatura do cartão", () => {
  it("antes do arquivo mostra contas e vencimento padrão, com o botão de anexar destacado; não grava nada", async () => {
    const api = mockarGravacao({ fatura: tela }, () => ({ corpo: {} }))
    render(<FaturaCartao />)
    expect(await screen.findByLabelText("Vencimento da fatura")).toHaveValue("2026-12-10")
    expect(screen.queryByText("Selecione uma fatura CSV para visualizar a prévia e importar.")).not.toBeInTheDocument()
    expect(screen.getByLabelText("Arquivo CSV da fatura").className).toContain("file:bg-[var(--cor-info)]")
    expect(within(screen.getByLabelText("Conta do cartão")).getAllByRole("option").map((o) => o.textContent))
      .toEqual(["Cartão Teste Um", "Cartão Teste Dois"])
    expect(screen.queryByRole("button", { name: "Importar fatura" })).not.toBeInTheDocument()
    expect(api.gets).toEqual([BASE])
    expect(api.posts).toEqual([])
  })

  it("sem conta de cartão mostra o aviso da API no lugar da escolha", async () => {
    mockarGravacao({ fatura: { ...tela, contas: [], aviso_sem_conta: "Cadastre uma conta do tipo cartão de crédito antes de importar." } },
      () => ({ corpo: {} }))
    render(<FaturaCartao />)
    expect(await screen.findByText("Cadastre uma conta do tipo cartão de crédito antes de importar.")).toBeInTheDocument()
    expect(screen.queryByLabelText("Conta do cartão")).not.toBeInTheDocument()
  })

  it("leitura antiga que termina depois da nova é descartada: vale o último arquivo escolhido", async () => {
    // FileReader controlado: cada leitura só termina quando o teste manda.
    const leitores: { nome: string; terminar: () => void }[] = []
    class LeitorLento {
      result: string | null = null
      onload: (() => void) | null = null
      onerror: (() => void) | null = null
      readAsDataURL(f: File) {
        leitores.push({ nome: f.name, terminar: () => { this.result = `data:text/csv;base64,${btoa(f.name)}`; this.onload?.() } })
      }
    }
    vi.stubGlobal("FileReader", LeitorLento)
    const api = mockarGravacao({ fatura: tela }, () => ({ corpo: previa() }))
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo("fatura_a.csv")
    escolherArquivo("fatura_b.csv")
    expect(leitores.map((l) => l.nome)).toEqual(["fatura_a.csv", "fatura_b.csv"])
    leitores[1].terminar()
    expect(await screen.findByTestId("fatura-previa")).toBeInTheDocument()
    leitores[0].terminar()
    await new Promise((r) => setTimeout(r, 20))
    expect(api.posts).toEqual([{ caminho: `${BASE}/previa`, corpo: { nome: "fatura_b.csv", conteudo: btoa("fatura_b.csv") } }])
  })

  it("arquivo escolhido pede a prévia em base64, sem vencimento, e mostra cards e tabela da API", async () => {
    const api = mockarGravacao({ fatura: tela }, () => ({ corpo: previa() }))
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    expect(await screen.findByTestId("fatura-previa")).toBeInTheDocument()
    expect(api.posts).toEqual([{ caminho: `${BASE}/previa`, corpo: { nome: "fatura_2026-12-10.csv", conteudo: btoa("a;b\n1;2\n") } }])
    expect(screen.getByTestId("kpi-fatura-arquivo").textContent).toContain("2 lançamento(s) válidos")
    expect(screen.getByTestId("kpi-fatura-liquido").textContent).toContain("27,80")
    expect(screen.getByTestId("kpi-fatura-creditos").textContent).toContain("Estornos:")
    expect(screen.getByTestId("kpi-fatura-parceladas").textContent).toContain("1")
    expect(screen.getByTestId("kpi-fatura-cartoes").textContent).toContain("1111, 2222")
    const tabela = screen.getByRole("table", { name: "Prévia da fatura" })
    expect(within(tabela).getByText("LOJA TESTE")).toBeInTheDocument()
    expect(within(tabela).getByText("05/11/2026")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Importar fatura" })).toBeEnabled()
  })

  it("trocar o vencimento pede a prévia de novo com a data escolhida", async () => {
    const api = mockarGravacao({ fatura: tela }, () => ({ corpo: previa() }))
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    await screen.findByTestId("fatura-previa")
    fireEvent.change(screen.getByLabelText("Vencimento da fatura"), { target: { value: "2026-12-15" } })
    await waitFor(() => expect(api.posts).toHaveLength(2))
    expect(api.posts[1].corpo).toMatchObject({ vencimento: "2026-12-15" })
  })

  it("erros da leitura aparecem (até cinco + contagem) e travam a importação", async () => {
    mockarGravacao({ fatura: tela }, () => ({
      corpo: previa({ erros: ["Erro sintético um.", "Erro sintético dois."], erros_extra: 3, pode_importar: false }),
    }))
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    expect(await screen.findByText("Erro sintético um.")).toBeInTheDocument()
    expect(screen.getByText("+ 3 erro(s) adicionais.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Importar fatura" })).toBeDisabled()
  })

  it("prévia sem linha válida mostra o recado e não oferece botões", async () => {
    mockarGravacao({ fatura: tela }, () => ({ corpo: previa({ total_linhas: 0, linhas: [], pode_importar: false }) }))
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    expect(await screen.findByText("Nenhuma linha válida encontrada na fatura.")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Importar fatura" })).not.toBeInTheDocument()
  })

  it("arquivo acima do limite é recusado na tela, sem chamar a API", async () => {
    const api = mockarGravacao({ fatura: { ...tela, tamanho_maximo: 4 } }, () => ({ corpo: previa() }))
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo("grande.csv", "conteudo grande")
    expect(await screen.findByText("O arquivo passa do limite de 0 MB.")).toBeInTheDocument()
    expect(api.posts).toEqual([])
  })

  it("prévia recusada pela API mostra a mensagem dela", async () => {
    mockarGravacao({ fatura: tela }, () => ({ status: 422, corpo: { detail: "Arquivo sintético inválido." } }))
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    expect(await screen.findByText("Arquivo sintético inválido.")).toBeInTheDocument()
  })

  it("importar envia arquivo, vencimento e conta escolhida e mostra a mensagem da API", async () => {
    const api = mockarGravacao({ fatura: tela }, (caminho) => caminho.endsWith("/previa")
      ? { corpo: previa() }
      : { corpo: { ok: true, mensagem: "Fatura importada: 2 novo(s) lançamento(s), 0 duplicado(s) ignorado(s).", inseridos: 2, ignorados: 0 } })
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    fireEvent.change(screen.getByLabelText("Conta do cartão"), { target: { value: "conta-dois" } })
    escolherArquivo()
    fireEvent.click(await screen.findByRole("button", { name: "Importar fatura" }))
    expect(await screen.findByText("Fatura importada: 2 novo(s) lançamento(s), 0 duplicado(s) ignorado(s).")).toBeInTheDocument()
    expect(api.posts[1]).toEqual({
      caminho: `${BASE}/importar`,
      corpo: { nome: "fatura_2026-12-10.csv", conteudo: btoa("a;b\n1;2\n"), vencimento: "2026-12-10", conta: "conta-dois" },
    })
  })

  it("importação recusada mostra a mensagem da API como falha", async () => {
    mockarGravacao({ fatura: tela }, (caminho) => caminho.endsWith("/previa")
      ? { corpo: previa() }
      : { status: 503, corpo: { detail: "Não foi possível gravar a fatura agora." } })
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    fireEvent.click(await screen.findByRole("button", { name: "Importar fatura" }))
    expect(await screen.findByTestId("saida-acao")).toHaveTextContent("Não foi possível gravar a fatura agora.")
  })

  it("corrigir pagamentos chama a API com a conta e mostra o resultado", async () => {
    const api = mockarGravacao({ fatura: tela }, (caminho) => caminho.endsWith("/previa")
      ? { corpo: previa() }
      : { corpo: { ok: true, corrigidos: 0, mensagem: "Nenhum lançamento incorreto encontrado." } })
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    fireEvent.click(await screen.findByRole("button", { name: "🔧 Corrigir pagamentos" }))
    expect(await screen.findByText("Nenhum lançamento incorreto encontrado.")).toBeInTheDocument()
    expect(api.posts[1]).toEqual({ caminho: `${BASE}/corrigir-pagamentos`, corpo: { conta: "conta-um" } })
  })

  it("limpar pede confirmação; cancelar não grava; confirmar manda confirmar: true", async () => {
    const api = mockarGravacao({ fatura: tela }, (caminho) => caminho.endsWith("/previa")
      ? { corpo: previa() }
      : { corpo: { ok: true, apagados: 2, mensagem: "2 lançamento(s) apagado(s)." } })
    render(<FaturaCartao />)
    await screen.findByLabelText("Arquivo CSV da fatura")
    escolherArquivo()
    fireEvent.click(await screen.findByRole("button", { name: "🗑️ Limpar fatura" }))
    expect(screen.getByText(/apagará todos os lançamentos CSV da fatura com vencimento 10\/12\/2026/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Cancelar" }))
    expect(api.posts).toHaveLength(1)
    fireEvent.click(screen.getByRole("button", { name: "🗑️ Limpar fatura" }))
    fireEvent.click(screen.getByRole("button", { name: "✅ Confirmar limpeza" }))
    expect(await screen.findByText("2 lançamento(s) apagado(s).")).toBeInTheDocument()
    expect(api.posts[1]).toEqual({ caminho: `${BASE}/limpar`, corpo: { conta: "conta-um", vencimento: "2026-12-10", confirmar: true } })
  })
})

describe("Atualização de dados", () => {
  it("tem as subabas do Streamlit mais a Planilha, e todas gravam pela web", async () => {
    mockarGravacao({ fatura: tela, extrato: { bancos: ["Banco Teste"], mock: false, aviso_mock: null,
      tamanho_maximo: 1024, conferencias: [] }, cnpj: { extensoes: ["ofx"], mock: false, aviso_mock: null,
      tamanho_maximo: 1024 }, investimentos: {
      lotes: { b3: { titulo: "📊 B3", explicacao: "B3.", extensoes: ["xlsx"], tipos: [] },
               tesouro: { titulo: "🏦 Tesouro", explicacao: "Tesouro.", extensoes: ["xlsx"], tipos: [] } },
      nomad: { titulo: "🌎 Nomad", explicacao: "Nomad.", extensoes: ["pdf"] }, tem_dono: true,
      tamanho_maximo: 1024, total_maximo: 4096, max_arquivos_lote: 60, max_arquivos_nomad: 300 },
      csv: { tipos: [{ chave: "transacoes", rotulo: "Transações", obrigatorias: ["descricao"], opcionais: [],
             valores_tipo: ["receita"], modelo_csv: "descricao\n" }], extensoes: ["csv"], linhas_maximas: 5000,
             tamanho_maximo: 1024, tem_dono: true } }, () => ({ corpo: {} }))
    render(<AtualizacaoApp />)
    expect(screen.getAllByRole("tab").map((a) => a.getAttribute("aria-label"))).toEqual(["💳 Controle Financeiro", "📈 Investimentos", "🏢 CNPJ", "📄 Planilha"])
    expect(await screen.findByText("Fatura do cartão")).toBeInTheDocument()
    expect(screen.getByText("Extrato bancário")).toBeInTheDocument()
    expect(await screen.findByLabelText("Arquivo PDF do extrato")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "🏢 CNPJ" }))
    expect(await screen.findByLabelText("Extrato da conta da empresa (OFX)")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "📈 Investimentos" }))
    expect(await screen.findByLabelText("Arquivos — 📊 B3")).toBeInTheDocument()
    expect(screen.getByText("Arquivos da carteira")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("tab", { name: "📄 Planilha" }))
    expect(await screen.findByLabelText("Arquivo da planilha")).toBeInTheDocument()
    expect(screen.queryByText(/continua no app Streamlit/)).not.toBeInTheDocument()
  })
})
