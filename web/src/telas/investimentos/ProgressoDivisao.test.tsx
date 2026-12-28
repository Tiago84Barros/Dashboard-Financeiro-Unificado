import { fireEvent, render, screen, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import type { NotaCriacao, PainelDivisao, ReferenciaDivisao } from "./estrategiaApi"
import { NotaDivisao } from "./NotaDivisao"
import { ProgressoDivisao } from "./ProgressoDivisao"

// Dados 100% sintéticos (repositório público). A conta é da API: aqui só o que a tela mostra e envia.
afterEach(() => vi.unstubAllGlobals())

const BOTAO = "Usar a divisão dos estudos na minha estratégia"
const ADOTAR = { asset_class_targets: { renda_fixa: 10, acoes_br: 30, fiis: 20, exterior: 40 } }

function referencia(chave: string, rotulo: string): ReferenciaDivisao {
  return {
    chave, rotulo, divisao: `DIVISÃO ${chave}`, resumo: [`RESUMO ${chave}`],
    linhas: [{ classe: "acoes_br", rotulo: "Ações brasileiras", valor: 500, atual_pct: 50, alvo_pct: 30,
               diferenca_pp: 20, aportar: 0, falta: 0 },
             { classe: "fiis", rotulo: "FIIs", valor: 100, atual_pct: 10, alvo_pct: 20,
               diferenca_pp: -10, aportar: 1000, falta: 1500 }],
  }
}

function painel(extra: Partial<PainelDivisao> = {}): PainelDivisao {
  return {
    avisos: [], vazio: null, sem_divisao: null, aporte: 1000, padrao: "estrategia",
    referencias: [referencia("estrategia", "Minha estratégia"), referencia("estudo", "Divisão dos estudos")],
    por_dentro: ["POR DENTRO"], estudo: "ESTUDO", origem: "ORIGEM", limites: ["LIMITE"], adotar: ADOTAR, ...extra,
  }
}

function mockar(corpo: unknown, status = 200) {
  const fn = vi.fn(async (_url: string) => new Response(JSON.stringify(corpo), { status }))
  vi.stubGlobal("fetch", fn)
  return () => fn.mock.calls.map(([u]) => new URL(u, "http://localhost").pathname)
}

describe("ProgressoDivisao", () => {
  it("em Investimentos compara com a estratégia, deixa trocar e não oferece gravação", async () => {
    const urls = mockar(painel())
    render(<ProgressoDivisao />)
    expect(await screen.findByText("RESUMO estrategia")).toBeInTheDocument()
    const tabela = screen.getByRole("table")
    expect(within(tabela).getByText("+20,0")).toBeInTheDocument()
    expect(within(tabela).getByText("-10,0")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("radio", { name: "Divisão dos estudos" }))
    expect(screen.getByText("RESUMO estudo")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: BOTAO })).not.toBeInTheDocument()
    expect(urls()).toEqual(["/api/configuracoes/estrategia/divisao"])
  })

  it("sem aporte mensal não mostra a coluna do próximo aporte", async () => {
    mockar(painel({ aporte: null }))
    render(<ProgressoDivisao />)
    await screen.findByText("RESUMO estrategia")
    expect(screen.queryByText("Do próximo aporte")).not.toBeInTheDocument()
  })

  it("quando só aporte não leva ao alvo, a falta aparece como N/D e não como zero", async () => {
    const r = referencia("estrategia", "Minha estratégia")
    mockar(painel({ referencias: [{ ...r, linhas: r.linhas.map((l) => ({ ...l, falta: null })) }] }))
    render(<ProgressoDivisao />)
    await screen.findByText("RESUMO estrategia")
    expect(within(screen.getByRole("table")).getAllByText("N/D")).toHaveLength(2)
  })

  it("com rascunho aberto grava a divisão dos estudos só no clique", async () => {
    const salvar = vi.fn()
    mockar(painel({ rascunho: { id: "r1", revisao: "v2" } }))
    render(<ProgressoDivisao edicao salvar={salvar} />)
    const botao = await screen.findByRole("button", { name: BOTAO })
    expect(salvar).not.toHaveBeenCalled()
    fireEvent.click(botao)
    expect(salvar).toHaveBeenCalledExactlyOnceWith("v2", ADOTAR)
  })

  it("sem rascunho explica como usar a divisão", async () => {
    mockar(painel({ rascunho: null }))
    render(<ProgressoDivisao edicao salvar={vi.fn()} />)
    expect(await screen.findByText(/comece ou edite a estratégia/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: BOTAO })).not.toBeInTheDocument()
  })
})

describe("NotaDivisao", () => {
  const nota: NotaCriacao = {
    texto: "TEXTO DA NOTA", estudo: null, aviso: null, limite: "LIMITE DA NOTA",
    etfs: [{ ticker: "SPY", nome: "NOME", pct_total: 24 }],
  }

  it("mostra a fatia e os fundos de índice do mercado pedido", async () => {
    const urls = mockar(nota)
    render(<NotaDivisao mercado="us" />)
    expect(await screen.findByText("TEXTO DA NOTA")).toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Fundos de índice do estudo" })).toHaveTextContent("24,0% do patrimônio")
    expect(urls()).toEqual(["/api/configuracoes/estrategia/divisao/criacao/us"])
  })

  it("falha da nota é nomeada", async () => {
    mockar({ detail: "x" }, 503)
    render(<NotaDivisao mercado="b3" />)
    expect(await screen.findByText(/Não foi possível ler a divisão do patrimônio/)).toBeInTheDocument()
  })
})
