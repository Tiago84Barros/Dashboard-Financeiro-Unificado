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
    chave, rotulo, divisao: `DIVISÃO ${chave}`, no_lugar_pct: 62, falta_aportar: 1500, meses: 2, resumo: [`RESUMO ${chave}`],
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

const abrirDetalhes = async () => fireEvent.click(await screen.findByRole("button", { name: "Mostrar detalhes" }))

describe("ProgressoDivisao", () => {
  it("abre com os gráficos e deixa a tabela e os textos nos detalhes", async () => {
    mockar(painel())
    render(<ProgressoDivisao />)
    expect(await screen.findByText("62%")).toBeInTheDocument()
    expect(screen.getByText("chega no alvo em cerca de 2 meses")).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Hoje: Ações brasileiras 50,0%, FIIs 10,0%" })).toBeInTheDocument()
    expect(screen.getByRole("img", { name: "Alvo: Ações brasileiras 30,0%, FIIs 20,0%" })).toBeInTheDocument()
    const barras = screen.getByRole("list", { name: "Hoje e alvo de cada classe" })
    expect(barras).toHaveTextContent("20,0 acima")
    expect(barras).toHaveTextContent("10,0 abaixo")
    const destino = screen.getByRole("list", { name: "Destino do próximo aporte" })
    expect(within(destino).getAllByRole("listitem")).toHaveLength(1)
    expect(destino).toHaveTextContent("FIIs")
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    expect(screen.queryByText("POR DENTRO")).not.toBeInTheDocument()
    await abrirDetalhes()
    expect(screen.getByRole("table")).toBeInTheDocument()
    expect(screen.getByText("POR DENTRO")).toBeInTheDocument()
  })

  it("cada classe tem a sua cor, e o que não tem classe fica em cinza", async () => {
    const r = referencia("estrategia", "Minha estratégia")
    const fora = { ...r.linhas[0], classe: "sem_classe", rotulo: "Fora", atual_pct: 5, alvo_pct: 0 }
    mockar(painel({ referencias: [{ ...r, linhas: [...r.linhas, fora] }] }))
    render(<ProgressoDivisao />)
    const itens = within(await screen.findByRole("list", { name: "Hoje e alvo de cada classe" })).getAllByRole("listitem")
    expect(itens[0].innerHTML).toContain("var(--cat-3)")
    expect(itens[1].innerHTML).toContain("var(--cat-2)")
    expect(itens[2].innerHTML).not.toContain("var(--cat-")
  })

  it("sem aporte informado diz onde informar e não mostra destino", async () => {
    const r = referencia("estrategia", "Minha estratégia")
    mockar(painel({ aporte: null, referencias: [{ ...r, meses: null, linhas: r.linhas.map((l) => ({ ...l, aportar: 0 })) }] }))
    render(<ProgressoDivisao />)
    expect(await screen.findByText("Não informado")).toBeInTheDocument()
    expect(screen.getByText(/informe na sua estratégia/)).toBeInTheDocument()
    expect(screen.queryByText("Para onde levar o próximo aporte")).not.toBeInTheDocument()
  })

  it("em Investimentos compara com a estratégia, deixa trocar e não oferece gravação", async () => {
    const urls = mockar(painel())
    render(<ProgressoDivisao />)
    await abrirDetalhes()
    expect(screen.getByText("RESUMO estrategia")).toBeInTheDocument()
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
    await abrirDetalhes()
    expect(screen.queryByText("Do próximo aporte")).not.toBeInTheDocument()
  })

  it("quando só aporte não leva ao alvo, a falta aparece como N/D e não como zero", async () => {
    const r = referencia("estrategia", "Minha estratégia")
    mockar(painel({ referencias: [{ ...r, falta_aportar: null, meses: null, linhas: r.linhas.map((l) => ({ ...l, falta: null })) }] }))
    render(<ProgressoDivisao />)
    await abrirDetalhes()
    expect(within(screen.getByRole("table")).getAllByText("N/D")).toHaveLength(2)
    expect(screen.getByText("Só aporte não basta")).toBeInTheDocument()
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
    texto: "TEXTO DA NOTA", hoje: "HOJE DA NOTA", aviso: null, detalhes: ["DETALHE DA NOTA"],
    etfs: [{ ticker: "SPY", nome: "NOME", pct_total: 24 }],
  }

  it("mostra a fatia e os fundos de índice do mercado pedido", async () => {
    const urls = mockar(nota)
    render(<NotaDivisao mercado="us" />)
    expect(await screen.findByText("TEXTO DA NOTA")).toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Fundos de índice" })).toHaveTextContent("24,0% do patrimônio")
    expect(screen.getByText("HOJE DA NOTA")).toBeInTheDocument()
    expect(screen.queryByText("DETALHE DA NOTA")).not.toBeVisible()
    expect(urls()).toEqual(["/api/configuracoes/estrategia/divisao/criacao/us"])
  })

  it("falha da nota é nomeada", async () => {
    mockar({ detail: "x" }, 503)
    render(<NotaDivisao mercado="b3" />)
    expect(await screen.findByText(/Não foi possível ler a divisão do patrimônio/)).toBeInTheDocument()
  })
})
