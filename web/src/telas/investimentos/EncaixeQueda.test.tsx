import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { EncaixeQueda } from "./EncaixeQueda"
import type { CalculoEncaixe, EncaixeInicial, ResultadoEncaixe } from "./estrategiaApi"

// Dados 100% sintéticos (repositório público). A conta é da API: aqui só o que a tela mostra e envia.
afterEach(() => vi.unstubAllGlobals())

const ROTA = "/api/configuracoes/estrategia/encaixe"

function inicial(extra: Partial<EncaixeInicial> = {}): EncaixeInicial {
  return {
    valor_carteira: 200000, exemplo: false, queda_salva_pct: null, rascunho: null,
    tabela: [
      { oscila_pct: 0, brasil_pct: 0, outros_paises_pct: 0 },
      { oscila_pct: 20, brasil_pct: 11.1, outros_paises_pct: 15.1 },
      { oscila_pct: 45, brasil_pct: 29, outros_paises_pct: 35.4 },
    ],
    avisos_fixos: ["FIXO PASSADO", "FIXO RECOMENDA", "FIXO RESERVA"], legenda: "LEGENDA DA TABELA",
    origem: "ORIGEM DA TABELA", avisos: [], ...extra,
  }
}

function resultado(extra: Partial<ResultadoEncaixe> = {}): ResultadoEncaixe {
  return {
    situacao: "PASSA", motivo: "MOTIVO DO PLANO", teto_pct: 20, oscila_pct: 45, oscila_max_pct: 45,
    incompleto: false, passado: "PASSADO DO PLANO", avisos: [], ...extra,
  }
}

function calculo(extra: Partial<CalculoEncaixe> = {}): CalculoEncaixe {
  return {
    teto: "TEXTO DO TETO", plano: resultado(),
    carteira: resultado({ situacao: "CABE", motivo: "MOTIVO DA CARTEIRA", passado: null }), avisos: [], ...extra,
  }
}

interface Post { caminho: string; corpo: Record<string, unknown> }

function mockar(dados: EncaixeInicial, conta: CalculoEncaixe | null = calculo()) {
  const posts: Post[] = []
  vi.stubGlobal("fetch", vi.fn(async (u: string, init?: RequestInit) => {
    const { pathname } = new URL(u, "http://localhost")
    if (pathname === "/api/chat/token") return new Response(JSON.stringify({ cabecalho: "X-Token", token: "t" }))
    if (init?.method === "POST") {
      posts.push({ caminho: pathname, corpo: JSON.parse(String(init.body)) })
      return conta ? new Response(JSON.stringify(conta))
        : new Response(JSON.stringify({ detail: "FALHA NEUTRA" }), { status: 503 })
    }
    return new Response(JSON.stringify(dados))
  }))
  return posts
}

const mover = (v: number) =>
  fireEvent.change(screen.getByRole("slider"), { target: { value: String(v) } })

describe("EncaixeQueda", () => {
  it("sem resposta: pergunta, não supõe valor e não faz a conta", async () => {
    const posts = mockar(inicial())
    render(<EncaixeQueda revisao="r1" />)
    expect(await screen.findByText(/Você ainda não respondeu/)).toBeInTheDocument()
    expect(screen.getByRole("slider")).toHaveAttribute("aria-valuetext", "sem resposta")
    await new Promise((r) => setTimeout(r, 400))
    expect(posts).toEqual([])
    for (const t of ["FIXO PASSADO", "FIXO RECOMENDA", "FIXO RESERVA", "LEGENDA DA TABELA", "ORIGEM DA TABELA"])
      expect(screen.getByText(t)).toBeVisible()
  })

  it("mover o controle põe a queda em reais na pergunta e pede a conta à API", async () => {
    const posts = mockar(inicial())
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByRole("slider")
    mover(20)
    const pergunta = screen.getByTestId("pergunta-queda")
    expect(pergunta.textContent).toMatch(/R\$\s200\.000/)
    expect(pergunta.textContent).toMatch(/R\$\s160\.000/)
    expect(pergunta.textContent).toMatch(/um ano para voltar/)
    expect(await screen.findByText("TEXTO DO TETO")).toBeInTheDocument()
    expect(posts).toEqual([{ caminho: ROTA, corpo: { queda_pct: 20, rf_oscila_pct: null } }])
    expect(within(screen.getByRole("region", { name: "Seu plano" })).getByText("MOTIVO DO PLANO")).toBeInTheDocument()
    expect(within(screen.getByRole("region", { name: "Sua carteira de hoje" })).getByText("MOTIVO DA CARTEIRA"))
      .toBeInTheDocument()
  })

  it("queda salva já abre respondida", async () => {
    const posts = mockar(inicial({ queda_salva_pct: 25 }))
    render(<EncaixeQueda revisao="r1" />)
    expect(await screen.findByText("TEXTO DO TETO")).toBeInTheDocument()
    expect(posts[0].corpo).toEqual({ queda_pct: 25, rf_oscila_pct: null })
  })

  it("zero é resposta, não falta de resposta", async () => {
    const posts = mockar(inicial({ queda_salva_pct: 0 }))
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByText("TEXTO DO TETO")
    expect(posts[0].corpo.queda_pct).toBe(0)
  })

  it("arrastar rápido faz um pedido só, com o último valor", async () => {
    const posts = mockar(inicial())
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByRole("slider")
    mover(10); mover(15); mover(30)
    await screen.findByText("TEXTO DO TETO")
    expect(posts.map((p) => p.corpo.queda_pct)).toEqual([30])
  })

  it("a parte da renda fixa que oscila é opcional e vai na conta", async () => {
    const posts = mockar(inicial({ queda_salva_pct: 20 }))
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByText("TEXTO DO TETO")
    fireEvent.change(screen.getByLabelText(/Quanto da sua renda fixa/), { target: { value: "40" } })
    await waitFor(() => expect(posts.at(-1)?.corpo).toEqual({ queda_pct: 20, rf_oscila_pct: 40 }))
    fireEvent.change(screen.getByLabelText(/Quanto da sua renda fixa/), { target: { value: "" } })
    await waitFor(() => expect(posts.at(-1)?.corpo).toEqual({ queda_pct: 20, rf_oscila_pct: null }))
  })

  it("renda fixa fora de 0 a 100 avisa e não vai para a API", async () => {
    const posts = mockar(inicial({ queda_salva_pct: 20 }))
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByText("TEXTO DO TETO")
    fireEvent.change(screen.getByLabelText(/Quanto da sua renda fixa/), { target: { value: "140" } })
    expect(await screen.findByText(/de 0 a 100/)).toBeInTheDocument()
    await new Promise((r) => setTimeout(r, 400))
    expect(posts).toHaveLength(1)
  })

  it("sem carteira lida, diz que o valor é um exemplo e mostra a falha", async () => {
    mockar(inicial({ exemplo: true, valor_carteira: 100000, avisos: ["CARTEIRA FORA"] }), calculo({ carteira: null }))
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByRole("slider")
    mover(20)
    expect(screen.getByText(/é um exemplo/)).toBeInTheDocument()
    expect(screen.getByText(/CARTEIRA FORA/)).toBeInTheDocument()
    await screen.findByText("TEXTO DO TETO")
    expect(screen.queryByRole("region", { name: "Sua carteira de hoje" })).toBeNull()
  })

  it("salva só com edição aberta, e só a queda", async () => {
    mockar(inicial({ rascunho: { id: "id-1", revisao: "rev-1" } }))
    const salvar = vi.fn()
    render(<EncaixeQueda revisao="r1" salvar={salvar} />)
    await screen.findByRole("slider")
    expect(screen.queryByRole("button", { name: /Salvar esta resposta/ })).toBeNull()
    mover(30)
    fireEvent.click(await screen.findByRole("button", { name: /Salvar esta resposta/ }))
    expect(salvar).toHaveBeenCalledWith("rev-1", { max_drawdown_tolerance_pct: 30 })
  })

  it("sem edição aberta, diz como mudar e não oferece salvar", async () => {
    mockar(inicial({ queda_salva_pct: 20 }))
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByText("TEXTO DO TETO")
    mover(30)
    expect(screen.queryByRole("button", { name: /Salvar/ })).toBeNull()
    expect(screen.getByText(/edite a estratégia/)).toBeInTheDocument()
  })

  it("mostra a tabela inteira e marca o teto da resposta", async () => {
    mockar(inicial({ queda_salva_pct: 20 }))
    render(<EncaixeQueda revisao="r1" />)
    await screen.findByText("TEXTO DO TETO")
    const tabela = screen.getByRole("table")
    expect(within(tabela).getAllByRole("row")).toHaveLength(4)
    expect(within(tabela).getByText(/20%.*seu limite/)).toBeInTheDocument()
    expect(within(tabela).getByText("35,4%")).toBeInTheDocument()
  })

  it("falha da conta aparece e não deixa resultado velho na tela", async () => {
    mockar(inicial({ queda_salva_pct: 20 }), null)
    render(<EncaixeQueda revisao="r1" />)
    expect(await screen.findByRole("alert")).toHaveTextContent("FALHA NEUTRA")
    expect(screen.queryByText("TEXTO DO TETO")).toBeNull()
  })
})
