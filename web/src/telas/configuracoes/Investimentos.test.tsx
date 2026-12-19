import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { type Post, mockarGravacao } from "@/test/gravacao"
import { Investimentos } from "./Investimentos"
import type { InvestimentosTela, ResumoInvestimento, RespostaLote } from "./tipos"

// Tudo sintético (repositório público): nomes de arquivo, abas e contagens inventados.
const tela = (extra: Partial<InvestimentosTela> = {}): InvestimentosTela => ({
  lotes: {
    b3: { titulo: "📊 Dados Históricos B3 (.xlsx)", explicacao: "Envie **quantos** arquivos quiser.", extensoes: ["xlsx"], tipos: ["Negociação"] },
    tesouro: { titulo: "🏦 Dados Históricos Tesouro Direto (.xlsx)", explicacao: "Consolidado ou Analítico.", extensoes: ["xlsx"], tipos: ["Consolidado"] },
  },
  nomad: { titulo: "🌎 Dados Históricos Internacionais (.pdf)", explicacao: "Notas em PDF.", extensoes: ["pdf"] },
  tem_dono: true, tamanho_maximo: 5 * 1024 * 1024, total_maximo: 40 * 1024 * 1024,
  max_arquivos_lote: 60, max_arquivos_nomad: 300, ...extra,
})

const resumo = (extra: Partial<ResumoInvestimento> = {}): ResumoInvestimento => ({
  status: "success", records_imported: 7, transactions_imported: 5, incomes_imported: 2, positions_imported: 0,
  duplicates_skipped: 3, rows_skipped: 1, events_recorded: 0, avisos: [], avisos_total: 0, erros: 0,
  data_snapshot: null, instituicao: null, executado_em: "13/12/2026 10:00",
  arquivos_ignorados: 0, notas_ignorados: [], notas_total: 0,
  recalculo: { ok: true, posicoes: 4, operacoes: 9, alertas: 0 }, ...extra,
})

const lote = (extra: Partial<RespostaLote> = {}): RespostaLote => ({
  resumo: resumo(),
  por_arquivo: [{ arquivo: "negociacao-teste.xlsx", tipo: "Negociação", status: "success", novos: 7, duplicados: 3, ignorados: 1 }],
  recusados: [], ...extra,
})

const BASE = "/api/configuracoes/importacao/investimentos"
const B3 = "Arquivos — 📊 Dados Históricos B3 (.xlsx)"
const TESOURO = "Arquivos — 🏦 Dados Históricos Tesouro Direto (.xlsx)"
const NOMAD = "Arquivos — 🌎 Dados Históricos Internacionais (.pdf)"

type Respostas = Partial<Record<"importar" | "nomad" | "recalcular", { status?: number; corpo: unknown }>>

function mockar(respostas: Respostas = {}, leitura: InvestimentosTela = tela()) {
  return mockarGravacao({ investimentos: leitura }, (caminho) => {
    const nome = caminho.split("/").pop() as keyof Respostas
    const padrao = {
      importar: { corpo: lote() },
      nomad: { corpo: { resumo: resumo({ records_imported: 2 }) } },
      recalcular: { corpo: { ok: true, mensagem: "✅ 4 posições recalculadas a partir de 9 operações.", recalculo: null } },
    }
    return respostas[nome] ?? padrao[nome] ?? { status: 404, corpo: { detail: "sem mock" } }
  })
}

const arquivo = (nome: string, conteudo = "sintetico") => new File([conteudo], nome)
const escolher = (rotulo: string, arquivos: File[]) =>
  fireEvent.change(screen.getByLabelText(rotulo), { target: { files: arquivos } })
const postsPara = (api: { posts: Post[] }, nome: string) => api.posts.filter((p) => p.caminho === `${BASE}/${nome}`)

afterEach(() => vi.unstubAllGlobals())

describe("Importação de investimentos", () => {
  it("mostra os três blocos, o recado de senha e o Recalcular, sem as explicações dos arquivos", async () => {
    mockar()
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    expect(screen.getByLabelText(TESOURO)).toBeInTheDocument()
    expect(screen.getByLabelText(NOMAD)).toBeInTheDocument()
    expect(screen.getByText(/não solicita senha da B3, XP, Nomad ou banco/)).toBeInTheDocument()
    expect(screen.queryByText(/quantos/)).toBeNull()
    expect(screen.queryByText("Consolidado ou Analítico.")).toBeNull()
    expect(screen.queryByText("Notas em PDF.")).toBeNull()
    expect(screen.getByRole("button", { name: "Recalcular" })).toBeEnabled()
    for (const b of screen.getAllByRole("button", { name: "Importar" })) expect(b).toBeDisabled()
  })

  it("importa o lote da B3 com os arquivos em base64 e mostra o resumo do Streamlit", async () => {
    const api = mockar()
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    escolher(B3, [arquivo("negociacao-teste.xlsx"), arquivo("movimentacao-teste.xlsx")])
    fireEvent.click(screen.getByRole("button", { name: "Importar 2 arquivos" }))
    expect(await screen.findByText("✅ Importação concluída — 7 registros novos.")).toBeInTheDocument()
    const [post] = postsPara(api, "importar")
    expect(post.corpo.lote).toBe("b3")
    expect(post.corpo.arquivos).toEqual([
      { nome: "negociacao-teste.xlsx", conteudo: btoa("sintetico") },
      { nome: "movimentacao-teste.xlsx", conteudo: btoa("sintetico") },
    ])
    expect(screen.getByTestId("kpi-b3-principal")).toHaveTextContent("Operações")
    expect(screen.getByTestId("kpi-b3-principal")).toHaveTextContent("5")
    expect(screen.getByTestId("kpi-b3-duplicados")).toHaveTextContent("3")
    expect(screen.getByText(/Executado em 13\/12\/2026 10:00/)).toBeInTheDocument()
    expect(screen.getByText(/Carteira atualizada: 4 posições recalculadas a partir de 9 operações/)).toBeInTheDocument()
    expect(screen.getByText("Detalhe por arquivo (1)")).toBeInTheDocument()
    expect(screen.getByText(/Negociação · 7 novos · 3 duplicados · 1 ignorados/)).toBeInTheDocument()
    // O campo volta vazio: um segundo clique não reenvia o mesmo lote.
    expect(screen.getAllByRole("button", { name: "Importar" })[0]).toBeDisabled()
  })

  it("manda o lote do Tesouro com lote=tesouro e mostra Posições quando a importação traz foto", async () => {
    const api = mockar({ importar: { corpo: lote({ resumo: resumo({ positions_imported: 6, data_snapshot: "2026-11-30", instituicao: "Banco Teste" }) }) } })
    render(<Investimentos />)
    await screen.findByLabelText(TESOURO)
    escolher(TESOURO, [arquivo("tesouro-teste.xlsx")])
    fireEvent.click(screen.getAllByRole("button", { name: "Importar" })[1])
    await screen.findByTestId("resultado-tesouro")
    expect(postsPara(api, "importar")[0].corpo.lote).toBe("tesouro")
    expect(screen.getByTestId("kpi-tesouro-principal")).toHaveTextContent("Posições")
    expect(screen.getByText(/Data do snapshot: 2026-11-30 · Instituição: Banco Teste/)).toBeInTheDocument()
  })

  it("mostra os recusados e o 'nenhum arquivo' como o Streamlit", async () => {
    mockar({ importar: { corpo: { resumo: null, por_arquivo: [], recusados: [{ arquivo: "planilha-teste.xlsx", abas: ["Aba1", "Aba2"] }, { arquivo: "quebrado-teste.xlsx", abas: [] }] } } })
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    escolher(B3, [arquivo("planilha-teste.xlsx"), arquivo("quebrado-teste.xlsx")])
    fireEvent.click(screen.getByRole("button", { name: "Importar 2 arquivos" }))
    expect(await screen.findByText("⚠️ 2 arquivo(s) não reconhecido(s) — nenhum dado deles foi gravado.")).toBeInTheDocument()
    expect(screen.getByText(/abas encontradas: Aba1, Aba2/)).toBeInTheDocument()
    expect(screen.getByText(/abas encontradas: não foi possível abrir/)).toBeInTheDocument()
    expect(screen.queryByText("⚪ Nenhum arquivo foi importado.")).not.toBeInTheDocument()
  })

  it("lote vazio diz que nenhum arquivo foi importado", async () => {
    mockar({ importar: { corpo: { resumo: null, por_arquivo: [], recusados: [] } } })
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    escolher(B3, [arquivo("negociacao-teste.xlsx")])
    fireEvent.click(screen.getAllByRole("button", { name: "Importar" })[0])
    expect(await screen.findByText("⚪ Nenhum arquivo foi importado.")).toBeInTheDocument()
  })

  it("mostra falha, recálculo que falhou, avisos e arquivos ignorados", async () => {
    mockar({
      nomad: { corpo: { resumo: resumo({
        status: "failed", recalculo: { ok: false, posicoes: 0, operacoes: 0, alertas: 0 },
        avisos: ["Rode a migração de teste."], avisos_total: 1,
        arquivos_ignorados: 52, notas_ignorados: ["nota-teste-1.pdf"], notas_total: 52,
      }) } },
    })
    render(<Investimentos />)
    await screen.findByLabelText(NOMAD)
    escolher(NOMAD, [arquivo("nota-teste.pdf")])
    fireEvent.click(screen.getAllByRole("button", { name: "Importar" })[2])
    expect(await screen.findByText("❌ Falha na importação.")).toBeInTheDocument()
    expect(screen.getByText("📊 Não foi possível recalcular a carteira.")).toBeInTheDocument()
    expect(screen.getByText("⚠️ 1 aviso(s) para você")).toBeInTheDocument()
    expect(screen.getByText("• Rode a migração de teste.")).toBeInTheDocument()
    expect(screen.getByText(/52 arquivo\(s\) ignorado\(s\) intencionalmente/)).toBeInTheDocument()
    expect(screen.getByText("… e mais 51 arquivos.")).toBeInTheDocument()
  })

  it("a Nomad manda só os arquivos e mostra o resumo dela", async () => {
    const api = mockar()
    render(<Investimentos />)
    await screen.findByLabelText(NOMAD)
    escolher(NOMAD, [arquivo("nota-teste.pdf")])
    fireEvent.click(screen.getAllByRole("button", { name: "Importar" })[2])
    expect(await screen.findByText("✅ Importação concluída — 2 registros novos.")).toBeInTheDocument()
    expect(postsPara(api, "nomad")[0].corpo).toEqual({ arquivos: [{ nome: "nota-teste.pdf", conteudo: btoa("sintetico") }] })
    expect(screen.queryByText(/Detalhe por arquivo/)).not.toBeInTheDocument()
  })

  it("recusa no navegador arquivo grande, lote grande e arquivos demais, sem chamar a API", async () => {
    const api = mockar({}, tela({ tamanho_maximo: 4, total_maximo: 6, max_arquivos_lote: 2 }))
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    escolher(B3, [arquivo("grande-teste.xlsx", "12345")])
    expect(screen.getByText(/Um dos arquivos passa de/)).toBeInTheDocument()
    escolher(B3, [arquivo("a-teste.xlsx", "1234"), arquivo("b-teste.xlsx", "1234")])
    expect(screen.getByText(/Os arquivos somam mais de/)).toBeInTheDocument()
    escolher(B3, [arquivo("a-teste.xlsx", "1"), arquivo("b-teste.xlsx", "1"), arquivo("c-teste.xlsx", "1")])
    expect(screen.getByText("Escolha no máximo 2 arquivos por vez.")).toBeInTheDocument()
    expect(screen.getAllByRole("button", { name: "Importar" })[0]).toBeDisabled()
    expect(api.posts).toHaveLength(0)
  })

  it("mostra o erro da API sem perder o bloco", async () => {
    mockar({ importar: { status: 422, corpo: { detail: { codigo: "TOTAL_GRANDE", mensagem: "Os arquivos somam mais de 40 MB; envie em duas vezes." } } } })
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    escolher(B3, [arquivo("negociacao-teste.xlsx")])
    fireEvent.click(screen.getAllByRole("button", { name: "Importar" })[0])
    expect(await screen.findByRole("alert")).toBeInTheDocument()
    expect(screen.getByLabelText(B3)).toBeInTheDocument()
  })

  it("Recalcular pede confirmação e manda confirmar=true", async () => {
    const api = mockar()
    render(<Investimentos />)
    fireEvent.click(await screen.findByRole("button", { name: "Recalcular" }))
    expect(api.posts).toHaveLength(0)
    fireEvent.click(screen.getByRole("button", { name: "Sim, recalcular" }))
    expect(await screen.findByText("✅ 4 posições recalculadas a partir de 9 operações.")).toBeInTheDocument()
    expect(postsPara(api, "recalcular")[0].corpo).toEqual({ confirmar: true })
  })

  it("sem dono no servidor, Importar e Recalcular ficam desligados", async () => {
    mockar({}, tela({ tem_dono: false }))
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    escolher(B3, [arquivo("negociacao-teste.xlsx")])
    expect(screen.getAllByRole("button", { name: "Importar" })[0]).toBeDisabled()
    expect(screen.getByRole("button", { name: "Recalcular" })).toBeDisabled()
    expect(screen.getByText(/não tem dono configurado/)).toBeInTheDocument()
  })

  it("uma gravação por vez: enquanto a B3 importa, os outros botões ficam desligados", async () => {
    let soltar: () => void = () => {}
    const espera = new Promise<void>((r) => { soltar = r })
    mockar()
    const original = globalThis.fetch
    vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
      if (init?.method === "POST" && String(u).endsWith("/importar")) await espera
      return original(u, init)
    }))
    render(<Investimentos />)
    await screen.findByLabelText(B3)
    escolher(B3, [arquivo("negociacao-teste.xlsx")])
    escolher(NOMAD, [arquivo("nota-teste.pdf")])
    fireEvent.click(screen.getAllByRole("button", { name: "Importar" })[0])
    expect(await screen.findByText("Importando arquivo da B3…")).toBeInTheDocument()
    expect(screen.getAllByRole("button", { name: "Importar" })[1]).toBeDisabled()
    expect(screen.getByRole("button", { name: "Recalcular" })).toBeDisabled()
    soltar()
    await waitFor(() => expect(screen.queryByText("Importando arquivo da B3…")).not.toBeInTheDocument())
  })
})
